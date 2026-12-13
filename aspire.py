#!/usr/bin/env python3
"""ASPIRE-Pro — tuteur intelligent à contraintes pour apprendre SQL.

Lancement :   python aspire.py            (ouvre le navigateur sur http://127.0.0.1:8000)
Options   :   --port 8080                 changer de port
              --lan                       accessible aux autres appareils du même réseau (Wi-Fi de la salle)
              --reset                     repartir d'une base neuve (comptes et données de démonstration)
              --no-browser                ne pas ouvrir le navigateur
"""
import argparse
import os
import shutil
import socket
import sys
import threading
import webbrowser

if sys.version_info < (3, 9):
    sys.exit("ASPIRE-Pro demande Python 3.9 ou plus récent (https://www.python.org/downloads/).")

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from aspire.server import make_server  # noqa: E402
from aspire.tutor import Tutor  # noqa: E402


def free_port(host, start):
    for port in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    sys.exit(f"Aucun port libre entre {start} et {start + 19}.")


def lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def main():
    ap = argparse.ArgumentParser(description="ASPIRE-Pro, tuteur SQL à contraintes")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    ap.add_argument("--host", default=os.environ.get("HOST"))
    ap.add_argument("--lan", action="store_true", help="écouter sur le réseau local")
    ap.add_argument("--data", default=os.environ.get("ASPIRE_DATA", os.path.join(ROOT, "data")))
    ap.add_argument("--reset", action="store_true", help="effacer les données et repartir de zéro")
    ap.add_argument("--no-demo", action="store_true", help="ne pas créer les élèves de démonstration")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()

    host = a.host or ("0.0.0.0" if a.lan else "127.0.0.1")
    if a.reset and os.path.isdir(a.data):
        shutil.rmtree(a.data)
    tutor = Tutor(a.data, demo=not a.no_demo)
    port = free_port(host, a.port) if not os.environ.get("PORT") else a.port
    httpd = make_server(tutor, host, port)

    url = f"http://127.0.0.1:{port}"
    print("=" * 62)
    print("  ASPIRE-Pro — tuteur intelligent à contraintes (SQL)")
    print(f"  Ouvrez : {url}")
    if host == "0.0.0.0" and lan_ip():
        print(f"  Sur le réseau local : http://{lan_ip()}:{port}")
    print("  Comptes : etudiant / etudiant123   prof / prof123   auteur / auteur123")
    print("  Pour arrêter : Ctrl+C")
    print("=" * 62, flush=True)
    if not a.no_browser and not os.environ.get("PORT"):
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt d'ASPIRE-Pro.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
