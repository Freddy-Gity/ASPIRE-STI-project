"""Couche « tuteur » : relie le moteur de contraintes, la base d'exercice, le modèle de
l'étudiant (probabiliste) et le module pédagogique (feedback gradué, choix du problème),
ainsi que les espaces auteur et enseignant."""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
import tempfile
import threading
from datetime import datetime, timedelta, timezone

from . import practice
from . import seed_domain as sd
from .db import Database
from .engine import LEVEL_NAMES, NOTIONS, Engine, build_feedback
from .learning import learn
from .sqlparse import CLAUSE_KEYS, compose_sql, split_full

# Modèle de l'étudiant : traçage bayésien des connaissances (BKT, Corbett et Anderson, 1995)
# appliqué à chaque contrainte, comme dans les tuteurs à contraintes probabilistes (Mayo et Mitrovic, 2001).
BKT = {"p0": 0.2, "transit": 0.08, "slip": 0.1, "guess": 0.3}
MASTERED = 0.85
KNOWN_GENRES = ["reference", "relation", "non-ambigu", "obligatoire", "enumeration", "type-compatible", "dependance-groupement",
                "groupement-requis", "agregat-ou-groupe", "type-numerique", "interdit-dans-where", "une-colonne"]


def bkt_update(p, ok):
    s, g, t = BKT["slip"], BKT["guess"], BKT["transit"]
    post = p * (1 - s) / (p * (1 - s) + (1 - p) * g) if ok else p * s / (p * s + (1 - p) * (1 - g))
    return post + (1 - post) * t


class DomainError(Exception):
    def __init__(self, message, details=None):
        super().__init__(message)
        self.message, self.details = message, details or []


