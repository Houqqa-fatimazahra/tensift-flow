"""API du modèle MLlib (M3) : versions enregistrées et prédictions.

Tests unitaires : registre de fichiers de métadonnées et service de prédiction simulé (sans Spark), pour les
routes, les erreurs et l'enveloppe. Tests d'intégration : vrai service, vrai modèle enregistré.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api.model_routes as model_routes
from api.main import app
from api.results import StreamResults
from api.routes import get_results
from tensift.ml import ModelNotFound, ModelRegistry, train_and_evaluate
from test_ml_features import LALLA, YACOUB, clean_table, day
from test_ml_serving import readings
from test_ml_training import trends

BACKEND = Path(__file__).resolve().parents[1]


def metadata(version, rmse=1.0):
    return {"version": version, "cree_le": "2026-12-22T09:00:00Z", "horizon_jours": 1, "features": ["taux_pct"],
            "metriques_test": {"modele": {"mae": 0.5, "rmse": rmse}, "reference_naive": {"mae": 0.6, "rmse": 1.3}}}


def fake_registry(root, *versions):
    for version in versions:
        (root / version).mkdir(parents=True)
        (root / version / "metadata.json").write_text(json.dumps(metadata(version)))
    return ModelRegistry(root)


class FakeService:
    """Remplace le service de prédiction : aucune session Spark."""

    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def predict(self, rows, version=None):
        self.calls.append((rows, version))
        if self.error:
            raise self.error
        return self.result


FORECAST = {"version": "v0002", "horizon_jours": 1, "non_prevus": [], "previsions": [
    {"barrage_id": LALLA, "date_base": "2026-11-30", "date_cible": "2026-12-01", "taux_pct": 73.0,
     "variation_prevue_pts": -0.2, "taux_prevu_pct": 72.8, "taux_naif_pct": 73.0}]}


@pytest.fixture
def client(tmp_path, monkeypatch):
    registry = fake_registry(tmp_path / "modeles", "v0001", "v0002")
    app.dependency_overrides[model_routes.get_registry] = lambda: registry
    app.dependency_overrides[get_results] = lambda: StreamResults(tmp_path / "flux", retries=0)
    service = FakeService(FORECAST)
    monkeypatch.setattr(model_routes, "get_prediction_service", lambda _registry: service)
    yield TestClient(app), service, tmp_path
    app.dependency_overrides.clear()


# ---------- Versions (sans Spark) ----------

def test_derniere_version(client):
    c, _, _ = client
    body = c.get("/api/modele").json()
    assert body["data"] == metadata("v0002")
    assert (body["meta"]["source"], body["meta"]["kind"], body["meta"]["modele"]) == ("spark", "real", "v0002")


def test_liste_et_detail_des_versions(client):
    c, _, _ = client
    data = c.get("/api/modele/versions").json()["data"]
    assert [v["version"] for v in data["versions"]] == ["v0001", "v0002"] and data["derniere"] == "v0002"
    assert data["versions"][0] == {"version": "v0001", "cree_le": "2026-12-22T09:00:00Z", "horizon_jours": 1,
                                   "rmse_modele": 1.0, "rmse_reference_naive": 1.3, "mae_modele": 0.5,
                                   "mae_reference_naive": 0.6}
    assert c.get("/api/modele/versions/v0001").json()["data"]["version"] == "v0001"
    assert c.get("/api/modele/versions/v0042").status_code == 404


def test_aucun_modele_503_sans_demarrer_spark(tmp_path, monkeypatch):
    app.dependency_overrides[model_routes.get_registry] = lambda: ModelRegistry(tmp_path / "vide")
    monkeypatch.setattr(model_routes, "get_prediction_service", lambda _r: pytest.fail("Spark démarré"))
    try:
        c = TestClient(app)
        for response in (c.get("/api/modele"), c.post("/api/modele/predictions", json={"releves": readings()})):
            assert response.status_code == 503 and "entrainer" in response.json()["detail"]
        assert c.get("/api/modele/versions").json()["data"] == {"versions": [], "derniere": None}
    finally:
        app.dependency_overrides.clear()


def test_routes_du_modele_sans_spark():
    code = ("import sys; from fastapi.testclient import TestClient; from api.main import app; c = TestClient(app); "
            "codes = [c.get('/api/modele/versions').status_code]; "
            "print(codes, any(m.split('.')[0] == 'pyspark' for m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), capture_output=True, text=True, check=True)
    assert out.stdout.strip().splitlines()[-1] == "[200] False"


# ---------- Prédictions (service simulé) ----------

def test_prediction_sur_releves_fournis(client):
    c, service, _ = client
    response = c.post("/api/modele/predictions", json={"releves": readings(), "version": "v0002"})
    assert response.status_code == 200
    body = response.json()
    assert body["data"] == FORECAST
    assert (body["meta"]["kind"], body["meta"]["modele"], body["meta"]["origine"]) == ("prediction", "v0002", "requete")
    rows, version = service.calls[0]
    assert version == "v0002" and len(rows) == len(readings())
    assert rows[0] == {"date": __import__("datetime").date.fromisoformat(readings()[0]["date"]),
                       "barrage_id": readings()[0]["barrage_id"], "taux_pct": readings()[0]["taux_pct"]}


def test_prediction_sur_les_releves_du_flux(client):
    c, service, root = client
    assert c.post("/api/modele/predictions", json={}).status_code == 503          # le flux n'a rien écrit
    flux = root / "flux"
    (flux / "vues").mkdir(parents=True)
    (flux / "etat_flux.json").write_text(json.dumps({"dernier_micro_batch": 0}))
    (flux / "vues" / "etat_journalier_barrages.json").write_text(json.dumps([
        {"date": "2026-08-01", "barrage_id": LALLA, "taux_pct": 75.0, "statut": "valide", "reserve_mm3": 38.1}]))
    response = c.post("/api/modele/predictions")                                    # sans corps
    assert response.status_code == 200 and response.json()["meta"]["origine"] == "flux"
    assert service.calls[-1][0] == [{"date": "2026-08-01", "barrage_id": LALLA, "taux_pct": 75.0, "statut": "valide"}]


@pytest.mark.parametrize("body", [
    {"releves": [{"date": "31/11/2026", "barrage_id": LALLA, "taux_pct": 70}]},
    {"releves": [{"date": "2026-11-30", "barrage_id": LALLA, "taux_pct": "beaucoup"}]},
    {"releves": [{"date": "2026-11-30", "taux_pct": 70}]},
    {"releves": []},
])
def test_corps_invalide_422(client, body):
    c, _, _ = client
    assert c.post("/api/modele/predictions", json=body).status_code == 422


def test_erreurs_du_service_traduites(client):
    c, service, _ = client
    service.error = ValueError("relevé n° 1 : barrage inconnu « x »")
    response = c.post("/api/modele/predictions", json={"releves": readings()})
    assert response.status_code == 422 and "barrage inconnu" in response.json()["detail"]
    service.error = ModelNotFound("version de modèle inconnue : v0002")
    assert c.post("/api/modele/predictions", json={"releves": readings()}).status_code == 404
    assert c.post("/api/modele/predictions", json={"releves": readings(), "version": "v0099"}).status_code == 404
    service.error, service.result = None, {**FORECAST, "previsions": [],
                                           "non_prevus": [{"barrage_id": LALLA, "date_base": "2026-11-30",
                                                           "raison": "historique insuffisant"}]}
    response = c.post("/api/modele/predictions", json={"releves": readings()})
    assert response.status_code == 422 and "historique insuffisant" in response.json()["detail"]


# ---------- Intégration : vrai service, vrai modèle ----------

@pytest.fixture
def real_model(spark, tmp_path):
    registry = ModelRegistry(tmp_path / "modeles")
    registry.save(train_and_evaluate(clean_table(spark, trends(40))))
    app.dependency_overrides[model_routes.get_registry] = lambda: registry
    app.dependency_overrides[get_results] = lambda: StreamResults(tmp_path / "flux", retries=0)
    model_routes._service = None
    yield TestClient(app), registry
    model_routes._service = None            # la session Spark est partagée avec les autres tests : pas d'arrêt
    app.dependency_overrides.clear()


def test_integration_prediction_avec_le_vrai_modele(real_model):
    c, registry = real_model
    response = c.post("/api/modele/predictions", json={"releves": readings()})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["version"] == "v0001" and [f["barrage_id"] for f in data["previsions"]] == [LALLA, YACOUB]
    lalla = data["previsions"][0]
    assert (lalla["date_base"], lalla["date_cible"]) == (day(40).isoformat(), day(41).isoformat())
    assert lalla["variation_prevue_pts"] == pytest.approx(1.0, abs=0.05)
    assert model_routes._service.registry.root == registry.root


def test_integration_nouvelle_version_prise_sans_redemarrer(spark, real_model):
    c, registry = real_model
    first = c.post("/api/modele/predictions", json={"releves": readings()}).json()["data"]
    registry.save(train_and_evaluate(clean_table(spark, [(n, d, 200 - t) for n, d, t in trends(40)])))
    second = c.post("/api/modele/predictions", json={"releves": readings()}).json()["data"]
    assert (first["version"], second["version"]) == ("v0001", "v0002")
    assert c.get("/api/modele").json()["data"]["version"] == "v0002"


def test_integration_historique_insuffisant_422(real_model):
    c, _ = real_model
    response = c.post("/api/modele/predictions", json={"releves": readings(3)})
    assert response.status_code == 422 and "8 jours consécutifs" in response.json()["detail"]
