"""Source du flux : le dossier d'arrivée.

Format d'un fichier déposé :
  - nom : releves_AAAA-MM-JJ.jsonl (un fichier par jour de relevés) ;
  - contenu : JSON Lines, une ligne par relevé brut, avec exactement les colonnes des relevés bruts
    de la phase 1 (ingestion.spark_reader.raw_schema). Le flux et le traitement par lots partagent
    donc le même contrat : les règles de la table propre pourront s'appliquer sans conversion.

Contrat de dépôt (à respecter par tout producteur de fichiers, dont le futur rejoueur) :
  - écrire d'abord un fichier *.tmp, puis le renommer : le fichier n'apparaît que complet ;
  - déposer les jours dans l'ordre chronologique, avec une date de modification strictement croissante :
    Spark lit les fichiers dans l'ordre de leur date de modification, et deux fichiers déposés dans la même
    milliseconde peuvent être lus dans le désordre.

Choix de lecture :
  - schéma imposé (jamais d'inférence) : un fichier inattendu ne change pas les colonnes du flux.
    Spark déclare toutefois toutes les colonnes d'une source de fichiers comme pouvant être nulles :
    les noms et les types du contrat sont garantis, pas l'absence de valeurs nulles, qui reste vérifiée
    par les règles de la table propre ;
  - mode FAILFAST : une ligne JSON illisible arrête la requête avec une erreur explicite,
    au lieu d'être ignorée en silence ;
  - filtre sur le nom de fichier : un fichier en cours d'écriture (*.tmp) n'est jamais lu à moitié.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from ..ingestion.spark_reader import raw_schema

if TYPE_CHECKING:
    from pyspark.sql import DataFrame, SparkSession

    from .config import StreamingConfig


def landing_schema():
    """Schéma d'une ligne déposée : celui des relevés bruts (un seul contrat pour le lot et le flux)."""
    return raw_schema()


def landing_file_name(day: date) -> str:
    """Nom du fichier d'un jour de relevés : releves_2026-08-01.jsonl."""
    return f"releves_{day.isoformat()}.jsonl"


def read_landing(spark: "SparkSession", config: "StreamingConfig") -> "DataFrame":
    """DataFrame de streaming sur le dossier d'arrivée (rien n'est lu avant le démarrage de la requête)."""
    return (
        spark.readStream.format("json")
        .schema(landing_schema())
        .option("mode", "FAILFAST")
        .option("dateFormat", "yyyy-MM-dd")
        .option("pathGlobFilter", config.file_glob)
        .option("maxFilesPerTrigger", config.max_files_per_trigger)
        .load(str(config.landing_dir))
    )
