"""Création de la session Spark partagée par tous les jobs.

L'import de PySpark est fait dans la fonction : l'API peut ainsi démarrer
(et répondre à /api/health) même si Spark n'est pas encore installé.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .config import settings

if TYPE_CHECKING:  # Uniquement pour l'autocomplétion, pas d'import à l'exécution.
    from pyspark.sql import SparkSession


def get_spark(app_suffix: str | None = None) -> "SparkSession":
    """Renvoie une session Spark configurée pour le projet.

    Args:
        app_suffix: nom court du job (ex. "collecte", "streaming"),
            ajouté au nom de l'application pour la retrouver dans l'interface Spark.
    """
    from pyspark.sql import SparkSession

    name = settings.spark_app_name if not app_suffix else f"{settings.spark_app_name}-{app_suffix}"

    return (
        SparkSession.builder.appName(name)
        .master(settings.spark_master)
        # Peu de données : on réduit le nombre de partitions de shuffle (200 par défaut).
        .config("spark.sql.shuffle.partitions", "8")
        # Dates manipulées sans décalage de fuseau horaire.
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
