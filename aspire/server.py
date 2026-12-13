"""Serveur web d'ASPIRE-Pro : API JSON + fichiers de l'interface.

Uniquement la bibliothèque standard de Python (aucune installation), pour que l'application
se lance partout avec « python aspire.py ».
"""
from __future__ import annotations

import json
import mimetypes
import os
import re
import traceback
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .tutor import DomainError, Tutor

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
COOKIE = "aspire_session"
ROLES = {"etudiant", "enseignant", "auteur"}
# Types fixés à la main : sous Windows, le registre peut annoncer .js en text/plain.
TYPES = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon",
         ".json": "application/json; charset=utf-8"}


class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


ROUTES = []


def route(method, pattern, roles=None):
    rx = re.compile("^" + pattern + "$")

    def deco(fn):
        ROUTES.append((method, rx, roles, fn))
        return fn
    return deco


def require(body, *keys):
    for k in keys:
        if not isinstance(body.get(k), str) or not body[k].strip():
            raise HttpError(400, f"Champ manquant : {k}")


# ---------------------------------------------------------------------------
#  API
# ---------------------------------------------------------------------------
@route("POST", "/api/login")
def login(h, body, user):
    require(body, "username", "password")
    u = h.tutor.db.authenticate(body["username"].strip(), body["password"])
    if not u:
        raise HttpError(401, "Identifiant ou mot de passe incorrect.")
    h.set_cookie = h.tutor.db.new_session(u["id"])
    return {"user": {k: u[k] for k in ("id", "username", "display_name", "role")}}


@route("POST", "/api/register")
def register(h, body, user):
    require(body, "username", "password", "display_name")
    name = body["username"].strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", name):
        raise HttpError(400, "Identifiant : 3 à 30 caractères (lettres, chiffres, . _ -).")
    if len(body["password"]) < 6:
        raise HttpError(400, "Le mot de passe doit faire au moins 6 caractères.")
    try:
        uid = h.tutor.db.create_user(name, body["display_name"].strip()[:60], "etudiant", body["password"])
    except Exception:
        raise HttpError(409, "Cet identifiant est déjà pris.")
    h.set_cookie = h.tutor.db.new_session(uid)
    return {"user": h.tutor.db.user(uid)}


@route("POST", "/api/logout")
def logout(h, body, user):
    if h.token:
        h.tutor.db.end_session(h.token)
    h.set_cookie = ""
    return {"ok": True}


@route("GET", "/api/me")
def me(h, body, user):
    return {"user": user}


@route("GET", "/api/domain")
def domain_info(h, body, user):
    d = h.tutor.domain()
    return {"name": d["name"], "schema": d["schema"], "tables": h.tutor.schema_overview()}


# ----- étudiant -----
@route("GET", "/api/problems", {"etudiant", "enseignant", "auteur"})
def problems(h, body, user):
    return {"problems": h.tutor.problems_for(user["id"])}


@route("POST", "/api/run", {"etudiant", "enseignant", "auteur"})
def run(h, body, user):
    return h.tutor.run(body.get("answer") or {})


@route("POST", "/api/submit", {"etudiant", "enseignant", "auteur"})
def submit(h, body, user):
    try:
        return h.tutor.submit(user, int(body.get("problem_id")), body.get("answer") or {}, body.get("level", "auto"))
    except (KeyError, TypeError, ValueError):
        raise HttpError(404, "Problème inconnu.")


@route("GET", "/api/model", {"etudiant", "enseignant", "auteur"})
def model(h, body, user):
    return h.tutor.model(user["id"])


@route("GET", "/api/next", {"etudiant", "enseignant", "auteur"})
def next_problem(h, body, user):
    cur = h.query.get("current")
    return h.tutor.next_problem(user["id"], int(cur) if cur and cur.isdigit() else None)


@route("POST", "/api/model/reset", {"etudiant", "enseignant", "auteur"})
def reset_model(h, body, user):
    h.tutor.db.reset_attempts(user["id"])
    return {"ok": True}


# ----- enseignant -----
@route("GET", "/api/teacher/overview", {"enseignant"})
def teacher_overview(h, body, user):
    return h.tutor.class_overview()


@route("GET", r"/api/teacher/students/(\d+)", {"enseignant"})
def teacher_student(h, body, user, sid):
    try:
        return h.tutor.student_detail(int(sid))
    except KeyError:
        raise HttpError(404, "Élève inconnu.")


# ----- auteur -----
@route("GET", "/api/author/domain", {"auteur", "enseignant"})
def author_domain(h, body, user):
    return h.tutor.author_view()


@route("GET", "/api/author/compare", {"auteur", "enseignant"})
def author_compare(h, body, user):
    return h.tutor.compare_sets()


@route("POST", "/api/author/problem/check", {"auteur"})
def author_check_problem(h, body, user):
    return h.tutor.check_problem(body)


@route("POST", "/api/author/problem", {"auteur"})
def author_save_problem(h, body, user):
    return h.tutor.save_problem(body)


