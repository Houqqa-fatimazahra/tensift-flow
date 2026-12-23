"""M2 : entraînement et évaluation d'un premier modèle de régression Spark MLlib.

    table propre ──M1──► jeu de features ──découpage temporel──► entraînement (début) │ test (fin)
                                                                   LinearRegression     évaluation :
                                                                                        modèle vs « demain = aujourd'hui »

Choix fixés AVANT de regarder les résultats (aucun réglage sur la période de test) :
  - découpage temporel : les TRAIN_FRACTION premiers jours (75 %) pour l'entraînement, les suivants pour le test ;
    jamais de tirage au hasard (jours voisins et barrages d'un même jour sont corrélés). Purge : une ligne
    d'entraînement dont la date cible (J + h) tombe dans la période de test est retirée, sinon sa cible
    révélerait un taux de la période de test ;
  - modèle : LinearRegression, paramètres fixes (MODEL_PARAMS), solveur « normal » (exact, déterministe) ;
  - le modèle apprend la VARIATION du taux entre J et J + h (cible_variation_pts) ; le taux prévu vaut
    taux(J) + variation prévue. La référence naïve correspond donc à une variation prévue nulle, et la
    régularisation ne peut pas éloigner le modèle de cette persistance ;
  - métriques (RegressionEvaluator), en points de taux : MAE, RMSE, R² sur le taux et R² sur la variation.
    Le R² sur le taux est toujours proche de 1 (il mesure surtout les écarts entre barrages) : il ne suffit pas
    à juger un modèle ; la comparaison à la référence naïve, si.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING

from pyspark.ml.evaluation import RegressionEvaluator
from pyspark.ml.regression import LinearRegression, LinearRegressionModel
from pyspark.sql import functions as F

from .features import DEFAULT_HORIZON_DAYS, FEATURES_COL, LABEL_COL, build_feature_dataset, feature_names

if TYPE_CHECKING:
    from pyspark.ml import PipelineModel
    from pyspark.sql import DataFrame

TRAIN_FRACTION = 0.75
TRAINING_LABEL = "cible_variation_pts"
PRED_VARIATION = "prediction_variation_pts"
PRED_TAUX = "prediction_taux_pct"
NAIVE_TAUX = "prediction_naive_taux_pct"
MODEL_PARAMS = {"regParam": 0.01, "elasticNetParam": 0.0, "standardization": True, "fitIntercept": True,
                "solver": "normal", "maxIter": 100}
MIN_DAYS_PER_PART = 1


@dataclass(frozen=True)
class TemporalSplit:
    """Découpage temporel : toutes les dates d'entraînement précèdent toutes les dates de test."""

    train_start: date
    train_end: date
    test_start: date
    test_end: date
    train_days: int
    test_days: int
    train_rows: int
    test_rows: int

    def to_dict(self) -> dict:
        return {"entrainement": {"du": self.train_start.isoformat(), "au": self.train_end.isoformat(),
                                 "jours": self.train_days, "lignes": self.train_rows},
                "test": {"du": self.test_start.isoformat(), "au": self.test_end.isoformat(),
                         "jours": self.test_days, "lignes": self.test_rows}}


def temporal_split(dataset: "DataFrame", train_fraction: float = TRAIN_FRACTION):
    """Coupe le jeu de données par date : les premiers jours pour l'entraînement, les suivants pour le test.

    Returns:
        (train, test, TemporalSplit)
    """
    if not 0 < train_fraction < 1:
        raise ValueError("train_fraction doit être strictement entre 0 et 1")
    days = sorted(row.date for row in dataset.select("date").distinct().collect())
    cut = int(len(days) * train_fraction)
    if cut < MIN_DAYS_PER_PART or len(days) - cut < MIN_DAYS_PER_PART:
        raise ValueError(f"pas assez de jours pour un découpage temporel ({len(days)} jour(s))")
    test_start = days[cut]
    # Purge : la cible d'une ligne d'entraînement doit précéder la période de test.
    train = dataset.where(F.col("date_cible") < F.lit(test_start))
    test = dataset.where(F.col("date") >= F.lit(test_start))
    train_days = sorted(row.date for row in train.select("date").distinct().collect())
    if len(train_days) < MIN_DAYS_PER_PART:
        raise ValueError("pas assez de jours d'entraînement après la purge de l'horizon")
    split = TemporalSplit(train_days[0], train_days[-1], test_start, days[-1], len(train_days), len(days) - cut,
                          train.count(), test.count())
    return train, test, split


def regression() -> LinearRegression:
    """L'estimateur MLlib, avec ses paramètres fixes."""
    return LinearRegression(featuresCol=FEATURES_COL, labelCol=TRAINING_LABEL, predictionCol=PRED_VARIATION,
                            **MODEL_PARAMS)


