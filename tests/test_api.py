"""Tests de bout en bout : vrai serveur HTTP, vraies bases SQLite (dans un dossier temporaire)."""
import http.cookiejar
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from aspire.server import make_server  # noqa: E402
from aspire.tutor import Tutor  # noqa: E402


class Client:
    def __init__(self, base):
        self.base = base
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def login(self, u, p):
        return self.call("/api/login", {"username": u, "password": p})


class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.tutor = Tutor(cls.dir)
        cls.httpd = make_server(cls.tutor, "127.0.0.1", 0, quiet=True)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_static(self):
        with urllib.request.urlopen(self.base + "/") as r:
            self.assertIn(b"ASPIRE-Pro", r.read())
        with urllib.request.urlopen(self.base + "/app.js") as r:
            self.assertTrue(r.headers["Content-Type"].startswith("application/javascript"))

    def test_auth_and_roles(self):
        c = Client(self.base)
        self.assertEqual(c.call("/api/problems")[0], 401)
        self.assertEqual(c.login("etudiant", "faux")[0], 401)
        st, r = c.login("etudiant", "etudiant123")
        self.assertEqual(st, 200)
        self.assertEqual(r["user"]["role"], "etudiant")
        self.assertEqual(c.call("/api/teacher/overview")[0], 403)
        self.assertEqual(c.call("/api/author/domain")[0], 403)
        prof = Client(self.base)
        prof.login("prof", "prof123")
        st, o = prof.call("/api/teacher/overview")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(o["students"]), 5)
        aut = Client(self.base)
        aut.login("auteur", "auteur123")
        st, d = aut.call("/api/author/domain")
        self.assertEqual((d["counts"]["syntaxiques"], d["counts"]["problemes"], d["counts"]["ecrites"]), (25, 25, 11))
        self.assertGreaterEqual(d["counts"]["apprises"], 25)
        self.assertEqual(aut.call("/api/author/reset", {})[0], 200)   # auteur seulement
        self.assertEqual(prof.call("/api/author/domain")[0], 200)      # l'enseignante lit l'atelier
        self.assertEqual(prof.call("/api/author/reset", {})[0], 403)
        c.call("/api/logout", {})
        self.assertEqual(c.call("/api/problems")[0], 401)

    def test_register(self):
        c = Client(self.base)
        st, r = c.call("/api/register", {"username": "test.eleve", "password": "secret1", "display_name": "Test"})
        self.assertEqual(st, 200)
        self.assertEqual(r["user"]["role"], "etudiant")
        self.assertEqual(Client(self.base).call("/api/register", {"username": "test.eleve", "password": "secret1", "display_name": "X"})[0], 409)

    def test_tutoring_flow_and_persistence(self):
        c = Client(self.base)
        c.call("/api/register", {"username": "flux", "password": "secret1", "display_name": "Flux"})
        st, r = c.call("/api/submit", {"problem_id": 4, "answer": {"select": "nom", "from": "adherent", "where": "ville = Douala", "order": "nom"}})
        self.assertEqual(st, 200)
        self.assertFalse(r["correct"])
        self.assertEqual(r["level"], 1)
        self.assertFalse(r["execution"]["ok"])       # Douala sans apostrophes : SQLite refuse aussi
        st, r = c.call("/api/submit", {"problem_id": 4, "answer": {"select": "nom", "from": "adherent", "where": "ville = Douala", "order": "nom"}, "level": "4"})
        self.assertIn("apostrophes", r["feedback"]["lines"][0])
        st, r = c.call("/api/submit", {"problem_id": 4, "answer": {"select": "nom", "from": "adherent", "where": "ville = 'Douala'", "order": "nom"}})
        self.assertTrue(r["correct"])
        self.assertTrue(r["comparison"]["same"])
        self.assertEqual(r["execution"]["rows"], [["Abena Carine"], ["Ekwalla Junior"], ["Ngo Bassa Amina"]])
        # Persistance : un nouveau Tutor sur le même dossier retrouve les tentatives
        again = Tutor(self.dir)
        uid = next(u["id"] for u in again.db.users("etudiant") if u["username"] == "flux")
        m = again.model(uid)
        self.assertEqual(m["tentatives"], 3)
        self.assertTrue(m["problemes"][4]["resolu"])

    def test_disagreement_detected(self):
        c = Client(self.base)
        c.login("etudiant", "etudiant123")
        # >= au lieu de > : même résultat sur ces données, mais faux au regard de l'énoncé
        st, r = c.call("/api/submit", {"problem_id": 2, "answer": {"select": "titre, prix", "from": "livre", "where": "prix >= 10000"}, "level": "5"})
        self.assertFalse(r["correct"])
        self.assertTrue(r["comparison"]["same"])
        self.assertTrue(r["disagreement"])

    def test_or_now_supported(self):
        c = Client(self.base)
        c.login("etudiant", "etudiant123")
        st, r = c.call("/api/submit", {"problem_id": 4, "answer": {"select": "nom", "from": "adherent", "where": "ville = 'Douala' OR ville = 'Yaoundé'", "order": "nom"}})
        self.assertTrue(r["supported"])
        self.assertFalse(r["correct"])
        self.assertTrue(r["execution"]["ok"])

    def test_full_query_and_groupby(self):
        c = Client(self.base)
        c.login("etudiant", "etudiant123")
        sql = "SELECT a.nom, COUNT(*) FROM auteur a JOIN livre l ON a.id_auteur = l.id_auteur GROUP BY a.nom HAVING COUNT(*) >= 3"
        st, r = c.call("/api/submit", {"problem_id": 21, "answer": {"sql": sql}})
        self.assertEqual(st, 200)
        self.assertTrue(r["correct"], r["feedback"])
        self.assertEqual(r["clauses"]["having"], "COUNT(*) >= 3")
        st, r = c.call("/api/submit", {"problem_id": 23, "answer": {"sql": "SELECT titre, prix FROM livre WHERE prix > (SELECT AVG(prix) FROM livre) ORDER BY prix DESC"}})
        self.assertTrue(r["correct"], r["feedback"])
        st, m = c.call("/api/model")
        self.assertIsNotNone(m["maitrise"]["Sous-requêtes"])

    def test_author_problem_cycle(self):
        aut = Client(self.base)
        aut.login("auteur", "auteur123")
        bad = {"titre": "T", "texte": "E", "niveau": 3, "solutions": [{"select": "titre", "from": "livres"}]}
        st, r = aut.call("/api/author/problem", bad)
        self.assertEqual(st, 400)
        new = {"titre": "Livres de Mongo Beti", "texte": "Titres des livres de Mongo Beti.", "niveau": 3,
               "solutions": [{"select": "l.titre", "from": "livre l JOIN auteur a ON l.id_auteur = a.id_auteur", "where": "a.nom = 'Mongo Beti'"},
                             {"select": "titre", "from": "livre, auteur", "where": "livre.id_auteur = auteur.id_auteur AND nom = 'Mongo Beti'"}]}
        st, r = aut.call("/api/author/problem", new)
        self.assertEqual(st, 200, r)
        pid = r["id"]
        st, d = aut.call("/api/author/domain")
        self.assertIn(pid, [p["id"] for p in d["problems"]])
        el = Client(self.base)
        el.login("etudiant", "etudiant123")
        st, s = el.call("/api/submit", {"problem_id": pid, "answer": {"select": "titre", "from": "livre JOIN auteur ON livre.id_auteur = auteur.id_auteur", "where": "nom = 'Mongo Beti'"}})
        self.assertTrue(s["correct"], s["feedback"])
        st, s = el.call("/api/submit", {"problem_id": pid, "answer": {"select": "titre", "from": "livre, auteur", "where": "nom = 'Mongo Beti'"}})
        self.assertFalse(s["correct"])
        self.assertEqual(aut.call("/api/author/problem/delete", {"id": pid})[0], 200)

    def test_author_ontology_preview(self):
        aut = Client(self.base)
        aut.login("auteur", "auteur123")
        st, d = aut.call("/api/author/domain")
        onto = d["ontology"]
        st, r = aut.call("/api/author/ontology/preview", {"ontology": onto})
        self.assertEqual(st, 200)
        self.assertEqual(r["diff"], {"ajoutees": [], "retirees": []})
        self.assertEqual(r["broken"], [])
        self.assertEqual(aut.call("/api/author/ontology/preview", {"ontology": {"x": 1}})[0], 400)

    def test_teacher_export_and_detail(self):
        prof = Client(self.base)
        prof.login("prof", "prof123")
        st, o = prof.call("/api/teacher/overview")
        self.assertTrue(o["alerts"])
        st, d = prof.call(f"/api/teacher/students/{o['students'][0]['id']}")
        self.assertEqual(st, 200)
        with prof.opener.open(self.base + "/api/teacher/export.csv") as r:
            text = r.read().decode("utf-8-sig")
            self.assertIn("text/csv", r.headers["Content-Type"])
        self.assertGreater(len(text.splitlines()), 5)

    def test_sql_sandbox(self):
        c = Client(self.base)
        c.login("etudiant", "etudiant123")
        bad = [
            {"select": "titre", "from": "livre; DROP TABLE livre"},
            {"select": "titre", "from": "livre; DELETE FROM livre"},
            {"select": "*", "from": "pragma_table_info('livre')"},
            {"select": "load_extension('x')", "from": "livre"},
        ]
        for a in bad:
            st, r = c.call("/api/run", {"answer": a})
            self.assertEqual(st, 200)
            self.assertFalse(r["ok"], a)
        st, r = c.call("/api/run", {"answer": {"select": "COUNT(*)", "from": "livre"}})
        self.assertEqual(r["rows"], [[22]])
        st, r = c.call("/api/run", {"answer": {"select": "x", "from": "(WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n) SELECT x FROM n)"}})
        self.assertTrue(r["ok"] or "arrêtée" in r.get("error", ""))
        self.assertLessEqual(len(r.get("rows", [])), 200)

    def test_next_problem(self):
        c = Client(self.base)
        c.login("amina", "amina123")
        st, r = c.call("/api/next")
        self.assertEqual(st, 200)
        self.assertIsNotNone(r["problem"])


if __name__ == "__main__":
    unittest.main()
