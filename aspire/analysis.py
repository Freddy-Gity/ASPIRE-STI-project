"""Analyse sémantique d'une requête : résolution des noms (tables, alias, colonnes) et
construction de sa « forme canonique », un ensemble d'éléments typés par concept :

    Table, Projection, Agrégat, Distinct, Jointure, Filtre, SousRequête,
    Groupement, CondGroupe, Tri, Limite

Deux requêtes écrites différemment mais équivalentes donnent les mêmes éléments :
JOIN … ON ou jointure dans le WHERE, alias de tables, BETWEEN ou deux bornes, IN ou OR,
comparaison inversée (10000 < prix), NOT poussé dans les conditions (lois de De Morgan)…
Les contraintes sémantiques comparent ces éléments à ceux de la solution idéale.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

CONCEPTS = ["Table", "Projection", "Agrégat", "Distinct", "Jointure", "Filtre", "SousRequête",
            "Groupement", "CondGroupe", "Tri", "Limite"]
# Propriétés « de détail » comparées une fois les éléments appariés par leur identité
DETAILS = {"Filtre": ["op", "valeur"], "CondGroupe": ["op", "valeur"], "Tri": ["sens"],
           "SousRequête": ["op", "sousrequete"], "Agrégat": ["argument"], "Limite": ["valeur"]}
NOTION_OF = {"Table": "FROM", "Projection": "SELECT", "Distinct": "SELECT", "Agrégat": "Agrégats", "Jointure": "Jointure",
             "Filtre": "WHERE", "SousRequête": "Sous-requêtes", "Groupement": "GROUP BY", "CondGroupe": "GROUP BY",
             "Tri": "ORDER BY", "Limite": "ORDER BY"}
CLAUSE_OF = {"Table": "FROM", "Projection": "SELECT", "Distinct": "SELECT", "Agrégat": "SELECT", "Jointure": "WHERE",
             "Filtre": "WHERE", "SousRequête": "WHERE", "Groupement": "GROUP BY", "CondGroupe": "HAVING",
             "Tri": "ORDER BY", "Limite": "ORDER BY"}
NEG = {"=": "<>", "<>": "=", "<": ">=", ">=": "<", ">": "<=", "<=": ">", "IN": "NOT IN", "NOT IN": "IN",
       "LIKE": "NOT LIKE", "NOT LIKE": "LIKE", "IS NULL": "IS NOT NULL", "IS NOT NULL": "IS NULL",
       "EXISTS": "NOT EXISTS", "NOT EXISTS": "EXISTS", "BETWEEN": "NOT BETWEEN", "NOT BETWEEN": "BETWEEN"}
FLIP = {"<": ">", ">": "<", "<=": ">=", ">=": "<=", "=": "=", "<>": "<>"}


# ---------------------------------------------------------------------------
#  Portées et résolution des noms
# ---------------------------------------------------------------------------
class Scope:
    def __init__(self, schema: dict, query: dict, parent: "Scope | None" = None):
        self.schema, self.query, self.parent = schema, query, parent
        self.items = query.get("from") or []
        self.alias = {}
        for it in self.items:
            self.alias[it["table"]] = it["table"]
            if it.get("alias"):
                self.alias[it["alias"]] = it["table"]
        self.tables = [it["table"] for it in self.items]
        self.select_alias = {}
        for s in query.get("select") or []:
            if s.get("alias"):
                self.select_alias[s["alias"].lower()] = s["expr"]

    def resolve(self, col: dict, loose: bool = True) -> dict:
        """-> {"key": "table.col" | "?.col", "table", "name", "status": ok|loose|ambigu|inconnu|hors-from}"""
        S, name, tq = self.schema, col["name"], col.get("table")
        if tq:
            if tq in self.alias:
                t = self.alias[tq]
                if t in S and name in S[t]:
                    return {"key": f"{t}.{name}", "table": t, "name": name, "status": "ok"}
                return {"key": f"?.{name}", "table": None, "name": name, "status": "inconnu"}
            if self.parent:
                r = self.parent.resolve(col, loose=False)
                if r["status"] == "ok":
                    return r
            if loose and tq in S and name in S[tq]:
                return {"key": f"{tq}.{name}", "table": tq, "name": name, "status": "hors-from"}
            return {"key": f"?.{name}", "table": None, "name": name, "status": "inconnu"}
        owners = list(dict.fromkeys(t for t in self.tables if t in S and name in S[t]))
        if len(owners) == 1:
            return {"key": f"{owners[0]}.{name}", "table": owners[0], "name": name, "status": "ok"}
        if len(owners) > 1:
            return {"key": f"?.{name}", "table": None, "name": name, "status": "ambigu"}
        if self.parent:
            r = self.parent.resolve(col, loose=False)
            if r["status"] in ("ok", "ambigu"):
                return r
        if loose:
            everywhere = [t for t in S if name in S[t]]
            if len(everywhere) == 1:
                return {"key": f"{everywhere[0]}.{name}", "table": everywhere[0], "name": name, "status": "hors-from"}
        return {"key": f"?.{name}", "table": None, "name": name, "status": "inconnu"}

    def type_of(self, e):
        if e["t"] == "col":
            r = self.resolve(e)
            return self.schema[r["table"]][r["name"]] if r["table"] else None
        if e["t"] == "num":
            return "nombre"
        if e["t"] == "str":
            return "texte"
        if e["t"] == "func":
            if e["name"] == "COUNT":
                return "nombre"
            if e["name"] in ("SUM", "AVG"):
                return "nombre"
            if e["name"] in ("MIN", "MAX") and e["args"]:
                return self.type_of(e["args"][0])
            return None
        if e["t"] == "arith":
            return "texte" if e["op"] == "||" else "nombre"
        return None


def walk(e):
    """Parcourt une expression (sans entrer dans les sous-requêtes)."""
    if not isinstance(e, dict):
        return
    yield e
    for k in ("l", "r", "e", "lo", "hi", "pat"):
        if k in e and isinstance(e[k], dict):
            yield from walk(e[k])
    for k in ("items", "args"):
        for x in e.get(k) or []:
            yield from walk(x)


def subqueries(e):
    for n in walk(e):
        if n["t"] in ("subq", "insub", "exists"):
            yield n["q"]


def has_agg(e):
    return any(n["t"] == "func" and n.get("agg") for n in walk(e))


def conjuncts(e):
    if e is None:
        return []
    if e["t"] == "and":
        return [c for x in e["items"] for c in conjuncts(x)]
    return [e]


def negate(e):
    """Pousse un NOT à l'intérieur d'une condition (De Morgan)."""
    t = e["t"]
    if t == "not":
        return e["e"]
    if t == "and":
        return {"t": "or", "items": [negate(x) for x in e["items"]], "raw": e.get("raw", "")}
    if t == "or":
        return {"t": "and", "items": [negate(x) for x in e["items"]], "raw": e.get("raw", "")}
    if t == "cmp":
        return {**e, "op": NEG[e["op"]]}
    if t in ("in", "insub", "like", "between", "exists"):
        return {**e, "neg": not e.get("neg")}
    if t == "isnull":
        return {**e, "neg": not e.get("neg")}
    return {"t": "not", "e": e, "raw": e.get("raw", "")}


def push_not(e):
    if e is None:
        return None
    t = e["t"]
    if t == "not":
        return push_not(negate(push_not(e["e"])))
    if t in ("and", "or"):
        return {**e, "items": [push_not(x) for x in e["items"]]}
    return e


# ---------------------------------------------------------------------------
#  Clés canoniques
# ---------------------------------------------------------------------------
def key(e, sc: Scope) -> str:
    t = e["t"]
    if t == "col":
        if not e.get("table") and e["name"] in sc.select_alias and sc.select_alias[e["name"]] is not e \
                and sc.resolve(e, loose=False)["status"] not in ("ok", "ambigu"):
            alias_expr = sc.select_alias[e["name"]]
            if alias_expr["t"] != "col" or alias_expr["name"] != e["name"]:
                return key(alias_expr, sc)
        return sc.resolve(e)["key"]
    if t == "num":
        return str(e["v"])
    if t == "str":
        return "'" + str(e["v"]).lower() + "'"
    if t == "null":
        return "NULL"
    if t == "star":
        return f"{e['table']}.*" if e.get("table") else "*"
    if t == "func":
        if e.get("star"):
            return f"{e['name']}(*)"
        inner = ", ".join(key(a, sc) for a in e["args"])
        return f"{e['name']}({'DISTINCT ' if e.get('distinct') else ''}{inner})"
    if t == "arith":
        return f"({key(e['l'], sc)} {e['op']} {key(e['r'], sc)})"
    if t == "subq":
        return "(sous-requête)"
    return e.get("raw", "?")


def short(k: str) -> str:
    """« livre.titre » -> « titre » pour les messages."""
    if "(" not in k and "." in k:
        return k.split(".", 1)[1]
    return k


def value_of(e, sc):
    t = e["t"]
    if t == "num":
        return {"type": "nombre", "v": e["v"]}
    if t == "str":
        return {"type": "texte", "v": e["v"]}
    if t == "null":
        return {"type": "null", "v": None}
    if t == "col":
        return {"type": "col", "v": key(e, sc)}
    return {"type": "expr", "v": key(e, sc)}


def same_value(a, b) -> bool:
    if a is None or b is None:
        return a is b
    if isinstance(a, dict) and isinstance(b, dict):
        if a.get("type") == "set" or b.get("type") == "set":
            return a.get("type") == b.get("type") and {norm_v(x) for x in a["v"]} == {norm_v(x) for x in b["v"]}
        if a.get("type") == "range" or b.get("type") == "range":
            return a.get("type") == b.get("type") and all(same_value(x, y) for x, y in zip(a["v"], b["v"]))
        return norm_v(a) == norm_v(b)
    return a == b


def norm_v(v):
    if v["type"] in ("nombre", "texte"):
        x = v["v"]
        if isinstance(x, float) and x.is_integer():
            x = int(x)
        return str(x).lower()
    return (v["type"], str(v["v"]).lower())


def value_text(v) -> str:
    if v is None:
        return ""
    if v["type"] == "texte":
        return "'" + str(v["v"]) + "'"
    if v["type"] == "set":
        return "(" + ", ".join(value_text(x) for x in v["v"]) + ")"
    if v["type"] == "range":
        return " AND ".join(value_text(x) for x in v["v"])
    if v["type"] == "null":
        return "NULL"
    return str(v["v"])


# ---------------------------------------------------------------------------
#  Forme canonique (éléments)
# ---------------------------------------------------------------------------
def element(concept, ident, raw, **props):
    return {"concept": concept, "id": ident, "raw": raw, **props}


def canonical(query: dict, schema: dict, parent: Scope | None = None) -> dict:
    sc = Scope(schema, query, parent)
    els: list[dict] = []
    used_join_syntax = any(it.get("join") for it in sc.items)

    for it in sc.items:
        els.append(element("Table", it["table"], it.get("raw") or it["table"]))
    # Projections
    for s in query.get("select") or []:
        e = s["expr"]
        if e["t"] == "func" and e.get("agg"):
            arg = "*" if e.get("star") else ", ".join(key(a, sc) for a in e["args"])
            if e.get("distinct"):
                arg = "DISTINCT " + arg
            els.append(element("Agrégat", e["name"], s.get("raw") or e.get("raw", ""), argument=arg, label=key(e, sc)))
        else:
            els.append(element("Projection", key(e, sc), s.get("raw") or e.get("raw", ""), star=e["t"] == "star"))
    if query.get("distinct"):
        els.append(element("Distinct", "DISTINCT", "DISTINCT"))
    # Conditions : ON des jointures + WHERE
    conds = []
    for it in sc.items:
        conds += conjuncts(push_not(it.get("on")))
    conds += conjuncts(push_not(query.get("where")))
    for c in conds:
        els += condition_elements(c, sc, "Filtre")
    for g in query.get("group") or []:
        e = g
        if e["t"] == "num" and isinstance(e["v"], int) and 1 <= e["v"] <= len(query.get("select") or []):
            e = query["select"][e["v"] - 1]["expr"]
        els.append(element("Groupement", key(e, sc), g.get("raw", "")))
    for c in conjuncts(push_not(query.get("having"))):
        els += condition_elements(c, sc, "CondGroupe")
    for o in query.get("order") or []:
        e = o["expr"]
        if e["t"] == "num" and isinstance(e["v"], int) and 1 <= e["v"] <= len(query.get("select") or []):
            e = query["select"][e["v"] - 1]["expr"]
        els.append(element("Tri", key(e, sc), o.get("raw", ""), sens=o["dir"]))
    if query.get("limit") is not None:
        els.append(element("Limite", "LIMIT", f"LIMIT {query['limit']}", valeur={"type": "nombre", "v": query["limit"]}))
    return {"elements": els, "scope": sc, "join_syntax": used_join_syntax}


def condition_elements(c, sc: Scope, concept: str) -> list[dict]:
    t, raw = c["t"], c.get("raw", "")
    if t == "cmp":
        l, r, op = c["l"], c["r"], c["op"]
        if l["t"] in ("num", "str", "null", "subq") and r["t"] not in ("num", "str", "null", "subq"):
            l, r, op = r, l, FLIP[op]
        if r["t"] == "subq":
            return [element("SousRequête", key(l, sc), raw, op=op, sousrequete=canonical(r["q"], sc.schema, sc), sub=r["q"])]
        if concept == "Filtre" and l["t"] == "col" and r["t"] == "col" and op == "=":
            a, b = sc.resolve(l), sc.resolve(r)
            if not (a["table"] and a["table"] == b["table"]):
                pair = sorted([a["key"], b["key"]])
                return [element("Jointure", " = ".join(pair), raw)]
        return [element(concept, key(l, sc), raw, op=op, valeur=value_of(r, sc))]
    if t == "between":
        lo, hi = value_of(c["lo"], sc), value_of(c["hi"], sc)
        if c.get("neg"):
            return [element(concept, key(c["e"], sc), raw, op="NOT BETWEEN", valeur={"type": "range", "v": [lo, hi]})]
        k = key(c["e"], sc)
        return [element(concept, k, raw, op=">=", valeur=lo), element(concept, k, raw, op="<=", valeur=hi)]
    if t == "in":
        vals = [value_of(x, sc) for x in c["items"]]
        return [element(concept, key(c["e"], sc), raw, op="NOT IN" if c.get("neg") else "IN", valeur={"type": "set", "v": vals})]
    if t == "insub":
        return [element("SousRequête", key(c["e"], sc), raw, op="NOT IN" if c.get("neg") else "IN",
                        sousrequete=canonical(c["q"], sc.schema, sc), sub=c["q"])]
    if t == "exists":
        return [element("SousRequête", "EXISTS", raw, op="NOT EXISTS" if c.get("neg") else "EXISTS",
                        sousrequete=canonical(c["q"], sc.schema, sc), sub=c["q"])]
    if t == "like":
        return [element(concept, key(c["e"], sc), raw, op="NOT LIKE" if c.get("neg") else "LIKE", valeur=value_of(c["pat"], sc))]
    if t == "isnull":
        return [element(concept, key(c["e"], sc), raw, op="IS NOT NULL" if c.get("neg") else "IS NULL", valeur=None)]
    if t == "or":
        # OR d'égalités sur un même attribut = IN
        atoms = [condition_elements(x, sc, concept) for x in c["items"]]
        flat = [a for grp in atoms for a in grp]
        if all(len(g) == 1 for g in atoms) and flat and all(a["concept"] == concept and a.get("op") in ("=", "IN") for a in flat) \
                and len({a["id"] for a in flat}) == 1:
            vals = []
            for a in flat:
                vals += a["valeur"]["v"] if a["op"] == "IN" else [a["valeur"]]
            return [element(concept, flat[0]["id"], raw, op="IN", valeur={"type": "set", "v": vals})]
        ids = sorted({a["id"] for a in flat})
        txt = sorted(" AND ".join(describe(a) for a in g) for g in atoms)
        return [element(concept, "OR(" + ", ".join(ids) + ")", raw, op="OR",
                        valeur={"type": "set", "v": [{"type": "texte", "v": x} for x in txt]})]
    # condition sans opérateur (ex. « WHERE prix ») ou expression non reconnue
    return [element(concept, key(c, sc), raw, op="?", valeur=None, malforme=True)]


def describe(el) -> str:
    if el["concept"] == "Jointure":
        return el["id"]
    if el["concept"] == "SousRequête":
        return f"{el['id']} {el['op']} (sous-requête)"
    return f"{el['id']} {el.get('op', '')} {value_text(el.get('valeur'))}".strip()


# ---------------------------------------------------------------------------
#  Équivalences (généralisations apprises à partir des paires de solutions)
# ---------------------------------------------------------------------------
def _prev_day(s):
    try:
        d = date.fromisoformat(s)
    except (TypeError, ValueError):
        return None
    return d


def normalize_bound(el, gens: set):
    """x > 1999  ->  x >= 2000 (entiers) ; d > '2025-12-31' -> d >= '2026-01-01' (dates)."""
    op, v = el.get("op"), el.get("valeur")
    if op not in ("<", ">") or not v:
        return op, v
    if "bornes_entieres" in gens and v["type"] == "nombre" and isinstance(v["v"], int):
        return (">=", {"type": "nombre", "v": v["v"] + 1}) if op == ">" else ("<=", {"type": "nombre", "v": v["v"] - 1})
    if "bornes_dates" in gens and v["type"] == "texte":
        d = _prev_day(v["v"])
        if d:
            nd = d + timedelta(days=1) if op == ">" else d - timedelta(days=1)
            return (">=" if op == ">" else "<="), {"type": "texte", "v": nd.isoformat()}
    return op, v


def detail_value(el, prop, gens: set):
    if prop in ("op", "valeur") and el["concept"] in ("Filtre", "CondGroupe"):
        op, v = normalize_bound(el, gens)
        return op if prop == "op" else v
    if prop == "argument" and "count_colonne" in gens and el["id"] == "COUNT":
        a = el.get("argument", "")
        # COUNT(colonne) compte les lignes où la colonne n'est pas NULL : identique à COUNT(*)
        # quand la colonne est obligatoire (NOT NULL), ce qui est le cas des colonnes de la base d'exercice.
        return "*" if a == "*" or re.fullmatch(r"[a-z_]\w*\.[a-z_]\w*", a) else a
    return el.get(prop)


def same_detail(a, b, prop, gens: set, compare_sub=None) -> bool:
    if prop == "sousrequete":
        return compare_sub(a["sousrequete"], b["sousrequete"]) == [] if compare_sub else True
    va, vb = detail_value(a, prop, gens), detail_value(b, prop, gens)
    if prop == "valeur":
        return same_value(va, vb)
    if isinstance(va, str) and isinstance(vb, str):
        return va.upper() == vb.upper()
    return va == vb


def pair_elements(student, ideal, concept, gens: set, compare_sub=None):
    """Apparie les éléments d'un concept : même identité, puis le plus de détails égaux."""
    want = [e for e in ideal if e["concept"] == concept]
    got = [e for e in student if e["concept"] == concept]
    details = DETAILS.get(concept, [])
    pairs, free_w, free_g = [], list(want), list(got)
    for k in range(len(details), -1, -1):
        for w in list(free_w):
            for g in free_g:
                if g["id"] == w["id"] and all(same_detail(g, w, p, gens, compare_sub) for p in details[:k]):
                    pairs.append((w, g))
                    free_w = [x for x in free_w if x is not w]
                    free_g = [x for x in free_g if x is not g]
                    break
    # Projection : l'élève a écrit SELECT * -> toutes les colonnes sont « présentes »
    return {"want": want, "got": got, "pairs": pairs, "missing": free_w, "extra": free_g}
