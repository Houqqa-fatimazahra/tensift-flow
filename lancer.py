#!/usr/bin/env python3
"""Tensift Flow : installation, préparation, vérification et démonstration en une commande.

    python lancer.py installer   (une fois, AVEC Internet) environnement Python du backend + dépendances web
    python lancer.py preparer    (avant le jour J) table propre, modèle MLlib, application web compilée
    python lancer.py verifier    liste de contrôle de la démo, sans réseau
    python lancer.py             démonstration (= « demarrer ») : SANS réseau, une seule commande
        options : --port 8000  --reinitialiser (rejouer le flux depuis le début)  --sans-navigateur

Sous Windows : lancer.cmd (mêmes commandes). Ce fichier n'utilise que la bibliothèque standard de Python :
il fonctionne avant même l'installation. Le jour de la démonstration, aucune commande n'accède au réseau :
fichiers officiels, table propre, modèle et application (polices comprises) sont déjà sur le disque.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from dataclasses import dataclass
from pathlib import Path

# PySpark 3.5 : Python 3.10 à 3.12. Sous Windows, 3.11 au plus : avec Python 3.12 et plus, les processus Python
# de Spark s'arrêtent (« Python worker exited unexpectedly », bug SPARK-53759, sans correctif dans PySpark 3.5).
PYTHON_MIN = (3, 10)
PYTHON_MAX = (3, 11) if os.name == "nt" else (3, 12)
PYTHON_RANGE = f"Python {PYTHON_MIN[0]}.{PYTHON_MIN[1]} à {PYTHON_MAX[0]}.{PYTHON_MAX[1]}"
JAVA_SUPPORTED = (8, 11, 17)                        # PySpark 3.5 : Java 8, 11 ou 17 (17 conseillé)
DEFAULT_PORT = 8000
BACKEND_MODULES = ("pyspark", "numpy", "fastapi", "uvicorn", "openpyxl")
EXTERNAL_FONT_HOSTS = ("fonts.googleapis.com", "fonts.gstatic.com")


# ───────────── Projet et vérifications (fonctions pures, testées) ─────────────

class Project:
    """Chemins du projet (tous relatifs à la racine, pour les tests)."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.backend = self.root / "backend"
        self.web = self.root / "web"
        self.data = self.root / "data"
        self.raw = self.data / "raw"
        self.clean_table = self.data / "processed" / "releves_propres"
        self.models = self.data / "processed" / "modeles"
        self.dist = self.web / "dist"

    def venv_python(self) -> Path | None:
        for candidate in (self.backend / ".venv" / "Scripts" / "python.exe", self.backend / ".venv" / "bin" / "python"):
            if candidate.exists():
                return candidate
        return None

    def backend_python(self) -> str:
        venv = self.venv_python()
        return str(venv) if venv else sys.executable

    def has_clean_table(self) -> bool:
        """Table propre complète : Spark n'écrit _SUCCESS qu'à la fin (un essai interrompu laisse un dossier sans)."""
        return (self.clean_table / "_SUCCESS").exists()

    def has_model(self) -> bool:
        return self.models.exists() and any((p / "metadata.json").exists() for p in self.models.glob("v[0-9]*"))


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str
    fix: str = ""
    blocking: bool = True


def python_version_ok(version: tuple[int, int]) -> bool:
    return PYTHON_MIN <= tuple(version[:2]) <= PYTHON_MAX


def venv_version(venv: Path) -> tuple[int, int]:
    """Version (majeure, mineure) du Python de backend/.venv ; (0, 0) s'il ne répond pas."""
    result = subprocess.run([str(venv), "-c", "import sys; print(*sys.version_info[:2])"], capture_output=True, text=True)
    parts = result.stdout.split()
    return (int(parts[0]), int(parts[1])) if result.returncode == 0 and len(parts) == 2 else (0, 0)


def parse_java_major(output: str) -> int | None:
    """« openjdk version "17.0.9" » → 17 ; « java version "1.8.0_392" » → 8 ; illisible → None."""
    match = re.search(r'version "(\d+)(?:\.(\d+))?', output)
    if not match:
        return None
    major = int(match.group(1))
    return int(match.group(2)) if major == 1 and match.group(2) else major


