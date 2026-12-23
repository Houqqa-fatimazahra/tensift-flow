"""M3 : service de prédiction, à partir du dernier modèle enregistré (sans réentraînement).

    nouveaux relevés (date, barrage, taux) ──features de M1──► mise en forme enregistrée ──régression enregistrée──►
    taux prévu au jour J + h, pour le dernier jour J de chaque barrage

Séparation des rôles :
  - les features sont calculées par le code de M1 (build_feature_table), exactement comme à l'entraînement ;
  - la mise en forme et la régression sont celles du modèle enregistré (registre versionné), jamais réentraînées ;
  - la dernière version est chargée automatiquement ; si une nouvelle version apparaît, elle est prise
    à la prédiction suivante.
Pour prévoir le jour J + h d'un barrage, il faut ses relevés des 8 jours consécutifs J − 7 à J (features sur
7 jours exacts, voir M1). Un barrage sans cet historique est signalé dans « non_prevus », jamais estimé.
"""

from __future__ import annotations

import math
import threading
from datetime import date, timedelta
from typing import TYPE_CHECKING

from pyspark.sql import functions as F

from ..barrages import BARRAGES_PAR_ID
from .features import NUMERIC_FEATURES, WINDOW_DAYS, build_feature_table
from .registry import LoadedModel, ModelRegistry
from .training import NAIVE_TAUX, PRED_TAUX, PRED_VARIATION, predict

if TYPE_CHECKING:
    from pyspark.sql import SparkSession

READING_SCHEMA = "date date, barrage_id string, statut string, taux_pct double"
MIN_HISTORY_DAYS = WINDOW_DAYS + 1      # J − 7 à J : 8 jours consécutifs


def _parse_readings(readings) -> list[tuple]:
    """Valide les relevés ({date, barrage_id, taux_pct[, statut]}) ; ValueError si l'un est inutilisable."""
    rows, seen = [], set()
    for i, reading in enumerate(readings):
        try:
            day = reading["date"] if isinstance(reading["date"], date) else date.fromisoformat(str(reading["date"]))
            dam, taux = reading["barrage_id"], float(reading["taux_pct"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"relevé n° {i + 1} invalide : date (AAAA-MM-JJ), barrage_id et taux_pct requis") from error
        if dam not in BARRAGES_PAR_ID:
            raise ValueError(f"relevé n° {i + 1} : barrage inconnu « {dam} »")
        if not math.isfinite(taux):
            raise ValueError(f"relevé n° {i + 1} : taux_pct doit être un nombre fini")
        if (day, dam) in seen:
            raise ValueError(f"relevé en double : {dam} le {day.isoformat()}")
        seen.add((day, dam))
        rows.append((day, dam, reading.get("statut") or "valide", taux))
    if not rows:
        raise ValueError("aucun relevé fourni")
    return rows


class PredictionService:
    """Prévisions à partir du registre de modèles ; une seule session Spark, modèles gardés en mémoire."""

    def __init__(self, spark: "SparkSession", registry: ModelRegistry):
        self.spark = spark
        self.registry = registry
        self._lock = threading.Lock()
        self._cache: dict[str, LoadedModel] = {}

    def model(self, version: str | None = None) -> LoadedModel:
        """Le modèle demandé, ou le dernier enregistré (relu depuis le disque une seule fois par version)."""
        with self._lock:
            name = self.registry.resolve(version)
            if name not in self._cache:
                self._cache[name] = self.registry.load(name)
            return self._cache[name]

    def predict(self, readings, version: str | None = None) -> dict:
        """Prévoit le taux au jour J + h pour le dernier jour J de chaque barrage présent dans les relevés.

        Returns:
            {"version", "horizon_jours", "previsions": [...], "non_prevus": [...]}, triés par barrage.
        """
        rows = _parse_readings(readings)
        model = self.model(version)
        horizon = model.horizon_days
        last_day = {}
        for day, dam, _, _ in rows:
            last_day[dam] = max(day, last_day.get(dam, day))

        table = build_feature_table(self.spark.createDataFrame(rows, READING_SCHEMA), horizon)
        bases = self.spark.createDataFrame(sorted((dam, day) for dam, day in last_day.items()),
                                           "barrage_id string, date date")
        candidates = table.join(bases, ["barrage_id", "date"])
        complete = F.lit(True)
        for column in NUMERIC_FEATURES:
            complete = complete & F.col(column).isNotNull()
        ready = candidates.where(complete)

        forecasts = []
        if ready.limit(1).count():
            scored = predict(model.regression, model.features.transform(ready)).orderBy("barrage_id").collect()
            forecasts = [{
                "barrage_id": r.barrage_id, "date_base": r.date.isoformat(),
                "date_cible": (r.date + timedelta(days=horizon)).isoformat(),
                "taux_pct": r.taux_pct, "variation_prevue_pts": r[PRED_VARIATION],
                "taux_prevu_pct": r[PRED_TAUX], "taux_naif_pct": r[NAIVE_TAUX],
            } for r in scored]
        predicted = {f["barrage_id"] for f in forecasts}
        missing = [{
            "barrage_id": dam, "date_base": day.isoformat(),
            "raison": f"historique insuffisant : {MIN_HISTORY_DAYS} jours consécutifs requis, du "
                      f"{(day - timedelta(days=MIN_HISTORY_DAYS - 1)).isoformat()} au {day.isoformat()}",
        } for dam, day in sorted(last_day.items()) if dam not in predicted]
        return {"version": model.version, "horizon_jours": horizon, "previsions": forecasts, "non_prevus": missing}
