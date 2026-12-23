"""API : lecture des résultats écrits par le pipeline (barrages, état du flux, vues, mesures).

Les fichiers servis sont produits par le vrai pipeline (état S3 + écriture R1) sur 3 jours de synthèse,
une seule fois pour tout le module. L'API, elle, ne lance jamais Spark : elle lit ces fichiers.
"""

import json
import shutil
import subprocess
import sys
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.results import MEASURES_DIR, STATUS_FILE, VIEWS_DIR, StreamResults
from api.routes import get_results
from tensift.barrages import BARRAGES
from tensift.streaming import ResultWriter, StateHandler, StreamState, StreamingConfig, run_available
from tensift.streaming import writer as writer_module
from test_streaming_clean import YACOUB, drop
from test_streaming_state import day_records

DAYS = [date(2026, 8, 30) + timedelta(days=i) for i in range(3)]
PUBLIC_VIEWS = ["agregats_mensuels_barrages", "agregats_mensuels_bassin", "bassin_journalier", "calendrier",
                "etat_journalier_barrages", "statistiques_barrages", "story_mode"]


@pytest.fixture(scope="module")
def results_dir(spark, tmp_path_factory):
    """Résultats réels du pipeline : 3 micro-batchs (30 août, 31 août, 1er septembre), 2 barrages par jour."""
    root = tmp_path_factory.mktemp("pipeline")
    config = StreamingConfig(landing_dir=root / "landing", checkpoint_dir=root / "checkpoints",
                             output_dir=root / "results" / "stream")
    for d in DAYS:
        drop(config, d, day_records(d))
    run_available(spark, config, StateHandler(StreamState(spark, config.state_path),
                                              on_update=ResultWriter(config.output_dir)))
    return config.output_dir


def client_for(results: StreamResults) -> TestClient:
    app.dependency_overrides[get_results] = lambda: results
    return TestClient(app)


@pytest.fixture
def client(results_dir):
    yield client_for(StreamResults(results_dir))
    app.dependency_overrides.clear()


@pytest.fixture
def empty_client(tmp_path):
    yield client_for(StreamResults(tmp_path / "absent", retries=0))
    app.dependency_overrides.clear()


def read(path):
    return json.loads(path.read_text("utf-8"))


# ---------- Indépendance ----------

