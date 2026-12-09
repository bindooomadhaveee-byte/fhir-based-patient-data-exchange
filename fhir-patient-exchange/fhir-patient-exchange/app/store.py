"""Tiny SQLite-backed store for FHIR resources (stored as JSON)."""
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ResourceStore:
    def __init__(self, path=":memory:"):
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS resources (
                   resource_type TEXT NOT NULL,
                   id TEXT NOT NULL,
                   version INTEGER NOT NULL,
                   body TEXT NOT NULL,
                   PRIMARY KEY (resource_type, id))"""
        )
        self._conn.commit()

    def _stamp(self, resource, rtype, rid, version):
        resource = dict(resource)
        resource["resourceType"] = rtype
        resource["id"] = rid
        resource["meta"] = {"versionId": str(version), "lastUpdated": _now()}
        return resource

    def upsert(self, rtype, rid, resource):
        """Create or replace. Returns (stored_resource, created_bool)."""
        with self._lock:
            row = self._conn.execute(
                "SELECT version FROM resources WHERE resource_type=? AND id=?",
                (rtype, rid),
            ).fetchone()
            version = (row[0] + 1) if row else 1
            stored = self._stamp(resource, rtype, rid, version)
            self._conn.execute(
                "INSERT OR REPLACE INTO resources VALUES (?,?,?,?)",
                (rtype, rid, version, json.dumps(stored)),
            )
            self._conn.commit()
            return stored, row is None

    def create(self, rtype, resource):
        return self.upsert(rtype, str(uuid.uuid4()), resource)[0]

    def read(self, rtype, rid):
        with self._lock:
            row = self._conn.execute(
                "SELECT body FROM resources WHERE resource_type=? AND id=?",
                (rtype, rid),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def delete(self, rtype, rid):
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM resources WHERE resource_type=? AND id=?", (rtype, rid)
            )
            self._conn.commit()
            return cur.rowcount > 0

    def all(self, rtype):
        with self._lock:
            rows = self._conn.execute(
                "SELECT body FROM resources WHERE resource_type=? ORDER BY id", (rtype,)
            ).fetchall()
        return [json.loads(r[0]) for r in rows]
