"""M2 : découpage temporel, régression linéaire Spark MLlib, évaluation contre la référence naïve.

On vérifie le découpage (ordre, purge de l'horizon), l'absence de fuite de la période de test, le calcul exact
des métriques, le déterminisme, l'enregistrement du modèle, et le résultat réel documenté dans docs/.
"""

import json
import math
from pathlib import Path

import pytest

from tensift.clean import build_clean_table
from tensift.ingestion.spark_reader import read_raw_dataframe
from tensift.ml import (
    MODEL_PARAMS, build_feature_dataset, feature_names, load_model, predict, regression, save_model,
    temporal_split, train_and_evaluate,
)
from tensift.ml.training import NAIVE_TAUX, PRED_TAUX, PRED_VARIATION
from test_ml_features import LALLA, YACOUB, clean_table, day

RESULTS = Path(__file__).resolve().parents[2] / "docs" / "mllib_resultats.json"


def trends(n_days=40):
    """Deux barrages à tendance régulière : +1 point par jour et −0,5 point par jour (variation prévisible)."""
    return [(n, LALLA, 40.0 + n) for n in range(1, n_days + 1)] + [(n, YACOUB, 90.0 - 0.5 * n) for n in range(1, n_days + 1)]


# ---------- Découpage temporel ----------

def test_decoupage_temporel_ordonne_et_purge(spark):
    dataset, _ = build_feature_dataset(clean_table(spark, trends(40)))   # jours 8 à 39 exploitables : 32 jours
    train, test, split = temporal_split(dataset, 0.75)
    assert (split.test_start, split.test_end, split.test_days) == (day(32), day(39), 8)
    # Purge : le jour 31 (cible = jour 32, dans le test) est retiré de l'entraînement.
    assert (split.train_start, split.train_end, split.train_days) == (day(8), day(30), 23)
    assert max(r.date for r in train.collect()) < min(r.date for r in test.collect())
    assert max(r.date_cible for r in train.collect()) < split.test_start
    assert (split.train_rows, split.test_rows) == (46, 16)


def test_decoupage_impossible_refuse(spark):
    dataset, _ = build_feature_dataset(clean_table(spark, trends(10)))   # jours 8 et 9 seulement
    with pytest.raises(ValueError):
        temporal_split(dataset, 1.0)
    with pytest.raises(ValueError, match="pas assez"):
        temporal_split(dataset.where("date = '2026-08-08'"), 0.75)


# ---------- Modèle et prévisions ----------

def test_modele_apprend_la_variation_et_bat_la_reference_naive(spark):
    result = train_and_evaluate(clean_table(spark, trends(40)))
    rows = result.test_predictions.collect()
    for row in rows:
        assert row[PRED_TAUX] == pytest.approx(row.taux_pct + row[PRED_VARIATION])
        assert row[NAIVE_TAUX] == row.taux_pct
    metrics = result.test_metrics
    assert metrics["reference_naive"]["mae"] == pytest.approx(0.75)      # moyenne de |+1| et |−0,5|
    assert metrics["modele"]["mae"] < 0.05 and metrics["gain_rmse_pct"] > 90
    assert result.model.summary.numInstances == result.split.train_rows  # seules les lignes d'entraînement


def test_aucune_fuite_de_la_periode_de_test(spark):
    """Changer tous les taux de la période de test ne change pas le modèle appris."""
    base = train_and_evaluate(clean_table(spark, trends(40)))
    start = base.split.test_start
    changed = [(n, dam, taux * 2 if day(n) >= start else taux) for n, dam, taux in trends(40)]
    other = train_and_evaluate(clean_table(spark, changed))
    assert other.split == base.split
    assert other.model.coefficients.toArray().tolist() == base.model.coefficients.toArray().tolist()
    assert other.model.intercept == base.model.intercept


