"""Traitement de chaque micro-batch.

Spark appelle le traitement une fois par micro-batch (foreachBatch), avec un DataFrame ordinaire
et le numéro du micro-batch. Toute la suite de la phase 2 se branche ici : un traitement est
simplement un objet appelable (batch, batch_id) → None.

BatchJournal est le traitement par défaut de cette étape : il ne calcule aucun indicateur, il note
seulement ce que chaque micro-batch a reçu (nombre de lignes, jours couverts). Il sert à vérifier
le comportement du flux (un jour par micro-batch, reprise sans doublon) et aux tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from pyspark.sql import DataFrame


class BatchHandler(Protocol):
    """Contrat d'un traitement de micro-batch."""

    def __call__(self, batch: "DataFrame", batch_id: int) -> None: ...


@dataclass(frozen=True)
class BatchInfo:
    """Ce qu'un micro-batch a reçu (informations techniques, aucune valeur métier)."""

    batch_id: int
    rows: int
    first_day: date | None
    last_day: date | None


@dataclass
class BatchJournal:
    """Traitement par défaut : garde en mémoire une BatchInfo par micro-batch non vide."""

    entries: list[BatchInfo] = field(default_factory=list)

    def __call__(self, batch: "DataFrame", batch_id: int) -> None:
        from pyspark.sql import functions as F

        summary = batch.agg(F.count("*").alias("rows"), F.min("date").alias("first"), F.max("date").alias("last")).first()
        if summary["rows"]:
            self.entries.append(BatchInfo(batch_id, summary["rows"], summary["first"], summary["last"]))

    @property
    def total_rows(self) -> int:
        return sum(entry.rows for entry in self.entries)
