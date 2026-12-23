"""M3 : registre versionné des modèles et service de prédiction (sans réentraînement)."""

import json
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from tensift.clean import build_clean_table
from tensift.ingestion.spark_reader import read_raw_dataframe
from tensift.ml import ModelNotFound, ModelRegistry, PredictionService, build_feature_table, predict, train_and_evaluate
from tensift.ml.training import PRED_TAUX
from test_ml_features import LALLA, YACOUB, clean_table, day
from test_ml_training import trends

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def trained(spark):
    """Deux modèles différents (tendances de 40 jours, puis tendances inversées)."""
    first = train_and_evaluate(clean_table(spark, trends(40)))
    reversed_trends = [(n, dam, 200 - taux) for n, dam, taux in trends(40)]
    second = train_and_evaluate(clean_table(spark, reversed_trends))
    return first, second


def readings(n_days=10, last=40):
    """Relevés « nouveaux » au format du service : les n derniers jours des deux tendances."""
    return [{"date": day(n).isoformat(), "barrage_id": dam, "taux_pct": taux}
            for n, dam, taux in trends(last) if n > last - n_days]


# ---------- Registre ----------

def test_registre_vide(tmp_path):
    registry = ModelRegistry(tmp_path / "modeles")
    assert (registry.versions(), registry.latest()) == ([], None)
    with pytest.raises(ModelNotFound, match="entrainer"):
        registry.resolve()


def test_versions_successives_jamais_ecrasees(spark, tmp_path, trained):
    registry = ModelRegistry(tmp_path / "modeles")
    when = datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc)
    assert registry.save(trained[0], created_at=when) == "v0001"
    first_files = sorted(p.relative_to(tmp_path) for p in (tmp_path / "modeles" / "v0001").rglob("*"))
    assert registry.save(trained[1]) == "v0002"
    assert registry.versions() == ["v0001", "v0002"] and registry.latest() == "v0002"
    assert sorted(p.relative_to(tmp_path) for p in (tmp_path / "modeles" / "v0001").rglob("*")) == first_files
    meta = registry.metadata("v0001")
    assert (meta["version"], meta["cree_le"]) == ("v0001", "2026-12-22T09:00:00Z")
    assert meta["metriques_test"] == json.loads(json.dumps(trained[0].report()["metriques_test"]))
    assert registry.metadata()["version"] == "v0002"                     # sans argument : la dernière


def test_restes_et_dossiers_etrangers_ignores(spark, tmp_path, trained):
    root = tmp_path / "modeles"
    registry = ModelRegistry(root)
    (root / ".tmp-v0001").mkdir(parents=True)                            # écriture interrompue
    (root / "v0005").mkdir()                                             # sans metadata.json : incomplète
    (root / "brouillon").mkdir()
    assert registry.versions() == []
    assert registry.save(trained[0]) == "v0001"
    assert not (root / ".tmp-v0001").exists()                           # reste effacé à l'écriture suivante
    for number in (9, 10):                                               # ordre numérique, pas alphabétique
        target = root / f"v{number:04d}"
        target.mkdir()
        (target / "metadata.json").write_text("{}")
    assert registry.versions() == ["v0001", "v0009", "v0010"]


def test_modele_relu_sans_reentrainement(spark, tmp_path, trained):
    registry = ModelRegistry(tmp_path / "modeles")
    registry.save(trained[0])
    loaded = registry.load()
    assert (loaded.version, loaded.horizon_days) == ("v0001", 1)
    table = build_feature_table(clean_table(spark, trends(40))).where("exploitable")
    original = predict(trained[0].model, trained[0].features.transform(table)).orderBy("date", "barrage_id")
    reloaded = predict(loaded.regression, loaded.features.transform(table)).orderBy("date", "barrage_id")
    assert [r[PRED_TAUX] for r in reloaded.collect()] == [r[PRED_TAUX] for r in original.collect()]
    with pytest.raises(ModelNotFound, match="inconnue"):
        registry.load("v0042")


