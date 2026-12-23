"""Stockage de la table propre (Parquet) et exposition à Spark SQL."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from .schema import CLEAN_SCHEMA

if TYPE_CHECKING:
    from pyspark.sql import DataFrame, SparkSession

# Nom de la vue temporaire interrogée par les requêtes Spark SQL de l'étape suivante
CLEAN_VIEW = "releves_propres"


def write_clean_table(clean: "DataFrame", path: Path | str) -> None:
    """Écrit la table en Parquet, partitionnée par mois (remplace la version précédente)."""
    clean.write.mode("overwrite").partitionBy("annee", "mois").parquet(str(path))


def read_clean_table(spark: "SparkSession", path: Path | str) -> "DataFrame":
    """Relit la table en imposant le schéma (Parquet ne garde pas la nullabilité ni l'ordre des colonnes)."""
    frame = spark.read.parquet(str(path))
    return spark.createDataFrame(frame.select(*CLEAN_SCHEMA.fieldNames()).rdd, CLEAN_SCHEMA)


def register_view(clean: "DataFrame") -> str:
    """Rend la table interrogeable en SQL : SELECT … FROM releves_propres."""
    clean.createOrReplaceTempView(CLEAN_VIEW)
    return CLEAN_VIEW
