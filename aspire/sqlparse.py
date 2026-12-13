"""Analyseur SQL (sous-ensemble SELECT) écrit pour le tuteur, sans dépendance.

Il transforme chaque case de la réponse (SELECT, FROM, WHERE, GROUP BY, HAVING, ORDER BY)
en arbre syntaxique. Il couvre : colonnes qualifiées, alias, *, DISTINCT, fonctions
d'agrégat (COUNT, SUM, AVG, MIN, MAX), expressions arithmétiques, comparaisons, AND / OR /
NOT, BETWEEN, IN (liste ou sous-requête), LIKE, IS NULL, EXISTS, sous-requêtes, JOIN … ON,
LIMIT. Les erreurs sont rendues en français, avec la position.

Les nœuds sont des dictionnaires : {"t": "col", "table": ..., "name": ..., "raw": ...}, etc.
"""
from __future__ import annotations

import re

KEYWORDS = {
    "SELECT", "FROM", "WHERE", "GROUP", "BY", "HAVING", "ORDER", "ASC", "DESC", "AND", "OR", "NOT", "IN", "LIKE",
    "BETWEEN", "IS", "NULL", "AS", "DISTINCT", "JOIN", "INNER", "LEFT", "RIGHT", "OUTER", "FULL", "CROSS", "ON",
    "EXISTS", "LIMIT", "UNION", "ALL", "CASE", "WHEN", "THEN", "ELSE", "END", "OFFSET", "NATURAL", "USING",
}
AGGREGATES = {"COUNT", "SUM", "AVG", "MIN", "MAX"}
CLAUSE_WORDS = {"SELECT", "FROM", "WHERE", "GROUP", "HAVING", "ORDER", "LIMIT"}
CMP_OPS = {"=", "<>", "!=", "<", ">", "<=", ">="}

TOKEN_RE = re.compile(r"""
  (?P<ws>\s+)
 |(?P<num>\d+(?:\.\d+)?)
 |(?P<str>'(?:[^']|'')*'|"(?:[^"])*")
 |(?P<ustr>'[^']*$)
 |(?P<id>[A-Za-z_À-ÿ][\wÀ-ÿ]*)
 |(?P<op><>|!=|>=|<=|\|\||[=<>+\-*/%(),.;])
 |(?P<other>.)
""", re.X | re.S)


class SqlError(Exception):
    def __init__(self, message, pos=None, token=None):
        super().__init__(message)
        self.message, self.pos, self.token = message, pos, token


def tokenize(text: str) -> list[dict]:
    toks = []
    for m in TOKEN_RE.finditer(text):
        kind, val = m.lastgroup, m.group(0)
        if kind == "ws":
            continue
        if kind == "ustr":
            raise SqlError("Une apostrophe ouvre un texte qui n'est jamais refermé.", m.start(), val)
        if kind == "other":
            raise SqlError(f"Caractère inattendu « {val} ».", m.start(), val)
        if kind == "id" and val.upper() in KEYWORDS:
            toks.append({"k": "kw", "v": val.upper(), "raw": val, "pos": m.start()})
        elif kind == "str":
            body = val[1:-1].replace("''", "'") if val[0] == "'" else val[1:-1]
            toks.append({"k": "str", "v": body, "raw": val, "pos": m.start(), "dq": val[0] == '"'})
        elif kind == "num":
            f = float(val)
            toks.append({"k": "num", "v": int(f) if f.is_integer() and "." not in val else f, "raw": val, "pos": m.start()})
        else:
            toks.append({"k": kind, "v": val, "raw": val, "pos": m.start()})
    toks.append({"k": "eof", "v": None, "raw": "", "pos": len(text)})
    return toks


