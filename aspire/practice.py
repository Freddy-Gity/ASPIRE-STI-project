"""Base d'exercice : une vraie base SQLite où l'on exécute les requêtes de l'élève.

Sécurité : la base est ouverte en lecture seule, un « authorizer » SQLite refuse tout ce qui
n'est pas une lecture (pas d'INSERT, DROP, ATTACH, PRAGMA…), une seule instruction est
acceptée, le temps de calcul et le nombre de lignes renvoyées sont limités.
"""
from __future__ import annotations

import os
import sqlite3
import time
from collections import Counter

from .sqlparse import compose_sql  # noqa: F401  (réexporté)

MAX_ROWS = 200
MAX_SECONDS = 2.0

_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
if hasattr(sqlite3, "SQLITE_RECURSIVE"):
    _ALLOWED.add(sqlite3.SQLITE_RECURSIVE)


def build_practice_db(path: str, sql: str) -> None:
    """(Re)crée la base d'exercice à partir du script SQL du domaine."""
    tmp = path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    try:
        con.executescript(sql)
        con.commit()
    finally:
        con.close()
    os.replace(tmp, path)


def _authorizer(action, *args):
    return sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY


def _translate(msg: str) -> str:
    """Rend les messages de SQLite compréhensibles pour un débutant."""
    m = msg
    rules = [
        ("no such table: ", "La table « {} » n'existe pas dans la base."),
        ("no such column: ", "La colonne « {} » n'existe pas (ou n'est pas dans une table du FROM)."),
        ("ambiguous column name: ", "La colonne « {} » existe dans plusieurs tables : précisez table.colonne."),
    ]
    for prefix, fr in rules:
        if m.startswith(prefix):
            return fr.format(m[len(prefix):])
    if "syntax error" in m:
        near = m.split('near "')[1].split('"')[0] if 'near "' in m else ""
        return f"Erreur de syntaxe SQL{(' près de « ' + near + ' »') if near else ''}."
    if "incomplete input" in m:
        return "La requête est incomplète."
    if "not authorized" in m:
        return "Seules les requêtes de lecture (SELECT) sont autorisées sur la base d'exercice."
    if "interrupted" in m:
        return f"La requête a pris plus de {MAX_SECONDS:g} s et a été arrêtée."
    if "one statement at a time" in m:
        return "Une seule requête à la fois."
    return "Erreur SQLite : " + m


def execute(db_path: str, sql: str) -> dict:
    """Exécute une requête en lecture seule. Renvoie colonnes, lignes ou erreur."""
    uri = "file:" + os.path.abspath(db_path).replace("\\", "/") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, check_same_thread=False)
    start = time.monotonic()
    try:
        con.set_authorizer(_authorizer)
        con.set_progress_handler(lambda: 1 if time.monotonic() - start > MAX_SECONDS else 0, 10_000)
        cur = con.execute(sql.rstrip().rstrip(";"))
        cols = [d[0] for d in cur.description or []]
        rows = cur.fetchmany(MAX_ROWS + 1)
        truncated = len(rows) > MAX_ROWS
        return {"ok": True, "sql": sql, "columns": cols, "rows": [list(r) for r in rows[:MAX_ROWS]],
                "truncated": truncated, "ms": round((time.monotonic() - start) * 1000, 1)}
    except sqlite3.Error as e:
        return {"ok": False, "sql": sql, "error": _translate(str(e))}
    except Exception as e:  # pragma: no cover
        return {"ok": False, "sql": sql, "error": "Erreur : " + str(e)}
    finally:
        con.close()


def _norm(v):
    if isinstance(v, str):
        return v.casefold()
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def compare(student: dict, expected: dict, ordered: bool, runs=None) -> dict:
    """Compare deux résultats d'exécution. L'ordre des colonnes est ignoré ; l'ordre des lignes ne
    compte que si l'énoncé demande un tri, et seulement entre lignes qui ne sont pas à égalité sur la
    clé de tri (runs = tailles des groupes à égalité, dans l'ordre attendu)."""
    if not student.get("ok") or not expected.get("ok"):
        return {"same": False, "reason": "La requête n'a pas pu être exécutée."}
    sc, ec = len(student["columns"]), len(expected["columns"])
    if sc != ec:
        return {"same": False, "reason": f"Votre résultat a {sc} colonne(s), le résultat attendu en a {ec}."}

    def cols_sorted(rows):
        return [tuple(sorted((_norm(v) for v in r), key=lambda x: (str(type(x)), str(x)))) for r in rows]

    s_rows, e_rows = cols_sorted(student["rows"]), cols_sorted(expected["rows"])
    if len(s_rows) != len(e_rows):
        return {"same": False, "reason": f"Votre résultat a {len(s_rows)} ligne(s), le résultat attendu en a {len(e_rows)}."}
    if Counter(s_rows) != Counter(e_rows):
        return {"same": False, "reason": "Les lignes obtenues ne sont pas celles attendues."}
    if ordered and s_rows != e_rows:
        if runs and sum(runs) == len(e_rows):
            i = 0
            for n in runs:
                if Counter(s_rows[i:i + n]) != Counter(e_rows[i:i + n]):
                    return {"same": False, "reason": "Les bonnes lignes, mais pas dans le bon ordre."}
                i += n
        else:
            return {"same": False, "reason": "Les bonnes lignes, mais pas dans le bon ordre."}
    return {"same": True, "reason": "Même résultat que la solution attendue."}


def schema_overview(db_path: str, tables: list[str], sample: int = 5) -> list[dict]:
    """Tables, colonnes et quelques lignes, pour l'afficher à l'élève."""
    out = []
    for t in tables:
        res = execute(db_path, f"SELECT * FROM {t} LIMIT {sample}")
        cnt = execute(db_path, f"SELECT COUNT(*) FROM {t}")
        out.append({"table": t, "columns": res.get("columns", []), "rows": res.get("rows", []),
                    "count": cnt["rows"][0][0] if cnt.get("ok") else None})
    return out
