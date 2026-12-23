"""Assemblage et démarrage de la requête Structured Streaming.

    dossier d'arrivée ──readStream──► micro-batch ──foreachBatch──► BatchHandler
                                          │
                                          └── point de contrôle (fichiers déjà traités, numéro de batch)

Deux modes de déclenchement :
  - continu (start_stream) : un micro-batch toutes les `trigger_interval`, jusqu'à l'arrêt ;
  - disponibles (run_available) : traite tous les fichiers présents, un micro-batch par groupe de
    `max_files_per_trigger` fichiers, puis s'arrête (rejeu complet, tests).
Un `transform` optionnel s'applique au flux lu, avant les micro-batchs (S2 : règles de ligne de la
table propre, voir cleaning.py). Sans lui, le traitement reçoit les relevés bruts.
Dans les deux cas, le point de contrôle garantit qu'un fichier déjà traité ne l'est jamais une seconde fois,
même après un arrêt.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from .source import read_landing

if TYPE_CHECKING:
    from pyspark.sql import DataFrame, SparkSession
    from pyspark.sql.streaming import StreamingQuery

    from .config import StreamingConfig
    from .handlers import BatchHandler


Transform = Callable[["DataFrame"], "DataFrame"]


def start_stream(spark: "SparkSession", config: "StreamingConfig", handler: "BatchHandler",
                 *, available_now: bool = False, transform: Transform | None = None) -> "StreamingQuery":
    """Démarre la requête et la renvoie (elle tourne en arrière-plan ; query.stop() pour l'arrêter)."""
    config.ensure_dirs()
    stream = read_landing(spark, config)
    if transform is not None:
        stream = transform(stream)
    writer = (
        stream.writeStream
        .queryName(config.query_name)
        .foreachBatch(handler)
        .option("checkpointLocation", str(config.checkpoint_path))
    )
    writer = writer.trigger(availableNow=True) if available_now else writer.trigger(processingTime=config.trigger_interval)
    return writer.start()


def run_available(spark: "SparkSession", config: "StreamingConfig", handler: "BatchHandler",
                  *, transform: Transform | None = None) -> None:
    """Traite tous les fichiers disponibles puis s'arrête. Relance l'erreur de la requête s'il y en a une."""
    from pyspark.errors import StreamingQueryException

    query = start_stream(spark, config, handler, available_now=True, transform=transform)
    try:
        query.awaitTermination()
    except StreamingQueryException as error:
        raise RuntimeError(f"La requête de streaming « {config.query_name} » a échoué : {error}") from error