def test_metriques_calculees_exactement(spark):
    result = train_and_evaluate(clean_table(spark, trends(40)))
    rows = result.test_predictions.collect()

    def manual(column):
        errors = [r[column] - r.cible_taux_pct for r in rows]
        mean_label = sum(r.cible_taux_pct for r in rows) / len(rows)
        mean_var = sum(r.cible_variation_pts for r in rows) / len(rows)
        ss_taux = sum((r.cible_taux_pct - mean_label) ** 2 for r in rows)
        ss_var = sum((r.cible_variation_pts - mean_var) ** 2 for r in rows)
        res = sum(e * e for e in errors)
        return {"mae": sum(abs(e) for e in errors) / len(rows), "rmse": math.sqrt(res / len(rows)),
                "r2_taux": 1 - res / ss_taux, "r2_variation": 1 - res / ss_var}

    for name, column in (("modele", PRED_TAUX), ("reference_naive", NAIVE_TAUX)):
        for metric, value in manual(column).items():
            assert result.test_metrics[name][metric] == pytest.approx(value, rel=1e-9, abs=1e-12), (name, metric)
    assert set(result.test_metrics["par_barrage"]) == {LALLA, YACOUB}


def test_entrainement_deterministe(spark):
    first = train_and_evaluate(clean_table(spark, trends(40)))
    second = train_and_evaluate(clean_table(spark, trends(40)))
    assert first.report() == second.report()
    assert MODEL_PARAMS["solver"] == "normal"                            # solveur exact, sans tirage aléatoire


def test_rapport_complet(spark):
    report = train_and_evaluate(clean_table(spark, trends(40))).report()
    assert set(report) == {"horizon_jours", "modele", "decoupage", "features", "coefficients", "intercept",
                           "metriques_test", "metriques_entrainement"}
    assert list(report["coefficients"]) == feature_names()
    assert report["modele"]["cible_apprise"] == "cible_variation_pts"
    json.dumps(report)                                                   # sérialisable tel quel


def test_modele_enregistre_puis_relu(spark, tmp_path):
    result = train_and_evaluate(clean_table(spark, trends(40)))
    save_model(result, tmp_path / "modele")
    features, model = load_model(tmp_path / "modele")
    dataset, _ = build_feature_dataset(clean_table(spark, trends(40)))
    again = predict(model, features.transform(dataset.drop("features"))).orderBy("date", "barrage_id")
    expected = predict(result.model, dataset).orderBy("date", "barrage_id")
    assert [r[PRED_TAUX] for r in again.collect()] == [r[PRED_TAUX] for r in expected.collect()]


def test_estimateur_mllib(spark):
    estimator = regression()
    assert type(estimator).__name__ == "LinearRegression"
    assert (estimator.getLabelCol(), estimator.getFeaturesCol()) == ("cible_variation_pts", "features")


# ---------- Résultat réel ----------

def test_resultat_reel_identique_aux_resultats_documentes(spark, real_files):
    """Les chiffres publiés dans docs/mllib_resultats.json sont ceux que calcule le code sur les données officielles."""
    raw, _ = read_raw_dataframe(spark, real_files)
    report = train_and_evaluate(build_clean_table(raw)).report()
    split = report["decoupage"]
    assert (split["entrainement"]["du"], split["entrainement"]["au"], split["entrainement"]["lignes"]) == ("2026-08-08", "2026-10-30", 420)
    assert (split["test"]["du"], split["test"]["au"], split["test"]["lignes"]) == ("2026-11-01", "2026-11-29", 145)

    documented = json.loads(RESULTS.read_text("utf-8"))

    def close(a, b):
        if isinstance(a, dict):
            assert set(a) == set(b)
            for key in a:
                close(a[key], b[key])
        elif isinstance(a, float):
            assert a == pytest.approx(b, rel=1e-6, abs=1e-9)
        else:
            assert a == b

    close(report, documented)
    for metric in ("mae", "rmse"):
        assert all(math.isfinite(report["metriques_test"][name][metric]) for name in ("modele", "reference_naive"))