class Parser:
    def __init__(self, text: str):
        self.text = text
        self.toks = tokenize(text)
        self.i = 0

    # ---------- utilitaires ----------
    @property
    def cur(self):
        return self.toks[self.i]

    def peek(self, n=1):
        return self.toks[min(self.i + n, len(self.toks) - 1)]

    def at_kw(self, *words):
        return self.cur["k"] == "kw" and self.cur["v"] in words

    def at_op(self, *ops):
        return self.cur["k"] == "op" and self.cur["v"] in ops

    def take(self):
        t = self.cur
        self.i += 1
        return t

    def expect_op(self, op, what=None):
        if not self.at_op(op):
            self.fail(f"« {op} » attendu{(' ' + what) if what else ''}")
        return self.take()

    def expect_kw(self, kw):
        if not self.at_kw(kw):
            self.fail(f"Le mot-clé {kw} est attendu")
        return self.take()

    def fail(self, msg):
        t = self.cur
        near = f" près de « {t['raw']} »" if t["k"] != "eof" else " (la clause se termine trop tôt)"
        raise SqlError(msg + near + ".", t["pos"], t["raw"])

    def src(self, a, b):
        """Texte source entre deux index de jetons."""
        start = self.toks[a]["pos"]
        end = self.toks[b]["pos"] if b < len(self.toks) else len(self.text)
        return self.text[start:end].strip()

    def end(self, clause):
        if self.at_op(";") and self.peek()["k"] == "eof":
            self.take()
        if self.cur["k"] != "eof":
            if self.at_kw(*CLAUSE_WORDS):
                raise SqlError(f"Écrivez chaque clause dans sa propre case : « {self.cur['raw']} … » ne va pas dans la case {clause}.",
                               self.cur["pos"], self.cur["raw"])
            self.fail(f"La case {clause} contient des éléments en trop")

    # ---------- listes de clauses ----------
    def select_list(self):
        distinct = False
        if self.at_kw("DISTINCT"):
            self.take()
            distinct = True
        elif self.at_kw("ALL"):
            self.take()
        items = [self.select_item()]
        while self.at_op(","):
            self.take()
            items.append(self.select_item())
        return distinct, items

    def select_item(self):
        a = self.i
        if self.at_op("*"):
            self.take()
            return {"expr": {"t": "star", "table": None, "raw": "*"}, "alias": None, "raw": "*"}
        if self.cur["k"] == "id" and self.peek()["v"] == "." and self.peek(2)["v"] == "*":
            tab = self.take()["v"]
            self.take(); self.take()
            return {"expr": {"t": "star", "table": tab.lower(), "raw": f"{tab}.*"}, "alias": None, "raw": f"{tab}.*"}
        e = self.expr()
        alias = None
        if self.at_kw("AS"):
            self.take()
            if self.cur["k"] not in ("id", "str"):
                self.fail("Un nom d'alias est attendu après AS")
            alias = self.take()["v"]
        elif self.cur["k"] == "id":
            alias = self.take()["v"]
            return {"expr": e, "alias": alias, "bare": True, "raw": self.src(a, self.i)}
        return {"expr": e, "alias": alias, "raw": self.src(a, self.i)}

    def from_list(self):
        items = [self.table_ref(None)]
        while True:
            if self.at_op(","):
                self.take()
                items.append(self.table_ref(None))
                continue
            join = None
            if self.at_kw("JOIN"):
                join = "INNER"
            elif self.at_kw("INNER") and self.peek()["v"] == "JOIN":
                self.take()
                join = "INNER"
            elif self.at_kw("LEFT", "RIGHT", "FULL"):
                join = self.take()["v"]
                if self.at_kw("OUTER"):
                    self.take()
                if not self.at_kw("JOIN"):
                    self.fail("JOIN attendu")
            elif self.at_kw("CROSS", "NATURAL"):
                self.fail(f"{self.cur['v']} JOIN n'est pas pris en charge par le tuteur ; utilisez JOIN … ON")
            if join is None:
                break
            self.expect_kw("JOIN")
            ref = self.table_ref(join)
            if self.at_kw("ON"):
                self.take()
                ref["on"] = self.expr()
            elif self.at_kw("USING"):
                self.fail("USING n'est pas pris en charge ; écrivez JOIN … ON table1.col = table2.col")
            else:
                ref["on"] = None  # signalé par une contrainte (JOIN sans ON)
            items.append(ref)
        return items

    def table_ref(self, join):
        a = self.i
        if self.at_op("("):
            self.fail("Les sous-requêtes dans le FROM ne sont pas prises en charge")
        if self.cur["k"] != "id":
            self.fail("Un nom de table est attendu")
        name = self.take()["v"]
        alias = None
        if self.at_kw("AS"):
            self.take()
            if self.cur["k"] != "id":
                self.fail("Un alias est attendu après AS")
            alias = self.take()["v"]
        elif self.cur["k"] == "id":
            alias = self.take()["v"]
        return {"table": name.lower(), "alias": alias.lower() if alias else None, "join": join, "on": None,
                "raw": self.src(a, self.i)}

    def expr_list(self):
        items = [self.expr()]
        while self.at_op(","):
            self.take()
            items.append(self.expr())
        return items

    def order_list(self):
        items = []
        while True:
            a = self.i
            e = self.expr()
            d, explicit = "ASC", False
            if self.at_kw("ASC", "DESC"):
                d, explicit = self.take()["v"], True
            elif self.cur["k"] == "id":
                d, explicit = self.take()["v"].upper(), True  # sens invalide : signalé par une contrainte
            items.append({"expr": e, "dir": d, "explicit": explicit, "raw": self.src(a, self.i)})
            if not self.at_op(","):
                return items
            self.take()

    # ---------- requête complète (sous-requêtes) ----------
    def query(self):
        a = self.i
        self.expect_kw("SELECT")
        distinct, sel = self.select_list()
        q = {"distinct": distinct, "select": sel, "from": [], "where": None, "group": [], "having": None,
             "order": [], "limit": None}
        if self.at_kw("FROM"):
            self.take()
            q["from"] = self.from_list()
        if self.at_kw("WHERE"):
            self.take()
            q["where"] = self.expr()
        if self.at_kw("GROUP"):
            self.take()
            self.expect_kw("BY")
            q["group"] = self.expr_list()
        if self.at_kw("HAVING"):
            self.take()
            q["having"] = self.expr()
        if self.at_kw("ORDER"):
            self.take()
            self.expect_kw("BY")
            q["order"] = self.order_list()
        if self.at_kw("LIMIT"):
            self.take()
            if self.cur["k"] != "num":
                self.fail("Un nombre est attendu après LIMIT")
            q["limit"] = self.take()["v"]
        if self.at_kw("UNION"):
            self.fail("UNION n'est pas pris en charge par le tuteur")
        q["raw"] = self.src(a, self.i)
        return q

    # ---------- expressions ----------
    def expr(self):
        a = self.i
        e = self.or_expr()
        e.setdefault("raw", self.src(a, self.i))
        return e

    def or_expr(self):
        a = self.i
        items = [self.and_expr()]
        while self.at_kw("OR"):
            self.take()
            items.append(self.and_expr())
        return items[0] if len(items) == 1 else {"t": "or", "items": items, "raw": self.src(a, self.i)}

    def and_expr(self):
        a = self.i
        items = [self.not_expr()]
        while self.at_kw("AND"):
            self.take()
            items.append(self.not_expr())
        return items[0] if len(items) == 1 else {"t": "and", "items": items, "raw": self.src(a, self.i)}

    def not_expr(self):
        a = self.i
        if self.at_kw("NOT"):
            self.take()
            e = self.not_expr()
            return {"t": "not", "e": e, "raw": self.src(a, self.i)}
        return self.predicate()

    def predicate(self):
        a = self.i
        if self.at_kw("EXISTS"):
            self.take()
            self.expect_op("(", "après EXISTS")
            q = self.query()
            self.expect_op(")", "pour fermer la sous-requête")
            return {"t": "exists", "q": q, "neg": False, "raw": self.src(a, self.i)}
        left = self.additive()
        neg = False
        if self.at_kw("NOT") and self.peek()["v"] in ("IN", "LIKE", "BETWEEN"):
            self.take()
            neg = True
        if self.cur["k"] == "op" and self.cur["v"] in CMP_OPS:
            op = self.take()["v"]
            op = "<>" if op == "!=" else op
            if self.at_kw("ANY", "ALL", "SOME"):
                self.fail("ANY / ALL ne sont pas pris en charge")
            right = self.additive()
            return {"t": "cmp", "op": op, "l": left, "r": right, "raw": self.src(a, self.i)}
        if self.at_kw("BETWEEN"):
            self.take()
            lo = self.additive()
            self.expect_kw("AND")
            hi = self.additive()
            return {"t": "between", "e": left, "lo": lo, "hi": hi, "neg": neg, "raw": self.src(a, self.i)}
        if self.at_kw("IN"):
            self.take()
            self.expect_op("(", "après IN")
            if self.at_kw("SELECT"):
                q = self.query()
                self.expect_op(")", "pour fermer la sous-requête")
                return {"t": "insub", "e": left, "q": q, "neg": neg, "raw": self.src(a, self.i)}
            items = [self.additive()]
            while self.at_op(","):
                self.take()
                items.append(self.additive())
            self.expect_op(")", "pour fermer la liste du IN")
            return {"t": "in", "e": left, "items": items, "neg": neg, "raw": self.src(a, self.i)}
        if self.at_kw("LIKE"):
            self.take()
            pat = self.additive()
            return {"t": "like", "e": left, "pat": pat, "neg": neg, "raw": self.src(a, self.i)}
        if self.at_kw("IS"):
            self.take()
            n = False
            if self.at_kw("NOT"):
                self.take()
                n = True
            self.expect_kw("NULL")
            return {"t": "isnull", "e": left, "neg": n, "raw": self.src(a, self.i)}
        return left

    def additive(self):
        a = self.i
        e = self.mult()
        while self.at_op("+", "-", "||"):
            op = self.take()["v"]
            r = self.mult()
            e = {"t": "arith", "op": op, "l": e, "r": r, "raw": self.src(a, self.i)}
        return e

    def mult(self):
        a = self.i
        e = self.unary()
        while self.at_op("*", "/", "%"):
            op = self.take()["v"]
            r = self.unary()
            e = {"t": "arith", "op": op, "l": e, "r": r, "raw": self.src(a, self.i)}
        return e

    def unary(self):
        if self.at_op("-") and self.peek()["k"] == "num":
            self.take()
            t = self.take()
            return {"t": "num", "v": -t["v"], "raw": "-" + t["raw"]}
        return self.primary()

    def primary(self):
        a = self.i
        t = self.cur
        if t["k"] == "num":
            self.take()
            return {"t": "num", "v": t["v"], "raw": t["raw"]}
        if t["k"] == "str":
            self.take()
            return {"t": "str", "v": t["v"], "raw": t["raw"], "dq": t.get("dq", False)}
        if self.at_kw("NULL"):
            self.take()
            return {"t": "null", "raw": "NULL"}
        if self.at_op("("):
            self.take()
            if self.at_kw("SELECT"):
                q = self.query()
                self.expect_op(")", "pour fermer la sous-requête")
                return {"t": "subq", "q": q, "raw": self.src(a, self.i)}
            e = self.expr()
            self.expect_op(")", "pour fermer la parenthèse")
            e = dict(e)
            e["paren"] = True
            return e
        if self.at_kw("CASE"):
            self.fail("CASE n'est pas pris en charge par le tuteur")
        if t["k"] == "id":
            self.take()
            if self.at_op("("):
                return self.func(t, a)
            if self.at_op("."):
                self.take()
                if self.cur["k"] != "id":
                    if self.at_op("*"):
                        self.fail("table.* n'est permis que dans le SELECT")
                    self.fail("Un nom de colonne est attendu après le point")
                c = self.take()
                return {"t": "col", "table": t["v"].lower(), "name": c["v"].lower(), "raw": self.src(a, self.i)}
            return {"t": "col", "table": None, "name": t["v"].lower(), "raw": t["raw"]}
        if t["k"] == "kw":
            if t["v"] in CLAUSE_WORDS:
                self.fail(f"Le mot-clé {t['v']} est inattendu ici : chaque clause va dans sa propre case")
            self.fail(f"Le mot-clé {t['v']} est inattendu ici")
        if t["k"] == "eof":
            self.fail("Une expression est attendue")
        self.fail("Expression invalide")

    def func(self, t, a):
        name = t["v"].upper()
        self.expect_op("(")
        if name not in AGGREGATES:
            # fonctions scalaires simples (UPPER, LOWER, LENGTH, ROUND…) : acceptées telles quelles
            args = [] if self.at_op(")") else self.expr_list()
            self.expect_op(")", f"pour fermer {name}(")
            return {"t": "func", "name": name, "args": args, "distinct": False, "star": False, "agg": False, "raw": self.src(a, self.i)}
        distinct = star = False
        args = []
        if self.at_kw("DISTINCT"):
            self.take()
            distinct = True
        if self.at_op("*"):
            self.take()
            star = True
        elif not self.at_op(")"):
            args = [self.expr()]
        self.expect_op(")", f"pour fermer {name}(")
        return {"t": "func", "name": name, "args": args, "distinct": distinct, "star": star, "agg": True, "raw": self.src(a, self.i)}


