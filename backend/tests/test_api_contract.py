"""Routes au format exact du contrat de l'application web : calendrier, bassin-jour, extrait, état du pipeline.

Elles servent les données réelles sous la forme que le frontend attend, sans recalcul. Le frontend vérifie
lui-même ce format (web/tests/realData.test.mjs) ; ici, on vérifie le contenu et l'origine des données.
"""

import json
import threading

import pytest
from fastapi.testclient import TestClient

from api.contract_routes import EXTRACT_DAYS
from api.main import app
from api.model_routes import get_registry
from api.results import StreamResults
from api.routes import get_results
from tensift.barrages import BARRAGES
from tensift.ingestion import read_workbooks
from tensift.ml.registry import ModelRegistry
from test_api import results_dir  # noqa: F401 — résultats réels du pipeline (fixture)
from test_api_pipeline import make, wait_until


@pytest.fixture(autouse=True)
def clear_overrides():
    yield
    app.dependency_overrides.clear()


# ---------- Calendrier ----------

def test_calendrier_des_fichiers_officiels(tmp_path):
    _, client = make(tmp_path)                                    # 10 jours de synthèse comme fichiers officiels
    body = client.get("/api/mesures/calendrier").json()
    assert body["meta"] == {**body["meta"], "source": "spark", "kind": "real"}
    assert body["data"]["jours"] == [f"2026-08-{d:02d}" for d in range(1, 11)]


def test_lecture_des_fichiers_officiels_en_arriere_plan(tmp_path):
    """Tant que la lecture (lente) n'est pas finie : 503 « lecture en cours » ; ensuite, les données."""
    release = threading.Event()
    controller, client = make(tmp_path)
    original = controller.load_records

    def slow(data):
        release.wait(timeout=10)
        return original(data)

    controller.load_records = slow
    controller.records = lambda wait=0.1, _f=controller.records: _f(wait=wait)   # attente courte pour le test
    response = client.get("/api/mesures/calendrier")
    assert response.status_code == 503 and "lecture des fichiers officiels en cours" in response.json()["detail"]
    release.set()
    assert wait_until(lambda: client.get("/api/mesures/calendrier").status_code == 200)


def test_fichiers_officiels_absents_503(tmp_path):
    from api.pipeline import Unavailable

    def missing(_data):
        raise Unavailable("fichiers officiels absents : lancer « python -m tensift.ingestion telecharger »")

    controller, client = make(tmp_path)
    controller.load_records = missing
    for path in ("/api/mesures/calendrier", "/api/sql/extrait", "/api/streaming/source"):
        response = client.get(path)
        assert response.status_code == 503 and "telecharger" in response.json()["detail"], path


# ---------- Bassin par jour ----------

def test_bassin_jour_est_la_vue_ecrite_par_le_pipeline(results_dir):  # noqa: F811
    app.dependency_overrides[get_results] = lambda: StreamResults(results_dir)
    body = TestClient(app).get("/api/sql/bassin-jour").json()
    expected = json.loads((results_dir / "vues" / "bassin_journalier.json").read_text("utf-8"))
    assert body["data"] == {"lignes": expected} and body["meta"]["kind"] == "real"
    assert set(expected[0]) == {"date", "nb_barrages", "reserve_totale_mm3", "capacite_mm3", "taux_bassin_pct",
                                "variation_mm3"}                    # colonnes de DAILY_SCHEMA


def test_bassin_jour_sans_resultats_503(tmp_path):
    app.dependency_overrides[get_results] = lambda: StreamResults(tmp_path / "absent", retries=0)
    assert TestClient(app).get("/api/sql/bassin-jour").status_code == 503


# ---------- Extrait réel ----------

def test_extrait_reel_des_fichiers_officiels(tmp_path, real_files):
    records, _ = read_workbooks(real_files)
    controller, client = make(tmp_path, records=records)
    data = client.get("/api/sql/extrait").json()["data"]

    assert data["barrages"] == [{"id": b.id, "nom": b.nom, "colonne": "abcde"[i], "capacite_mm3": b.capacite_mm3}
                                for i, b in enumerate(BARRAGES)]
    assert data["fichiers"] == [
        {"nom": "data_barrages_tensift_aout_2026.xlsx", "annee": 2026, "mois": 8, "format_date": "jour"},
        {"nom": "data_barrages_tensift_nov_2026.xlsx", "annee": 2026, "mois": 11, "format_date": "jour"},
    ]
    rows = data["lignes_brutes"]
    assert len(rows) == len(EXTRACT_DAYS) == 6 and [r["date_brute"] for r in rows] == ["1", "2", "3", "7", "8", "9"]
    # Chaque valeur est celle lue dans le fichier officiel, sans correction.
    by_key = {(r.date.isoformat(), r.barrage_id): r for r in records}
    for row, day in zip(rows, EXTRACT_DAYS):
        for i, b in enumerate(BARRAGES):
            source = by_key[(day, b.id)]
            assert (row[f"reserve_{'abcde'[i]}"], row[f"taux_{'abcde'[i]}"]) == (source.reserve_mm3, source.taux_pct)
            assert row["fichier"] == source.fichier


# ---------- État du pipeline ----------

def test_etat_du_pipeline_suit_l_etat_reel(tmp_path):
    controller, client = make(tmp_path, seconds_per_day=0.3)
    models = tmp_path / "modeles"
    app.dependency_overrides[get_registry] = lambda: ModelRegistry(models)

    def stages():
        return client.get("/api/pipeline/status").json()["data"]["etapes"]

    assert stages() == {"collecte": "idle", "streaming": "idle", "sql": "idle", "mllib": "idle",
                        "application": "active", "decision": "idle"}      # aucun fichier officiel, rien d'écrit
    controller.data.raw.mkdir(parents=True)
    from tensift.ingestion.sources import RESOURCES
    for resource in RESOURCES:
        (controller.data.raw / resource.fichier).write_bytes(b"")
    assert stages()["collecte"] == "done"

    client.post("/api/streaming/start")
    out = controller.config.output_dir
    out.mkdir(parents=True)
    (out / "etat_flux.json").write_text(json.dumps({"dernier_micro_batch": 0, "micro_batchs_recus": 1,
                                                    "jours_dans_les_vues": 1, "dernier_jour": "2026-08-01"}))
    assert (stages()["streaming"], stages()["sql"]) == ("active", "active")
    client.post("/api/streaming/pause")
    assert (stages()["streaming"], stages()["sql"]) == ("paused", "done")
    client.post("/api/streaming/stop")
    assert (stages()["streaming"], stages()["sql"], stages()["mllib"], stages()["decision"]) == ("done", "done", "idle", "idle")

    (models / "v0001").mkdir(parents=True)                                 # un modèle enregistré
    (models / "v0001" / "metadata.json").write_text(json.dumps({"version": "v0001"}))
    assert (stages()["mllib"], stages()["decision"]) == ("done", "done")


# ---------- Synonyme du filtre des mesures ----------

def test_filtre_barrage_id_synonyme_de_barrage(results_dir):  # noqa: F811
    app.dependency_overrides[get_results] = lambda: StreamResults(results_dir)
    client = TestClient(app)
    by_alias = client.get("/api/mesures", params={"barrage_id": "lalla-takerkoust"}).json()["data"]["lignes"]
    by_name = client.get("/api/mesures", params={"barrage": "lalla-takerkoust"}).json()["data"]["lignes"]
    assert by_alias == by_name and {r["barrage_id"] for r in by_alias} == {"lalla-takerkoust"}
    assert client.get("/api/mesures", params={"barrage_id": "inconnu"}).status_code == 404
