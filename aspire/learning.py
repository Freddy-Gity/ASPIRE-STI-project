"""Apprentissage des contraintes sémantiques à partir des solutions des problèmes (étape 7 d'ASPIRE).

Principe (d'après Suraweera, Mitrovic et Martin, 2005 ; Mitrovic et al., 2009) :

1. Génération d'hypothèses. Chaque solution est décomposée en éléments typés par les
   concepts de l'ontologie (Table, Projection, Filtre, Jointure, Tri…). Pour chaque concept
   rencontré dans au moins une solution, on propose des contraintes très spécifiques :
     - présence : « si la solution idéale contient un élément X, l'élève doit en avoir un équivalent » ;
     - détail   : « … et chacune de ses propriétés (opérateur, valeur, sens du tri…) doit être identique » ;
     - absence  : « l'élève ne doit pas avoir d'élément X que la solution idéale n'a pas ».
2. Validation par paires. Pour chaque problème qui a plusieurs solutions correctes, on prend
   chaque paire (une solution joue l'idéale, l'autre joue l'élève). Une solution correcte ne
   doit violer aucune contrainte : si c'est le cas, la contrainte est trop stricte.
3. Généralisation. On essaie alors les opérateurs de généralisation connus (bornes entières
   équivalentes, bornes de dates, COUNT(colonne) = COUNT(*)) ; on garde le premier qui fait
   disparaître la violation sans en créer ailleurs. Si aucun ne suffit, les deux solutions
   relèvent de stratégies différentes : elles restent des solutions idéales distinctes et le
   diagnostic comparera l'élève à la plus proche.
4. Vérification finale : aucune solution idéale ne doit violer une contrainte apprise.

Tout est tracé, pour que l'auteur (et le jury) voie ce que le système a appris et pourquoi.
"""
from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from . import analysis as an
from .engine import HANDWRITTEN, Engine

GENERALISATIONS = {
    "bornes_entieres": {"titre": "Bornes entières équivalentes",
                        "texte": "Sur un attribut entier, « x > 1999 » équivaut à « x >= 2000 » (et « x < 2011 » à « x <= 2010 »).",
                        "concerne": [("Filtre", "op"), ("Filtre", "valeur"), ("CondGroupe", "op"), ("CondGroupe", "valeur")]},
    "bornes_dates": {"titre": "Bornes de dates équivalentes",
                     "texte": "Sur une date, « d > '2025-12-31' » équivaut à « d >= '2026-01-01' ».",
                     "concerne": [("Filtre", "op"), ("Filtre", "valeur")]},
    "count_colonne": {"titre": "COUNT(colonne) équivaut à COUNT(*)",
                      "texte": "Sur une colonne obligatoire (NOT NULL), COUNT(colonne) compte les mêmes lignes que COUNT(*).",
                      "concerne": [("Agrégat", "argument")]},
}
ORDER = ["Table", "Projection", "Agrégat", "Distinct", "Jointure", "Filtre", "SousRequête", "Groupement", "CondGroupe", "Tri", "Limite"]


def candidate_parts(concept):
    parts = [(concept, "presence", None)]
    parts += [(concept, "detail", p) for p in an.DETAILS.get(concept, [])]
    parts.append((concept, "absence", None))
    return parts


def collect_concepts(canon, out: dict, where: str):
    for e in canon["elements"]:
        out.setdefault(e["concept"], set()).add(where)
        if e["concept"] == "SousRequête":
            collect_concepts(e["sousrequete"], out, where)


