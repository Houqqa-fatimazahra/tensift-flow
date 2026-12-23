"""Routes au format des écrans MLlib et Décision : /api/mllib/modele, /api/mllib/previsions, /api/decisions."""

import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

import api.mllib_routes as mllib_routes
import api.model_routes as model_routes
from api.main import app
from api.results import StreamResults
from api.routes import get_results
from tensift.ml import ModelRegistry, PredictionService, train_and_evaluate
from test_ml_features import LALLA, YACOUB, clean_table, day
from test_ml_training import trends


def reset():
    model_routes._service = None
    model_routes._warmup.update(thread=None, error=None, root=None)
    mllib_routes._forecast_cache.update(key=None, value=None)


@pytest.fixture(autouse=True)
def clean_state():
    reset()
    yield
    reset()
    app.dependency_overrides.clear()


def write_flow(root, rows, batch=0):
    """Ce qu'écrit R1 : etat_flux.json et la vue etat_journalier_barrages (colonnes utilisées ici)."""
    (root / "vues").mkdir(parents=True, exist_ok=True)
    (root / "etat_flux.json").write_text(json.dumps({"dernier_micro_batch": batch}))
    (root / "vues" / "etat_journalier_barrages.json").write_text(json.dumps(rows))


def flow_rows(days=10, last=40):
    return [{"date": day(n).isoformat(), "barrage_id": dam, "taux_pct": taux, "statut": "valide"}
            for n, dam, taux in trends(last) if n > last - days]


def metadata(version="v0003"):
    return {"version": version, "cree_le": "2026-12-22T09:00:00Z", "horizon_jours": 1,
            "decoupage": {"methode": "temporel"},
            "metriques_test": {"modele": {"mae": 0.5, "rmse": 1.2, "r2_taux": 0.98, "r2_variation": 0.16},
                               "reference_naive": {"mae": 0.56, "rmse": 1.35, "r2_taux": 0.97, "r2_variation": -0.04}}}


def fake_registry(root, *versions):
    for version in versions:
        (root / version).mkdir(parents=True)
        (root / version / "metadata.json").write_text(json.dumps(metadata(version)))
    return ModelRegistry(root)


class FakeService:
    def __init__(self, result):
        self.result, self.calls = result, 0

    def predict(self, rows, version=None):
        self.calls += 1
        return self.result


FORECAST = {"version": "v0003", "horizon_jours": 1, "non_prevus": [], "previsions": [
    {"barrage_id": LALLA, "date_base": day(40).isoformat(), "date_cible": day(41).isoformat(), "taux_pct": 80.0,
     "variation_prevue_pts": 1.0, "taux_prevu_pct": 81.0, "taux_naif_pct": 80.0},
    {"barrage_id": YACOUB, "date_base": day(40).isoformat(), "date_cible": day(41).isoformat(), "taux_pct": 70.0,
     "variation_prevue_pts": -0.5, "taux_prevu_pct": 69.5, "taux_naif_pct": 70.0}]}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    def make(versions=("v0003",), forecast=FORECAST):
        registry = fake_registry(tmp_path / "modeles", *versions)
        app.dependency_overrides[model_routes.get_registry] = lambda: registry
        app.dependency_overrides[get_results] = lambda: StreamResults(tmp_path / "flux", retries=0)
        service = FakeService(forecast)
        monkeypatch.setattr(mllib_routes, "prediction_service_ready", lambda _r: service)
        return TestClient(app), service, tmp_path / "flux"
    return make


# ---------- /api/mllib/modele ----------

def test_modele_sans_modele_enregistre(setup):
    client, _, _ = setup(versions=())
    data = client.get("/api/mllib/modele").json()["data"]
    assert data == {"entraine": False, "modele_retenu": None, "horizon_jours": None, "entraine_le": None,
                    "metriques": {"rmse": None, "mae": None, "r2": None},
                    "reference_naive": {"rmse": None, "mae": None, "r2": None}}


