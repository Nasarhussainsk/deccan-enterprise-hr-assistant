"""Stage, validate, promote, inspect, or roll back the local handbook index."""

import argparse
import json

from chromadb import PersistentClient
from hr_assistant.config import settings
from hr_assistant.rag.ingestion import parse_handbook
from hr_assistant.rag.rebuild import (
    create_staged_collection,
    promote_and_verify,
    validate_collection,
    validate_employee_annual_leave,
)
from hr_assistant.rag.store_lifecycle import (
    active_collection_name,
    promote_collection,
    read_manifest,
    rollback_collection,
)


def _json(data):
    print(json.dumps(data, indent=2, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("stage", help="Build and validate a new collection without changing active retrieval")
    promote_parser = commands.add_parser("promote", help="Validate, back up, then atomically activate a staged collection")
    promote_parser.add_argument("collection_name")
    commands.add_parser("rebuild", help="Stage, validate, back up, promote, and verify with automatic rollback")
    rollback_parser = commands.add_parser("rollback", help="Atomically restore the recorded backup collection")
    rollback_parser.add_argument("--collection", help="Optional explicit retained collection name")
    commands.add_parser("status", help="Show active, rollback and staged collection counts")
    args = parser.parse_args()

    if args.command == "stage":
        records = parse_handbook(settings.handbook_pdf_path)
        staged = create_staged_collection(records)
        validation = validate_collection(staged["collection_name"], records)
        retrieval = validate_employee_annual_leave(staged["collection_name"])
        _json({**staged, "validation": validation, "employee_retrieval": retrieval})
    elif args.command == "promote":
        _json(promote_and_verify(args.collection_name))
    elif args.command == "rebuild":
        from hr_assistant.rag.rebuild import rebuild_and_promote

        _json(rebuild_and_promote())
    elif args.command == "rollback":
        _json({"active_collection": rollback_collection(collection_name=args.collection)})
    else:
        client = PersistentClient(path=settings.vectorstore_path)
        manifest = read_manifest()
        names = [item if isinstance(item, str) else str(item) for item in client.list_collections()]
        counts = {name: client.get_collection(name).count() for name in names}
        _json({"manifest": manifest, "active_collection": active_collection_name(), "collection_counts": counts})


if __name__ == "__main__":
    main()
