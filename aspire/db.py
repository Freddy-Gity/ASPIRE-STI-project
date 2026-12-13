"""Base de l'application (SQLite) : comptes, sessions, domaine, problèmes, tentatives."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from . import seed_domain as sd

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  display_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('etudiant','enseignant','auteur')),
  pw_salt TEXT NOT NULL,
  pw_hash TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS domains (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  schema_json TEXT NOT NULL,
  ontology_json TEXT NOT NULL,
  practice_sql TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS problems (
  id INTEGER NOT NULL,
  domain_id INTEGER NOT NULL REFERENCES domains(id) ON DELETE CASCADE,
  niveau INTEGER NOT NULL,
  titre TEXT NOT NULL,
  texte TEXT NOT NULL,
  solutions_json TEXT NOT NULL,
  PRIMARY KEY (domain_id, id)
);
CREATE TABLE IF NOT EXISTS attempts (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  domain_id INTEGER NOT NULL,
  problem_id INTEGER NOT NULL,
  answer_json TEXT NOT NULL,
  sql TEXT NOT NULL,
  supported INTEGER NOT NULL,
  correct INTEGER,
  level INTEGER,
  violated_json TEXT NOT NULL DEFAULT '[]',
  satisfied_json TEXT NOT NULL DEFAULT '[]',
  result_same INTEGER,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS attempts_user ON attempts(user_id, domain_id, problem_id);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_password(pw: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()
    return salt, h


def check_password(pw: str, salt: str, h: str) -> bool:
    return hmac.compare_digest(hash_password(pw, salt)[1], h)


class Database:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with self.connect() as con:
            con.execute("PRAGMA journal_mode = WAL")
            con.executescript(SCHEMA_SQL)
            cols = {r[1] for r in con.execute("PRAGMA table_info(domains)")}
            if "learned_json" not in cols:       # migration depuis l'étape 1
                con.execute("ALTER TABLE domains ADD COLUMN learned_json TEXT")
            if "semantic_set" not in cols:
                con.execute("ALTER TABLE domains ADD COLUMN semantic_set TEXT NOT NULL DEFAULT 'apprises'")

    @contextmanager
    def connect(self):
        """Connexion courte : validée puis fermée à la fin du bloc (important sous Windows)."""
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA foreign_keys = ON")
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    # ---------- comptes ----------
    def create_user(self, username, display_name, role, password) -> int:
        salt, h = hash_password(password)
        with self.connect() as con:
            cur = con.execute("INSERT INTO users(username, display_name, role, pw_salt, pw_hash, created_at) VALUES (?,?,?,?,?,?)",
                              (username, display_name, role, salt, h, now()))
            return cur.lastrowid

    def authenticate(self, username, password):
        with self.connect() as con:
            u = con.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if u and check_password(password, u["pw_salt"], u["pw_hash"]):
            return dict(u)
        return None

    def new_session(self, user_id) -> str:
        token = secrets.token_urlsafe(32)
        with self.connect() as con:
            con.execute("INSERT INTO sessions(token, user_id, created_at) VALUES (?,?,?)", (token, user_id, now()))
        return token

    def session_user(self, token):
        if not token:
            return None
        with self.connect() as con:
            u = con.execute("SELECT u.id, u.username, u.display_name, u.role FROM sessions s JOIN users u ON u.id = s.user_id "
                            "WHERE s.token = ?", (token,)).fetchone()
        return dict(u) if u else None

    def end_session(self, token):
        with self.connect() as con:
            con.execute("DELETE FROM sessions WHERE token = ?", (token,))

    def users(self, role=None):
        with self.connect() as con:
            q = "SELECT id, username, display_name, role, created_at FROM users"
            rows = con.execute(q + (" WHERE role = ?" if role else "") + " ORDER BY display_name", (role,) if role else ()).fetchall()
        return [dict(r) for r in rows]

    def user(self, uid):
        with self.connect() as con:
            r = con.execute("SELECT id, username, display_name, role FROM users WHERE id = ?", (uid,)).fetchone()
        return dict(r) if r else None

    # ---------- domaine et problèmes ----------
    def domain(self, domain_id=1):
        with self.connect() as con:
            d = con.execute("SELECT * FROM domains WHERE id = ?", (domain_id,)).fetchone()
            if not d:
                return None
            probs = con.execute("SELECT * FROM problems WHERE domain_id = ? ORDER BY niveau, id", (domain_id,)).fetchall()
        return {
            "id": d["id"], "name": d["name"], "version": d["version"], "updated_at": d["updated_at"],
            "schema": json.loads(d["schema_json"]), "ontology": json.loads(d["ontology_json"]),
            "practice_sql": d["practice_sql"],
            "learned": json.loads(d["learned_json"]) if d["learned_json"] else None,
            "semantic_set": d["semantic_set"],
            "problems": [{"id": p["id"], "niveau": p["niveau"], "titre": p["titre"], "texte": p["texte"],
                          "solutions": json.loads(p["solutions_json"])} for p in probs],
        }

    def seed_domain(self):
        with self.connect() as con:
            if con.execute("SELECT 1 FROM domains WHERE id = 1").fetchone():
                return False
            con.execute("INSERT INTO domains(id, name, schema_json, ontology_json, practice_sql, updated_at) VALUES (1,?,?,?,?,?)",
                        (sd.DOMAIN_NAME, json.dumps(sd.SCHEMA, ensure_ascii=False), json.dumps(sd.ONTOLOGY, ensure_ascii=False),
                         sd.PRACTICE_SQL, now()))
            for p in sd.PROBLEMS:
                con.execute("INSERT INTO problems(id, domain_id, niveau, titre, texte, solutions_json) VALUES (?,?,?,?,?,?)",
                            (p["id"], 1, p["niveau"], p["titre"], p["texte"], json.dumps(p["solutions"], ensure_ascii=False)))
        return True

    def update_domain(self, domain_id=1, **fields):
        """Met à jour le domaine et augmente sa version (le moteur sera reconstruit)."""
        cols = {"name": "name", "schema": "schema_json", "ontology": "ontology_json", "practice_sql": "practice_sql",
                "learned": "learned_json", "semantic_set": "semantic_set"}
        sets, args = [], []
        for k, v in fields.items():
            sets.append(f"{cols[k]} = ?")
            args.append(json.dumps(v, ensure_ascii=False) if k in ("schema", "ontology", "learned") else v)
        sets += ["version = version + 1", "updated_at = ?"]
        args += [now(), domain_id]
        with self.connect() as con:
            con.execute(f"UPDATE domains SET {', '.join(sets)} WHERE id = ?", args)

    def save_problem(self, p, domain_id=1):
        with self.connect() as con:
            if p.get("id") is None:
                p["id"] = (con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM problems WHERE domain_id = ?", (domain_id,)).fetchone()[0])
            con.execute("INSERT INTO problems(id, domain_id, niveau, titre, texte, solutions_json) VALUES (?,?,?,?,?,?) "
                        "ON CONFLICT(domain_id, id) DO UPDATE SET niveau = excluded.niveau, titre = excluded.titre, "
                        "texte = excluded.texte, solutions_json = excluded.solutions_json",
                        (p["id"], domain_id, p["niveau"], p["titre"], p["texte"], json.dumps(p["solutions"], ensure_ascii=False)))
            con.execute("UPDATE domains SET version = version + 1, updated_at = ? WHERE id = ?", (now(), domain_id))
        return p["id"]

    def delete_problem(self, pid, domain_id=1):
        with self.connect() as con:
            con.execute("DELETE FROM problems WHERE domain_id = ? AND id = ?", (domain_id, pid))
            con.execute("UPDATE domains SET version = version + 1, updated_at = ? WHERE id = ?", (now(), domain_id))

    def reset_domain(self, domain_id=1):
        with self.connect() as con:
            v = con.execute("SELECT version FROM domains WHERE id = ?", (domain_id,)).fetchone()[0]
            con.execute("DELETE FROM problems WHERE domain_id = ?", (domain_id,))
            con.execute("DELETE FROM domains WHERE id = ?", (domain_id,))
        self.seed_domain()
        with self.connect() as con:
            con.execute("UPDATE domains SET version = ? WHERE id = ?", (v + 1, domain_id))

    # ---------- tentatives ----------
    def add_attempt(self, user_id, domain_id, problem_id, answer, sql, supported, correct, level, violated, satisfied, result_same,
                    created_at=None):
        with self.connect() as con:
            cur = con.execute(
                "INSERT INTO attempts(user_id, domain_id, problem_id, answer_json, sql, supported, correct, level, violated_json, "
                "satisfied_json, result_same, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (user_id, domain_id, problem_id, json.dumps(answer, ensure_ascii=False), sql, int(supported),
                 None if correct is None else int(correct), level, json.dumps(violated), json.dumps(satisfied),
                 None if result_same is None else int(result_same), created_at or now()))
            return cur.lastrowid

    def attempts(self, user_id=None, domain_id=1, problem_id=None):
        q, args = "SELECT * FROM attempts WHERE domain_id = ?", [domain_id]
        if user_id is not None:
            q += " AND user_id = ?"
            args.append(user_id)
        if problem_id is not None:
            q += " AND problem_id = ?"
            args.append(problem_id)
        with self.connect() as con:
            rows = con.execute(q + " ORDER BY id", args).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["answer"] = json.loads(d.pop("answer_json"))
            d["violated"] = json.loads(d.pop("violated_json"))
            d["satisfied"] = json.loads(d.pop("satisfied_json"))
            out.append(d)
        return out

    def reset_attempts(self, user_id, domain_id=1):
        with self.connect() as con:
            con.execute("DELETE FROM attempts WHERE user_id = ? AND domain_id = ?", (user_id, domain_id))
