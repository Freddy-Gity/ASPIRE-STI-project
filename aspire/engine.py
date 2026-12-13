"""
Moteur d'un tuteur à contraintes (Constraint-Based Modelling), sur le modèle d'ASPIRE
(Mitrovic et al., 2009) :

    ontologie -> structure de solution -> problèmes -> contraintes
    puis diagnostic -> modèle de l'étudiant -> module pédagogique.

Une contrainte = (condition de pertinence, condition de satisfaction).
- Les contraintes SYNTAXIQUES sont générées à partir de l'ontologie : chaque propriété d'un
  concept a un « genre » (référence, relation, énumération…) qui dit quelle règle produire.
- Les contraintes SÉMANTIQUES comparent la réponse à la solution idéale, élément par élément
  (voir analysis.py). Elles sont soit écrites à la main (M01–M11, celles d'ASPIRE-Lite), soit
  apprises à partir de paires de solutions (A01…, voir learning.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from . import analysis as an
from .sqlparse import CLAUSE_LABEL, parse_answer

SCALAR_FUNCTIONS = {"UPPER", "LOWER", "LENGTH", "ROUND", "ABS", "SUBSTR", "COALESCE", "IFNULL", "STRFTIME", "DATE"}
NOTIONS = ["SELECT", "FROM", "WHERE", "Jointure", "ORDER BY", "Agrégats", "GROUP BY", "Sous-requêtes"]
LEVEL_NAMES = {1: "Vérification rapide", 2: "Signal d'erreur", 3: "Indice", 4: "Indice détaillé",
               5: "Toutes les erreurs", 6: "Solution complète"}
COND_TYPES = {"cmp", "between", "in", "insub", "like", "isnull", "exists", "and", "or", "not"}
COMP_KEY = {"SELECT": "select", "FROM": "from", "WHERE": "where", "ORDER BY": "order", "GROUP BY": "group", "HAVING": "having"}


@dataclass
class Constraint:
    id: str
    type: str          # "syntaxique" | "sémantique"
    origine: str       # "générée" | "grammaire" | "écrite" | "apprise"
    clause: str
    notion: str
    description: str
    indice: str
    check: Callable[..., dict] = field(repr=False)
    source: dict | None = None
    parts: list | None = None   # sémantiques : [(concept, sorte, propriété)]

    def public(self) -> dict:
        d = {k: getattr(self, k) for k in ("id", "type", "origine", "clause", "notion", "description", "indice", "source")}
        d["parts"] = [list(p) for p in self.parts] if self.parts else None
        return d


def R(pertinente, erreurs) -> dict:
    out = []
    for e in erreurs:
        if e not in out:
            out.append(e)
    return {"pertinente": bool(pertinente), "erreurs": out}


# ---------------------------------------------------------------------------
#  Parcours des blocs (requête principale + sous-requêtes)
# ---------------------------------------------------------------------------
def blocks(query, schema, parent=None, depth=0):
    sc = an.Scope(schema, query, parent)
    yield query, sc, depth
    exprs = [s["expr"] for s in query.get("select") or []] + [query.get("where"), query.get("having")] + \
            [it.get("on") for it in query.get("from") or []]
    for e in exprs:
        if e:
            for q in an.subqueries(e):
                yield from blocks(q, schema, sc, depth + 1)


def lower_first(msg):
    return msg[0].lower() + msg[1:] if len(msg) > 1 and not msg[1].isupper() else msg


def prefix(depth, msg):
    return ("Dans la sous-requête : " + lower_first(msg)) if depth else msg


def cols(e):
    return [n for n in an.walk(e) if n["t"] == "col"]


def cols_outside_agg(e):
    if e is None:
        return []
    if e["t"] == "func" and e.get("agg"):
        return []
    if e["t"] == "col":
        return [e]
    out = []
    for k in ("l", "r", "e", "lo", "hi", "pat"):
        if isinstance(e.get(k), dict):
            out += cols_outside_agg(e[k])
    for k in ("items", "args"):
        for x in e.get(k) or []:
            out += cols_outside_agg(x)
    return out


def cond_atoms(e):
    if e is None:
        return []
    if e["t"] in ("and", "or"):
        return [a for x in e["items"] for a in cond_atoms(x)]
    if e["t"] == "not":
        return cond_atoms(e["e"])
    return [e]


# ---------------------------------------------------------------------------
#  Textes des contraintes sémantiques (par concept / sorte / propriété)
# ---------------------------------------------------------------------------
SEM_TEXT = {
    ("Table", "presence", None): ("Toutes les tables nécessaires sont dans le FROM.", "Il manque une table dans le FROM."),
    ("Table", "absence", None): ("Le FROM ne contient pas de table inutile.", "Le FROM contient une table en trop."),
    ("Projection", "presence", None): ("Le SELECT affiche toutes les informations demandées.", "Il manque une information dans le SELECT."),
    ("Projection", "absence", None): ("Le SELECT n'affiche que ce qui est demandé.", "Le SELECT affiche trop de choses."),
    ("Agrégat", "presence", None): ("Le SELECT contient les calculs (fonctions d'agrégat) demandés.", "Il manque un calcul (COUNT, SUM, AVG, MIN ou MAX)."),
    ("Agrégat", "detail", "argument"): ("Chaque fonction d'agrégat porte sur le bon argument.", "Une fonction d'agrégat ne porte pas sur le bon attribut."),
    ("Agrégat", "absence", None): ("Le SELECT ne contient pas de calcul inutile.", "Le SELECT contient un calcul non demandé."),
    ("Distinct", "presence", None): ("Les doublons sont éliminés (DISTINCT) quand l'énoncé le demande.", "Le résultat contient des doublons."),
    ("Distinct", "absence", None): ("DISTINCT n'est utilisé que s'il est nécessaire.", "DISTINCT n'est pas utile ici."),
    ("Jointure", "presence", None): ("Si plusieurs tables sont utilisées, la requête contient la condition de jointure qui les relie.",
                                     "Les tables ne sont pas reliées entre elles."),
    ("Jointure", "absence", None): ("La requête ne contient pas de jointure inutile.", "Une condition de jointure est en trop."),
    ("Filtre", "presence", None): ("Chaque filtre demandé par l'énoncé porte sur le bon attribut.", "Il manque une condition de filtre dans le WHERE."),
    ("Filtre", "detail", "op"): ("Le filtre utilise le bon opérateur de comparaison.", "Un opérateur de comparaison ne correspond pas à l'énoncé."),
    ("Filtre", "detail", "valeur"): ("Le filtre compare à la bonne valeur.", "Une valeur de comparaison est incorrecte."),
    ("Filtre", "absence", None): ("Le WHERE ne contient pas de condition inutile.", "Le WHERE contient une condition en trop."),
    ("SousRequête", "presence", None): ("La requête contient la sous-requête demandée, sur le bon attribut.", "Il manque une sous-requête."),
    ("SousRequête", "detail", "op"): ("La sous-requête est reliée par le bon opérateur (IN, EXISTS, comparaison…).",
                                      "La sous-requête n'est pas reliée par le bon opérateur."),
    ("SousRequête", "detail", "sousrequete"): ("La sous-requête elle-même est correcte.", "La sous-requête contient une erreur."),
    ("SousRequête", "absence", None): ("La requête ne contient pas de sous-requête inutile.", "Une sous-requête est en trop."),
    ("Groupement", "presence", None): ("Les lignes sont regroupées (GROUP BY) selon les attributs demandés.", "Il manque un regroupement (GROUP BY)."),
    ("Groupement", "absence", None): ("Le GROUP BY ne contient pas d'attribut inutile.", "Le GROUP BY contient un attribut en trop."),
    ("CondGroupe", "presence", None): ("Chaque condition sur les groupes (HAVING) demandée est présente.", "Il manque une condition sur les groupes (HAVING)."),
    ("CondGroupe", "detail", "op"): ("La condition HAVING utilise le bon opérateur.", "L'opérateur du HAVING ne correspond pas à l'énoncé."),
    ("CondGroupe", "detail", "valeur"): ("La condition HAVING compare à la bonne valeur.", "La valeur du HAVING est incorrecte."),
    ("CondGroupe", "absence", None): ("Le HAVING ne contient pas de condition inutile.", "Le HAVING contient une condition en trop."),
    ("Tri", "presence", None): ("Le résultat est trié sur les attributs demandés.", "Le tri du résultat ne correspond pas à l'énoncé."),
    ("Tri", "detail", "sens"): ("Le sens du tri (croissant ou décroissant) est le bon.", "Le sens du tri est inversé."),
    ("Tri", "absence", None): ("Le résultat n'est pas trié sur un attribut non demandé.", "Un tri non demandé a été ajouté."),
    ("Limite", "presence", None): ("Le nombre de lignes est limité (LIMIT) quand l'énoncé le demande.", "L'énoncé limite le nombre de lignes."),
    ("Limite", "detail", "valeur"): ("LIMIT a la bonne valeur.", "LIMIT n'a pas la bonne valeur."),
    ("Limite", "absence", None): ("LIMIT n'est utilisé que si l'énoncé le demande.", "LIMIT n'est pas demandé."),
}

# Les 11 contraintes écrites à la main d'ASPIRE-Lite, exprimées avec les mêmes briques.
HANDWRITTEN = [
    ("M01", [("Table", "presence", None)], "FROM", "FROM", "Toutes les tables nécessaires sont dans le FROM.", "Il manque une table dans le FROM."),
    ("M02", [("Table", "absence", None)], "FROM", "FROM", "Le FROM ne contient pas de table inutile.", "Le FROM contient une table en trop."),
    ("M03", [("Projection", "presence", None)], "SELECT", "SELECT", "Le SELECT affiche toutes les informations demandées.", "Il manque une information dans le SELECT."),
    ("M04", [("Projection", "absence", None)], "SELECT", "SELECT", "Le SELECT n'affiche que ce qui est demandé.", "Le SELECT affiche trop de choses."),
    ("M05", [("Jointure", "presence", None)], "Jointure", "WHERE",
     "Si plusieurs tables sont utilisées, le WHERE contient la condition de jointure qui les relie.", "Les tables ne sont pas reliées entre elles."),
    ("M06", [("Filtre", "presence", None)], "WHERE", "WHERE", "Chaque filtre demandé par l'énoncé porte sur le bon attribut.", "Il manque une condition de filtre dans le WHERE."),
    ("M07", [("Filtre", "detail", "op")], "WHERE", "WHERE", "Le filtre utilise le bon opérateur de comparaison.", "Un opérateur de comparaison ne correspond pas à l'énoncé."),
    ("M08", [("Filtre", "detail", "valeur")], "WHERE", "WHERE", "Le filtre compare à la bonne valeur.", "Une valeur de comparaison est incorrecte."),
    ("M09", [("Filtre", "absence", None), ("Jointure", "absence", None)], "WHERE", "WHERE", "Le WHERE ne contient pas de condition inutile.",
     "Le WHERE contient une condition en trop."),
    ("M10", [("Tri", "presence", None), ("Tri", "absence", None)], "ORDER BY", "ORDER BY",
     "Le résultat est trié quand l'énoncé le demande, sur le bon attribut.", "Le tri du résultat ne correspond pas à l'énoncé."),
    ("M11", [("Tri", "detail", "sens")], "ORDER BY", "ORDER BY", "Le sens du tri (croissant ou décroissant) est le bon.", "Le sens du tri est inversé."),
]


def same_id(g, w) -> bool:
    if g["id"] == w["id"]:
        return True
    return g["id"].startswith("?.") and "." in w["id"] and w["id"].split(".", 1)[1] == g["id"][2:]


def semantic_messages(concept, kind, prop, m, gens, compare_sub):
    """Messages d'erreur d'une partie de contrainte sémantique, à partir de l'appariement m."""
    errs = []
    if kind == "presence":
        star = concept == "Projection" and any(g.get("star") for g in m["got"])
        for w in m["missing"]:
            if star:
                continue
            name = an.short(w["id"])
            if concept == "Table":
                errs.append(f"Il faut aussi la table « {w['id']} » pour répondre à la question.")
            elif concept == "Projection":
                errs.append(f"L'énoncé demande aussi d'afficher « {name} ».")
            elif concept == "Agrégat":
                errs.append(f"L'énoncé demande un calcul avec la fonction {w['id']}.")
            elif concept == "Distinct":
                errs.append("L'énoncé demande d'éliminer les doublons : pensez à DISTINCT.")
            elif concept == "Jointure":
                errs.append(f"Reliez les tables avec la jointure {w['id']}.")
            elif concept == "Filtre":
                n = len([x for x in m["want"] if x["id"] == w["id"]])
                errs.append(f"L'énoncé impose {'une autre' if n > 1 else 'une'} condition sur « {name} ».")
            elif concept == "SousRequête":
                errs.append("L'énoncé demande une condition avec sous-requête" + ("" if w["id"] == "EXISTS" else f" sur « {name} »") + ".")
            elif concept == "Groupement":
                errs.append(f"Il faut regrouper les lignes par « {name} » (GROUP BY).")
            elif concept == "CondGroupe":
                errs.append(f"L'énoncé impose une condition sur les groupes (HAVING) portant sur {w['id']}.")
            elif concept == "Tri":
                errs.append(f"L'énoncé demande de trier par « {name} ».")
            elif concept == "Limite":
                errs.append("L'énoncé limite le nombre de lignes affichées (LIMIT).")
    elif kind == "absence":
        for g in m["extra"]:
            if concept == "Table":
                errs.append(f"La table « {g['id']} » n'est pas utile ici.")
            elif concept == "Projection":
                errs.append("SELECT * affiche toutes les colonnes : choisissez seulement celles demandées." if g.get("star")
                            else f"« {g['raw']} » n'est pas demandé par l'énoncé.")
            elif concept == "Agrégat":
                errs.append(f"Le calcul « {g['raw']} » n'est pas demandé.")
            elif concept == "Distinct":
                errs.append("DISTINCT n'est pas utile ici.")
            elif concept in ("Jointure", "Filtre", "CondGroupe"):
                errs.append(f"La condition « {g['raw']} » n'est pas demandée.")
            elif concept == "SousRequête":
                errs.append(f"La sous-requête « {g['raw']} » n'est pas demandée.")
            elif concept == "Groupement":
                errs.append(f"Le regroupement par « {g['raw']} » n'est pas demandé.")
            elif concept == "Tri":
                errs.append(f"Le tri par « {an.short(g['id'])} » n'est pas demandé.")
            elif concept == "Limite":
                errs.append("LIMIT n'est pas demandé ici.")
    else:
        for w, g in m["pairs"]:
            if prop == "sousrequete":
                errs += ["Dans la sous-requête : " + lower_first(e) for e in compare_sub(g["sousrequete"], w["sousrequete"])]
                continue
            if an.same_detail(g, w, prop, gens):
                continue
            name = an.short(g["id"])
            if prop == "op" and concept == "Filtre":
                errs.append(f"Relisez l'énoncé : l'opérateur « {g['op']} » sur {name} ne donne pas les bonnes lignes.")
            elif prop == "op" and concept == "CondGroupe":
                errs.append(f"Relisez l'énoncé : l'opérateur « {g['op']} » sur {g['id']} ne donne pas les bons groupes.")
            elif prop == "op":
                errs.append(f"La sous-requête n'est pas reliée par le bon opérateur (vous avez écrit « {g['op']} »).")
            elif prop == "valeur" and concept == "Limite":
                errs.append("LIMIT n'a pas la bonne valeur.")
            elif prop == "valeur":
                # l'opérateur doit être le même pour juger la valeur (sinon c'est l'opérateur qui est faux)
                if an.detail_value(g, "op", gens) != an.detail_value(w, "op", gens) or g.get("valeur") is None:
                    continue
                errs.append(f"La valeur comparée à {name if concept == 'Filtre' else g['id']} n'est pas celle de l'énoncé.")
            elif prop == "sens":
                errs.append(f"Le tri par {name} doit être {'croissant (ASC)' if w['sens'] == 'ASC' else 'décroissant (DESC)'}.")
            elif prop == "argument":
                errs.append(f"La fonction {g['id']} ne porte pas sur le bon attribut (« {g['raw']} »).")
    return errs