class Tutor:
    def __init__(self, data_dir: str, demo: bool = True):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.db = Database(os.path.join(data_dir, "aspire.db"))
        first_run = self.db.seed_domain()
        if first_run:
            for username, name, role, pw in sd.SEED_USERS:
                self.db.create_user(username, name, role, pw)
        self._lock = threading.RLock()
        self._engine = None
        self._engine_version = None
        self._relevant = {}
        self.practice_path = os.path.join(data_dir, "bibliotheque.db")
        self._ensure_practice_db()
        if not self.domain().get("learned"):
            self.relearn()
        if first_run and demo:
            self.seed_demo()

    # =====================================================================
    #  Domaine
    # =====================================================================
    def domain(self):
        return self.db.domain(1)

    def engine(self) -> Engine:
        with self._lock:
            d = self.domain()
            if self._engine is None or self._engine_version != d["version"]:
                self._engine = Engine(d["schema"], d["ontology"], d["problems"], d.get("learned"), d.get("semantic_set") or "apprises")
                self._engine_version = d["version"]
                self._relevant = {}
                self._ensure_practice_db()
            return self._engine

    def _ensure_practice_db(self):
        d = self.domain()
        stamp = self.practice_path + ".sql"
        current = None
        if os.path.exists(stamp):
            with open(stamp, encoding="utf-8") as f:
                current = f.read()
        if not os.path.exists(self.practice_path) or current != d["practice_sql"]:
            practice.build_practice_db(self.practice_path, d["practice_sql"])
            with open(stamp, "w", encoding="utf-8") as f:
                f.write(d["practice_sql"])

    def relevant(self, problem) -> list[str]:
        eng = self.engine()
        if problem["id"] not in self._relevant:
            self._relevant[problem["id"]] = eng.relevant_constraints(problem)
        return self._relevant[problem["id"]]

    def schema_overview(self):
        return practice.schema_overview(self.practice_path, list(self.domain()["schema"].keys()))

    # =====================================================================
    #  Exécution et soumission
    # =====================================================================
    @staticmethod
    def normalize_answer(answer: dict) -> dict:
        if answer.get("sql") is not None and not any(answer.get(k) for k in CLAUSE_KEYS):
            return split_full(str(answer["sql"]))
        return {k: str(answer.get(k) or "") for k in CLAUSE_KEYS}

    def run(self, answer: dict) -> dict:
        a = self.normalize_answer(answer)
        r = practice.execute(self.practice_path, compose_sql(a))
        r["clauses"] = a
        return r

    def _expected(self, sol):
        res = practice.execute(self.practice_path, compose_sql(sol))
        return res, bool(sol.get("order")), self._tie_runs(sol) if sol.get("order") else None

    def _tie_runs(self, sol):
        """Longueurs des groupes de lignes à égalité sur les clés de tri : l'ordre à l'intérieur d'un groupe est libre."""
        keys = re.split(r"\s+LIMIT\s+", sol.get("order", ""), flags=re.I)[0]
        exprs = [re.sub(r"\s+(ASC|DESC)\s*$", "", k.strip(), flags=re.I) for k in keys.split(",") if k.strip()]
        if not exprs or sol["select"].strip().upper().startswith("DISTINCT"):
            return None
        probe = dict(sol)
        probe["select"] = ", ".join(exprs)
        res = practice.execute(self.practice_path, compose_sql(probe))
        if not res.get("ok"):
            return None
        runs, prev = [], object()
        for r in res["rows"]:
            if runs and r == prev:
                runs[-1] += 1
            else:
                runs.append(1)
            prev = r
        return runs

    def submit(self, user: dict, problem_id: int, answer: dict, level_choice="auto", created_at=None) -> dict:
        eng = self.engine()
        problem = eng.problem(int(problem_id))
        if not problem:
            raise KeyError("problème inconnu")
        answer = self.normalize_answer(answer)
        sql = compose_sql(answer)
        executed = practice.execute(self.practice_path, sql)
        d = eng.diagnose(answer, problem)

        if d["unsupported"]:
            expected, ordered, runs = self._expected(problem["solutions"][0])
            comparison = practice.compare(executed, expected, ordered, runs)
            self.db.add_attempt(user["id"], 1, problem["id"], answer, sql, False, None, None, [], [], comparison["same"], created_at)
            return {"supported": False, "messages": d["unsupported"], "execution": executed, "expected": self._mask(expected, True),
                    "comparison": comparison, "clauses": answer, "model": self.model(user["id"])}

        previous = [a for a in self.db.attempts(user["id"], 1, problem["id"]) if a["supported"]]
        level = min(len(previous) + 1, 5) if level_choice in (None, "", "auto") else max(1, min(6, int(level_choice)))
        fb = build_feedback(d, level, problem)
        expected, ordered, runs = self._expected(d["closest"])
        comparison = practice.compare(executed, expected, ordered, runs)
        violated = [c.id for c, _ in d["violated"]]
        satisfied = [c.id for c, _ in d["satisfied"]]
        self.db.add_attempt(user["id"], 1, problem["id"], answer, sql, True, d["correct"], level, violated, satisfied,
                            comparison["same"], created_at)
        show_expected = d["correct"] or level >= 5 or comparison["same"]
        return {
            "supported": True, "correct": d["correct"], "level": level, "level_name": LEVEL_NAMES[level], "feedback": fb,
            "violated": [{"id": c.id, "clause": c.clause, "type": c.type, "description": c.description, "erreurs": r["erreurs"]}
                         for c, r in d["violated"]] if level >= 5 else [],
            "n_violated": len(violated), "n_satisfied": len(satisfied),
            "execution": executed, "expected": self._mask(expected, not show_expected), "comparison": comparison,
            "disagreement": bool(executed.get("ok")) and d["correct"] != comparison["same"],
            "clauses": answer, "model": self.model(user["id"]),
        }

    @staticmethod
    def _mask(expected, hide):
        if not hide:
            return expected
        return {"ok": expected.get("ok"), "columns": expected.get("columns"), "count": len(expected.get("rows", [])), "hidden": True}

    # =====================================================================
    #  Modèle de l'étudiant (probabiliste, par contrainte)
    # =====================================================================
    def model(self, user_id: int, attempts=None) -> dict:
        eng = self.engine()
        attempts = self.db.attempts(user_id, 1) if attempts is None else attempts
        known = {c.id: c for c in eng.all_constraints()}
        stats, problems, history = {}, {}, []
        for a in attempts:
            p = problems.setdefault(a["problem_id"], {"essais": 0, "resolu": False})
            if not a["supported"]:
                continue
            p["essais"] += 1
            if a["correct"]:
                p["resolu"] = True
            for cid, ok in [(c, True) for c in a["satisfied"]] + [(c, False) for c in a["violated"]]:
                if cid not in known:
                    continue
                m = stats.setdefault(cid, {"pertinente": 0, "respectee": 0, "violee": 0, "p": BKT["p0"]})
                m["pertinente"] += 1
                m["respectee" if ok else "violee"] += 1
                m["p"] = bkt_update(m["p"], ok)
            history.append({"date": a["created_at"], "problem_id": a["problem_id"], "correct": bool(a["correct"]),
                            "moyenne": round(sum(m["p"] for m in stats.values()) / len(stats), 3) if stats else None})
        mastery, counts = {}, {}
        for n in NOTIONS:
            ps = [stats[cid]["p"] for cid, c in known.items() if c.notion == n and cid in stats]
            mastery[n] = round(sum(ps) / len(ps), 3) if ps else None
            counts[n] = len(ps)
        return {"contraintes": stats, "problemes": problems, "maitrise": mastery, "contraintes_par_notion": counts,
                "tentatives": sum(1 for a in attempts if a["supported"]),
                "resolus": sum(1 for p in problems.values() if p["resolu"]),
                "maitrisees": sum(1 for m in stats.values() if m["p"] >= MASTERED),
                "historique": history, "parametres": BKT}

    def problems_for(self, user_id: int) -> list[dict]:
        m = self.model(user_id)
        eng = self.engine()
        out = []
        for p in sorted(eng.problems, key=lambda p: (p["niveau"], p["id"])):
            st = m["problemes"].get(p["id"], {"essais": 0, "resolu": False})
            out.append({"id": p["id"], "niveau": p["niveau"], "titre": p["titre"], "texte": p["texte"],
                        "notions": eng.notions_of(p), **st})
        return out

    def next_problem(self, user_id: int, current_id=None) -> dict:
        """Choisit le problème non résolu où l'élève a le plus à apprendre : moyenne de (1 - P(maîtrise))
        sur les contraintes que le problème met en jeu, sans dépasser d'un niveau le plus facile restant."""
        eng = self.engine()
        m = self.model(user_id)
        P = lambda cid: m["contraintes"].get(cid, {}).get("p", BKT["p0"])
        cands = [p for p in eng.problems if not m["problemes"].get(p["id"], {}).get("resolu") and p["id"] != current_id]
        if not cands:
            return {"problem": None, "why": "Tous les problèmes sont résolus. Bravo !", "classement": []}
        max_level = min(p["niveau"] for p in cands) + 1
        scored = []
        for p in cands:
            if p["niveau"] > max_level:
                continue
            rel = self.relevant(p)
            gain = sum(1 - P(c) for c in rel) / len(rel) if rel else 0
            new = sum(1 for c in rel if c not in m["contraintes"])
            scored.append((gain, p, rel, new))
        scored.sort(key=lambda x: (-x[0], x[1]["niveau"], x[1]["id"]))
        gain, p, rel, new = scored[0]
        weak = sorted([n for n in eng.notions_of(p) if m["maitrise"].get(n) is not None], key=lambda n: m["maitrise"][n])
        if weak and m["maitrise"][weak[0]] < MASTERED:
            why = (f"Choisi pour retravailler la notion « {weak[0]} » (maîtrise estimée à {round(m['maitrise'][weak[0]] * 100)} %). "
                   f"Ce problème met en jeu {len(rel)} contraintes, dont {new} jamais rencontrée(s).")
        else:
            why = f"Choisi pour découvrir de nouvelles notions : {new} contrainte(s) jamais rencontrée(s), niveau {p['niveau']}."
        return {"problem": {"id": p["id"], "titre": p["titre"], "niveau": p["niveau"]}, "why": why,
                "classement": [{"id": q["id"], "titre": q["titre"], "niveau": q["niveau"], "score": round(g, 3)} for g, q, _, _ in scored[:5]]}

    # =====================================================================
    #  Espace enseignant
    # =====================================================================
    def class_overview(self) -> dict:
        eng = self.engine()
        all_attempts = self.db.attempts(None, 1)
        by_user = {}
        for a in all_attempts:
            by_user.setdefault(a["user_id"], []).append(a)
        students, alerts = [], []
        for u in self.db.users("etudiant"):
            atts = by_user.get(u["id"], [])
            m = self.model(u["id"], atts)
            students.append({"id": u["id"], "username": u["username"], "display_name": u["display_name"],
                             "tentatives": m["tentatives"], "resolus": m["resolus"], "maitrise": m["maitrise"],
                             "maitrisees": m["maitrisees"], "derniere_activite": atts[-1]["created_at"] if atts else None})
            for pid, st in m["problemes"].items():
                if st["essais"] >= 3 and not st["resolu"]:
                    p = eng.problem(pid)
                    alerts.append({"student": u["display_name"], "id": u["id"], "kind": "bloqué",
                                   "text": f"{st['essais']} essais sans succès sur « {p['titre'] if p else pid} »."})
            low = [n for n, v in m["maitrise"].items() if v is not None and v < 0.5 and m["contraintes_par_notion"][n] >= 1]
            if low:
                alerts.append({"student": u["display_name"], "id": u["id"], "kind": "notion",
                               "text": "Maîtrise estimée sous 50 % en " + ", ".join(low) + "."})
        violations = {}
        for a in all_attempts:
            for cid in a["violated"]:
                violations[cid] = violations.get(cid, 0) + 1
        cons = {c.id: c for c in eng.syntactic + eng.handwritten + eng.learned_constraints}
        top = sorted(violations.items(), key=lambda kv: -kv[1])[:10]
        pstats = []
        for p in sorted(eng.problems, key=lambda p: (p["niveau"], p["id"])):
            atts = [a for a in all_attempts if a["problem_id"] == p["id"] and a["supported"]]
            tried = {a["user_id"] for a in atts}
            solved = {a["user_id"] for a in atts if a["correct"]}
            pstats.append({"id": p["id"], "titre": p["titre"], "niveau": p["niveau"], "tentatives": len(atts),
                           "eleves": len(tried), "resolus": len(solved),
                           "taux": round(sum(1 for a in atts if a["correct"]) / len(atts), 3) if atts else None})
        today = datetime.now(timezone.utc).date()
        days = [(today - timedelta(days=13 - i)).isoformat() for i in range(14)]
        act = {d: {"date": d, "tentatives": 0, "correctes": 0} for d in days}
        for a in all_attempts:
            d = (a["created_at"] or "")[:10]
            if d in act and a["supported"]:
                act[d]["tentatives"] += 1
                act[d]["correctes"] += 1 if a["correct"] else 0
        notion_avg = {}
        for n in NOTIONS:
            vs = [s["maitrise"][n] for s in students if s["maitrise"][n] is not None]
            notion_avg[n] = round(sum(vs) / len(vs), 3) if vs else None
        return {"students": students, "n_problems": len(eng.problems), "alerts": alerts, "problems": pstats,
                "activity": list(act.values()), "notions": NOTIONS, "notion_avg": notion_avg,
                "top_violations": [{"id": cid, "count": n, "description": cons[cid].description if cid in cons else "(contrainte retirée)",
                                    "notion": cons[cid].notion if cid in cons else "", "type": cons[cid].type if cid in cons else ""}
                                   for cid, n in top],
                "total_attempts": sum(1 for a in all_attempts if a["supported"]),
                "correct_attempts": sum(1 for a in all_attempts if a["supported"] and a["correct"])}

    def student_detail(self, user_id: int) -> dict:
        u = self.db.user(user_id)
        if not u or u["role"] != "etudiant":
            raise KeyError("élève inconnu")
        eng = self.engine()
        probs = {p["id"]: p["titre"] for p in eng.problems}
        atts = self.db.attempts(user_id, 1)
        m = self.model(user_id, atts)
        cons = {c.id: c for c in eng.all_constraints()}
        weakest = sorted(m["contraintes"].items(), key=lambda kv: kv[1]["p"])[:6]
        return {"user": u, "model": m, "next": self.next_problem(user_id),
                "faibles": [{"id": cid, "p": round(v["p"], 3), "description": cons[cid].description if cid in cons else ""}
                            for cid, v in weakest],
                "attempts": [{"problem_id": a["problem_id"], "titre": probs.get(a["problem_id"], "?"), "sql": a["sql"],
                              "supported": bool(a["supported"]), "correct": a["correct"], "violated": a["violated"],
                              "created_at": a["created_at"]} for a in reversed(atts)]}

    def export_csv(self) -> str:
        o = self.class_overview()
        lines = ["eleve;identifiant;tentatives;problemes_resolus;" + ";".join("maitrise_" + n.replace(" ", "_") for n in o["notions"])]
        for s in o["students"]:
            vals = ["" if s["maitrise"][n] is None else str(round(s["maitrise"][n] * 100)) for n in o["notions"]]
            lines.append(";".join([s["display_name"], s["username"], str(s["tentatives"]), str(s["resolus"])] + vals))
        return "﻿" + "\r\n".join(lines) + "\r\n"

    # =====================================================================
    #  Espace auteur
    # =====================================================================
    def author_view(self) -> dict:
        d = self.domain()
        eng = self.engine()
        learned = d.get("learned") or {}
        return {"name": d["name"], "version": d["version"], "schema": d["schema"], "ontology": d["ontology"],
                "problems": sorted(d["problems"], key=lambda p: (p["niveau"], p["id"])), "practice_sql": d["practice_sql"],
                "syntactic": [c.public() for c in eng.syntactic], "skipped": eng.skipped,
                "handwritten": [c.public() for c in eng.handwritten], "learned": [c.public() for c in eng.learned_constraints],
                "semantic_set": eng.active,
                "learning": {k: learned.get(k) for k in ("date", "stats", "trace", "generalisations_detail", "retrouvees")},
                "genres": KNOWN_GENRES,
                "counts": {"syntaxiques": len(eng.syntactic), "semantiques": len(eng.semantic), "problemes": len(eng.problems),
                           "apprises": len(eng.learned_constraints), "ecrites": len(eng.handwritten)}}

    def relearn(self):
        d = self.domain()
        result = learn(d["schema"], d["ontology"], d["problems"])
        self.db.update_domain(1, learned=result)
        return result

    def check_solution(self, sol: dict, eng: Engine | None = None, db_path: str | None = None) -> list[str]:
        """Une solution idéale doit être du SQL que le tuteur comprend, sans erreur de syntaxe, et s'exécuter."""
        eng = eng or self.engine()
        errs = []
        s = eng.analyse(sol)
        for k, m in s["errors"].items():
            errs.append(f"{k.upper()} : {m}")
        if not errs:
            for c in eng.syntactic:
                r = c.check(s)
                if r["pertinente"] and r["erreurs"]:
                    errs += [f"{c.id} : {e}" for e in r["erreurs"]]
        res = practice.execute(db_path or self.practice_path, compose_sql(sol))
        if not res.get("ok"):
            errs.append("Exécution : " + res.get("error", ""))
        elif not res["rows"]:
            errs.append("Attention : cette solution ne renvoie aucune ligne sur la base d'exercice.")
        return errs

    def check_problem(self, data: dict) -> dict:
        sols = [{k: str(s.get(k) or "").strip() for k in CLAUSE_KEYS} for s in data.get("solutions") or []]
        out = []
        for sol in sols:
            if not (sol["select"] or sol["from"]):
                out.append({"erreurs": ["Solution vide."], "execution": None})
                continue
            out.append({"erreurs": self.check_solution(sol), "execution": practice.execute(self.practice_path, compose_sql(sol))})
        return {"solutions": out}

    def save_problem(self, data: dict) -> dict:
        titre = str(data.get("titre") or "").strip()
        texte = str(data.get("texte") or "").strip()
        try:
            niveau = int(data.get("niveau") or 1)
        except (TypeError, ValueError):
            niveau = 1
        sols = []
        for s in data.get("solutions") or []:
            sol = {k: str(s.get(k) or "").strip() for k in CLAUSE_KEYS}
            if sol["select"] or sol["from"]:
                sols.append(sol)
        if not titre or not texte:
            raise DomainError("Le titre et l'énoncé sont obligatoires.")
        if not sols:
            raise DomainError("Il faut au moins une solution idéale.")
        report = []
        for k, sol in enumerate(sols, 1):
            report += [f"Solution {k} — {e}" for e in self.check_solution(sol) if not e.startswith("Attention")]
        if report:
            raise DomainError("Le problème n'est pas enregistré : corrigez les solutions.", report)
        pid = data.get("id")
        pid = int(pid) if pid not in (None, "") else None
        pid = self.db.save_problem({"id": pid, "niveau": max(1, min(5, niveau)), "titre": titre, "texte": texte, "solutions": sols})
        learned = self.relearn()
        return {"id": pid, "learning": learned["stats"]}

    def delete_problem(self, pid: int):
        self.db.delete_problem(pid)
        self.relearn()

    def preview_ontology(self, onto: dict) -> dict:
        """Valide une ontologie et montre les contraintes syntaxiques qu'elle produirait."""
        if not isinstance(onto, dict) or not isinstance(onto.get("concepts"), dict) or not isinstance(onto.get("structure"), list):
            raise DomainError("L'ontologie doit contenir « concepts » (objet) et « structure » (liste).")
        errs = []
        for name, c in onto["concepts"].items():
            if not isinstance(c, dict):
                errs.append(f"Concept « {name} » : doit être un objet.")
                continue
            if c.get("parent") and c["parent"] not in onto["concepts"]:
                errs.append(f"Concept « {name} » : le parent « {c['parent']} » n'existe pas.")
            for pn, p in (c.get("proprietes") or {}).items():
                if not isinstance(p, dict) or "genre" not in p:
                    errs.append(f"{name}.{pn} : il faut un « genre ».")
                elif p["genre"] not in KNOWN_GENRES:
                    errs.append(f"{name}.{pn} : genre « {p['genre']} » inconnu (genres possibles : {', '.join(KNOWN_GENRES)}).")
                elif p["genre"] == "enumeration" and not (isinstance(p.get("valeurs"), list) and p["valeurs"]):
                    errs.append(f"{name}.{pn} : une énumération a besoin d'une liste « valeurs ».")
        for st in onto["structure"]:
            if not isinstance(st, dict) or st.get("concept") not in onto["concepts"]:
                errs.append(f"Structure : le concept « {st.get('concept') if isinstance(st, dict) else st} » n'existe pas.")
            elif st.get("composant") not in ("SELECT", "FROM", "WHERE", "GROUP BY", "HAVING", "ORDER BY"):
                errs.append(f"Structure : composant « {st.get('composant')} » inconnu.")
            elif not isinstance(st.get("min", 0), int) or st.get("min", 0) < 0:
                errs.append(f"Structure : « min » doit être un entier positif ({st.get('composant')}).")
        if errs:
            raise DomainError("L'ontologie contient des erreurs.", errs)
        d = self.domain()
        old = Engine(d["schema"], d["ontology"], d["problems"], d.get("learned"))
        new = Engine(d["schema"], onto, d["problems"], d.get("learned"))
        before = {(c.id, c.description) for c in old.syntactic}
        after = {(c.id, c.description) for c in new.syntactic}
        diff = {"ajoutees": [{"id": i, "description": t} for i, t in sorted(after - before)],
                "retirees": [{"id": i, "description": t} for i, t in sorted(before - after)]}
        broken = []
        for p in d["problems"]:
            for k, sol in enumerate(p["solutions"], 1):
                broken += [f"P{p['id']} solution {k} — {e}" for e in self.check_solution(sol, new) if not e.startswith("Attention")]
        return {"constraints": [c.public() for c in new.syntactic], "skipped": new.skipped, "diff": diff, "broken": broken,
                "count": len(new.syntactic)}

    def save_ontology(self, onto: dict) -> dict:
        prev = self.preview_ontology(onto)
        if prev["broken"]:
            raise DomainError("Avec cette ontologie, des solutions idéales deviennent incorrectes.", prev["broken"])
        self.db.update_domain(1, ontology=onto)
        self.relearn()
        return prev

    def save_practice_sql(self, sql: str) -> dict:
        """Remplace les données d'exercice : le schéma est déduit automatiquement de la base créée."""
        tmpdir = tempfile.mkdtemp()
        path = os.path.join(tmpdir, "essai.db")
        try:
            try:
                practice.build_practice_db(path, sql)
            except sqlite3.Error as e:
                raise DomainError("Le script SQL contient une erreur : " + str(e))
            con = sqlite3.connect(path)
            try:
                tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                                                    "AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]
                schema = {}
                for t in tables:
                    schema[t.lower()] = {}
                    for _, name, typ, *_ in con.execute(f'PRAGMA table_info("{t}")'):
                        typ = (typ or "").upper()
                        schema[t.lower()][name.lower()] = "nombre" if any(x in typ for x in ("INT", "REAL", "NUM", "FLOA", "DOUB", "DEC")) else "texte"
            finally:
                con.close()
            if not schema:
                raise DomainError("Le script ne crée aucune table.")
            d = self.domain()
            trial = Engine(schema, d["ontology"], d["problems"], d.get("learned"))
            broken = []
            for p in d["problems"]:
                for k, sol in enumerate(p["solutions"], 1):
                    broken += [f"P{p['id']} solution {k} — {e}" for e in self.check_solution(sol, trial, path) if not e.startswith("Attention")]
            if broken:
                raise DomainError("Avec ces données, des solutions idéales ne fonctionnent plus.", broken)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        self.db.update_domain(1, practice_sql=sql, schema=schema)
        self._ensure_practice_db()
        self.relearn()
        return {"schema": schema}

    def set_semantic_set(self, which: str):
        if which not in ("apprises", "écrites"):
            raise DomainError("Jeu inconnu.")
        self.db.update_domain(1, semantic_set=which)

    def reset_domain(self):
        self.db.reset_domain(1)
        self._ensure_practice_db()
        self.relearn()

    def compare_sets(self) -> dict:
        """Compare les verdicts des contraintes apprises et écrites sur toutes les tentatives enregistrées."""
        eng = self.engine()
        if not eng.learned_constraints:
            return {"n": 0, "accord": 0, "desaccord": 0, "exemples": []}
        same = diff = 0
        examples = []
        for a in self.db.attempts(None, 1):
            p = eng.problem(a["problem_id"])
            if not p or not a["supported"]:
                continue
            d1 = eng.diagnose(a["answer"], p, eng.learned_constraints)
            d2 = eng.diagnose(a["answer"], p, eng.handwritten)
            if d1["correct"] == d2["correct"]:
                same += 1
            else:
                diff += 1
                if len(examples) < 6:
                    wrong = d1 if not d1["correct"] else d2
                    examples.append({"sql": a["sql"], "probleme": p["titre"], "apprises": d1["correct"], "ecrites": d2["correct"],
                                     "detail": [e for _, r in wrong["violated"] for e in r["erreurs"]][:3]})
        return {"n": same + diff, "accord": same, "desaccord": diff, "exemples": examples}

    # =====================================================================
    #  Données de démonstration
    # =====================================================================
    def seed_demo(self):
        start = datetime.now(timezone.utc) - timedelta(days=9)
        k = 0
        for username, name, attempts in sd.DEMO_STUDENTS:
            uid = self.db.create_user(username, name, "etudiant", username + "123")
            for pid, ans in attempts:
                k += 1
                ts = (start + timedelta(hours=4 * k + (k % 3))).isoformat(timespec="seconds")
                self.submit({"id": uid}, pid, ans, "auto", created_at=ts)
