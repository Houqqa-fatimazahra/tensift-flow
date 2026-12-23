"""Lanceur de la démonstration (lancer.py, à la racine) : vérifications, environnement, démarrage réel."""

import hashlib
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("lancer", ROOT / "lancer.py")
lancer = importlib.util.module_from_spec(spec)
sys.modules["lancer"] = lancer          # requis par dataclass pour un module chargé par son chemin
spec.loader.exec_module(lancer)


# ---------- Fonctions de vérification ----------

@pytest.mark.parametrize("output, major", [
    ('openjdk version "17.0.9" 2023-10-17', 17),
    ('java version "1.8.0_392"', 8),
    ('openjdk version "21.0.5" 2024-10-15', 21),
    ('openjdk version "11" 2018-09-25', 11),
    ("", None),
    ("commande introuvable", None),
])
def test_version_de_java(output, major):
    assert lancer.parse_java_major(output) == major


def test_versions_de_python_prises_en_charge():
    # Windows : 3.11 au plus (PySpark 3.5 plante avec Python 3.12+, bug SPARK-53759) ; ailleurs : 3.12 au plus.
    windows = os.name == "nt"
    assert [lancer.python_version_ok(v) for v in [(3, 9), (3, 10), (3, 11), (3, 12), (3, 13)]] == \
        [False, True, True, not windows, False]
    assert lancer.PYTHON_RANGE == ("Python 3.10 à 3.11" if windows else "Python 3.10 à 3.12")


def test_hadoop_pour_windows_trouve_dans_le_projet(tmp_path):
    project = lancer.Project(tmp_path)
    assert lancer.hadoop_home(project, {}) is None
    bin_dir = tmp_path / "outils" / "hadoop" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "winutils.exe").write_text("")
    assert lancer.hadoop_home(project, {}) is None                       # hadoop.dll manque encore
    (bin_dir / "hadoop.dll").write_text("")
    assert lancer.hadoop_home(project, {"HADOOP_HOME": str(tmp_path / "absent")}) == bin_dir.parent
    env = lancer.demo_env(project, {"PATH": "x"})
    assert env["HADOOP_HOME"] == str(bin_dir.parent) and env["PATH"].startswith(str(bin_dir))


def test_table_propre_inachevee_refaite(tmp_path):
    project = lancer.Project(tmp_path)
    project.clean_table.mkdir(parents=True)                     # essai interrompu : dossier sans _SUCCESS
    assert not project.has_clean_table()
    (project.clean_table / "_SUCCESS").write_text("")
    assert project.has_clean_table()


def test_installer_recree_un_venv_de_mauvaise_version(tmp_path, monkeypatch):
    project = lancer.Project(tmp_path)
    venv = project.backend / ".venv" / "bin" / "python"
    venv.parent.mkdir(parents=True)
    venv.write_text("")
    calls = []
    monkeypatch.setattr(lancer, "venv_version", lambda _venv: (3, 13))
    monkeypatch.setattr(lancer, "_run", lambda command, cwd, env=None: calls.append(command[1:]))
    monkeypatch.setattr(lancer, "_npm", lambda: None)
    assert lancer.installer(project, None) == 0
    assert calls[0] == ["-m", "venv", "--clear", ".venv"]                 # recréé avec le Python du lanceur
    assert calls[1][:3] == ["-m", "pip", "install"]


def test_fichiers_officiels_controles_par_empreinte(tmp_path):
    (tmp_path / "a.xlsx").write_bytes(b"officiel")
    (tmp_path / "b.xlsx").write_bytes(b"autre")
    entries = [{"fichier": "a.xlsx", "sha256": hashlib.sha256(b"officiel").hexdigest()},
               {"fichier": "b.xlsx", "sha256": hashlib.sha256(b"original").hexdigest()},
               {"fichier": "c.xlsx", "sha256": "0" * 64}]
    (tmp_path / "manifest.json").write_text(json.dumps({"fichiers": entries}))
    assert lancer.raw_file_problems(tmp_path) == ["b.xlsx modifié (empreinte différente)", "c.xlsx absent"]
    assert lancer.raw_file_problems(tmp_path / "vide") == ["manifest.json absent"]