class Engine:
    """Moteur pour un domaine : schéma de la base + ontologie + problèmes (+ contraintes apprises)."""

    def __init__(self, schema: dict, ontology: dict, problems: list[dict], learned: dict | None = None, active: str = "apprises"):
        self.schema = {t.lower(): {a.lower(): ty for a, ty in c.items()} for t, c in schema.items()}
        self.ontology = ontology
        self.problems = problems
        self.learned = learned
        self.gens = set((learned or {}).get("generalisations", []))
        self.syntactic, self.skipped = self.generate_syntactic(ontology)
        self.handwritten = [self._sem_constraint(cid, parts, "écrite", notion, clause, d, ind)
                            for cid, parts, notion, clause, d, ind in HANDWRITTEN]
        self.learned_constraints = [self.from_spec(s) for s in (learned or {}).get("constraints", [])]
        self.active = "apprises" if (active == "apprises" and self.learned_constraints) else "écrites"
        self.semantic = self.learned_constraints if self.active == "apprises" else self.handwritten
        self._ideal_cache = {}

    # ---------- aides ----------
    def all_attributes(self) -> set:
        return {a for c in self.schema.values() for a in c}

    def all_constraints(self) -> list[Constraint]:
        return self.syntactic + self.semantic

    def constraint(self, cid):
        return next((c for c in self.syntactic + self.handwritten + self.learned_constraints if c.id == cid), None)

    def problem(self, pid):
        return next((p for p in self.problems if p["id"] == pid), None)

    # =====================================================================
    #  Contraintes SYNTAXIQUES générées à partir de l'ontologie
    # =====================================================================
    def generate_syntactic(self, onto: dict):
        out = [Constraint("S00", "syntaxique", "grammaire", "*", "SELECT", "Chaque clause est écrite en SQL bien formé.",
                          "Une clause contient une erreur d'écriture SQL.", self._check_grammar,
                          {"regle": "grammaire SQL (analyseur)"})]
        skipped = []
        n = [1]

        def new_id():
            v = "S%02d" % n[0]
            n[0] += 1
            return v

        for st in onto["structure"]:
            if st.get("min", 0) >= 1 and st["composant"] in COMP_KEY:
                out.append(self._card_constraint(new_id(), st))
            props = (onto["concepts"].get(st["concept"]) or {}).get("proprietes") or {}
            for pname, p in props.items():
                c = self._from_property(st, pname, p)
                if c:
                    c.id = new_id()
                    out.append(c)
                else:
                    skipped.append({"composant": st["composant"], "concept": st["concept"], "propriete": pname, "genre": p.get("genre")})
        return out, skipped

    def _check_grammar(self, s, i=None):
        errs = [f"{CLAUSE_LABEL[k]} : {m}" for k, m in s["errors"].items()]
        for item in s["query"].get("select") or []:
            if item.get("bare") and item["alias"].lower() in self.all_attributes() and item["expr"]["t"] == "col":
                errs.append(f"SELECT : il manque sans doute une virgule entre « {item['expr']['raw']} » et « {item['alias']} ».")
        return R(True, errs)

    def _card_constraint(self, cid, st):
        comp, concept = st["composant"], st["concept"]
        key = COMP_KEY[comp]

        def check(s, i=None):
            if key in s["errors"]:
                return R(False, [])
            v = s["query"].get(key)
            empty = (not v) if isinstance(v, list) else v is None
            return R(True, [f"La clause {comp} est vide : elle est obligatoire."] if empty else [])

        return Constraint(cid, "syntaxique", "générée", comp, comp, f"La clause {comp} doit contenir au moins un élément ({concept}).",
                          f"Il manque quelque chose dans la clause {comp}.", check,
                          {"composant": comp, "concept": concept, "regle": "cardinalité minimale", "min": st["min"]})

    def _refs(self, q, sc, comp):
        """Références d'attributs écrites dans un composant."""
        if comp == "SELECT":
            return [c for s in q.get("select") or [] for c in cols(s["expr"])]
        if comp in ("ORDER BY", "GROUP BY"):
            exprs = [o["expr"] for o in q.get("order") or []] if comp == "ORDER BY" else list(q.get("group") or [])
            out = []
            for e in exprs:
                if e["t"] == "col" and not e.get("table") and e["name"] in sc.select_alias:
                    continue
                out += cols(e)
            return out
        return []

    def _from_property(self, st, pname, p):
        comp, concept, genre = st["composant"], st["concept"], p.get("genre")
        S = self.schema
        src = {"composant": comp, "concept": concept, "propriete": pname, "genre": genre}
        notion = {"HAVING": "GROUP BY"}.get(comp, comp)
        notion = {"Agrégat": "Agrégats", "Jointure": "Jointure", "SousRequête": "Sous-requêtes"}.get(concept, notion)

        def mk(desc, indice, check):
            return Constraint("", "syntaxique", "générée", comp, notion, desc, indice, check, src)

        def over_blocks(fn):
            """Applique fn(q, sc) -> (pertinente, erreurs) à la requête et à ses sous-requêtes."""
            def check(s, i=None):
                rel, errs = False, []
                for q, sc, depth in blocks(s["query"], S):
                    r, e = fn(q, sc)
                    rel = rel or r
                    errs += [prefix(depth, x) for x in e]
                return R(rel, errs)
            return check

        what = {"SELECT": "du SELECT", "ORDER BY": "du ORDER BY", "GROUP BY": "du GROUP BY"}.get(comp, comp)

        if concept == "Table" and genre == "reference":
            def fn(q, sc):
                return bool(sc.tables), [f"La table « {t} » n'existe pas. Tables possibles : {', '.join(S)}." for t in sc.tables if t not in S]
            return mk("Chaque table du FROM doit exister dans le schéma de la base.", "Une des tables du FROM n'existe pas.", over_blocks(fn))

        if genre == "reference" and p.get("vers") == "schema.attributs" and comp in ("SELECT", "ORDER BY", "GROUP BY"):
            allat = self.all_attributes()

            def fn(q, sc):
                refs = self._refs(q, sc, comp)
                errs = [f"« {r['raw']} » n'est pas un attribut de la base." for r in refs if r["name"] not in allat]
                rel = bool(refs)
                if comp == "ORDER BY":
                    rel = rel or bool(q.get("order"))
                    for o in q.get("order") or []:
                        e = o["expr"]
                        if e["t"] == "num" and isinstance(e["v"], int) and not (1 <= e["v"] <= len(q.get("select") or [])):
                            errs.append(f"ORDER BY {e['raw']} : il n'y a pas de colonne n° {e['raw']} dans le SELECT.")
                return rel, errs
            return mk(f"Chaque attribut {what} doit exister dans le schéma.", f"Un attribut {what} n'existe pas.", over_blocks(fn))

        if genre == "relation" and p.get("vers") == "FROM" and comp in ("SELECT", "ORDER BY", "GROUP BY"):
            allat = self.all_attributes()

            def fn(q, sc):
                refs = [r for r in self._refs(q, sc, comp) if r["name"] in allat]
                errs = [f"« {r['raw']} » n'appartient à aucune table du FROM ({', '.join(sc.tables) or 'vide'})."
                        for r in refs if sc.resolve(r)["status"] in ("hors-from", "inconnu")]
                return bool(refs), errs
            return mk(f"Chaque attribut {what} doit appartenir à une table citée dans le FROM.",
                      f"Un attribut {what} vient d'une table absente du FROM.", over_blocks(fn))

        if concept == "Attribut" and genre == "non-ambigu":
            def fn(q, sc):
                exprs = [s["expr"] for s in q.get("select") or []] + [o["expr"] for o in q.get("order") or []] + \
                        list(q.get("group") or []) + [q.get("where"), q.get("having")] + [it.get("on") for it in q.get("from") or []]
                refs = [c for e in exprs if e for c in cols(e) if not c.get("table") and c["name"] not in sc.select_alias]
                errs = [f"« {c['raw']} » existe dans plusieurs tables du FROM : écrivez table.{c['name']}."
                        for c in refs if sc.resolve(c)["status"] == "ambigu"]
                return bool(refs) and len(sc.tables) > 1, errs
            return mk("Un attribut présent dans deux tables du FROM doit être préfixé par sa table (ex. livre.id_auteur).",
                      "Un nom d'attribut est ambigu.", over_blocks(fn))

        if concept == "Condition" and genre == "obligatoire":
            allat = self.all_attributes()

            def fn(q, sc):
                atoms = cond_atoms(q.get("where"))
                errs = []
                for a in atoms:
                    if a["t"] not in COND_TYPES:
                        errs.append(f"La condition « {a.get('raw', '')} » n'a pas la forme attribut opérateur valeur (ex. prix > 10000).")
                        continue
                    inner = [x for k in ("l", "r", "e", "lo", "hi", "pat") if isinstance(a.get(k), dict) for x in cols(a[k])] + \
                            [x for it in a.get("items") or [] for x in cols(it)]
                    for c in inner:
                        if c["name"] not in allat and c["name"] not in sc.select_alias:
                            errs.append(f"Dans « {a.get('raw', '')} », {c['raw']} n'est pas un attribut : "
                                        f"si c'est un texte, écrivez-le entre apostrophes ('{c['raw']}').")
                return bool(atoms), errs
            return mk("Chaque condition du WHERE a la forme : attribut opérateur valeur.", "Une condition du WHERE est mal écrite.", over_blocks(fn))

        if concept in ("Condition", "CondGroupe") and genre == "enumeration":
            vals = p["valeurs"]
            ck = "where" if concept == "Condition" else "having"

            def fn(q, sc):
                atoms = cond_atoms(q.get(ck))
                return bool(atoms), [f"Opérateur « {a['op']} » non autorisé dans « {a.get('raw', '')} »." for a in atoms
                                     if a["t"] == "cmp" and a["op"] not in vals]
            where = "d'une condition" if concept == "Condition" else "d'une condition HAVING"
            return mk(f"L'opérateur {where} fait partie de : {' '.join(vals)}.", "Un opérateur de comparaison n'est pas valide.", over_blocks(fn))

        if concept == "Condition" and genre == "type-compatible":
            def fn(q, sc):
                atoms = cond_atoms(q.get("where")) + cond_atoms(q.get("having"))
                return bool(atoms), [e for a in atoms for e in self._type_errors(a, sc)]
            return mk("La valeur comparée doit avoir le même type que l'attribut (nombre sans apostrophes, texte entre apostrophes).",
                      "Le type d'une valeur ne correspond pas à son attribut.", over_blocks(fn))

        if concept == "Tri" and genre == "enumeration":
            vals = p["valeurs"]

            def fn(q, sc):
                o = q.get("order") or []
                return bool(o), [f"« {x['raw']} » : le sens doit être {' ou '.join(vals)}." for x in o if x["dir"] not in vals]
            noms = {"ASC": "ASC (croissant)", "DESC": "DESC (décroissant)"}
            return mk(f"Le sens d'un tri est {' ou '.join(noms.get(v, v) for v in vals)}.", "Le sens du tri n'est pas valide.", over_blocks(fn))

        if concept == "Groupement" and genre == "dependance-groupement":
            def fn(q, sc):
                sel = q.get("select") or []
                grouped = bool(q.get("group")) or any(an.has_agg(s["expr"]) for s in sel) or q.get("having") is not None
                if not grouped:
                    return False, []
                gkeys = set()
                for g in q.get("group") or []:
                    e = g
                    if e["t"] == "num" and isinstance(e["v"], int) and 1 <= e["v"] <= len(sel):
                        e = sel[e["v"] - 1]["expr"]
                    gkeys.add(an.key(e, sc))
                errs = []
                for s in sel:
                    e = s["expr"]
                    if e["t"] == "star":
                        errs.append("SELECT * n'est pas possible avec un regroupement : choisissez les colonnes.")
                        continue
                    if an.key(e, sc) in gkeys:
                        continue
                    for c in cols_outside_agg(e):
                        if an.key(c, sc) not in gkeys:
                            errs.append(f"« {c['raw']} » est affiché sans être dans le GROUP BY ni dans une fonction d'agrégat.")
                return True, errs
            return mk("Avec un regroupement, chaque attribut du SELECT est dans le GROUP BY ou dans une fonction d'agrégat.",
                      "Un attribut du SELECT n'est ni regroupé ni agrégé.", over_blocks(fn))

        if concept == "CondGroupe" and genre == "groupement-requis":
            def fn(q, sc):
                h = q.get("having")
                if h is None:
                    return False, []
                errs = []
                if not q.get("group"):
                    errs.append("Une condition HAVING s'utilise avec un GROUP BY (pour filtrer des lignes, utilisez WHERE).")
                errs += [f"La condition HAVING « {a.get('raw', '')} » n'a pas la forme expression opérateur valeur (ex. COUNT(*) > 2)."
                         for a in cond_atoms(h) if a["t"] not in COND_TYPES]
                return True, errs
            return mk("Une condition HAVING s'utilise avec GROUP BY et a la forme expression opérateur valeur.",
                      "La clause HAVING est mal utilisée.", over_blocks(fn))

        if concept == "CondGroupe" and genre == "agregat-ou-groupe":
            def fn(q, sc):
                h = q.get("having")
                if h is None:
                    return False, []
                gkeys = {an.key(g, sc) for g in q.get("group") or []}
                return True, [f"« {c['raw']} » dans HAVING : mettez cette condition dans le WHERE, ou utilisez une fonction d'agrégat."
                              for c in cols_outside_agg(h) if an.key(c, sc) not in gkeys and c["name"] not in sc.select_alias]
            return mk("Le HAVING porte sur des fonctions d'agrégat ou sur des attributs du GROUP BY.",
                      "Une condition du HAVING devrait être dans le WHERE.", over_blocks(fn))

        if concept == "Agrégat" and genre == "enumeration":
            vals = set(p["valeurs"])

            def fn(q, sc):
                exprs = [s["expr"] for s in q.get("select") or []] + [q.get("having")] + [o["expr"] for o in q.get("order") or []]
                funcs = [n for e in exprs if e for n in an.walk(e) if n["t"] == "func"]
                return bool(funcs), [f"« {f['name']} » n'est pas une fonction connue. Fonctions d'agrégat possibles : {', '.join(p['valeurs'])}."
                                     for f in funcs if f["name"] not in vals and f["name"] not in SCALAR_FUNCTIONS]
            return mk(f"Une fonction d'agrégat fait partie de : {', '.join(p['valeurs'])}.", "Une fonction n'existe pas.", over_blocks(fn))

        if concept == "Agrégat" and genre == "type-numerique":
            def fn(q, sc):
                exprs = [s["expr"] for s in q.get("select") or []] + [q.get("having")] + [o["expr"] for o in q.get("order") or []]
                funcs = [n for e in exprs if e for n in an.walk(e) if n["t"] == "func" and n.get("agg")]
                errs = []
                for f in funcs:
                    if f.get("star") and f["name"] != "COUNT":
                        errs.append(f"« {f['raw']} » : seule COUNT accepte *. Indiquez l'attribut à calculer.")
                    elif not f.get("star") and not f["args"]:
                        errs.append(f"« {f['raw']} » : il manque l'argument de la fonction.")
                    elif f["name"] in ("SUM", "AVG") and f["args"] and sc.type_of(f["args"][0]) == "texte":
                        errs.append(f"« {f['raw']} » : {f['name']} calcule sur des nombres, or cet attribut est un texte.")
                return bool(funcs), errs
            return mk("SUM et AVG portent sur un attribut numérique ; seule COUNT accepte *.",
                      "Une fonction d'agrégat porte sur un argument du mauvais type.", over_blocks(fn))

        if concept == "Agrégat" and genre == "interdit-dans-where":
            def fn(q, sc):
                exprs = [q.get("where")] + [it.get("on") for it in q.get("from") or []]
                bad = [n for e in exprs if e for n in an.walk(e) if n["t"] == "func" and n.get("agg")]
                return q.get("where") is not None, [f"« {f['raw']} » ne peut pas être dans le WHERE : une condition sur un calcul de groupe va dans HAVING."
                                                    for f in bad]
            return mk("Une fonction d'agrégat ne s'utilise pas dans le WHERE (mais dans le SELECT ou le HAVING).",
                      "Une fonction d'agrégat est mal placée.", over_blocks(fn))

        if concept == "Jointure" and genre == "obligatoire":
            def fn(q, sc):
                joins = [it for it in q.get("from") or [] if it.get("join")]
                return bool(joins), [f"« JOIN {it['table']} » : précisez la condition de jointure avec ON (ex. ON a.id = b.id)."
                                     for it in joins if it.get("on") is None]
            return mk("Chaque JOIN est suivi d'une condition ON.", "Il manque la condition ON d'une jointure.", over_blocks(fn))

        if concept == "Jointure" and genre == "relation":
            def fn(q, sc):
                items = q.get("from") or []
                errs, rel = [], False
                for k, it in enumerate(items):
                    if not it.get("join") or not it.get("on"):
                        continue
                    rel = True
                    known = {prev["table"] for prev in items[:k + 1]}
                    on_cols = cols(it["on"])
                    for c in on_cols:
                        r = sc.resolve(c)
                        if r["status"] == "ok" and r["table"] not in known:
                            errs.append(f"La condition ON de « JOIN {it['table']} » utilise « {c['raw']} », d'une table jointe plus loin.")
                    if on_cols and not any(sc.resolve(c)["table"] == it["table"] for c in on_cols):
                        errs.append(f"La condition ON de « JOIN {it['table']} » ne relie pas la table {it['table']}.")
                return rel, errs
            return mk("La condition ON relie la table jointe à une table déjà citée.", "Une condition ON ne relie pas les bonnes tables.", over_blocks(fn))

        if concept == "SousRequête" and genre == "une-colonne":
            def fn(q, sc):
                subs = [n for e in [q.get("where"), q.get("having")] + [s["expr"] for s in q.get("select") or []] if e
                        for n in an.walk(e) if n["t"] in ("insub", "subq")]
                return bool(subs), ["La sous-requête utilisée avec IN ou une comparaison doit renvoyer une seule colonne."
                                    for n in subs if len(n["q"].get("select") or []) != 1 or n["q"]["select"][0]["expr"]["t"] == "star"]
            return mk("Une sous-requête utilisée avec IN ou une comparaison renvoie une seule colonne.",
                      "Une sous-requête renvoie trop de colonnes.", over_blocks(fn))
        return None

    def _type_errors(self, a, sc):
        errs, raw = [], a.get("raw", "")

        def lit_type(e):
            if e["t"] == "num":
                return "nombre"
            if e["t"] == "str":
                return "texte"
            if e["t"] == "arith" and e["op"] in "+-*/%" and all(x["t"] == "num" for x in (e["l"], e["r"]) if isinstance(x, dict)):
                return "nombre"
            if e["t"] == "arith" and e["op"] == "-" and e["l"]["t"] == "arith":
                return "nombre"  # 2026-01-01 écrit sans apostrophes
            return None

        def check(attr, lit):
            if attr["t"] != "col":
                return
            t, lt = sc.type_of(attr), lit_type(lit)
            if not t or not lt or t == lt:
                return
            if t == "texte":
                errs.append(f"Dans « {raw} », {attr['name']} est un texte : mettez la valeur entre apostrophes, ex. '{lit['raw']}'.")
            else:
                errs.append(f"Dans « {raw} », {attr['name']} est un nombre : écrivez la valeur sans apostrophes.")

        if a["t"] == "cmp":
            l, r = a["l"], a["r"]
            if l["t"] != "col" and r["t"] == "col":
                l, r = r, l
            check(l, r)
        elif a["t"] == "between":
            check(a["e"], a["lo"])
            check(a["e"], a["hi"])
        elif a["t"] == "in":
            for it in a["items"]:
                check(a["e"], it)
        elif a["t"] == "like":
            if a["pat"]["t"] != "str":
                errs.append(f"Dans « {raw} », le motif de LIKE s'écrit entre apostrophes, ex. 'D%'.")
            elif a["e"]["t"] == "col" and sc.type_of(a["e"]) == "nombre":
                errs.append(f"Dans « {raw} », LIKE s'utilise sur un texte, or {a['e']['name']} est un nombre.")
        return errs

    # =====================================================================
    #  Contraintes SÉMANTIQUES (écrites ou apprises)
    # =====================================================================
    def _sem_constraint(self, cid, parts, origine, notion, clause, desc, indice, source=None):
        parts = [tuple(p) for p in parts]

        def check(s, i, gens=None):
            return self.check_parts(parts, s["canon"], i["canon"], gens)
        return Constraint(cid, "sémantique", origine, clause, notion, desc, indice, check, source, parts)

    def from_spec(self, spec):
        parts = [tuple(p) for p in spec["parts"]]
        c0 = parts[0]
        desc, ind = SEM_TEXT[(c0[0], c0[1], c0[2])]
        return self._sem_constraint(spec["id"], parts, "apprise", an.NOTION_OF[c0[0]], an.CLAUSE_OF[c0[0]], desc, ind,
                                    {k: spec[k] for k in ("vue_dans", "generalisee_par") if k in spec})

    def check_parts(self, parts, s_canon, i_canon, gens=None, sem=None):
        gens = self.gens if gens is None else gens
        rel, errs = False, []
        for concept, kind, prop in parts:
            m = an.pair_elements(s_canon["elements"], i_canon["elements"], concept, gens)
            if m["missing"] and m["extra"]:      # attributs non résolus (« ?.titre ») : on compare le nom
                for w in list(m["missing"]):
                    g = next((g for g in m["extra"] if same_id(g, w)), None)
                    if g:
                        m["pairs"].append((w, g))
                        m["missing"].remove(w)
                        m["extra"].remove(g)
            if (len(m["got"]) if kind == "absence" else len(m["want"])) > 0 or (concept == "Table" and kind == "presence"):
                rel = True
            errs += semantic_messages(concept, kind, prop, m, gens, lambda a, b: self.compare_canon(a, b, gens, sem))
        return R(rel, errs)

    def compare_canon(self, s_canon, i_canon, gens=None, sem=None):
        """Toutes les erreurs sémantiques entre deux formes canoniques (sert aux sous-requêtes)."""
        out = []
        for c in (sem if sem is not None else self.semantic):
            r = self.check_parts(c.parts, s_canon, i_canon, gens, sem)
            if r["pertinente"]:
                out += r["erreurs"]
        return out

    # =====================================================================
    #  Diagnostic
    # =====================================================================
    def analyse(self, answer: dict) -> dict:
        p = parse_answer(answer)
        p["canon"] = an.canonical(p["query"], self.schema)
        return p

    def ideal(self, problem, k):
        ck = (problem["id"], k, repr(problem["solutions"][k]))
        if ck not in self._ideal_cache:
            self._ideal_cache[ck] = self.analyse(problem["solutions"][k])
        return self._ideal_cache[ck]

    def unsupported(self, s) -> list[str]:
        return [f"{CLAUSE_LABEL[k]} : {m}" for k, m in s["errors"].items() if "pas pris en charge" in m or "dans sa propre case" in m]

    def diagnose(self, answer: dict, problem: dict, semantic=None) -> dict:
        s = self.analyse(answer)
        sem_set = self.semantic if semantic is None else semantic
        syn = [(c, c.check(s)) for c in self.syntactic]
        best = None
        for k in range(len(problem["solutions"])):
            i = self.ideal(problem, k)
            sem = [(c, self.check_parts(c.parts, s["canon"], i["canon"], None, sem_set)) for c in sem_set]
            nv = sum(1 for _, r in sem if r["pertinente"] and r["erreurs"])
            if best is None or nv < best[1]:
                best = (sem, nv, problem["solutions"][k], k)
        results = syn + best[0]
        violated = [(c, r) for c, r in results if r["pertinente"] and r["erreurs"]]
        satisfied = [(c, r) for c, r in results if r["pertinente"] and not r["erreurs"]]
        return {"correct": not violated, "violated": violated, "satisfied": satisfied, "closest": best[2],
                "closest_index": best[3], "parsed": s, "unsupported": self.unsupported(s)}

    def relevant_constraints(self, problem) -> list[str]:
        d = self.diagnose(problem["solutions"][0], problem)
        return [c.id for c, _ in d["satisfied"]]

    def notions_of(self, problem) -> list[str]:
        els = self.ideal(problem, 0)["canon"]["elements"]
        concepts = {e["concept"] for e in els}
        ns = []
        for c in ["Projection", "Table", "Filtre", "Jointure", "Tri", "Agrégat", "Groupement", "SousRequête"]:
            if c in concepts or (c == "Projection" and "Agrégat" in concepts) or (c == "Groupement" and "CondGroupe" in concepts):
                n = an.NOTION_OF[c]
                if n not in ns:
                    ns.append(n)
        return ns