def raw_file_problems(raw_dir: Path) -> list[str]:
    """Fichiers officiels manquants ou modifiés, d'après leur empreinte SHA-256 dans manifest.json."""
    manifest = raw_dir / "manifest.json"
    if not manifest.exists():
        return ["manifest.json absent"]
    problems = []
    for entry in json.loads(manifest.read_text("utf-8"))["fichiers"]:
        path = raw_dir / entry["fichier"]
        if not path.exists():
            problems.append(f"{entry['fichier']} absent")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            problems.append(f"{entry['fichier']} modifié (empreinte différente)")
    return problems


def external_resources(dist: Path) -> list[str]:
    """Fichiers de l'application compilée qui chargeraient des polices depuis Internet."""
    found = []
    for path in sorted(dist.rglob("*")):
        if path.suffix in (".html", ".css", ".js") and path.is_file():
            text = path.read_text("utf-8", errors="ignore")
            if any(host in text for host in EXTERNAL_FONT_HOSTS):
                found.append(path.name)
    return found


def port_free(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
        except OSError:
            return False
    return True


def hadoop_home(project: Project, environ: dict | None = None) -> Path | None:
    """Dossier Hadoop pour Spark sous Windows (bin/winutils.exe et bin/hadoop.dll), ou None.

    Sans lui, Spark calcule mais ne peut pas écrire de fichiers (« HADOOP_HOME and hadoop.home.dir are unset »).
    Cherché dans HADOOP_HOME, puis dans outils/hadoop du projet.
    """
    environ = os.environ if environ is None else environ
    candidates = [Path(environ["HADOOP_HOME"])] if environ.get("HADOOP_HOME") else []
    candidates.append(project.root / "outils" / "hadoop")
    for home in candidates:
        if (home / "bin" / "winutils.exe").exists() and (home / "bin" / "hadoop.dll").exists():
            return home
    return None


def demo_env(project: Project, base: dict | None = None) -> dict:
    """Variables d'environnement de la démo : Spark sur la machine locale, sans dépendre du réseau.

    SPARK_LOCAL_IP : sans réseau, le nom de la machine peut ne pas se résoudre ; Spark se lie à 127.0.0.1.
    PYSPARK_PYTHON : les processus Python de Spark utilisent l'environnement du backend.
    TENSIFT_STREAM_TRIGGER : un micro-batch par seconde au plus (rythme de démo), sauf réglage déjà fait.
    HADOOP_HOME (Windows) : winutils.exe et hadoop.dll, sans lesquels Spark ne peut pas écrire de fichiers.
    """
    env = dict(os.environ if base is None else base)
    python = project.backend_python()
    env.update(SPARK_LOCAL_IP="127.0.0.1", PYSPARK_PYTHON=python, PYSPARK_DRIVER_PYTHON=python,
               PYTHONIOENCODING="utf-8")
    env.setdefault("TENSIFT_STREAM_TRIGGER", "1 second")
    hadoop = hadoop_home(project, env)
    if hadoop:
        env["HADOOP_HOME"] = str(hadoop)
        env["PATH"] = str(hadoop / "bin") + os.pathsep + env.get("PATH", "")
    return env


def uvicorn_command(project: Project, port: int) -> list[str]:
    return [project.backend_python(), "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", str(port)]


def run_checks(project: Project, port: int = DEFAULT_PORT, *, java_output: str | None = None,
               backend_ok: bool | None = None) -> list[Check]:
    """Liste de contrôle de la démonstration. java_output et backend_ok : imposés par les tests."""
    checks = []
    venv = project.venv_python()
    checks.append(Check("Environnement Python du backend", venv is not None,
                        str(venv.relative_to(project.root)) if venv else "backend/.venv absent",
                        "python lancer.py installer (avec Internet)"))
    if backend_ok is None:
        backend_ok = venv is not None and subprocess.run(
            [str(venv), "-c", f"import sys; assert {PYTHON_MIN} <= sys.version_info[:2] <= {PYTHON_MAX}; import "
             + ", ".join(BACKEND_MODULES)],
            capture_output=True).returncode == 0
    checks.append(Check(f"Dépendances du backend ({PYTHON_RANGE}, PySpark, NumPy, FastAPI…)", backend_ok,
                        "importables" if backend_ok else "manquantes ou version de Python non prise en charge",
                        "python lancer.py installer (avec Internet)"))
    if java_output is None:
        java = shutil.which("java")
        java_output = subprocess.run([java, "-version"], capture_output=True, text=True).stderr if java else ""
    major = parse_java_major(java_output)
    checks.append(Check("Java (Spark)", major is not None,
                        f"Java {major}" + ("" if major in JAVA_SUPPORTED or major is None else
                                           " (fonctionne, mais PySpark 3.5 conseille Java 17)") if major else "introuvable",
                        "installer Java 17 (Temurin) et l'ajouter au PATH"))
    if os.name == "nt":
        hadoop = hadoop_home(project)
        checks.append(Check("winutils.exe et hadoop.dll (écriture des fichiers par Spark sous Windows)", hadoop is not None,
                            str(hadoop) if hadoop else "introuvables",
                            "copier winutils.exe et hadoop.dll dans outils\\hadoop\\bin (voir docs/DEMO_HORS_LIGNE.md)"))
    problems = raw_file_problems(project.raw)
    checks.append(Check("Fichiers officiels data.gov.ma (4, empreintes vérifiées)", not problems,
                        "conformes au manifeste" if not problems else " ; ".join(problems),
                        "python -m tensift.ingestion telecharger (dans backend, avec Internet)"))
    checks.append(Check("Table propre", project.has_clean_table(), "data/processed/releves_propres",
                        "python lancer.py preparer"))
    checks.append(Check("Modèle MLlib enregistré", project.has_model(), "data/processed/modeles",
                        "python lancer.py preparer"))
    built = (project.dist / "index.html").exists()
    checks.append(Check("Application web compilée", built, "web/dist", "python lancer.py preparer"))
    external = external_resources(project.dist) if built else []
    checks.append(Check("Aucune ressource Internet dans l'application", built and not external,
                        "polices embarquées" if built and not external else ", ".join(external) or "non compilée",
                        "python lancer.py preparer --forcer"))
    checks.append(Check(f"Port {port} libre", port_free(port), f"http://127.0.0.1:{port}",
                        f"fermer l'autre programme, ou --port {port + 1}"))
    return checks


# ───────────── Commandes ─────────────

def _run(command: list[str], cwd: Path, env: dict | None = None) -> None:
    print(f"  → {' '.join(command)}", flush=True)
    done = subprocess.run(command, cwd=str(cwd), env=env)
    if done.returncode != 0:
        raise SystemExit(f"Échec (code {done.returncode}) : {' '.join(command)}")


def _npm() -> str | None:
    return shutil.which("npm.cmd") or shutil.which("npm")


def installer(project: Project, _args) -> int:
    if not python_version_ok(sys.version_info[:2]):
        print(f"Python {sys.version_info[0]}.{sys.version_info[1]} : PySpark 3.5 demande ici {PYTHON_RANGE}. "
              "Sous Windows : « py -3.11 lancer.py installer ».")
        return 1
    venv = project.venv_python()
    if venv is None:
        _run([sys.executable, "-m", "venv", ".venv"], project.backend)
    elif not python_version_ok(venv_version(venv)):
        print(f"backend/.venv utilise une version de Python non prise en charge ({PYTHON_RANGE}) : il est recréé.")
        _run([sys.executable, "-m", "venv", "--clear", ".venv"], project.backend)
    _run([project.backend_python(), "-m", "pip", "install", "-r", "requirements.txt"], project.backend)
    npm = _npm()
    if npm:
        _run([npm, "ci"], project.web)
    else:
        print("npm introuvable : installez Node.js 18 ou plus pour compiler l'application (étape « preparer »).")
    print("Installation terminée. Étape suivante : python lancer.py preparer")
    return 0


def preparer(project: Project, args) -> int:
    env = demo_env(project)
    python = project.backend_python()
    if args.forcer or not project.has_clean_table():
        print("Table propre (Spark SQL)…")
        _run([python, "-m", "tensift.clean"], project.backend, env)
    if args.forcer or not project.has_model():
        print("Modèle MLlib (entraînement, évaluation, enregistrement)…")
        _run([python, "-m", "tensift.ml", "entrainer"], project.backend, env)
    if args.forcer or not (project.dist / "index.html").exists():
        npm = _npm()
        if not npm:
            print("npm introuvable : impossible de compiler l'application web (installez Node.js 18 ou plus).")
            return 1
        if not (project.web / "node_modules").exists():
            _run([npm, "ci"], project.web)                 # demande Internet, une seule fois
        print("Application web (compilation)…")
        _run([npm, "run", "build"], project.web)
    print("Préparation terminée. Vérification : python lancer.py verifier")
    return 0


def verifier(project: Project, args) -> int:
    checks = run_checks(project, args.port)
    for check in checks:
        print(f"  {'✓' if check.ok else '✗'} {check.name} : {check.detail}" + ("" if check.ok else f"\n      → {check.fix}"))
    failed = [c for c in checks if not c.ok and c.blocking]
    print("Prêt pour la démonstration, sans réseau." if not failed else f"{len(failed)} point(s) à corriger.")
    return 0 if not failed else 1


def demarrer(project: Project, args) -> int:
    failed = [c for c in run_checks(project, args.port) if not c.ok and c.blocking]
    if failed:
        for check in failed:
            print(f"  ✗ {check.name} : {check.detail}\n      → {check.fix}")
        return 1
    env = demo_env(project)
    if args.reinitialiser:
        _run([project.backend_python(), "-m", "tensift.streaming", "reinitialiser", "--oui"], project.backend, env)
    url = f"http://127.0.0.1:{args.port}"
    # Sous Windows, l'API a son propre groupe de processus : Ctrl+C reste au lanceur, qui l'arrête proprement.
    flags = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {}
    server = subprocess.Popen(uvicorn_command(project, args.port), cwd=str(project.backend), env=env, **flags)
    try:
        if not wait_for(f"{url}/api/health", timeout=90, process=server):
            print("L'API n'a pas démarré : voir les messages ci-dessus.")
            return 1
        print(f"\nTensift Flow est prêt : {url}\n"
              "Dans le Récit, chapitre Streaming : « Lecture » démarre le pipeline Spark.\n"
              "Ctrl+C pour tout arrêter (le flux et Spark s'arrêtent avec l'API).\n", flush=True)
        if not args.sans_navigateur:
            webbrowser.open(url)
        return server.wait()
    except KeyboardInterrupt:
        print("\nArrêt en cours…", flush=True)
        stop(server)
        return 0
    finally:
        if server.poll() is None:
            stop(server)


def wait_for(url: str, timeout: float, process=None) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=2) as response:      # adresse locale uniquement
                if response.status == 200:
                    return True
        except OSError:
            time.sleep(0.5)
    return False


