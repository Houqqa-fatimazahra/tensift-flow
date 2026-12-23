"""L'API sert l'application web compilée (web/dist) : une seule adresse pour la démonstration hors ligne."""

import pytest
from fastapi.testclient import TestClient

from api.main import app


@pytest.fixture
def dist(tmp_path, monkeypatch):
    root = tmp_path / "dist"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text('<div id="root"></div>')
    (root / "assets" / "app.js").write_text("console.log(1)")
    (root / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("hors du dossier")
    monkeypatch.setenv("TENSIFT_WEB_DIST", str(root))
    return root


def test_fichiers_de_l_application_servis(dist):
    client = TestClient(app)
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/favicon.svg").headers["content-type"].startswith("image/svg")


@pytest.mark.parametrize("path", ["/", "/console", "/recit/streaming", "/inconnu.png"])
def test_routes_de_l_application_renvoient_index(dist, path):
    response = TestClient(app).get(path)
    assert response.status_code == 200 and response.text == '<div id="root"></div>'


def test_api_prioritaire_et_routes_api_inconnues_en_404(dist):
    client = TestClient(app)
    assert client.get("/api/health").json()["status"] == "ok"
    response = client.get("/api/inconnue")
    assert response.status_code == 404 and response.headers["content-type"] == "application/json"


def test_aucun_fichier_hors_du_dossier(dist):
    client = TestClient(app)
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
        assert "hors du dossier" not in client.get(path).text


def test_sans_application_compilee_404_explicite(tmp_path, monkeypatch):
    monkeypatch.setenv("TENSIFT_WEB_DIST", str(tmp_path / "absent"))
    response = TestClient(app).get("/console")
    assert response.status_code == 404 and "lancer.py preparer" in response.json()["detail"]