def predict(model: LinearRegressionModel, dataset: "DataFrame") -> "DataFrame":
    """Ajoute la variation prévue, le taux prévu (taux(J) + variation) et la prévision naïve (taux(J))."""
    return (model.transform(dataset)
            .withColumn(PRED_TAUX, F.col("taux_pct") + F.col(PRED_VARIATION))
            .withColumn(NAIVE_TAUX, F.col("taux_pct")))


def _metrics(predictions: "DataFrame", taux_col: str) -> dict:
    """MAE, RMSE, R² (taux) et R² (variation) d'une colonne de taux prévu, contre cible_taux_pct."""
    def evaluate(label, prediction, metric):
        return RegressionEvaluator(labelCol=label, predictionCol=prediction, metricName=metric).evaluate(predictions)

    with_variation = predictions.withColumn("_variation_prevue", F.col(taux_col) - F.col("taux_pct"))
    r2_variation = RegressionEvaluator(labelCol=TRAINING_LABEL, predictionCol="_variation_prevue",
                                       metricName="r2").evaluate(with_variation)
    return {"mae": evaluate(LABEL_COL, taux_col, "mae"), "rmse": evaluate(LABEL_COL, taux_col, "rmse"),
            "r2_taux": evaluate(LABEL_COL, taux_col, "r2"), "r2_variation": r2_variation}


def evaluate(predictions: "DataFrame") -> dict:
    """Métriques du modèle et de la référence naïve, globales et par barrage, et gain de RMSE du modèle."""
    model, naive = _metrics(predictions, PRED_TAUX), _metrics(predictions, NAIVE_TAUX)
    per_dam = {}
    for dam in sorted(r.barrage_id for r in predictions.select("barrage_id").distinct().collect()):
        part = predictions.where(F.col("barrage_id") == dam)
        per_dam[dam] = {"modele": _metrics(part, PRED_TAUX), "reference_naive": _metrics(part, NAIVE_TAUX)}
    return {"modele": model, "reference_naive": naive,
            "gain_rmse_pct": 100 * (1 - model["rmse"] / naive["rmse"]) if naive["rmse"] else None,
            "par_barrage": per_dam}


@dataclass
class TrainingResult:
    """Tout ce que produit M2 : découpage, modèle, prévisions de test, métriques."""

    horizon_days: int
    split: TemporalSplit
    features: "PipelineModel"
    model: LinearRegressionModel
    test_predictions: "DataFrame"
    test_metrics: dict
    train_metrics: dict
    extra: dict = field(default_factory=dict)

    def report(self) -> dict:
        names = feature_names()
        return {
            "horizon_jours": self.horizon_days,
            "modele": {"type": "LinearRegression (Spark MLlib)", "parametres": dict(MODEL_PARAMS),
                       "cible_apprise": TRAINING_LABEL, "cible_evaluee": LABEL_COL},
            "decoupage": {"methode": f"temporel : {int(TRAIN_FRACTION * 100)} % des premiers jours pour l'entraînement, "
                                    "lignes dont la date cible tombe dans la période de test retirées (purge)",
                          **self.split.to_dict()},
            "features": names,
            "coefficients": dict(zip(names, self.model.coefficients.toArray().tolist())),
            "intercept": self.model.intercept,
            "metriques_test": self.test_metrics,
            "metriques_entrainement": self.train_metrics,
        }


def train_and_evaluate(clean: "DataFrame", horizon_days: int = DEFAULT_HORIZON_DAYS,
                       train_fraction: float = TRAIN_FRACTION) -> TrainingResult:
    """M1 (features) → découpage temporel → entraînement sur le début → évaluation sur la fin."""
    dataset, features = build_feature_dataset(clean, horizon_days)
    train, test, split = temporal_split(dataset.cache(), train_fraction)
    model = regression().fit(train)
    test_predictions = predict(model, test).orderBy("date", "barrage_id")
    return TrainingResult(horizon_days, split, features, model, test_predictions,
                          evaluate(test_predictions), evaluate(predict(model, train)))


def save_model(result: TrainingResult, directory) -> None:
    """Enregistre la mise en forme (PipelineModel de M1) et le modèle de régression.

    Utilisé par le registre versionné (registry.py), qui ajoute les métadonnées et le numéro de version.
    """
    from pathlib import Path

    directory = Path(directory)
    result.features.write().overwrite().save(str(directory / "mise_en_forme"))
    result.model.write().overwrite().save(str(directory / "regression"))


def load_model(directory):
    """Relit ce qu'a écrit save_model : (PipelineModel de mise en forme, LinearRegressionModel)."""
    from pathlib import Path

    from pyspark.ml import PipelineModel

    directory = Path(directory)
    return PipelineModel.load(str(directory / "mise_en_forme")), LinearRegressionModel.load(str(directory / "regression"))
