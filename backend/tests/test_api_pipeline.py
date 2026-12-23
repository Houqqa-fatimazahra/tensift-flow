"""API, deuxième partie : pilotage du pipeline (état, démarrage, pause, reprise, arrêt, vitesse, reset, source).

La plupart des tests remplacent le job Spark par un faux processus, pour vérifier chaque transition sans
attendre Spark ; le rejoueur, lui, est le vrai (fil d'exécution, dossier temporaire). Un test final pilote
le vrai job Spark sur les données officielles. La réinitialisation appelle toujours la vraie commande.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.pipeline import SPEEDS, PipelineController, Unavailable
from api.results import StreamResults
from api.routes import get_results
from api.streaming_routes import get_controller
from tensift.config import DataPaths
from tensift.streaming import StreamingConfig
from tensift.streaming.replayer import SPEED_PRESETS
from test_replayer import days

BACKEND = Path(__file__).resolve().parents[1]
RECORDS = days(10)                                    # 10 jours de synthèse, 2 barrages par jour


class FakeProcess:
    """Remplace le processus « python -m tensift.streaming demarrer »."""

    def __init__(self, command, ignore_signal=False, **kwargs):
        self.command, self.kwargs, self.ignore_signal = command, kwargs, ignore_signal
        self.returncode, self.signals, self.killed = None, [], False

    def poll(self):
        return self.returncode

    def send_signal(self, sig):
        self.signals.append(sig)
        if not self.ignore_signal:
            self.returncode = 0

    def wait(self, timeout=None):
        if self.returncode is None:
            raise subprocess.TimeoutExpired(self.command, timeout)
        return self.returncode

    def kill(self):
        self.killed, self.returncode = True, -9


class Launcher:
    def __init__(self, ignore_signal=False, fail=False):
        self.processes, self.ignore_signal, self.fail = [], ignore_signal, fail

    def __call__(self, command, **kwargs):
        if self.fail:
            raise OSError("python introuvable")
        process = FakeProcess(command, self.ignore_signal, **kwargs)
        self.processes.append(process)
        return process


def wait_until(predicate, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def landing_count(controller):
    return len(list(controller.config.landing_dir.glob("releves_*.jsonl")))


def make(tmp_path, *, seconds_per_day=0.05, launcher=None, records=RECORDS, **kwargs):
    data = DataPaths(tmp_path / "data")
    config = StreamingConfig(landing_dir=data.landing, checkpoint_dir=data.checkpoints, output_dir=data.results / "stream")
    controller = PipelineController(data=data, config=config, seconds_per_day=seconds_per_day,
                                    launcher=launcher or Launcher(), load_records=lambda _d: records,
                                    stop_timeout=5, **kwargs)
    app.dependency_overrides[get_controller] = lambda: controller
    app.dependency_overrides[get_results] = lambda: StreamResults(config.output_dir, retries=0)
    return controller, TestClient(app)


@pytest.fixture(autouse=True)
def clear_overrides():
    yield
    app.dependency_overrides.clear()


def status(client):
    response = client.get("/api/streaming/status")
    assert response.status_code == 200
    return response.json()["data"]


# ---------- État initial ----------

def test_vitesses_identiques_a_celles_du_rejoueur():
    assert SPEEDS == SPEED_PRESETS


def test_etat_initial_arrete_sans_lancer_spark(tmp_path):
    controller, client = make(tmp_path)
    body = client.get("/api/streaming/status").json()
    assert body["meta"]["source"] == "spark"
    assert body["data"] == {
        "etat": "stopped", "vitesse": 1, "jours_deposes": 0, "jours_a_rejouer": None, "rejeu_termine": False,
        "erreur": None, "fichiers_deposes": 0, "dernier_micro_batch": None, "micro_batchs": 0, "dernier_releve": None,
        "jours_traites": 0, "progression": None,
    }
    assert controller.launcher.processes == []


# ---------- Démarrage ----------

def test_demarrage_lance_le_job_et_le_rejeu(tmp_path):
    controller, client = make(tmp_path)
    response = client.post("/api/streaming/start")
    assert response.status_code == 200 and response.json()["data"]["etat"] == "running"

    [process] = controller.launcher.processes
    assert process.command[1:] == ["-m", "tensift.streaming", "demarrer"]
    assert process.kwargs["env"]["TENSIFT_DATA_DIR"] == str(controller.data.root)
    assert process.kwargs["cwd"] == str(BACKEND)
    assert wait_until(lambda: status(client)["rejeu_termine"])
    data = status(client)
    assert (data["etat"], data["jours_deposes"], data["jours_a_rejouer"], data["fichiers_deposes"]) == ("running", 10, 10, 10)
    assert landing_count(controller) == 10


def test_deuxieme_demarrage_refuse(tmp_path):
    controller, client = make(tmp_path)
    client.post("/api/streaming/start")
    response = client.post("/api/streaming/start")
    assert response.status_code == 409 and "déjà démarré" in response.json()["detail"]
    assert len(controller.launcher.processes) == 1
    client.post("/api/streaming/stop")


def test_demarrage_impossible_503(tmp_path):
    def missing(_data):
        raise Unavailable("fichiers officiels absents : lancer « python -m tensift.ingestion telecharger »")

    controller, client = make(tmp_path, records=None)
    controller.load_records = missing
    response = client.post("/api/streaming/start")
    assert response.status_code == 503 and "telecharger" in response.json()["detail"]

    controller, client = make(tmp_path, launcher=Launcher(fail=True))
    response = client.post("/api/streaming/start")
    assert response.status_code == 503 and "job Spark" in response.json()["detail"]
    assert status(client)["etat"] == "stopped"


# ---------- Pause et reprise ----------

def test_pause_puis_reprise(tmp_path):
    controller, client = make(tmp_path, seconds_per_day=0.3)
    assert client.post("/api/streaming/pause").status_code == 409             # pas démarré
    client.post("/api/streaming/start")
    assert client.post("/api/streaming/resume").status_code == 409            # pas en pause
    assert wait_until(lambda: landing_count(controller) >= 1)

    assert client.post("/api/streaming/pause").json()["data"]["etat"] == "paused"
    assert client.post("/api/streaming/pause").status_code == 409             # déjà en pause
    time.sleep(0.4)                                                           # fin du jour en cours
    frozen = landing_count(controller)
    time.sleep(1.0)
    assert landing_count(controller) == frozen < 10                           # plus aucun jour déposé

    assert client.post("/api/streaming/resume").json()["data"]["etat"] == "running"
    assert wait_until(lambda: landing_count(controller) > frozen)
    client.post("/api/streaming/stop")


# ---------- Vitesse ----------

@pytest.mark.parametrize("value, expected", [(5, 5), ("x10", 10), ("2", 2), ("X1", 1)])
def test_changement_de_vitesse(tmp_path, value, expected):
    controller, client = make(tmp_path, seconds_per_day=0.3)
    client.post("/api/streaming/start")
    response = client.post("/api/streaming/speed", json={"vitesse": value})
    assert response.status_code == 200 and response.json()["data"]["vitesse"] == expected
    assert controller._control.speed == expected                              # appliquée au rejeu en cours
    client.post("/api/streaming/stop")


@pytest.mark.parametrize("value", [0, 3, -1, 2.5, "x3", "rapide", "", None])
def test_vitesse_invalide_refusee(tmp_path, value):
    _, client = make(tmp_path)
    response = client.post("/api/streaming/speed", json={"vitesse": value})
    assert response.status_code == 422
    assert status(client)["vitesse"] == 1


def test_vitesse_choisie_avant_le_demarrage_est_conservee(tmp_path):
    controller, client = make(tmp_path, seconds_per_day=0.3)
    client.post("/api/streaming/speed", json={"vitesse": "x5"})
    client.post("/api/streaming/start")
    assert controller._control.speed == 5 and status(client)["vitesse"] == 5
    client.post("/api/streaming/stop")


# ---------- Arrêt ----------

def test_arret_propre_rejeu_puis_job(tmp_path):
    controller, client = make(tmp_path, seconds_per_day=0.3)
    assert client.post("/api/streaming/stop").status_code == 409              # déjà arrêté
    client.post("/api/streaming/start")
    assert wait_until(lambda: landing_count(controller) >= 1)
    response = client.post("/api/streaming/stop")
    assert response.status_code == 200 and response.json()["data"]["etat"] == "stopped"

    [process] = controller.launcher.processes
    expected = signal.SIGINT if os.name != "nt" else signal.CTRL_BREAK_EVENT
    assert process.signals == [expected] and not process.killed               # interruption, comme Ctrl+C
    deposited = landing_count(controller)
    time.sleep(0.6)
    assert landing_count(controller) == deposited < 10                        # le rejeu est arrêté
    assert client.post("/api/streaming/stop").status_code == 409


def test_arret_depuis_la_pause(tmp_path):
    controller, client = make(tmp_path, seconds_per_day=0.3)
    client.post("/api/streaming/start")
    client.post("/api/streaming/pause")
    assert client.post("/api/streaming/stop").json()["data"]["etat"] == "stopped"
    assert controller._thread is None


def test_job_qui_ne_s_arrete_pas_est_termine(tmp_path):
    controller, client = make(tmp_path, launcher=Launcher(ignore_signal=True))
    controller.stop_timeout = 0.2
    client.post("/api/streaming/start")
    client.post("/api/streaming/stop")
    assert controller.launcher.processes[0].killed


def test_job_spark_arrete_de_lui_meme_signale(tmp_path):
    controller, client = make(tmp_path, seconds_per_day=0.3)
    client.post("/api/streaming/start")
    controller.launcher.processes[0].returncode = 1                           # le job échoue
    data = status(client)
    assert data["etat"] == "stopped" and "code 1" in data["erreur"]
    assert client.post("/api/streaming/start").status_code == 200             # on peut relancer
    assert status(client)["erreur"] is None
    client.post("/api/streaming/stop")


def test_arret_de_l_api_arrete_le_pipeline(tmp_path):
    controller, client = make(tmp_path, seconds_per_day=0.3)
    client.post("/api/streaming/start")
    controller.close()
    assert status(client)["etat"] == "stopped" and controller.launcher.processes[0].signals


# ---------- Réinitialisation ----------

def test_reinitialisation_refusee_pendant_le_fonctionnement(tmp_path):
    _, client = make(tmp_path, seconds_per_day=0.3)
    client.post("/api/streaming/start")
    assert client.post("/api/streaming/reset").status_code == 409
    client.post("/api/streaming/pause")
    assert client.post("/api/streaming/reset").status_code == 409
    client.post("/api/streaming/stop")


def test_reinitialisation_par_la_commande_existante(tmp_path):
    controller, client = make(tmp_path)
    client.post("/api/streaming/start")
    assert wait_until(lambda: status(client)["rejeu_termine"])
    client.post("/api/streaming/stop")
    config = controller.config
    for folder in (config.checkpoint_path, config.state_path / "batch_id=0", config.output_dir / "vues"):
        folder.mkdir(parents=True)
    (config.output_dir / "etat_flux.json").write_text("{}")

    response = client.post("/api/streaming/reset")                              # vraie commande reinitialiser
    assert response.status_code == 200
    assert landing_count(controller) == 0
    assert not config.checkpoint_path.exists() and not config.state_path.exists() and not config.output_dir.exists()
    assert response.json()["data"]["jours_deposes"] == 0


def test_echec_de_la_reinitialisation_500(tmp_path):
    def failing(*_args, **_kwargs):
        return subprocess.CompletedProcess([], 1, stdout="", stderr="disque plein")

    _, client = make(tmp_path, runner=failing)
    response = client.post("/api/streaming/reset")
    assert response.status_code == 500 and "disque plein" in response.json()["detail"]


# ---------- État écrit par le pipeline, source ----------

def test_etat_complete_par_les_resultats_ecrits(tmp_path):
    controller, client = make(tmp_path)
    client.post("/api/streaming/start")
    assert wait_until(lambda: status(client)["rejeu_termine"])
    out = controller.config.output_dir                    # ce qu'écrirait R1 après le micro-batch 3 (4 jours)
    out.mkdir(parents=True)
    (out / "etat_flux.json").write_text(json.dumps({
        "dernier_micro_batch": 3, "micro_batchs_recus": 4, "jours_du_micro_batch": ["2026-08-04"],
        "jours_dans_les_vues": 4, "premier_jour": "2026-08-01", "dernier_jour": "2026-08-04",
        "lignes_par_vue": {}, "mesures": "mesures/batch_000003.json"}))
    data = status(client)
    assert (data["dernier_micro_batch"], data["micro_batchs"], data["dernier_releve"]) == (3, 4, "2026-08-04")
    assert (data["jours_traites"], data["jours_a_rejouer"], data["progression"]) == (4, 10, 0.4)
    client.post("/api/streaming/stop")


def test_source_du_flux(tmp_path):
    controller, client = make(tmp_path)
    before = client.get("/api/streaming/source").json()["data"]       # jours à rejouer, avant tout dépôt
    assert len(before["jours"]) == 10 and before["landing"]["fichiers"] == 0
    assert not before["checkpoint"]["existe"] and not before["resultats"]["existe"]
    assert status(client)["jours_a_rejouer"] == 10                     # connu dès que les fichiers sont lus

    client.post("/api/streaming/start")
    assert wait_until(lambda: status(client)["rejeu_termine"])
    client.post("/api/streaming/stop")
    config = controller.config
    (config.state_path / "batch_id=0").mkdir(parents=True)
    (config.state_path / "batch_id=1").mkdir()
    config.checkpoint_path.mkdir(parents=True)
    data = client.get("/api/streaming/source").json()["data"]
    assert len(data["jours"]) == 10 and data["jours"][0] == {"date": "2026-08-01", "lignes": 2}
    assert data["landing"]["fichiers"] == 10 and data["checkpoint"]["existe"]
    assert data["etat"] == {"dossier": data["etat"]["dossier"], "existe": True, "micro_batchs": 2}
    assert all(not Path(part["dossier"]).is_absolute() for part in
               (data["landing"], data["checkpoint"], data["etat"], data["resultats"]))


# ---------- Indépendance vis-à-vis de Java ----------

def test_pilotage_sans_java_tant_que_le_pipeline_n_est_pas_lance(tmp_path):
    """Java introuvable (PATH vide, pas de JAVA_HOME) : état et vitesse fonctionnent ; la source répond
    proprement (503 : fichiers officiels absents du dossier de données temporaire), sans chercher Java."""
    script = (
        "from fastapi.testclient import TestClient; from api.main import app; c = TestClient(app); "
        "print([c.get('/api/streaming/status').status_code, c.get('/api/streaming/source').status_code, "
        "c.post('/api/streaming/speed', json={'vitesse': 2}).status_code, c.post('/api/streaming/pause').status_code])"
    )
    env = {k: v for k, v in os.environ.items() if k not in ("JAVA_HOME", "PATH")}
    env.update(PATH=str(tmp_path / "aucun_programme"), TENSIFT_DATA_DIR=str(tmp_path / "data"))
    out = subprocess.run([sys.executable, "-c", script], cwd=str(BACKEND), env=env, capture_output=True, text=True,
                         timeout=120)
    assert out.returncode == 0, out.stderr[-500:]
    assert out.stdout.strip().splitlines()[-1] == "[200, 503, 200, 409]"


# ---------- Le vrai pipeline ----------

def test_pilotage_du_vrai_job_spark_sur_les_donnees_officielles(tmp_path, real_files):
    """Démarrage, pause, arrêt et réinitialisation du vrai job Spark, piloté par l'API."""
    if shutil.which("java") is None:
        pytest.skip("Java introuvable : Spark ne peut pas démarrer")
    data = DataPaths(tmp_path / "data")
    data.raw.mkdir(parents=True)
    for path in real_files:
        (data.raw / path.name).symlink_to(path)
    config = StreamingConfig(landing_dir=data.landing, checkpoint_dir=data.checkpoints, output_dir=data.results / "stream")
    controller = PipelineController(data=data, config=config, extra_env={"TENSIFT_STREAM_TRIGGER": "1 second"})
    app.dependency_overrides[get_controller] = lambda: controller
    app.dependency_overrides[get_results] = lambda: StreamResults(config.output_dir, retries=0)
    client = TestClient(app)
    try:
        controller.records(wait=300)            # lecture des classeurs officiels (lente), comme au démarrage de l'API
        client.post("/api/streaming/speed", json={"vitesse": "x10"})
        assert client.post("/api/streaming/start").status_code == 200
        assert wait_until(lambda: (status(client)["dernier_micro_batch"] or -1) >= 2, timeout=240), \
            (config.checkpoint_dir / "pipeline_api.log").read_text()[-2000:]
        assert client.post("/api/streaming/pause").json()["data"]["etat"] == "paused"
        data_status = client.post("/api/streaming/stop").json()["data"]
        assert data_status["etat"] == "stopped" and data_status["erreur"] is None
        assert data_status["jours_a_rejouer"] == 122 and data_status["progression"] > 0
        assert len(list((config.output_dir / "vues").glob("*.json"))) == 7

        assert client.post("/api/streaming/reset").status_code == 200
        assert not config.output_dir.exists() and not config.state_path.exists()
        assert landing_count(controller) == 0
    finally:
        controller.close()
