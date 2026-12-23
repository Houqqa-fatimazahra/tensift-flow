import io
import json

import pytest

from tensift.ingestion.download import DownloadError, download_all, sha256
from tensift.ingestion.sources import RESOURCES


class FakeResponse(io.BytesIO):
    def __init__(self, content: bytes, status: int = 200):
        super().__init__(content)
        self.status = status
        self.headers = {"Last-Modified": "Wed, 09 Dec 2026 12:49:00 GMT"}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def test_telechargement_et_manifeste(tmp_path):
    calls = []

    def opener(request, timeout):
        calls.append(request.full_url)
        return FakeResponse(b"PK\x03\x04" + request.full_url.encode())

    entries = download_all(tmp_path, opener=opener)
    assert len(calls) == 4 and len(entries) == 4
    manifest = json.loads((tmp_path / "manifest.json").read_text("utf-8"))
    assert manifest["licence"] == "ODbL"
    first = manifest["fichiers"][0]
    assert first["sha256"] == sha256(tmp_path / RESOURCES[0].fichier)
    assert not list(tmp_path.glob("*.part"))

    download_all(tmp_path, opener=opener)  # fichiers présents : rien n'est retéléchargé
    assert len(calls) == 4


def test_page_html_refusee(tmp_path):
    def opener(request, timeout):
        return FakeResponse(b"<html>Erreur</html>")

    with pytest.raises(DownloadError, match="pas un classeur Excel"):
        download_all(tmp_path, opener=opener)
    assert not list(tmp_path.glob("*.xlsx"))


def test_erreur_reseau_explicite(tmp_path):
    def opener(request, timeout):
        raise TimeoutError("délai dépassé")

    with pytest.raises(DownloadError, match="téléchargement impossible"):
        download_all(tmp_path, opener=opener)
