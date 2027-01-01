"""In-process notary: HMAC-chained log, blobs, head file.

Protects against model mistakes, NOT against hostile code on the same machine.
"""
import hashlib
import hmac
import json
import os
import sqlite3
import tempfile
import threading
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def sign(key: bytes, prev_mac: str, record: dict) -> str:
    return hmac.new(key, canonical([prev_mac, record]), hashlib.sha256).hexdigest()


def _now():
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Receipt:
    receipt_id: str
    status: str
    tool: str
    turn_id: str
    seq: int
    args_sha256: str
    result_sha256: Optional[str] = None


class LocalNotary:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "chain.db"
        self.head_path = self.data_dir / "head.json"
        self.blobs_dir = self.data_dir / "blobs"
        self.blobs_dir.mkdir(exist_ok=True)
        self.key_path = self.data_dir / ".notary_key"
        self._key = self._load_or_create_key()
        self._lock = threading.RLock()
        self._exec("CREATE TABLE IF NOT EXISTS chain (seq INTEGER PRIMARY KEY, record_json TEXT NOT NULL, mac TEXT NOT NULL)")
        self._session_id = str(uuid.uuid4())

    def _exec(self, sql, args=()):
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            rows = conn.execute(sql, args).fetchall()
            conn.commit()
        return rows

    def _load_or_create_key(self):
        if self.key_path.exists():
            return self.key_path.read_bytes()
        key = os.urandom(32)
        self.key_path.write_bytes(key)
        try:
            os.chmod(self.key_path, 0o600)
        except OSError:
            pass
        return key

    def _read_head(self):
        if not self.head_path.exists():
            return "", 0
        try:
            data = json.loads(self.head_path.read_text(encoding="utf-8"))
            return data.get("head", ""), int(data.get("count", 0))
        except (json.JSONDecodeError, ValueError, TypeError):
            return "", -1

    def _write_head_atomic(self, head, count):
        fd, tmp = tempfile.mkstemp(dir=str(self.data_dir), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps({"head": head, "count": count}))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.head_path)

    def store_blob(self, content):
        if isinstance(content, str):
            content = content.encode("utf-8")
        h = hashlib.sha256(content).hexdigest()
        path = self.blobs_dir / h
        if not path.exists():
            path.write_bytes(content)
        return h

    def get_blob(self, sha256):
        path = self.blobs_dir / sha256
        if not sha256 or not path.is_file():
            return None
        data = path.read_bytes()
        return data if hashlib.sha256(data).hexdigest() == sha256 else None

    def _append(self, record):
        with self._lock:
            return self._append_locked(record)

    def _append_locked(self, record):
        if not self.verify_chain():
            raise RuntimeError("log failed verification; refusing to extend it")
        rows = self._exec("SELECT mac FROM chain ORDER BY seq")
        head, count = self._read_head()
        actual = len(rows)
        if actual != count and actual != count + 1:
            raise RuntimeError(f"chain inconsistency: head count={count}, rows={actual}")
        prev = rows[-1][0] if rows else ""
        record = dict(record, seq=actual)
        mac = sign(self._key, prev, record)
        self._exec("INSERT INTO chain VALUES (?, ?, ?)", (actual, json.dumps(record, ensure_ascii=False), mac))
        self._write_head_atomic(mac, actual + 1)
        return actual, mac

    def write_intent(self, turn_id, tool, args, call_id):
        sha = self.store_blob(canonical(args))
        seq, _ = self._append({"type": "intent", "session_id": self._session_id, "turn_id": turn_id,
                               "call_id": call_id, "tool": tool, "args_sha256": sha,
                               "status": "PENDING", "timestamp": _now()})
        return Receipt(call_id, "PENDING", tool, turn_id, seq, sha)

    def write_outcome(self, turn_id, tool, call_id, args_sha256, status, result=None):
        result_sha = None
        if result is not None:
            try:
                result_sha = self.store_blob(canonical(result))
            except (TypeError, ValueError):
                result_sha = self.store_blob(b"<non-serialisable>")
        seq, _ = self._append({"type": "outcome", "session_id": self._session_id, "turn_id": turn_id,
                               "call_id": call_id, "tool": tool, "args_sha256": args_sha256,
                               "result_sha256": result_sha, "status": status, "timestamp": _now()})
        return Receipt(call_id, status, tool, turn_id, seq, args_sha256, result_sha)

    def _records(self):
        """Records are returned only if the whole chain verifies."""
        with self._lock:
            if not self.verify_chain():
                return []
            return [json.loads(r) for (r,) in self._exec("SELECT record_json FROM chain ORDER BY seq")]

    def get_receipt(self, receipt_id):
        best = None
        for rec in self._records():
            if rec.get("call_id") == receipt_id:
                best = rec
        return best

    def list_turn_receipts(self, turn_id):
        seen = {}
        for rec in self._records():
            if rec.get("turn_id") == turn_id and rec.get("call_id"):
                seen[rec["call_id"]] = rec
        return list(seen.values())

    def verify_chain(self):
        head, count = self._read_head()
        if count < 0:
            return False
        rows = self._exec("SELECT seq, record_json, mac FROM chain ORDER BY seq")
        if not self.head_path.exists() and rows:
            return False
        if len(rows) not in (count, count + 1):
            return False
        prev = ""
        for i, (seq, record_json, mac) in enumerate(rows):
            if not isinstance(mac, str) or not mac or not mac.isascii():
                return False
            try:
                record = json.loads(record_json)
                if record.get("seq") != seq or seq != i:
                    return False
                if not hmac.compare_digest(sign(self._key, prev, record), mac):
                    return False
            except (ValueError, TypeError, AttributeError):
                return False
            prev = mac
        if len(rows) == count:
            return head == "" if count == 0 else hmac.compare_digest(prev, head)
        # one row ahead after a crash: the head must still match the row before it
        macs = [""] + [r[2] for r in rows]
        return hmac.compare_digest(macs[count], head)

    def write_snapshot(self, snapshot_id, path, content_sha256, spans_meta):
        self._append({"type": "snapshot", "session_id": self._session_id, "snapshot_id": snapshot_id,
                      "path": path, "content_sha256": content_sha256, "spans": spans_meta, "timestamp": _now()})