def stop(process, timeout: float = 30) -> None:
    """Arrêt propre de l'API (elle arrête le flux et Spark), puis forcé si besoin.

    Linux et macOS : SIGINT. Windows : CTRL_BREAK_EVENT, envoyé à son groupe de processus (uvicorn le traite
    comme un arrêt propre). Dans les deux cas, l'API arrête d'abord le pipeline (rejeu, job Spark, prédiction).
    """
    if process.poll() is not None:
        return
    try:
        process.send_signal(signal.SIGINT if os.name != "nt" else signal.CTRL_BREAK_EVENT)
        process.wait(timeout=timeout)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()


def main(argv=None, root: Path | None = None) -> int:
    # Sortie redirigée vers un fichier sous Windows (cp1252) : « → » ou « ✓ » ne doivent pas arrêter le lanceur.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="lancer.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("commande", nargs="?", default="demarrer", choices=["installer", "preparer", "verifier", "demarrer"])
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--forcer", action="store_true", help="preparer : tout refaire")
    parser.add_argument("--reinitialiser", action="store_true", help="demarrer : rejouer le flux depuis le début")
    parser.add_argument("--sans-navigateur", action="store_true", help="demarrer : ne pas ouvrir le navigateur")
    args = parser.parse_args(argv)
    project = Project(root or Path(__file__).resolve().parent)
    return {"installer": installer, "preparer": preparer, "verifier": verifier, "demarrer": demarrer}[args.commande](project, args)


if __name__ == "__main__":
    sys.exit(main())
