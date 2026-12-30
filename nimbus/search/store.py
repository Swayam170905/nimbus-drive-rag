import json
import sqlite3
from contextlib import closing

import numpy as np


class Store:
    def __init__(self, path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("""CREATE TABLE IF NOT EXISTS documents (
                doc_id TEXT PRIMARY KEY, metadata TEXT NOT NULL, chunks TEXT NOT NULL, vectors BLOB
            )""")
            conn.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, signature TEXT)")
            conn.commit()

    def snapshot(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("BEGIN")
            signature = conn.execute("SELECT signature FROM state WHERE id=1").fetchone()
            rows = conn.execute("SELECT doc_id, metadata, chunks, vectors FROM documents").fetchall()
        return signature[0] if signature else None, {
            doc_id: (json.loads(metadata), json.loads(chunks), vectors)
            for doc_id, metadata, chunks, vectors in rows
        }

    def commit(self, signature, updates, deleted):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.executemany("DELETE FROM documents WHERE doc_id=?", [(key,) for key in deleted])
            conn.executemany("INSERT OR REPLACE INTO documents VALUES (?,?,?,?)", [
                (key, json.dumps(meta), json.dumps(chunks), vectors)
                for key, (meta, chunks, vectors) in updates.items()
            ])
            conn.execute("INSERT OR REPLACE INTO state VALUES (1,?)", (signature,))


def pack(vectors):
    return np.ascontiguousarray(vectors, dtype="<f4").tobytes()


def unpack(blob, count):
    return np.frombuffer(blob, dtype="<f4").reshape(count, -1)
