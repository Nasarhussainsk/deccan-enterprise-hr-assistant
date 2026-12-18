"""Interruption-safe active collection switching for persistent local Chroma."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import uuid


PRODUCTION_COLLECTION = "deccan_handbook_v7"
MANIFEST_NAME = "active_collection.json"
_COLLECTION_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,62}$")


def _root(persist_directory: str | Path | None = None) -> Path:
    if persist_directory is not None:
        return Path(persist_directory).resolve()
    from hr_assistant.config import settings

    return Path(settings.vectorstore_path).resolve()


def _validate_name(name: str) -> str:
    if not isinstance(name, str) or not _COLLECTION_NAME.fullmatch(name):
        raise ValueError("Invalid Chroma collection name")
    return name


def _manifest_path(root: Path) -> Path:
    return root / MANIFEST_NAME


def read_manifest(persist_directory: str | Path | None = None) -> dict:
    root = _root(persist_directory)
    path = _manifest_path(root)
    if not path.exists():
        return {"active_collection": PRODUCTION_COLLECTION, "rollback_collection": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        active = _validate_name(data["active_collection"])
        rollback = data.get("rollback_collection")
        if rollback is not None:
            _validate_name(rollback)
        return {**data, "active_collection": active, "rollback_collection": rollback}
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise RuntimeError("Active Chroma collection manifest is invalid; refusing to guess") from exc


def active_collection_name(persist_directory: str | Path | None = None) -> str:
    return read_manifest(persist_directory)["active_collection"]


@contextmanager
def _promotion_lock(root: Path):
    root.mkdir(parents=True, exist_ok=True)
    lock_file = (root / ".collection_lifecycle.lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0, os.SEEK_END)
            if lock_file.tell() == 0:
                lock_file.write(b"0")
                lock_file.flush()
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        lock_file.close()


def _atomic_write_manifest(root: Path, active: str, rollback: str | None) -> None:
    active = _validate_name(active)
    rollback = _validate_name(rollback) if rollback is not None else None
    data = {
        "active_collection": active,
        "rollback_collection": rollback,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    temporary = root / f".{MANIFEST_NAME}.{uuid.uuid4().hex}.tmp"
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(data, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, _manifest_path(root))
    finally:
        temporary.unlink(missing_ok=True)


def _copy_collection(client, source_name: str, backup_name: str) -> int:
    source = client.get_collection(source_name)
    source_count = source.count()
    backup = client.create_collection(name=backup_name, metadata=source.metadata)
    batch_size = 100
    for offset in range(0, source_count, batch_size):
        batch = source.get(
            limit=batch_size,
            offset=offset,
            include=["documents", "metadatas", "embeddings"],
        )
        if not batch["ids"]:
            continue
        backup.add(
            ids=batch["ids"],
            documents=batch["documents"],
            metadatas=batch["metadatas"],
            embeddings=batch["embeddings"],
        )
    if backup.count() != source_count:
        raise RuntimeError("Chroma backup count does not match the active collection")
    # Compare exact source payloads and metadata before allowing a pointer switch.
    for offset in range(0, source_count, batch_size):
        original = source.get(limit=batch_size, offset=offset, include=["documents", "metadatas"])
        copied = backup.get(ids=original["ids"], include=["documents", "metadatas"])
        copied_by_id = {
            item_id: (document, metadata)
            for item_id, document, metadata in zip(copied["ids"], copied["documents"], copied["metadatas"])
        }
        for item_id, document, metadata in zip(original["ids"], original["documents"], original["metadatas"]):
            if copied_by_id.get(item_id) != (document, metadata):
                raise RuntimeError("Chroma backup content verification failed")
        original_vectors = source.get(limit=batch_size, offset=offset, include=["embeddings"])
        copied_vectors = backup.get(ids=original_vectors["ids"], include=["embeddings"])
        vector_by_id = dict(zip(copied_vectors["ids"], copied_vectors["embeddings"]))
        for item_id, vector in zip(original_vectors["ids"], original_vectors["embeddings"]):
            if item_id not in vector_by_id or not (vector == vector_by_id[item_id]).all():
                raise RuntimeError("Chroma backup embedding verification failed")
    return source_count


def promote_collection(
    collection_name: str,
    persist_directory: str | Path | None = None,
    *,
    client=None,
) -> str:
    """Back up the active collection, then atomically switch the active pointer.

    Collections are not renamed or deleted. The manifest is replaced atomically,
    so existing Chroma clients can finish on their handle and new clients resolve
    the promoted collection. The returned backup collection is retained forever.
    """
    collection_name = _validate_name(collection_name)
    root = _root(persist_directory)
    root.mkdir(parents=True, exist_ok=True)
    if client is None:
        from chromadb import PersistentClient

        client = PersistentClient(path=str(root))
    with _promotion_lock(root):
        previous = read_manifest(root)["active_collection"]
        if previous == collection_name:
            raise ValueError("The staged collection is already active")
        client.get_collection(collection_name)  # Fail before backing up if stage is absent.
        client.get_collection(previous)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_name = f"deccan_handbook_backup_{stamp}_{uuid.uuid4().hex[:6]}"
        _copy_collection(client, previous, backup_name)
        _atomic_write_manifest(root, collection_name, backup_name)
    return backup_name


def rollback_collection(
    persist_directory: str | Path | None = None,
    *,
    client=None,
    collection_name: str | None = None,
) -> str:
    """Atomically point new readers to the retained pre-promotion collection."""
    root = _root(persist_directory)
    if client is None:
        from chromadb import PersistentClient

        client = PersistentClient(path=str(root))
    with _promotion_lock(root):
        manifest = read_manifest(root)
        current = manifest["active_collection"]
        target = _validate_name(collection_name) if collection_name else manifest.get("rollback_collection")
        if not target:
            raise RuntimeError("No rollback collection is recorded")
        client.get_collection(target)
        _atomic_write_manifest(root, target, current)
    return target

