"""S3 : l'état du flux (historique cumulé des micro-batchs).

    micro-batch N (relevés bruts) ──append──► état : <state_path>/batch_id=N/ (Parquet)
                                                  │
                     relevés bruts cumulés ◄──────┘
                              │ build_clean_table (phase 1, inchangée)
                              ▼
                     table propre cumulée ──run_views (requêtes SQL de la phase 1, inchangées)──► vues

Pourquoi un état : les vues SQL de la phase 1 portent sur plusieurs jours (variation depuis la veille,
moyenne mobile sur 7 jours, agrégats mensuels, statistiques). Un micro-batch ne contient qu'un jour ;
il faut donc garder tous les jours déjà reçus et recalculer sur l'ensemble.

Choix de conception :
  - l'état garde les relevés BRUTS (schéma raw_schema), pas les relevés propres : la table propre cumulée
    est reconstruite par build_clean_table, exactement comme le traitement par lots de la phase 1
    (mêmes règles de ligne, plus la détection des doublons, qui compare des lignes de jours différents) ;
  - un dossier Parquet par numéro de micro-batch, réécrit en entier à chaque écriture : si Spark redonne
    un micro-batch après une panne (même numéro), l'état est remplacé, jamais doublé ;
  - l'état est sur disque, à côté du point de contrôle : après un redémarrage, le point de contrôle dit
    quels fichiers sont déjà traités, l'état garde leurs relevés. Les deux se réinitialisent ensemble.
Rien n'est calculé de nouveau et aucun résultat définitif n'est écrit : les vues restent des DataFrames
Spark, que l'étape R1 écrira.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable

from ..clean.build import build_clean_table
from ..ingestion.spark_reader import raw_schema
from ..sql.runner import run_views

if TYPE_CHECKING:
    from datetime import date

    from pyspark.sql import DataFrame, SparkSession

_BATCH_DIR = re.compile(r"^batch_id=(\d+)$")


class StreamState:
    """Historique cumulé des relevés bruts reçus par le flux, persistant (Parquet)."""

    def __init__(self, spark: "SparkSession", path: Path):
        self.spark = spark
        self.path = Path(path)

    def batch_ids(self) -> list[int]:
        """Numéros des micro-batchs conservés, dans l'ordre."""
        if not self.path.exists():
            return []
        found = (_BATCH_DIR.match(p.name) for p in self.path.iterdir() if p.is_dir())
        return sorted(int(m.group(1)) for m in found if m)

    def append(self, batch: "DataFrame", batch_id: int) -> None:
        """Ajoute (ou remplace, si le numéro existe déjà) les relevés bruts d'un micro-batch."""
        columns = raw_schema().fieldNames()
        batch.select(*columns).write.mode("overwrite").parquet(str(self.path / f"batch_id={batch_id}"))

    def raw(self) -> "DataFrame":
        """Tous les relevés bruts reçus (colonnes de raw_schema)."""
        columns = raw_schema().fieldNames()
        if not self.batch_ids():
            return self.spark.createDataFrame([], raw_schema())
        return self.spark.read.schema(raw_schema()).parquet(str(self.path)).select(*columns)

    def clean(self) -> "DataFrame":
        """Table propre cumulée : build_clean_table de la phase 1 sur tous les relevés reçus."""
        return build_clean_table(self.raw())

    def views(self) -> dict[str, "DataFrame"]:
        """Vues SQL de la phase 1 sur la table propre cumulée ({nom: DataFrame}, rien n'est écrit)."""
        return run_views(self.spark, self.clean())

    def clear(self) -> None:
        """Efface l'état (à faire en même temps que le point de contrôle)."""
        shutil.rmtree(self.path, ignore_errors=True)


@dataclass(frozen=True)
class StateUpdate:
    """Ce que l'état contient après un micro-batch : de quoi calculer les indicateurs sur tout l'historique."""

    batch_id: int
    batch_ids: list[int]
    days: list["date"]
    """Jours contenus dans ce micro-batch (pour l'écriture de ses mesures, R1)."""
    clean: "DataFrame"
    views: dict[str, "DataFrame"]


@dataclass
class StateHandler:
    """Traitement de micro-batch (BatchHandler) qui maintient l'état.

    À chaque micro-batch : enregistre ses relevés bruts, reconstruit la table propre cumulée, prépare
    les vues SQL de la phase 1 sur l'ensemble des données reçues, puis appelle on_update (étape R1).
    Les DataFrames sont paresseux : aucun calcul n'a lieu tant qu'on ne les lit pas.
    """

    state: StreamState
    on_update: Callable[[StateUpdate], None] | None = None
    updates: list[int] = field(default_factory=list)

    def __call__(self, batch: "DataFrame", batch_id: int) -> None:
        self.state.append(batch, batch_id)
        days = sorted(row.date for row in batch.select("date").distinct().collect())
        clean = self.state.clean()
        update = StateUpdate(batch_id, self.state.batch_ids(), days, clean, run_views(self.state.spark, clean))
        self.updates.append(batch_id)
        if self.on_update is not None:
            self.on_update(update)