def build_feedback(d: dict, level: int, problem: dict) -> dict:
    """Feedback gradué sur 6 niveaux, comme ASPIRE / SQL-Tutor."""
    if d["correct"]:
        return {"kind": "ok", "level": level, "title": "Bravo, votre requête est correcte !",
                "lines": [f"Toutes les contraintes pertinentes sont respectées ({len(d['satisfied'])})."], "clauses": []}
    first_c, first_r = d["violated"][0]
    clauses = []
    for c, r in d["violated"]:
        labs = [e.split(" :")[0] for e in r["erreurs"]] if c.clause == "*" else [c.clause]
        for lab in labs:
            if lab in COMP_KEY and lab not in clauses:
                clauses.append(lab)
    if level <= 1:
        return {"kind": "bad", "level": 1, "title": "Ce n'est pas encore correct.", "lines": ["Essayez encore."], "clauses": []}
    if level == 2:
        return {"kind": "bad", "level": 2, "title": "Il y a une erreur dans : " + ", ".join(clauses) + ".", "lines": [], "clauses": clauses}
    if level == 3:
        return {"kind": "bad", "level": 3, "title": "Indice :", "lines": [first_c.indice], "clauses": clauses}
    if level == 4:
        return {"kind": "bad", "level": 4, "title": "Indice détaillé :", "lines": [first_r["erreurs"][0]], "clauses": clauses}
    if level == 5:
        return {"kind": "bad", "level": 5, "title": f"{len(d['violated'])} contrainte(s) violée(s)",
                "lines": [e for _, r in d["violated"] for e in r["erreurs"]], "clauses": clauses}
    s = problem["solutions"][0]
    sql = [f"SELECT {s['select']}"] + ([f"FROM {s['from']}"] if s.get("from") else []) + \
          [f"{CLAUSE_LABEL[k]} {s[k]}" for k in ("where", "group", "having", "order") if s.get(k)]
    return {"kind": "info", "level": 6, "title": "Une solution correcte :", "lines": [], "solution": sql, "clauses": clauses}
