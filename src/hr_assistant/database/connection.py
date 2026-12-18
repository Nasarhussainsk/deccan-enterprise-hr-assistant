import sqlite3
from pathlib import Path
from hr_assistant.config import settings

def connect(readonly: bool = True):
    path = Path(settings.database_path).resolve()
    if readonly:
        db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    else:
        db = sqlite3.connect(str(path))
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db
