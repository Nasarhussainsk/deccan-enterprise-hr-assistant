import pytest
from chromadb import PersistentClient

from hr_assistant.config import settings
from hr_assistant.rag import rebuild
from hr_assistant.rag.rebuild import create_staged_collection, validate_collection
from hr_assistant.rag.store_lifecycle import (
    PRODUCTION_COLLECTION,
    active_collection_name,
    promote_collection,
    rollback_collection,
)


class DeterministicEmbeddings:
    """Small local-only embedding stub for lifecycle tests."""

    @staticmethod
    def _vector(text):
        return [float((sum(text.encode("utf-8")) % 97) + 1), 1.0, 2.0]

    def embed_documents(self, texts):
        return [self._vector(text) for text in texts]

    def embed_query(self, text):
        return self._vector(text)


def _seed_collection(client, name, item_id, text):
    collection = client.create_collection(name=name)
    collection.add(ids=[item_id], documents=[text], metadatas=[{"access_tier": "ALL"}], embeddings=[[1.0, 2.0, 3.0]])
    return collection


def test_staging_does_not_modify_active_production_collection(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "vectorstore_path", str(tmp_path))
    client = PersistentClient(path=str(tmp_path))
    production = _seed_collection(client, PRODUCTION_COLLECTION, "original", "production stays intact")
    records = [{"id": "stage-id", "text": "staged content", "metadata": {"access_tier": "ALL"}}]

    staged = create_staged_collection(records, embedding_function=DeterministicEmbeddings())

    assert active_collection_name() == PRODUCTION_COLLECTION
    assert production.count() == 1
    assert production.get(include=["documents"])["documents"] == ["production stays intact"]
    assert client.get_collection(staged["collection_name"]).count() == 1


def test_failed_validation_prevents_promotion(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "vectorstore_path", str(tmp_path))
    client = PersistentClient(path=str(tmp_path))
    _seed_collection(client, PRODUCTION_COLLECTION, "original", "old")
    stage = _seed_collection(client, "deccan_handbook_stage_test1", "stage-id", "new")
    monkeypatch.setattr(rebuild, "parse_handbook", lambda _path: [{"id": "stage-id", "text": "new", "metadata": {}}])
    monkeypatch.setattr(rebuild, "validate_collection", lambda *_: (_ for _ in ()).throw(RuntimeError("invalid stage")))

    with pytest.raises(RuntimeError, match="invalid stage"):
        rebuild.promote_and_verify("deccan_handbook_stage_test1")

    assert stage.count() == 1
    assert active_collection_name() == PRODUCTION_COLLECTION
    assert client.get_collection(PRODUCTION_COLLECTION).get(include=["documents"])["documents"] == ["old"]


def test_successful_promotion_preserves_production_and_creates_verified_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "vectorstore_path", str(tmp_path))
    client = PersistentClient(path=str(tmp_path))
    original = _seed_collection(client, PRODUCTION_COLLECTION, "original", "production payload")
    stage = _seed_collection(client, "deccan_handbook_stage_test2", "stage-id", "new payload")

    backup_name = promote_collection("deccan_handbook_stage_test2", client=client)

    assert active_collection_name() == "deccan_handbook_stage_test2"
    assert original.count() == 1
    assert stage.count() == 1
    backup = client.get_collection(backup_name)
    assert backup.count() == original.count()
    assert backup.get(include=["documents"])["documents"] == ["production payload"]
    assert backup.get(include=["embeddings"])["embeddings"].tolist() == [[1.0, 2.0, 3.0]]


def test_failed_post_promotion_validation_rolls_back_to_preserved_collection(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "vectorstore_path", str(tmp_path))
    client = PersistentClient(path=str(tmp_path))
    _seed_collection(client, PRODUCTION_COLLECTION, "original", "recoverable original")
    _seed_collection(client, "deccan_handbook_stage_test3", "stage-id", "staged replacement")
    monkeypatch.setattr(rebuild, "parse_handbook", lambda _path: [{"id": "stage-id", "text": "staged replacement", "metadata": {}}])
    calls = {"count": 0}

    def validation(*_args):
        calls["count"] += 1
        if calls["count"] == 2:
            raise RuntimeError("post-promotion validation failed")
        return {"chunk_count": 1}

    monkeypatch.setattr(rebuild, "validate_collection", validation)
    monkeypatch.setattr(rebuild, "validate_employee_annual_leave", lambda *_: {})

    with pytest.raises(RuntimeError, match="rolled back"):
        rebuild.promote_and_verify("deccan_handbook_stage_test3")

    restored = active_collection_name()
    assert restored.startswith("deccan_handbook_backup_")
    assert client.get_collection(restored).get(include=["documents"])["documents"] == ["recoverable original"]
    assert client.get_collection(PRODUCTION_COLLECTION).get(include=["documents"])["documents"] == ["recoverable original"]
    assert client.get_collection("deccan_handbook_stage_test3").get(include=["documents"])["documents"] == ["staged replacement"]


def test_corrected_parser_chunks_pass_metadata_and_sqlite_tier_validation(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "vectorstore_path", str(tmp_path))
    from hr_assistant.rag.ingestion import parse_handbook

    records = parse_handbook(settings.handbook_pdf_path)
    staged = create_staged_collection(records, embedding_function=DeterministicEmbeddings())
    result = validate_collection(staged["collection_name"], records)

    assert result["chunk_count"] == 386
    assert {"ALL", "MGR", "HR"} <= set(result["tiers"])
    assert result["page_22_chunks"] >= 3
