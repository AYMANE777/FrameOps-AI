"""Durable state, approval and scoped runtime memory."""
import hashlib
import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

STAGES = ("DISCOVERED", "VERIFIED", "SCRIPTED", "STORYBOARDED", "ASSETS_READY",
          "RENDERED", "QC_PASSED", "AWAITING_APPROVAL", "APPROVED", "PUBLISHING", "PUBLISHED")
TERMINAL = {"DELETED", "REJECTED", "FAILED", "REGENERATION_REQUESTED", "PUBLISHED"}


def process_alive(pid):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return ctypes.get_last_error() != 87
        try:
            code = wintypes.DWORD()
            return not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS jobs(
          id TEXT PRIMARY KEY, topic TEXT NOT NULL, topic_key TEXT UNIQUE NOT NULL,
          state TEXT NOT NULL, data TEXT NOT NULL, artifact TEXT, hash TEXT,
          approved_hash TEXT, expires REAL, approver TEXT, attempts INTEGER DEFAULT 0,
          updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS events(
          id INTEGER PRIMARY KEY, job TEXT, state TEXT, detail TEXT, at REAL);
        CREATE TABLE IF NOT EXISTS memory(
          id INTEGER PRIMARY KEY, kind TEXT, subject TEXT, summary TEXT,
          verified INTEGER, at REAL);
        CREATE TABLE IF NOT EXISTS locks(name TEXT PRIMARY KEY, owner TEXT, until REAL);
        CREATE TABLE IF NOT EXISTS approval_tokens(job TEXT PRIMARY KEY, token TEXT, hash TEXT);
        """)
        if "pid" not in {r[1] for r in self.db.execute("PRAGMA table_info(locks)")}:
            self.db.execute("ALTER TABLE locks ADD COLUMN pid INTEGER")

    def close(self):
        self.db.close()

    def create(self, topic, data=None):
        key = " ".join(topic.casefold().split())
        if not key:
            raise ValueError("Empty topic")
        jid = uuid.uuid4().hex
        with self.db:
            self.db.execute("INSERT INTO jobs(id,topic,topic_key,state,data,updated) VALUES(?,?,?,?,?,?)",
                            (jid, topic, key, STAGES[0], json.dumps(data or {}), time.time()))
            self.event(jid, STAGES[0], "created")
        return jid

    def event(self, jid, state, detail):
        self.db.execute("INSERT INTO events(job,state,detail,at) VALUES(?,?,?,?)",
                        (jid, state, detail, time.time()))

    def get(self, jid):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        if row is None:
            raise KeyError(jid)
        result = dict(row)
        result["data"] = json.loads(result["data"])
        return result

    def advance(self, jid, state, data=None, artifact=None):
        # Approval and publication have separate guarded entry points.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            job = self.get(jid)
            old = job["state"]
            if old in TERMINAL or state in {"APPROVED", "PUBLISHING", "PUBLISHED"}:
                raise ValueError("Use guarded transition")
            if state not in {"FAILED", "REJECTED", "REGENERATION_REQUESTED"}:
                if old not in STAGES or STAGES.index(state) != STAGES.index(old) + 1:
                    raise ValueError(f"Invalid transition {old} -> {state}")
            merged = job["data"] | (data or {})
            path = str(Path(artifact).resolve()) if artifact else job["artifact"]
            sha = digest(path) if artifact else job["hash"]
            if state == "AWAITING_APPROVAL" and not sha:
                raise ValueError("Artifact required")
            self.db.execute("UPDATE jobs SET state=?,data=?,artifact=?,hash=?,approved_hash=NULL,expires=NULL,approver=NULL,updated=? WHERE id=?",
                            (state, json.dumps(merged), path, sha, time.time(), jid))
            self.event(jid, state, "transition")

    def decide(self, jid, action, user, allowed_user, ttl=3600):
        if not allowed_user or str(user) != str(allowed_user):
            raise PermissionError("Unauthorized approver")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            j = self.get(jid)
            if j["state"] != "AWAITING_APPROVAL":
                raise ValueError("Not awaiting approval")
            if not j["artifact"] or digest(j["artifact"]) != j["hash"]:
                raise ValueError("Artifact changed")
            state = {"approve": "APPROVED", "reject": "REJECTED",
                     "regenerate": "REGENERATION_REQUESTED"}[action]
            self.db.execute("UPDATE jobs SET state=?,approved_hash=?,expires=?,approver=?,updated=? WHERE id=?",
                            (state, j["hash"] if action == "approve" else None,
                             time.time()+ttl, str(user), time.time(), jid))
            self.event(jid, state, "authorized decision")

    def begin_publish(self, jid):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            j = self.get(jid)
            if (j["state"] != "APPROVED" or not j["expires"] or j["expires"] < time.time()
                    or not j["approved_hash"] or j["approved_hash"] != j["hash"]
                    or digest(j["artifact"]) != j["hash"]):
                raise PermissionError("Valid approval for unchanged artifact required")
            self.db.execute("UPDATE jobs SET state='PUBLISHING',updated=? WHERE id=?", (time.time(), jid))
            self.event(jid, "PUBLISHING", "approval checked")
        return j

    def published(self, jid, remote_id):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.get(jid)["state"] != "PUBLISHING" or not remote_id:
                raise ValueError("Publication not in progress")
            self.db.execute("UPDATE jobs SET state='PUBLISHED',data=json_set(data,'$.remote_id',?),updated=? WHERE id=?",
                            (remote_id, time.time(), jid))
            self.event(jid, "PUBLISHED", "remote receipt stored")

    def regenerate(self, jid):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            j = self.get(jid)
            if j["state"] != "REGENERATION_REQUESTED":
                raise ValueError("Regeneration was not requested")
            key = j["topic_key"] + " #regeneration:" + jid
            existing = self.db.execute("SELECT id FROM jobs WHERE topic_key=?", (key,)).fetchone()
            if existing:
                return existing[0]
            child = uuid.uuid4().hex
            data = {"parent": jid, "demo": bool(j["data"].get("demo") or j["data"].get("fiction"))}
            if j["data"].get("mode") == "CARTOON_STORY_MODE":
                data = {k: j["data"][k] for k in ("mode", "cartoon_demo", "art", "target_seconds", "renderer", "fps", "text_model", "voice_name", "voice_index", "input_mode", "style", "review_plan") if k in j["data"]}
                data["parent"] = jid
            if j["data"].get("mode") == "CINEMATIC_STORY_MODE":
                data = {"mode": "CINEMATIC_STORY_MODE", "style": j["data"]["style"], "parent": jid}
            if j["data"].get("mode") == "HYBRID_ANIMATION_MODE":
                data = {k: j["data"][k] for k in ("mode", "profile", "backend", "output_name") if k in j["data"]}
                data["parent"] = jid
            self.db.execute("INSERT INTO jobs(id,topic,topic_key,state,data,updated) VALUES(?,?,?,?,?,?)",
                            (child, j["topic"], key, "DISCOVERED", json.dumps(data), time.time()))
            self.event(child, "DISCOVERED", "regenerated from " + jid)
            return child

    def remember(self, kind, subject, summary, verified=False):
        with self.db:
            self.db.execute("INSERT INTO memory(kind,subject,summary,verified,at) VALUES(?,?,?,?,?)",
                            (kind, subject, summary, int(verified), time.time()))

    def recall(self, query, limit=5):
        # Lightweight token similarity, restricted to verified records.
        import re
        tokens = set(re.findall(r"\w+", query.lower()))
        rows = self.db.execute("SELECT * FROM memory WHERE verified=1 ORDER BY at DESC").fetchall()
        scored = [(len(tokens & set(re.findall(r"\w+", (r['subject']+' '+r['summary']).lower()))), dict(r)) for r in rows]
        return [r for score, r in sorted(scored, key=lambda x: x[0], reverse=True) if score][:limit]

    def pending(self):
        return [dict(r) for r in self.db.execute(
            "SELECT id,state,topic FROM jobs WHERE state NOT IN ('DELETED','PUBLISHED','REJECTED','FAILED','REGENERATION_REQUESTED') ORDER BY updated")]

    def failure(self, jid, error):
        # Error messages may include URLs or credentials. Store only the type.
        with self.db:
            self.db.execute("UPDATE jobs SET attempts=attempts+1,updated=? WHERE id=?", (time.time(), jid))
            state = self.get(jid)["state"]
            import platform
            self.event(jid, "ERROR", json.dumps({"stage": state, "type": type(error).__name__,
                                                  "platform": platform.system(),
                                                  "diagnosis": "unverified"}))

    def checkpoint_draft(self, jid, story):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            j = self.get(jid)
            if j["state"] != "VERIFIED":
                raise ValueError("Draft checkpoint requires VERIFIED state")
            data = j["data"] | {"draft": story}
            self.db.execute("UPDATE jobs SET data=?,updated=? WHERE id=?", (json.dumps(data), time.time(), jid))
            self.event(jid, "DRAFT_SAVED", "Unverified draft")

    def checkpoint_verification(self, jid, claims):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            j = self.get(jid)
            if j["state"] != "VERIFIED":
                raise ValueError("Verification checkpoint requires VERIFIED state")
            data = j["data"] | {"rejected_claim_review": claims}
            self.db.execute("UPDATE jobs SET data=?,updated=? WHERE id=?", (json.dumps(data), time.time(), jid))
            self.event(jid, "CLAIMS_REJECTED", "Human or revised draft required")

    def claim(self, name, seconds=3600):
        owner = uuid.uuid4().hex
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute("DELETE FROM locks WHERE name=? AND until<?", (name, time.time()))
            row = self.db.execute("SELECT pid FROM locks WHERE name=?", (name,)).fetchone()
            if row and row["pid"] and not process_alive(row["pid"]):
                self.db.execute("DELETE FROM locks WHERE name=?", (name,))
            try:
                self.db.execute("INSERT INTO locks(name,owner,until,pid) VALUES(?,?,?,?)",
                                (name, owner, time.time()+seconds, os.getpid()))
            except sqlite3.IntegrityError as e:
                raise RuntimeError("Resource occupied") from e
        return owner

    def release(self, name, owner):
        with self.db:
            self.db.execute("DELETE FROM locks WHERE name=? AND owner=?", (name, owner))

    @contextmanager
    def heartbeat(self, name, owner, seconds=3600):
        import threading
        stop = threading.Event()
        def renew():
            connection = sqlite3.connect(self.path, timeout=30)
            try:
                while not stop.wait(min(30, seconds / 3)):
                    with connection:
                        connection.execute("UPDATE locks SET until=? WHERE name=? AND owner=?",
                                           (time.time()+seconds, name, owner))
            finally:
                connection.close()
        # A separate connection cannot access a private in-memory database.
        thread = None
        if str(self.path) != ":memory:":
            thread = threading.Thread(target=renew, daemon=True)
            thread.start()
        try:
            yield
        finally:
            stop.set()
            if thread:
                thread.join()
            self.release(name, owner)