def test_modele_enregistre_au_format_de_l_ecran(setup):
    client, _, _ = setup()
    body = client.get("/api/mllib/modele").json()
    data = body["data"]
    assert (data["entraine"], data["modele_retenu"], data["horizon_jours"], data["entraine_le"]) == (
        True, "LinearRegression", 1, "2026-12-22T09:00:00Z")
    assert data["metriques"] == {"rmse": 1.2, "mae": 0.5, "r2": 0.16}                # R² de la variation
    assert data["reference_naive"] == {"rmse": 1.35, "mae": 0.56, "r2": -0.04}
    assert (body["meta"]["kind"], body["meta"]["modele"]) == ("real", "v0003")


# ---------- /api/mllib/previsions ----------

def test_previsions_du_dernier_modele_sur_les_releves_du_flux(setup):
    client, service, flux = setup()
    write_flow(flux, flow_rows())
    body = client.get("/api/mllib/previsions").json()
    assert body["meta"]["kind"] == "prediction" and body["meta"]["modele"] == "v0003"
    assert body["data"]["lignes"] == [
        {"date_reference": day(40).isoformat(), "barrage_id": LALLA, "horizon_j": 1, "date_prevue": day(41).isoformat(),
         "taux_actuel_pct": 80.0, "taux_prevu_pct": 81.0, "modele": "v0003"},
        {"date_reference": day(40).isoformat(), "barrage_id": YACOUB, "horizon_j": 1, "date_prevue": day(41).isoformat(),
         "taux_actuel_pct": 70.0, "taux_prevu_pct": 69.5, "modele": "v0003"}]


def test_previsions_vides_sans_flux(setup):
    client, service, _ = setup()
    assert client.get("/api/mllib/previsions").json()["data"]["lignes"] == [] and service.calls == 0


def test_previsions_vides_sans_modele(tmp_path, setup):
    client, service, flux = setup(versions=())
    write_flow(flux, flow_rows())
    assert client.get("/api/mllib/previsions").json()["data"]["lignes"] == [] and service.calls == 0


def test_previsions_gardees_tant_que_modele_et_flux_ne_changent_pas(setup):
    client, service, flux = setup()
    write_flow(flux, flow_rows(), batch=4)
    client.get("/api/mllib/previsions")
    client.get("/api/decisions")
    assert service.calls == 1
    time.sleep(1.1)                                                # date d'écriture différente
    write_flow(flux, flow_rows(), batch=5)                         # nouveau micro-batch
    client.get("/api/mllib/previsions")
    assert service.calls == 2


def test_demarrage_du_service_en_cours_503(setup, monkeypatch):
    client, _, flux = setup()
    write_flow(flux, flow_rows())

    def starting(_registry):
        raise model_routes.ServiceStarting("démarrage du service de prédiction (Spark) en cours : réessayer")

    monkeypatch.setattr(mllib_routes, "prediction_service_ready", starting)
    for path in ("/api/mllib/previsions", "/api/decisions"):
        response = client.get(path)
        assert response.status_code == 503 and "en cours" in response.json()["detail"]


# ---------- /api/decisions ----------

def test_decisions_taux_reels_prevision_et_seuils_du_scenario(setup):
    client, _, flux = setup()
    write_flow(flux, flow_rows())
    body = client.get("/api/decisions").json()
    data = body["data"]
    assert (data["nature_observations"], data["nature_previsions"], data["horizon"]) == ("real", "prediction", ["J+1"])
    assert data["seuils_officiels"] == {"vigilance": None, "alerte": None, "source": None}
    assert data["seuils_scenario"] == {"vigilance": 50.0, "alerte": 30.0}
    by_id = {b["id"]: b for b in data["barrages"]}
    assert set(by_id) == {LALLA, YACOUB}
    assert (by_id[LALLA]["nom"], by_id[LALLA]["taux_actuel"], by_id[LALLA]["taux_prevus"]) == ("Lalla Takerkoust", 80.0, [81.0])
    assert by_id[YACOUB]["taux_actuel"] == 70.0                    # dernier jour du flux : 90 − 0,5 × 40
    assert data["date_observation"] == day(40).isoformat()
    assert all(len(b["taux_prevus"]) == len(data["horizon"]) for b in data["barrages"])   # règle du contrat