def learn(schema: dict, ontology: dict, problems: list[dict]) -> dict:
    eng = Engine(schema, ontology, problems, None, "écrites")
    trace = []
    analysed = {}
    n_solutions = 0
    for p in problems:
        for k, sol in enumerate(p["solutions"]):
            a = eng.analyse(sol)
            n_solutions += 1
            if a["errors"]:
                trace.append({"etape": "analyse", "texte": f"P{p['id']} solution {k + 1} ignorée : {'; '.join(a['errors'].values())}"})
                continue
            analysed[(p["id"], k)] = a["canon"]

    # 1. hypothèses
    seen: dict = {}
    for (pid, k), canon in analysed.items():
        collect_concepts(canon, seen, f"P{pid}")
    candidates = []
    for concept in ORDER:
        if concept not in seen:
            continue
        parts = candidate_parts(concept)
        for part in parts:
            candidates.append({"parts": [part], "vue_dans": sorted(seen[concept], key=lambda x: int(x[1:]))})
        trace.append({"etape": "hypothèses", "texte": f"Concept « {concept} » vu dans {len(seen[concept])} problème(s) : "
                                                      f"{len(parts)} contraintes candidates (présence, "
                                                      f"{', '.join(p for _, _, p in parts if p) or 'pas de détail'}, absence)."})

    # 2-3. validation par paires et généralisation
    gens: set = set()
    by_problem = {}
    for (pid, k), canon in analysed.items():
        by_problem.setdefault(pid, []).append((k, canon))
    pairs_checked = 0
    strategies = []

    objs = [SimpleNamespace(parts=[tuple(x) for x in c["parts"]]) for c in candidates]

    def violations(canon_s, canon_i, g):
        out = []
        for c in candidates:
            r = eng.check_parts(c["parts"], canon_s, canon_i, g, objs)
            if r["pertinente"] and r["erreurs"]:
                out.append((c, r["erreurs"]))
        return out

    for pid, sols in sorted(by_problem.items()):
        if len(sols) < 2:
            continue
        for ki, ci in sols:
            for kj, cj in sols:
                if ki == kj:
                    continue
                pairs_checked += 1
                v = violations(cj, ci, gens)
                if not v:
                    trace.append({"etape": "paire", "texte": f"P{pid} : la solution {kj + 1} respecte toutes les contraintes "
                                                             f"quand la solution {ki + 1} sert d'idéale (rien à généraliser)."})
                    continue
                for c, errs in v:
                    part = c["parts"][0]
                    fixed = None
                    for gname, g in GENERALISATIONS.items():
                        if gname in gens or (part[0], part[2]) not in g["concerne"]:
                            continue
                        r = eng.check_parts(c["parts"], cj, ci, gens | {gname}, objs)
                        if not r["erreurs"]:
                            fixed = gname
                            break
                    if fixed:
                        gens.add(fixed)
                        c.setdefault("generalisee_par", []).append(fixed)
                        trace.append({"etape": "généralisation",
                                      "texte": f"P{pid}, solutions {ki + 1} et {kj + 1} : la contrainte « {part[0]} / {part[2] or part[1]} » "
                                               f"refusait une solution correcte ({errs[0]}). Généralisation retenue : "
                                               f"{GENERALISATIONS[fixed]['titre']}."})
                # ce qui reste violé après généralisation : stratégies différentes
                rest = violations(cj, ci, gens)
                if rest:
                    strategies.append(pid)
                    trace.append({"etape": "stratégie",
                                  "texte": f"P{pid} : les solutions {ki + 1} et {kj + 1} suivent deux stratégies différentes "
                                           f"({rest[0][1][0]}). Elles restent deux solutions idéales ; l'élève sera comparé à la plus proche."})

    # 4. vérification : aucune solution idéale ne viole une contrainte apprise (comparée à elle-même)
    bad = []
    for (pid, k), canon in analysed.items():
        for c, errs in violations(canon, canon, gens):
            bad.append(f"P{pid} sol. {k + 1} : {errs[0]}")
    trace.append({"etape": "vérification", "texte": "Aucune solution idéale ne viole les contraintes apprises." if not bad
                  else "Problèmes détectés : " + " ; ".join(bad[:5])})

    for n, c in enumerate(candidates, 1):
        c["id"] = "A%02d" % n
    # contraintes écrites à la main retrouvées
    learned_parts = {tuple(c["parts"][0]) for c in candidates}
    retrouvees = [{"id": cid, "retrouvee": all(tuple(p) in learned_parts for p in parts)} for cid, parts, *_ in HANDWRITTEN]
    return {
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "constraints": candidates,
        "generalisations": sorted(gens),
        "generalisations_detail": [{"id": g, **{k: v for k, v in GENERALISATIONS[g].items() if k != "concerne"}} for g in sorted(gens)],
        "trace": trace,
        "stats": {"problemes": len(problems), "solutions": n_solutions, "paires": pairs_checked,
                  "concepts": len(seen), "contraintes": len(candidates), "strategies_distinctes": sorted(set(strategies)),
                  "ecrites_retrouvees": sum(1 for r in retrouvees if r["retrouvee"]), "ecrites_total": len(retrouvees)},
        "retrouvees": retrouvees,
    }
