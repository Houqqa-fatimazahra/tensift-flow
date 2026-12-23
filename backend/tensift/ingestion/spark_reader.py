"""Relevés bruts → DataFrame Spark.

Pourquoi la lecture Excel n'est pas faite par Spark lui-même :
Spark n'a pas de lecteur .xlsx intégré. Le connecteur tiers spark-excel lit une plage fixe de cellules,
alors que la plage change d'un mois à l'autre (A3, A4, B5…). Les quatre fichiers font 610 relevés :
on les lit en Python (openpyxl, mise en page détectée), puis on les confie à Spark avec un schéma fixe.
Toutes les étapes suivantes (table propre, Spark SQL, streaming, MLlib) travaillent sur ce DataFrame.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from .reader import read_workbooks

if TYPE_CHECKING:
    from pyspark.sql import DataFrame, SparkSession


def raw_schema():
    """Schéma des relevés bruts (identique pour les quatre mises en page)."""
    from pyspark.sql.types import ArrayType, DateType, DoubleType, IntegerType, StringType, StructField, StructType

    return StructType([
        StructField("fichier", StringType(), False),
        StructField("feuille", StringType(), False),
        StructField("date", DateType(), False),
        StructField("jour", IntegerType(), False),
        StructField("barrage_id", StringType(), False),
        StructField("barrage_nom_source", StringType(), False),
        StructField("capacite_mm3", DoubleType(), True),
        StructField("reserve_mm3", DoubleType(), True),
        StructField("taux_pct", DoubleType(), True),
        StructField("reserve_brut", StringType(), True),
        StructField("taux_brut", StringType(), True),
        StructField("cellule_reserve", StringType(), False),
        StructField("cellule_taux", StringType(), False),
        StructField("anomalies", ArrayType(StringType(), False), False),
    ])


def read_raw_dataframe(spark: "SparkSession", paths) -> tuple["DataFrame", list]:
    """Lit les classeurs et renvoie (DataFrame des relevés bruts, rapports de lecture)."""
    records, reports = read_workbooks([Path(p) for p in paths])
    rows = [
        (r.fichier, r.feuille, r.date, r.jour, r.barrage_id, r.barrage_nom_source, r.capacite_mm3,
         r.reserve_mm3, r.taux_pct, r.reserve_brut, r.taux_brut, r.cellule_reserve, r.cellule_taux,
         list(r.anomalies))
        for r in records
    ]
    return spark.createDataFrame(rows, schema=raw_schema()), reports