def test_l_api_n_importe_ni_spark_ni_le_pipeline():
    code = ("import sys; import api.main; "
            "print(any(m.split('.')[0] == 'pyspark' or m.startswith('tensift.streaming') or m.startswith('tensift.sql')"
            " for m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         cwd=str(__import__("pathlib").Path(__file__).resolve().parents[1]))
    assert out.stdout.strip() == "False"


def test_noms_de_fichiers_identiques_a_ceux_du_pipeline():
    assert (VIEWS_DIR, MEASURES_DIR, STATUS_FILE) == (writer_module.VIEWS_DIR, writer_module.MEASURES_DIR,
                                                      writer_module.STATUS_FILE)
    assert writer_module.measures_file_name(7) == "batch_000007.json"


# ---------- Barrages ----------

def test_liste_des_barrages_du_referentiel(empty_client):
    """Disponible même avant tout résultat du flux : c'est le référentiel utilisé par le pipeline."""
    response = empty_client.get("/api/barrages")
    assert response.status_code == 200
    body = response.json()
    assert (body["meta"]["source"], body["meta"]["origine"], body["meta"]["kind"]) == ("spark", "referentiel", "real")
    assert body["data"] == [{"id": b.id, "nom": b.nom, "nom_source": b.nom_source, "capacite_mm3": b.capacite_mm3}
                            for b in BARRAGES]


# ---------- État du flux ----------

def test_etat_du_flux_tel_qu_ecrit(client, results_dir):
    body = client.get("/api/flux/etat").json()
    assert body["data"] == read(results_dir / STATUS_FILE)
    assert body["data"]["dernier_micro_batch"] == 2 and body["data"]["dernier_jour"] == "2026-09-01"
    meta = body["meta"]
    assert (meta["source"], meta["kind"], meta["micro_batch"]) == ("spark", "real", 2)
    assert meta["generated_at"].endswith("Z") and len(meta["generated_at"]) == 20


# ---------- Vues ----------

def test_liste_des_vues_et_nombre_de_lignes(client, results_dir):
    data = client.get("/api/vues").json()["data"]
    assert [v["nom"] for v in data] == PUBLIC_VIEWS
    counts = read(results_dir / STATUS_FILE)["lignes_par_vue"]
    assert {v["nom"]: v["lignes"] for v in data} == counts


@pytest.mark.parametrize("name", PUBLIC_VIEWS)
def test_chaque_vue_servie_exactement_comme_ecrite(client, results_dir, name):
    body = client.get(f"/api/vues/{name}").json()
    assert body["data"] == {"vue": name, "lignes": read(results_dir / VIEWS_DIR / f"{name}.json")}
    assert body["meta"]["micro_batch"] == 2


@pytest.mark.parametrize("name", ["inconnue", "statistiques_globales", "etat_flux", "Bassin_Journalier", "..%2Fetat_flux"])
def test_vue_inconnue_ou_interne_refusee(client, name):
    assert client.get(f"/api/vues/{name}").status_code == 404


# ---------- Mesures ----------

def test_toutes_les_mesures_dans_l_ordre_des_micro_batchs(client, results_dir):
    rows = client.get("/api/mesures").json()["data"]["lignes"]
    expected = [{**row, "micro_batch": i} for i in range(3)
                for row in read(results_dir / MEASURES_DIR / f"batch_00000{i}.json")]
    assert rows == expected and len(rows) == 6
    assert [r["date"] for r in rows] == sorted(r["date"] for r in rows)


def test_filtres_des_mesures(client):
    by_dam = client.get("/api/mesures", params={"barrage": YACOUB}).json()["data"]["lignes"]
    assert len(by_dam) == 3 and {r["barrage_id"] for r in by_dam} == {YACOUB}
    window = client.get("/api/mesures", params={"depuis": "2026-08-31", "jusqua": "2026-08-31"}).json()["data"]["lignes"]
    assert {r["date"] for r in window} == {"2026-08-31"} and len(window) == 2
    assert client.get("/api/mesures", params={"barrage": "inconnu"}).status_code == 404
    assert client.get("/api/mesures", params={"depuis": "31/08/2026"}).status_code == 422


def test_micro_batchs_et_mesures_d_un_micro_batch(client, results_dir):
    items = client.get("/api/mesures/micro-batchs").json()["data"]
    assert items == [{"micro_batch": i, "jours": [d.isoformat()], "lignes": 2} for i, d in enumerate(DAYS)]
    one = client.get("/api/mesures/micro-batchs/1").json()["data"]
    assert one == {"micro_batch": 1, "lignes": read(results_dir / MEASURES_DIR / "batch_000001.json")}
    assert client.get("/api/mesures/micro-batchs/9").status_code == 404
    assert client.get("/api/mesures/micro-batchs/-1").status_code == 404


# ---------- Absence de résultats, écriture en cours, lecture seule ----------

@pytest.mark.parametrize("path", ["/api/flux/etat", "/api/vues", "/api/vues/bassin_journalier", "/api/mesures",
                                  "/api/mesures/micro-batchs", "/api/mesures/micro-batchs/0"])
def test_sans_resultats_du_flux_503_explicite(empty_client, path):
    response = empty_client.get(path)
    assert response.status_code == 503 and "tensift.streaming" in response.json()["detail"]


def test_systeme_disponible_sans_resultats(empty_client):
    assert empty_client.get("/api/health").json()["status"] == "ok"
    assert empty_client.get("/api/meta").status_code == 200


def test_vues_en_cours_de_remplacement_lecture_reessayee(results_dir, tmp_path):
    copy = tmp_path / "stream"
    shutil.copytree(results_dir, copy)
    hidden = copy.parent / "vues_de_cote"
    (copy / VIEWS_DIR).rename(hidden)
    sleeps = []

    def sleep_then_restore(delay):          # le pipeline termine son remplacement pendant l'attente
        sleeps.append(delay)
        if len(sleeps) == 2:
            hidden.rename(copy / VIEWS_DIR)

    try:
        response = client_for(StreamResults(copy, retries=5, retry_delay=0.01, sleep=sleep_then_restore)).get("/api/vues")
        assert response.status_code == 200 and len(sleeps) == 2

        (copy / VIEWS_DIR).rename(hidden)   # cette fois, le dossier ne revient pas
        sleeps.clear()
        stuck = client_for(StreamResults(copy, retries=3, retry_delay=0.01, sleep=lambda d: sleeps.append(d)))
        response = stuck.get("/api/vues/bassin_journalier")
        assert response.status_code == 503 and "en cours" in response.json()["detail"] and len(sleeps) == 3
    finally:
        app.dependency_overrides.clear()


def test_lecture_seule_aucun_fichier_modifie(client, results_dir):
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in results_dir.rglob("*") if p.is_file()}
    for path in ["/api/flux/etat", "/api/vues", "/api/mesures", "/api/mesures/micro-batchs"] + [
            f"/api/vues/{name}" for name in PUBLIC_VIEWS]:
        assert client.get(path).status_code == 200
    after = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in results_dir.rglob("*") if p.is_file()}
    assert after == before
