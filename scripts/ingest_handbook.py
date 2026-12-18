from pathlib import Path
from hr_assistant.rag.retriever import ingest
print(f"Indexed {ingest()} handbook chunks")
