"""Staged, validated handbook rebuilds for the local persistent Chroma store."""

from __future__ import annotations

from datetime import datetime, timezone
import re
import uuid

from hr_assistant.config import settings
from hr_assistant.rag.ingestion import parse_handbook
from hr_assistant.rag.store_lifecycle import (
    active_collection_name,
    promote_collection,
    rollback_collection,
)


REQUIRED_METADATA = {
    "document_id", "document_title", "document_version", "effective_date",
    "chapter_number", "chapter_title", "policy_id", "section_title",
    "page_number", "pdf_page_index", "printed_page_number", "access_tier", "source_file",
}
TIER_RANK = {"ALL": 0, "MGR": 1, "HR": 2}


def create_staged_collection(
    records: list[dict] | None = None,
    *,
    collection_name: str | None = None,
    embedding_function=None,
) -> dict:
    """Embed parser output into a new collection without touching the active one."""
    from langchain_chroma import Chroma
    from langchain_core.documents import Document
    if embedding_function is None:
        from hr_assistant.rag.retriever import _embeddings

        embedding_function = _embeddings()

    if records is None:
        records = parse_handbook(settings.handbook_pdf_path)
    if not records:
        raise RuntimeError("Corrected parser returned no handbook chunks")
    ids = [record["id"] for record in records]
    if len(ids) != len(set(ids)):
        raise RuntimeError("Corrected parser returned duplicate chunk IDs")
    name = collection_name or f"deccan_handbook_stage_{uuid.uuid4().hex[:16]}"
    store = Chroma(
        collection_name=name,
        persist_directory=settings.vectorstore_path,
        embedding_function=embedding_function,
        create_collection_if_not_exists=True,
    )
    documents = [Document(page_content=record["text"], metadata=record["metadata"]) for record in records]
    for start in range(0, len(records), 64):
        store.add_documents(documents[start:start + 64], ids=ids[start:start + 64])
    if store._collection.count() != len(records):
        raise RuntimeError("Staged Chroma collection count differs from parser output")
    return {"collection_name": name, "chunk_count": len(records)}


def validate_collection(collection_name: str, records: list[dict] | None = None) -> dict:
    """Compare persisted staged content with parser output and SQLite policy ACLs."""
    import sqlite3
    from chromadb import PersistentClient

    if records is None:
        records = parse_handbook(settings.handbook_pdf_path)
    client = PersistentClient(path=settings.vectorstore_path)
    collection = client.get_collection(collection_name)
    if collection.count() != len(records):
        raise RuntimeError(f"Staged chunk count {collection.count()} != parsed count {len(records)}")
    stored = collection.get(include=["documents", "metadatas"])
    by_id = {
        chunk_id: (text, metadata)
        for chunk_id, text, metadata in zip(stored["ids"], stored["documents"], stored["metadatas"])
    }
    expected = {record["id"]: record for record in records}
    if len(by_id) != len(expected) or set(by_id) != set(expected):
        raise RuntimeError("Staged collection IDs differ from corrected parser output")

    db = sqlite3.connect(settings.database_path)
    try:
        rule_rows = db.execute(
            "SELECT allowed_columns FROM access_rules WHERE table_name='handbook_sections' AND scope='all'"
        ).fetchall()
        if not rule_rows:
            raise RuntimeError("SQLite has no all-scope handbook_sections rules")
        rule_tiers = set()
        for (allowlist,) in rule_rows:
            rule_tiers.update(re.findall(r"'([A-Z]+)'", allowlist or ""))
        section_tiers = {
            row[0]: (row[1], row[2])
            for row in db.execute("SELECT policy_id,chapter_no,access_tier FROM handbook_sections")
        }
        chapters = {
            row[0]: (row[1], row[2])
            for row in db.execute("SELECT chapter_no,title,access_tier FROM handbook_chapters")
        }
    finally:
        db.close()

    page_22 = []
    policy_ids = set()
    for chunk_id, record in expected.items():
        text, metadata = by_id[chunk_id]
        if text != record["text"] or metadata != record["metadata"]:
            raise RuntimeError(f"Staged content or metadata differs from parser for chunk {chunk_id}")
        if not REQUIRED_METADATA <= metadata.keys():
            raise RuntimeError("A staged handbook chunk is missing required source metadata")
        if metadata["document_id"] != "DFS-HR-HB-2027-V7" or metadata["document_version"] != "7.0":
            raise RuntimeError("A staged chunk has unexpected handbook source metadata")
        if metadata["source_file"] != settings.handbook_pdf_path.replace("\\", "/").split("/")[-1]:
            raise RuntimeError("A staged chunk has unexpected source filename")
        page = metadata["page_number"]
        if not isinstance(page, int) or page < 1 or metadata["pdf_page_index"] != page - 1:
            raise RuntimeError("A staged chunk has invalid PDF page metadata")
        printed = metadata["printed_page_number"]
        if printed is not None and (not isinstance(printed, int) or printed < 1):
            raise RuntimeError("A staged chunk has invalid printed page metadata")
        tier = metadata["access_tier"]
        if tier not in rule_tiers or tier not in TIER_RANK:
            raise RuntimeError("A staged chunk tier is not present in SQLite access_rules")
        if metadata["chapter_number"] not in chapters:
            raise RuntimeError("A staged chunk has an unknown handbook chapter")
        chapter_title, chapter_tier = chapters[metadata["chapter_number"]]
        if metadata["chapter_title"] != chapter_title:
            raise RuntimeError("A staged chunk chapter title disagrees with SQLite")
        if TIER_RANK[tier] < TIER_RANK[chapter_tier]:
            raise RuntimeError("A staged chunk is less restrictive than its SQLite chapter tier")
        policy_id = metadata["policy_id"]
        if policy_id != "unmatched":
            section = section_tiers.get(policy_id)
            if not section:
                raise RuntimeError("A staged policy ID is not present in SQLite")
            policy_ids.add(policy_id)
            if metadata["chapter_number"] != section[0]:
                raise RuntimeError("A staged policy chunk is assigned to the wrong chapter")
            if TIER_RANK[tier] < TIER_RANK[section[1]]:
                raise RuntimeError("A staged policy chunk is less restrictive than its SQLite tier")
        if page == 22:
            page_22.append(metadata)

    if not page_22:
        raise RuntimeError("Staged collection has no PDF page 22 chunks")
    if any(m["chapter_number"] != "07" or m["chapter_title"] != "Leave Policy" or m["printed_page_number"] != 22 for m in page_22):
        raise RuntimeError("PDF page 22 has incorrect chapter or printed-page metadata")
    if any(m["chapter_number"] == "D" or "Appendix D" in m["chapter_title"] for m in page_22):
        raise RuntimeError("PDF page 22 contains incorrect Appendix D metadata")
    if not {"DFS-LV-7.1", "DFS-LV-7.2"} <= policy_ids:
        raise RuntimeError("Staged collection is missing required page 22 leave policies")
    return {"chunk_count": len(by_id), "policy_count": len(policy_ids), "page_22_chunks": len(page_22), "tiers": sorted(rule_tiers)}


