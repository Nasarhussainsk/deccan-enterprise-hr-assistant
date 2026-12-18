import os

import pytest

from hr_assistant.database.connection import connect
from hr_assistant.rag.ingestion import parse_handbook
from hr_assistant.security.authorization import Authorizer
from hr_assistant.security.identity import Identity


def test_pdf_page_22_chunks_keep_chapter_07_metadata():
    """Contents references to Appendix D must not move its chapter boundary."""
    records = parse_handbook("data/source/handbook.pdf")
    page_22 = [record["metadata"] for record in records if record["metadata"]["page_number"] == 22]

    assert page_22
    assert {meta["chapter_number"] for meta in page_22} == {"07"}
    assert all(meta["chapter_title"] == "Leave Policy" for meta in page_22)
    assert {meta["policy_id"] for meta in page_22} >= {"DFS-LV-7.1", "DFS-LV-7.2"}


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_RAG_TESTS") != "1",
    reason="Set RUN_LIVE_RAG_TESTS=1 to query the persisted Chroma collection using OpenAI embeddings.",
)
def test_existing_chroma_annual_leave_retrieval_is_employee_authorized():
    """Live retrieval smoke test; it loads, but never ingests, the existing collection."""
    from hr_assistant.config import settings
    from hr_assistant.rag.retriever import search

    assert os.path.isdir(settings.vectorstore_path), settings.vectorstore_path
    db = connect()
    try:
        row = db.execute(
            "SELECT user_id,username,employee_id,role,access_tier FROM users_roles "
            "WHERE username=? AND is_active=1",
            ("kavya.gill",),
        ).fetchone()
        assert row is not None
        employee = Identity(**dict(row))
        allowed_tiers = Authorizer(db).handbook_tiers(employee)
        assert allowed_tiers == {"ALL"}
        access_row = db.execute(
            "SELECT allowed_columns FROM access_rules "
            "WHERE role=? AND table_name='handbook_sections'",
            (employee.role,),
        ).fetchone()
        assert access_row is not None and "'ALL'" in access_row[0]
    finally:
        db.close()

    # search() opens deccan_handbook_v7 at settings.vectorstore_path and applies
    # the SQLite-derived tier filter before returning chunks; no ingest is called.
    results = search("What is the annual leave policy?", employee, top_k=3)
    assert results
    assert all(result["metadata"].get("access_tier") in allowed_tiers for result in results)
    metadata_by_policy = {result["metadata"].get("policy_id"): result["metadata"] for result in results}
    policies = set(metadata_by_policy)
    assert {"DFS-LV-7.1", "DFS-FAQ-29.3"} <= policies
    for policy_id in ("DFS-LV-7.1", "DFS-FAQ-29.3"):
        metadata = metadata_by_policy[policy_id]
        assert metadata.get("document_title") == "Deccan Financial Services Employee Handbook"
        assert metadata.get("document_version") == "7.0"
        assert metadata.get("chapter_number") in {"07", "29"}
        assert metadata.get("chapter_title")
        assert metadata.get("section_title")
        assert metadata.get("page_number") in {22, 78}
    # The persisted collection must agree with the corrected source parser too.
    # This intentionally detects stale metadata and cannot be repaired by changing
    # metadata in Chroma directly.
    for result in results:
        metadata = result["metadata"]
        if metadata.get("page_number") == 22:
            assert metadata.get("chapter_number") == "07", metadata
            assert metadata.get("chapter_title") == "Leave Policy", metadata
            assert metadata.get("printed_page_number") == 22, metadata