# ---------------------------------------------------------------------------
#  Analyse d'une réponse en 6 cases
# ---------------------------------------------------------------------------
CLAUSE_KEYS = ("select", "from", "where", "group", "having", "order")
CLAUSE_LABEL = {"select": "SELECT", "from": "FROM", "where": "WHERE", "group": "GROUP BY", "having": "HAVING", "order": "ORDER BY"}
CLAUSE_KW = {"select": r"SELECT", "from": r"FROM", "where": r"WHERE", "group": r"GROUP\s+BY", "having": r"HAVING", "order": r"ORDER\s+BY"}


def clean_clause(txt, key):
    """Espaces, point-virgule final, mot-clé retapé par l'élève (« SELECT titre »)."""
    t = re.sub(r"\s+", " ", txt or "").strip()
    t = re.sub(r";+\s*$", "", t).strip()
    return re.sub(r"^" + CLAUSE_KW[key] + r"\b\s*", "", t, flags=re.I).strip()


def cleaned(answer: dict) -> dict:
    return {k: clean_clause(answer.get(k), k) for k in CLAUSE_KEYS}


def parse_answer(answer: dict) -> dict:
    """Analyse chaque case. Renvoie la requête (arbre) et les erreurs d'analyse par case."""
    c = cleaned(answer)
    q = {"distinct": False, "select": [], "from": [], "where": None, "group": [], "having": None, "order": [], "limit": None}
    errors = {}

    def run(key, fn):
        if not c[key]:
            return
        p = Parser(c[key])
        try:
            fn(p)
            p.end(CLAUSE_LABEL[key])
        except SqlError as e:
            errors[key] = e.message

    def sel(p):
        q["distinct"], q["select"] = p.select_list()
    run("select", sel)
    run("from", lambda p: q.__setitem__("from", p.from_list()))
    run("where", lambda p: q.__setitem__("where", p.expr()))
    run("group", lambda p: q.__setitem__("group", p.expr_list()))
    run("having", lambda p: q.__setitem__("having", p.expr()))

    def order(p):
        q["order"] = p.order_list()
        if p.at_kw("LIMIT"):
            p.take()
            if p.cur["k"] != "num":
                p.fail("Un nombre est attendu après LIMIT")
            q["limit"] = p.take()["v"]
    run("order", order)
    q["raw"] = answer
    return {"query": q, "errors": errors, "clean": c}