def test_decisions_sans_prevision_complete_seulement_les_taux_actuels(setup):
    partial = {**FORECAST, "previsions": FORECAST["previsions"][:1],
               "non_prevus": [{"barrage_id": YACOUB, "date_base": day(40).isoformat(), "raison": "historique"}]}
    client, _, flux = setup(forecast=partial)
    write_flow(flux, flow_rows())
    data = client.get("/api/decisions").json()["data"]
    assert data["horizon"] == [] and all(b["taux_prevus"] == [] for b in data["barrages"])
    assert {b["id"]: b["taux_actuel"] for b in data["barrages"]} == {LALLA: 80.0, YACOUB: 70.0}


def test_decisions_sans_flux_aucun_barrage(setup):
    client, _, _ = setup()
    data = client.get("/api/decisions").json()["data"]
    assert (data["barrages"], data["horizon"]) == ([], [])


# ---------- Démarrage du service en arrière-plan ----------

def test_service_demarre_en_arriere_plan(tmp_path, monkeypatch):
    registry = ModelRegistry(tmp_path / "modeles")
    release = threading.Event()

    class Slow:
        registry = None
        _cache = {}

        def model(self):
            release.wait(5)
            self._cache["v0001"] = object()

    slow = Slow()
    slow.registry = registry
    monkeypatch.setattr(model_routes, "get_prediction_service", lambda _r: slow)
    with pytest.raises(model_routes.ServiceStarting, match="en cours"):
        model_routes.prediction_service_ready(registry, wait=0.1)
    release.set()
    model_routes._warmup["thread"].join(5)
    assert model_routes.prediction_service_ready(registry, wait=1) is slow


def test_echec_du_demarrage_signale_puis_retente(tmp_path, monkeypatch):
    registry = ModelRegistry(tmp_path / "modeles")
    attempts = []

    def failing(_r):
        attempts.append(1)
        raise RuntimeError("Java introuvable")

    monkeypatch.setattr(model_routes, "get_prediction_service", failing)
    with pytest.raises(model_routes.ServiceStarting, match="Java introuvable"):
        model_routes.prediction_service_ready(registry, wait=2)
    with pytest.raises(model_routes.ServiceStarting, match="Java introuvable"):
        model_routes.prediction_service_ready(registry, wait=2)
    assert len(attempts) == 2                                       # nouvelle tentative à l'appel suivant


# ---------- Intégration : vrai modèle, vrai service ----------

def test_integration_vrai_modele(spark, tmp_path):
    registry = ModelRegistry(tmp_path / "modeles")
    registry.save(train_and_evaluate(clean_table(spark, trends(40))))
    write_flow(tmp_path / "flux", flow_rows())
    app.dependency_overrides[model_routes.get_registry] = lambda: registry
    app.dependency_overrides[get_results] = lambda: StreamResults(tmp_path / "flux", retries=0)
    model_routes._service = PredictionService(spark, registry)      # session partagée avec les autres tests
    client = TestClient(app)

    lines = client.get("/api/mllib/previsions").json()["data"]["lignes"]
    expected = PredictionService(spark, registry).predict(flow_rows())["previsions"]
    assert [(l["barrage_id"], l["taux_prevu_pct"]) for l in lines] == [(f["barrage_id"], f["taux_prevu_pct"]) for f in expected]
    assert lines[0]["taux_prevu_pct"] == pytest.approx(81.0, abs=0.05)   # Lalla : 80 % + 1 point appris
    data = client.get("/api/decisions").json()["data"]
    assert data["horizon"] == ["J+1"] and len(data["barrages"]) == 2
    assert client.get("/api/mllib/modele").json()["data"]["entraine"] is True