@route("POST", "/api/author/problem/delete", {"auteur"})
def author_delete_problem(h, body, user):
    try:
        h.tutor.delete_problem(int(body.get("id")))
    except (TypeError, ValueError):
        raise HttpError(400, "Identifiant de problème invalide.")
    return {"ok": True}


@route("POST", "/api/author/ontology/preview", {"auteur"})
def author_preview_ontology(h, body, user):
    return h.tutor.preview_ontology(body.get("ontology"))


@route("POST", "/api/author/ontology", {"auteur"})
def author_save_ontology(h, body, user):
    return h.tutor.save_ontology(body.get("ontology"))


@route("POST", "/api/author/data", {"auteur"})
def author_save_data(h, body, user):
    require(body, "sql")
    return h.tutor.save_practice_sql(body["sql"])


@route("POST", "/api/author/learn", {"auteur"})
def author_learn(h, body, user):
    r = h.tutor.relearn()
    return {"stats": r["stats"], "trace": r["trace"]}


@route("POST", "/api/author/semantic-set", {"auteur"})
def author_semantic_set(h, body, user):
    h.tutor.set_semantic_set(body.get("set"))
    return {"ok": True}


@route("POST", "/api/author/reset", {"auteur"})
def author_reset(h, body, user):
    h.tutor.reset_domain()
    return {"ok": True}


@route("GET", "/api/teacher/export.csv", {"enseignant"})
def teacher_export(h, body, user):
    return RawResponse(h.tutor.export_csv().encode("utf-8"), "text/csv; charset=utf-8",
                       [("Content-Disposition", 'attachment; filename="aspire-classe.csv"')])


class RawResponse:
    def __init__(self, data, ctype, headers=()):
        self.data, self.ctype, self.headers = data, ctype, list(headers)


# ---------------------------------------------------------------------------
#  Gestionnaire HTTP
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    tutor: Tutor = None
    server_version = "ASPIRE-Pro/1.0"
    quiet = False

    def log_message(self, fmt, *args):
        if not self.quiet:
            super().log_message(fmt, *args)

    def _token(self):
        c = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return c[COOKIE].value if COOKIE in c else None

    def _send(self, status, payload: bytes, ctype, extra_headers=()):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in extra_headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    def _json(self, status, obj):
        headers = [("Cache-Control", "no-store")]
        if getattr(self, "set_cookie", None) is not None:
            if self.set_cookie:
                headers.append(("Set-Cookie", f"{COOKIE}={self.set_cookie}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000"))
            else:
                headers.append(("Set-Cookie", f"{COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"))
        self._send(status, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8", headers)

    def _api(self, method):
        url = urlparse(self.path)
        self.query = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.token = self._token()
        self.set_cookie = None
        try:
            body = {}
            if method == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                if n > 1_000_000:
                    raise HttpError(413, "Requête trop grosse.")
                raw = self.rfile.read(n) if n else b"{}"
                try:
                    body = json.loads(raw.decode("utf-8") or "{}")
                except ValueError:
                    raise HttpError(400, "JSON invalide.")
                if not isinstance(body, dict):
                    raise HttpError(400, "JSON invalide.")
            user = self.tutor.db.session_user(self.token)
            for m, rx, roles, fn in ROUTES:
                mt = rx.match(url.path)
                if m == method and mt:
                    if roles is not None:
                        if not user:
                            raise HttpError(401, "Connectez-vous d'abord.")
                        if user["role"] not in roles:
                            raise HttpError(403, "Cet espace n'est pas ouvert à votre rôle.")
                    out = fn(self, body, user, *mt.groups())
                    if isinstance(out, RawResponse):
                        return self._send(200, out.data, out.ctype, out.headers + [("Cache-Control", "no-store")])
                    return self._json(200, out)
            raise HttpError(404, "Adresse inconnue.")
        except HttpError as e:
            self._json(e.status, {"error": e.message})
        except DomainError as e:
            self._json(400, {"error": e.message, "details": e.details})
        except Exception:
            traceback.print_exc()
            self._json(500, {"error": "Erreur interne du serveur."})

    def _static(self):
        path = urlparse(self.path).path
        if path in ("/", ""):
            path = "/index.html"
        full = os.path.normpath(os.path.join(STATIC_DIR, path.lstrip("/")))
        if not full.startswith(STATIC_DIR) or not os.path.isfile(full):
            full = os.path.join(STATIC_DIR, "index.html")  # application à page unique
        with open(full, "rb") as f:
            data = f.read()
        ext = os.path.splitext(full)[1].lower()
        ctype = TYPES.get(ext) or mimetypes.guess_type(full)[0] or "application/octet-stream"
        self._send(200, data, ctype, [("Cache-Control", "no-cache")])

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._api("GET")
        return self._static()

    do_HEAD = do_GET

    def do_POST(self):
        if self.path.startswith("/api/"):
            return self._api("POST")
        self._json(405, {"error": "Méthode non autorisée."})


def make_server(tutor: Tutor, host="127.0.0.1", port=8000, quiet=False) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"tutor": tutor, "quiet": quiet})
    httpd = ThreadingHTTPServer((host, port), handler)
    httpd.daemon_threads = True
    return httpd
