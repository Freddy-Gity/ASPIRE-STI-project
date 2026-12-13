"""Tests du moteur : diagnostic par contraintes, contraintes générées, apprentissage.

- 44 cas de référence (repris d'ASPIRE-Lite), vérifiés avec les DEUX jeux de
  contraintes sémantiques : écrites à la main (M01–M11) et apprises (A01…) ;
- 48 cas sur les notions ajoutées (DISTINCT, IN, LIKE, JOIN, agrégats,
  GROUP BY / HAVING, sous-requêtes, LIMIT…) ;
- toutes les solutions idéales sont acceptées ;
- l'apprentissage retrouve les 11 contraintes écrites et les 3 généralisations.
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from aspire.engine import Engine  # noqa: E402
from aspire.learning import learn  # noqa: E402
from aspire.sqlparse import split_full  # noqa: E402
from aspire import seed_domain as sd  # noqa: E402

LEARNED = learn(sd.SCHEMA, sd.ONTOLOGY, sd.PROBLEMS)
LEARNED_ENG = Engine(sd.SCHEMA, sd.ONTOLOGY, sd.PROBLEMS, LEARNED, "apprises")
WRITTEN_ENG = Engine(sd.SCHEMA, sd.ONTOLOGY, sd.PROBLEMS, LEARNED, "écrites")


def load(name):
    with open(os.path.join(ROOT, "tests", name), encoding="utf-8") as f:
        return json.load(f)


def outcome(eng, pid, a):
    full = {k: "" for k in ("select", "from", "where", "group", "having", "order")}
    full.update(a)
    d = eng.diagnose(full, eng.problem(pid))
    if d["unsupported"]:
        return "unsupported", d["unsupported"]
    return d["correct"], [(c.id, r["erreurs"]) for c, r in d["violated"]]


class TestEngine(unittest.TestCase):
    def test_syntactic_generation(self):
        ids = [c.id for c in LEARNED_ENG.syntactic]
        self.assertEqual(ids[0], "S00")
        self.assertEqual(ids[1:], ["S%02d" % i for i in range(1, 25)])
        self.assertEqual(len(LEARNED_ENG.handwritten), 11)
        self.assertEqual(len(sd.PROBLEMS), 25)

    def test_ideal_solutions_accepted(self):
        for eng in (LEARNED_ENG, WRITTEN_ENG):
            for p in eng.problems:
                for s in p["solutions"]:
                    with self.subTest(set=eng.active, pid=p["id"]):
                        ok, v = outcome(eng, p["id"], s)
                        self.assertIs(ok, True, f"P{p['id']} {s} refusée : {v}")

    def test_reference_cases_both_sets(self):
        cases = load("cases_reference.json")
        self.assertEqual(len(cases), 44)
        for eng in (WRITTEN_ENG, LEARNED_ENG):
            for pid, a, expected, note in cases:
                with self.subTest(set=eng.active, pid=pid, note=note):
                    ok, info = outcome(eng, pid, a)
                    self.assertEqual(ok, expected, f"P{pid} « {note} » : {info}")

    def test_extended_cases(self):
        for pid, a, expected, note in load("cases_extended.json"):
            with self.subTest(pid=pid, note=note):
                ok, info = outcome(LEARNED_ENG, pid, a)
                self.assertEqual(ok, expected, f"P{pid} « {note} » : {info}")

    def test_messages(self):
        d = LEARNED_ENG.diagnose({"select": "nom", "from": "adherent", "where": "ville = Douala", "order": "nom"},
                                 LEARNED_ENG.problem(4))
        msgs = [e for _, r in d["violated"] for e in r["erreurs"]]
        self.assertTrue(any("Douala n'est pas un attribut" in m for m in msgs), msgs)

    def test_full_query_split(self):
        parts = split_full("SELECT titre FROM livre WHERE prix > (SELECT AVG(prix) FROM livre) ORDER BY prix DESC")
        self.assertEqual(parts["where"].strip(), "prix > (SELECT AVG(prix) FROM livre)")
        self.assertEqual(parts["order"].strip(), "prix DESC")


class TestLearning(unittest.TestCase):
    def test_stats(self):
        st = LEARNED["stats"]
        self.assertEqual(st["problemes"], 25)
        self.assertEqual(st["ecrites_retrouvees"], st["ecrites_total"])
        self.assertEqual(st["ecrites_total"], 11)
        self.assertGreaterEqual(st["contraintes"], 25)

    def test_generalisations(self):
        self.assertEqual(set(LEARNED["generalisations"]), {"bornes_entieres", "bornes_dates", "count_colonne"})

    def test_strategies(self):
        self.assertEqual(sorted(LEARNED["stats"]["strategies_distinctes"]), [22, 24])

    def test_generalisation_used(self):
        # « prix >= 10001 » n'est accepté que grâce à la généralisation apprise
        ok, _ = outcome(LEARNED_ENG, 2, {"select": "titre, prix", "from": "livre", "where": "prix >= 10001"})
        self.assertIs(ok, True)


if __name__ == "__main__":
    unittest.main()
