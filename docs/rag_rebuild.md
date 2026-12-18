# Safe local handbook index rebuild

The persistent Chroma store is at `data/vectorstore/chroma`. Production retrieval
uses the collection named `deccan_handbook_v7` until an active-collection manifest
exists. A rebuild creates a separate `deccan_handbook_stage_<id>` collection. It
does not write to or delete the active collection while parsing, embedding, or
validating the stage.

## Rebuild and promote

Run from the project root with the local environment configured, including
`OPENAI_API_KEY`:

```powershell
.venv\Scripts\python.exe scripts\rebuild_handbook.py status
.venv\Scripts\python.exe scripts\rebuild_handbook.py stage
.venv\Scripts\python.exe scripts\rebuild_handbook.py promote deccan_handbook_stage_<id>
```

`stage` parses the original PDF, embeds the chunks with the configured OpenAI
embedding model, validates chunk IDs/text/metadata against parser output and
SQLite access rules, and runs the annual-leave retrieval check as an Employee.
It leaves the currently active collection unchanged. The returned collection
name is needed for `promote`.

For the complete operation in one command:

```powershell
.venv\Scripts\python.exe scripts\rebuild_handbook.py rebuild
```

The command validates the stage first, copies the current active Chroma collection
into a new retained backup collection (including its existing embeddings, text,
and metadata), verifies that copy, and then atomically replaces
`data/vectorstore/chroma/active_collection.json`. It performs a second validation
and Employee retrieval through the normal active-store resolver after promotion.
If post-promotion validation fails, it atomically switches the manifest back to
the verified backup and raises an error. The failed staged collection and all
backups are retained for diagnosis and recovery.

The manifest pointer is replaced with `os.replace` in the same directory; the
Chroma persistence directory and its SQLite/HNSW files are never renamed while
Chroma clients are open. Existing requests can finish on their current collection
handle; new retrieval calls resolve the collection name from the manifest.
Promotion and rollback are serialized with a cross-process file lock.

## Inspect and rollback

```powershell
.venv\Scripts\python.exe scripts\rebuild_handbook.py status
.venv\Scripts\python.exe scripts\rebuild_handbook.py rollback
```

`status` lists the active collection, recorded rollback collection, and collection
counts without returning document text. `rollback` switches the manifest to the
recorded backup. To choose another retained collection explicitly:

```powershell
.venv\Scripts\python.exe scripts\rebuild_handbook.py rollback --collection deccan_handbook_backup_<timestamp>_<id>
```

Rollback never deletes either the promoted collection or backup. Backups are
ordinary retained collections in the same local Chroma persistence store; protect
the entire `data/vectorstore/chroma` directory as local application data.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest tests/security/test_rag_rebuild.py tests/security/test_handbook_ingestion.py -q
$env:RUN_LIVE_RAG_TESTS='1'
.venv\Scripts\python.exe -m pytest tests/security/test_rag_retrieval.py -q
Remove-Item Env:RUN_LIVE_RAG_TESTS
```

The lifecycle tests use temporary local Chroma databases and deterministic test
embeddings. The live retrieval test uses the configured OpenAI embedding API and
the active persistent collection; it never ingests data.