def validate_employee_annual_leave(collection_name: str | None = None) -> dict:
    """Run semantic retrieval as an Employee and check SQLite-derived tier scope."""
    from hr_assistant.database.connection import connect
    from hr_assistant.database.repository import HRRepository
    from hr_assistant.rag.retriever import search
    from hr_assistant.security.authorization import Authorizer

    db = connect()
    try:
        employee = HRRepository(db).identity("kavya.gill")
        if employee is None or employee.role != "EMPLOYEE":
            raise RuntimeError("Configured Employee demonstration identity was not found")
        allowed_tiers = Authorizer(db).handbook_tiers(employee)
        rule = db.execute(
            "SELECT allowed_columns FROM access_rules WHERE role=? AND table_name='handbook_sections'",
            (employee.role,),
        ).fetchone()
        if allowed_tiers != {"ALL"} or not rule or "'ALL'" not in rule[0]:
            raise RuntimeError("Employee handbook tier is inconsistent with SQLite access_rules")
    finally:
        db.close()

    results = search("What is the annual leave policy?", employee, top_k=3, collection_name=collection_name)
    if not results:
        raise RuntimeError("Employee annual-leave retrieval returned no authorized evidence")
    if any(result["metadata"].get("access_tier") not in allowed_tiers for result in results):
        raise RuntimeError("Employee retrieval returned a tier outside SQLite authorization")
    by_policy = {result["metadata"].get("policy_id"): result["metadata"] for result in results}
    if not {"DFS-LV-7.1", "DFS-FAQ-29.3"} <= by_policy.keys():
        raise RuntimeError("Employee annual-leave retrieval did not return the expected policy evidence")
    for policy_id in ("DFS-LV-7.1", "DFS-FAQ-29.3"):
        metadata = by_policy[policy_id]
        if metadata.get("document_title") != "Deccan Financial Services Employee Handbook" or metadata.get("document_version") != "7.0":
            raise RuntimeError("Employee retrieval returned incomplete source metadata")
        if not metadata.get("chapter_title") or not metadata.get("section_title") or not metadata.get("page_number"):
            raise RuntimeError("Employee retrieval returned incomplete chapter/section/page metadata")
    for result in results:
        metadata = result["metadata"]
        if metadata.get("page_number") == 22 and (
            metadata.get("chapter_number") != "07"
            or metadata.get("chapter_title") != "Leave Policy"
            or metadata.get("printed_page_number") != 22
        ):
            raise RuntimeError("Employee retrieval returned stale PDF page 22 metadata")
    return {"identity_role": employee.role, "authorized_tiers": sorted(allowed_tiers), "results": [by_policy[p] for p in ("DFS-LV-7.1", "DFS-FAQ-29.3")]}


def promote_and_verify(collection_name: str) -> dict:
    """Validate stage, back up active data, switch pointer, and auto-rollback on failure."""
    records = parse_handbook(settings.handbook_pdf_path)
    staged = validate_collection(collection_name, records)
    retrieval = validate_employee_annual_leave(collection_name)
    backup = promote_collection(collection_name)
    try:
        if active_collection_name() != collection_name:
            raise RuntimeError("Promoted collection is not the active collection")
        post_stage = validate_collection(collection_name, records)
        post_retrieval = validate_employee_annual_leave()
        return {
            "active_collection": collection_name,
            "backup_collection": backup,
            "chunk_count": post_stage["chunk_count"],
            "validation": post_stage,
            "employee_retrieval": post_retrieval,
        }
    except Exception as exc:
        restored = rollback_collection()
        raise RuntimeError(
            f"Post-promotion validation failed; active collection rolled back to {restored}"
        ) from exc


def rebuild_and_promote() -> dict:
    records = parse_handbook(settings.handbook_pdf_path)
    staged = create_staged_collection(records)
    validate_collection(staged["collection_name"], records)
    validate_employee_annual_leave(staged["collection_name"])
    return promote_and_verify(staged["collection_name"])

