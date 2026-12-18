from pathlib import Path
import hashlib, re, sqlite3
from bisect import bisect_right

POLICY_ID_PATTERN = re.compile(r"DFS-[A-Z]+-[A-Z0-9]+(?:\.\d+)*")


def _compact_heading_text(value: str) -> str:
    """Normalize PDF headings, including headings with spaced-out letters."""
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _find_chapter_heading_page(chapter: dict, page_texts: list[str]) -> int | None:
    """Find a chapter only where its numbered heading and title occur together.

    Matching the title alone is unsafe: contents pages and policy cross-references
    repeat chapter titles well before the actual chapter boundary.
    """
    number = str(chapter["no"]).strip()
    marker = f"appendix{number}" if number.isalpha() else f"chapter{int(number):02d}"
    title = _compact_heading_text(chapter["title"])
    for page_number, text in enumerate(page_texts, 1):
        compact = _compact_heading_text(text)
        marker_at = compact.find(marker)
        if marker_at < 0:
            continue
        # The title should be near the heading marker on this page, not merely
        # elsewhere on a contents or reference page.
        title_at = compact.find(title, marker_at)
        if title and title_at >= marker_at and title_at - marker_at <= 220:
            return page_number
    return None

def parse_handbook(path: str) -> list[dict]:
    """Extract tier-homogeneous, page-aware chunks from the supplied handbook."""
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("Install project dependencies (PyMuPDF) before handbook ingestion") from exc
    db=sqlite3.connect("data/database/deccan_hr.sqlite")
    sections={r[0]:{"chapter_no":r[1],"title":r[2],"tier":r[3],"page_start":r[4]} for r in db.execute("SELECT policy_id,chapter_no,title,access_tier,page_start FROM handbook_sections")}
    chapters=[{"no":r[0],"title":r[1],"tier":r[2],"start":r[3]} for r in db.execute("SELECT chapter_no,title,access_tier,page_start FROM handbook_chapters")]
    pdf=fitz.open(path); page_texts=[p.get_text("text") for p in pdf]
    # Database page_start values are the handbook's printed page numbers, which
    # match the PDF's 1-based page numbers for this source. Keep those trusted
    # boundaries; infer only missing ones from an actual numbered heading.
    for chapter in chapters:
        chapter["pdf_start"] = chapter["start"] or _find_chapter_heading_page(chapter, page_texts)
        section_pages=[r[0] for r in db.execute("SELECT page_start FROM handbook_sections WHERE chapter_no=? AND page_start IS NOT NULL",(chapter["no"],))]
        chapter["printed_start"]=chapter["start"] if chapter["start"] is not None else min(section_pages) if section_pages else None
    chapters=[c for c in chapters if c["pdf_start"] is not None]
    chapters.sort(key=lambda c:c["pdf_start"])
    starts=[c["pdf_start"] for c in chapters]
    rank={"ALL":0,"MGR":1,"HR":2}
    records=[]
    for page_number,text in enumerate(page_texts,1):
        chapter=chapters[max(0,bisect_right(starts,page_number)-1)] if chapters else None
        base_tier=chapter["tier"] if chapter else "ALL"
        matches=[m for m in POLICY_ID_PATTERN.finditer(text) if m.group() in sections]
        # Divide each PDF page at every known metadata policy ID so one vector chunk cannot
        # contain multiple policy access tiers. Unlabelled text inherits the chapter tier.
        boundaries=[0]+[m.start() for m in matches]+[len(text)]
        spans=[]
        if len(boundaries)==2:
            spans=[(0,len(text),None)]
        else:
            if boundaries[0]<boundaries[1]: spans.append((boundaries[0],boundaries[1],None))
            for j,m in enumerate(matches): spans.append((m.start(),boundaries[j+2],m.group()))
        for start,end,policy_id in spans:
            segment=text[start:end].strip()
            if not segment: continue
            section=sections.get(policy_id) if policy_id else None
            tier=section["tier"] if section else base_tier
            if rank.get(base_tier,2)>rank.get(tier,2): tier=base_tier
            metadata={"document_id":"DFS-HR-HB-2027-V7","document_title":"Deccan Financial Services Employee Handbook","document_version":"7.0","effective_date":"2027-01-01","chapter_number":section["chapter_no"] if section else chapter["no"] if chapter else "unknown","chapter_title":next((c["title"] for c in chapters if c["no"]==(section["chapter_no"] if section else chapter["no"] if chapter else None)),"Unmatched page"),"policy_id":policy_id or "unmatched","section_title":section["title"] if section else "Chapter content","page_number":page_number,"pdf_page_index":page_number-1,"printed_page_number":chapter["printed_start"]+(page_number-chapter["pdf_start"]) if chapter and chapter["printed_start"] is not None else None,"access_tier":tier,"source_file":Path(path).name}
            for n,offset in enumerate(range(0,len(segment),1500)):
                chunk=segment[offset:offset+1800]
                digest=hashlib.sha256(f"{page_number}:{policy_id}:{n}:{chunk}".encode()).hexdigest()
                records.append({"id":digest,"text":chunk,"metadata":metadata})
    return records