def split_full(sql: str) -> dict:
    """Découpe une requête complète en cases (mode « requête libre »), sans exiger qu'elle soit
    correcte : on repère les mots-clés de clause hors parenthèses et hors textes."""
    text = re.sub(r";+\s*$", "", (sql or "").strip())
    marks, depth, i, n = [], 0, 0, len(text)
    rx = re.compile(r"(SELECT|FROM|WHERE|GROUP\s+BY|HAVING|ORDER\s+BY)\b", re.I)
    while i < n:
        ch = text[i]
        if ch in "'\"":
            j = text.find(ch, i + 1)
            i = n if j < 0 else j + 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif depth == 0 and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
            m = rx.match(text, i)
            if m:
                k = {"SELECT": "select", "FROM": "from", "WHERE": "where", "HAVING": "having"}.get(m.group(1).upper())
                k = k or ("group" if m.group(1).upper().startswith("GROUP") else "order")
                marks.append((i, k, m.end()))
                i = m.end()
                continue
        i += 1
    out = {k: "" for k in CLAUSE_KEYS}
    if not marks or marks[0][0] != 0:
        out["select"] = text if not marks else text[:marks[0][0]].strip()
    for idx, (pos, k, end) in enumerate(marks):
        stop = marks[idx + 1][0] if idx + 1 < len(marks) else n
        chunk = text[end:stop].strip()
        out[k] = (out[k] + " " + chunk).strip() if out[k] else chunk
    return out


def compose_sql(answer: dict) -> str:
    c = cleaned(answer)
    parts = [f"SELECT {c['select']}"]
    if c["from"]:
        parts.append(f"FROM {c['from']}")
    for k in ("where", "group", "having", "order"):
        if c[k]:
            parts.append(f"{CLAUSE_LABEL[k]} {c[k]}")
    return "\n".join(parts)
