# Source inspection: supplied project folder

## Inventory

| Source | Found | Inspection result |
|---|---:|---|
| `IMP_1.md` | Yes | Master requirements for Implementation 1, phased order, acceptance criteria, plus cross-implementation requirements. |
| `deccan_hr_database_100_employees/deccan_hr_100.sqlite` | Yes | Copied unchanged to `data/database/deccan_hr.sqlite`; supplied validation run: 38 passed, 0 failed. |
| `schema.sql` | Yes | Copied to `data/source/schema.sql`; SQLite introspection independently enumerated actual schema objects. |
| `validate_db.py` | Yes | Copied to `scripts/validate_db.py`, executed successfully. |
| Database README | Yes | Copied to `data/source/database_README.md`; synthetic data, snapshot 2026-12-07. |
| CSV exports | Folder exists | All CSV names inventoried in source pack; use originals for optional cross-check. |
| ZIP archive named by brief | No | No ZIP file present in source folder; the expanded database pack is available. |
| Employee Handbook PDF | Yes | `Deccan_Financial_Services_Employee_Handbook_v7.pdf`, 88 pages; metadata identifies Version 7.0, effective 2027-01-01, document ID DFS-HR-HB-2027-V7. |
| Capstone brief PDF | Yes | Present but not treated as the app handbook. |

## Database summary

See `database_schema.md` for actual schema and `access_control_matrix.md` for all 56 role/table rules. Actual objects include 23 business tables, two views, the audit log, and SQLite sequence table. `roles` has EMPLOYEE/ALL, MANAGER/MGR, HR_ADMIN/HR, PAYROLL_ADMIN/HR. `users_roles` contains 100 mappings. Employee count 100; leave applications 457; balances 368; payroll 286; training records 504; handbook chapters 34 and sections 203. Counts and exact schemas are generated from the SQLite source copy.

## Handbook tiers

Handbook metadata schema has `ALL`, `MGR`, `HR`. Source role scope differs intentionally: employees get ALL; managers ALL+MGR; HR_ADMIN/PAYROLL_ADMIN ALL+MGR+HR. The actual per-section and per-chapter tier assignments are in database metadata. PDF page index is retained separately from printed policy `page_start`. Restricted POSH inquiries are absent from the supplied database.

## Proposed architecture

FastAPI and Streamlit frontend; trusted server-side identity resolution; deterministic authorization from `access_rules`; parameterized read-only repository; page-aware PDF parser and tier-filtered Chroma retriever; LangChain tools and LangGraph routing; optional LangSmith tracing; MCP server; SQLite audit log. Each component is kept in a separate module.

## Risks and ambiguities

1. The ZIP file is absent; expanded source files were used.
2. The handbook parser and vector ingestion can be prepared, but policy-to-page alignment and visual PDF inspection need human review after successful extraction.
3. Database permissions grant HR_ADMIN broad rows including disciplinary actions and payroll, while the additional brief calls for case-owner/need-to-know, anonymized medical/EAP, POSH, and payroll-specific limits. POSH/EAP repositories are not supplied; do not imply access exists. Any narrower safeguard requires source-specific mapping not represented in the schema.
4. The database `access_rules` has no query for own employee row under `directory_columns_only`; own profile uses a safe field projection.
5. MCP identity propagation and production OIDC are interfaces only until an identity provider and secret/configuration strategy exist.
6. API demo token is a username and must only be used locally.
7. No OpenAI API key was supplied, so live model, embeddings, LangSmith, and Chroma ingestion cannot be executed in this build environment.
8. Required complete source CSV cross-check and PDF visual review remain outstanding.

## Phase 1 validation report

- Source SQLite supplied validator: PASS, 38 checks, 0 failed.
- PDF metadata/page count: PASS, 88 pages, PDF 1.4, unencrypted.
- SQLite integrity and foreign-key checks: PASS via supplied validator.
- Source ZIP inventory: not found.
- All 88 pages were extracted with PyMuPDF and indexed in `handbook_extracted_inventory.md`; 190 policy IDs detected. 13 metadata entries (form/appendix directory items) have no matching ID in PDF text and need manual alignment review. Visual layout review is outstanding.