def test_lecture_du_registre_sans_spark(spark, tmp_path, trained):
    registry = ModelRegistry(tmp_path / "modeles")
    registry.save(trained[0])
    code = (f"import sys; from tensift.ml.registry import ModelRegistry; r = ModelRegistry({str(registry.root)!r}); "
            "print(r.versions(), r.metadata()['version'], any(m.split('.')[0] == 'pyspark' for m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "['v0001'] v0001 False"


# ---------- Service de prédiction ----------

def test_prevision_identique_au_modele_applique_aux_features_de_m1(spark, tmp_path, trained):
    registry = ModelRegistry(tmp_path / "modeles")
    registry.save(trained[0])
    result = PredictionService(spark, registry).predict(readings())
    assert (result["version"], result["horizon_jours"], result["non_prevus"]) == ("v0001", 1, [])
    assert [f["barrage_id"] for f in result["previsions"]] == [LALLA, YACOUB]
    # Référence : features de M1 au dernier jour, puis modèle d'origine (non enregistré).
    table = build_feature_table(clean_table(spark, [(n, d, t) for n, d, t in trends(40) if n > 30]))
    expected = predict(trained[0].model, trained[0].features.transform(table.where(f"date = '{day(40)}'")))
    expected = {r.barrage_id: r[PRED_TAUX] for r in expected.collect()}
    for forecast in result["previsions"]:
        assert (forecast["date_base"], forecast["date_cible"]) == (day(40).isoformat(), day(41).isoformat())
        assert forecast["taux_prevu_pct"] == pytest.approx(expected[forecast["barrage_id"]])
        assert forecast["taux_prevu_pct"] == pytest.approx(forecast["taux_pct"] + forecast["variation_prevue_pts"])
        assert forecast["taux_naif_pct"] == forecast["taux_pct"]
    lalla = next(f for f in result["previsions"] if f["barrage_id"] == LALLA)
    assert lalla["variation_prevue_pts"] == pytest.approx(1.0, abs=0.05)  # tendance apprise : +1 point par jour


def test_historique_insuffisant_signale_jamais_estime(spark, tmp_path, trained):
    registry = ModelRegistry(tmp_path / "modeles")
    registry.save(trained[0])
    rows = readings(10)
    rows = [r for r in rows if not (r["barrage_id"] == YACOUB and r["date"] == day(36).isoformat())]   # trou
    result = PredictionService(spark, registry).predict(rows)
    assert [f["barrage_id"] for f in result["previsions"]] == [LALLA]
    [missing] = result["non_prevus"]
    assert missing["barrage_id"] == YACOUB and "8 jours consécutifs" in missing["raison"]
    assert day(33).isoformat() in missing["raison"] and day(40).isoformat() in missing["raison"]


@pytest.mark.parametrize("rows, message", [
    ([], "aucun relevé"),
    ([{"date": "2026-08-01", "barrage_id": "inconnu", "taux_pct": 50}], "barrage inconnu"),
    ([{"date": "2026-08-01", "barrage_id": LALLA, "taux_pct": float("nan")}], "nombre fini"),
    ([{"date": "01/08/2026", "barrage_id": LALLA, "taux_pct": 50}], "invalide"),
    ([{"barrage_id": LALLA, "taux_pct": 50}], "invalide"),
    ([{"date": "2026-08-01", "barrage_id": LALLA, "taux_pct": 50}] * 2, "en double"),
])
def test_releves_invalides_refuses(spark, tmp_path, trained, rows, message):
    registry = ModelRegistry(tmp_path / "modeles")
    registry.save(trained[0])
    with pytest.raises(ValueError, match=message):
        PredictionService(spark, registry).predict(rows)


def test_derniere_version_chargee_automatiquement(spark, tmp_path, trained, monkeypatch):
    registry = ModelRegistry(tmp_path / "modeles")
    registry.save(trained[0])
    loads = []
    original = registry.load
    monkeypatch.setattr(registry, "load", lambda version=None: loads.append(version) or original(version))
    service = PredictionService(spark, registry)
    first = service.predict(readings())
    service.predict(readings())                                          # même version : pas relue
    registry.save(trained[1])                                            # nouvelle version enregistrée
    second = service.predict(readings())
    assert (first["version"], second["version"]) == ("v0001", "v0002") and loads == ["v0001", "v0002"]
    assert second["previsions"][0]["taux_prevu_pct"] != first["previsions"][0]["taux_prevu_pct"]
    assert service.predict(readings(), "v0001")["previsions"] == first["previsions"]   # version explicite
    with pytest.raises(ModelNotFound):
        service.predict(readings(), "v0099")


def test_prevision_sur_les_donnees_officielles(spark, tmp_path, real_files):
    raw, _ = read_raw_dataframe(spark, real_files)
    clean = build_clean_table(raw)
    registry = ModelRegistry(tmp_path / "modeles")
    registry.save(train_and_evaluate(clean))
    rows = [r.asDict() for r in clean.where("statut <> 'rejete'").select("date", "barrage_id", "statut", "taux_pct").collect()]
    result = PredictionService(spark, registry).predict(rows)
    assert len(result["previsions"]) == 5 and result["non_prevus"] == []
    assert {(f["date_base"], f["date_cible"]) for f in result["previsions"]} == {("2026-11-30", "2026-12-01")}
    last = {(r["barrage_id"]): r["taux_pct"] for r in rows if r["date"] == date(2026, 11, 30)}
    assert all(f["taux_pct"] == last[f["barrage_id"]] for f in result["previsions"])
