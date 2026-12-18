# Handbook inspection

Source: `Deccan_Financial_Services_Employee_Handbook_v7.pdf` (copied as `data/source/handbook.pdf`). `pdfinfo` reports 88 unencrypted A4 pages, title Deccan Financial Services Employee Handbook v7.0, subject employee handbook effective 1 January 2027, and document identifier DFS-HR-HB-2027-V7. The database contains 34 chapter/appendix records and 203 policy section records. Allowed tiers are `ALL`, `MGR`, and `HR`.

The parser preserves one-based PDF page and zero-based page index. Database `page_start` is metadata for printed handbook references; it is not treated as a PDF page index. Before claiming full handbook inspection, the full extracted text, page labels, all tables/appendices, and page alignment should be reviewed and reconciled against the DB metadata. The source says POSH inquiry records are absent. HR-tier access must not be interpreted as access to absent records.


Full page-by-page extraction lead, detected policy IDs, and coverage checks are recorded in `handbook_extracted_inventory.md`. The first broad regular expression found 190 IDs and missed appendix series with an alpha segment; after correcting the pattern, parser tests confirm all 203 database policy IDs are represented in parsed handbook chunks. PDF page and printed page are stored separately, with printed page mapping derived from chapter title positions and section start metadata. Fine-grained legibility of every PDF table remains a manual follow-up.