def test_vrais_fichiers_officiels_conformes():
    assert lancer.raw_file_problems(ROOT / "data" / "raw") == []


def test_ressources_internet_detectees(tmp_path):
    (tmp_path / "index.html").write_text('<link href="https://fonts.googleapis.com/css2?family=Inter">')
    (tmp_path / "app.js").write_text("console.log('local')")
    assert lancer.external_resources(tmp_path) == ["index.html"]


def test_environnement_de_la_demo(tmp_path):
    project = lancer.Project(tmp_path)
    env = lancer.demo_env(project, {"PATH": "/bin"})
    assert env["SPARK_LOCAL_IP"] == "127.0.0.1" and env["TENSIFT_STREAM_TRIGGER"] == "1 second"
    assert env["PYSPARK_PYTHON"] == env["PYSPARK_DRIVER_PYTHON"] == sys.executable   # pas d'environnement : Python courant
    assert lancer.demo_env(project, {"TENSIFT_STREAM_TRIGGER": "5 seconds"})["TENSIFT_STREAM_TRIGGER"] == "5 seconds"
    venv = tmp_path / "backend" / ".venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text("")
    assert lancer.demo_env(project, {})["PYSPARK_PYTHON"] == str(venv / "python")
    assert lancer.uvicorn_command(project, 8123)[1:] == ["-m", "uvicorn", "api.main:app", "--host", "127.0.0.1",
                                                         "--port", "8123"]


def test_liste_de_controle_d_un_projet_vide(tmp_path):
    checks = lancer.run_checks(lancer.Project(tmp_path), 8124, java_output="", backend_ok=False)
    failed = [c.name for c in checks if not c.ok]
    assert failed == [
        "Environnement Python du backend", f"Dépendances du backend ({lancer.PYTHON_RANGE}, PySpark, NumPy, FastAPI…)",
        "Java (Spark)", "Fichiers officiels data.gov.ma (4, empreintes vérifiées)", "Table propre",
        "Modèle MLlib enregistré", "Application web compilée", "Aucune ressource Internet dans l'application",
    ]
    assert all(c.fix for c in checks if not c.ok)                     # chaque échec dit quoi faire


def test_port_occupe_signale():
    import socket
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        port = sock.getsockname()[1]
        assert not lancer.port_free(port)


def test_demarrage_refuse_si_la_verification_echoue(tmp_path, capsys):
    assert lancer.main(["demarrer", "--port", "8125", "--sans-navigateur"], root=tmp_path) == 1
    assert "python lancer.py installer" in capsys.readouterr().out


# ---------- Démarrage réel, en une commande ----------

def test_demonstration_en_une_commande(tmp_path):
    """« python lancer.py demarrer » : API et application sur une seule adresse, puis arrêt propre par Ctrl+C."""
    project = lancer.Project(ROOT)
    if not ((project.dist / "index.html").exists() and project.has_clean_table() and project.has_model()):
        pytest.skip("projet non préparé (python lancer.py preparer)")
    if shutil.which("java") is None:
        pytest.skip("Java introuvable")
    port = 8790
    process = subprocess.Popen([sys.executable, str(ROOT / "lancer.py"), "demarrer", "--port", str(port),
                                "--sans-navigateur"], cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, start_new_session=True)
    lines, ready = [], threading.Event()

    def read_output():
        for line in process.stdout:
            lines.append(line)
            if "Tensift Flow est prêt" in line:
                ready.set()

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    try:
        # Attendre le message du lanceur lui-même (et pas seulement /api/health) : sans cela, sous charge,
        # Ctrl+C pouvait arriver avant que le lanceur ait constaté le démarrage.
        assert ready.wait(120), "".join(lines)[-2000:]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/console") as response:
            assert response.status == 200 and b'<div id="root">' in response.read()
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/mllib/modele") as response:
            assert json.loads(response.read())["data"]["entraine"] is True
    finally:
        os.killpg(process.pid, signal.SIGINT)                      # Ctrl+C dans le terminal
        process.wait(timeout=60)
        reader.join(timeout=10)
    output = "".join(lines)
    assert process.returncode == 0, output[-2000:]
    assert "Tensift Flow est prêt" in output and "Arrêt en cours" in output
