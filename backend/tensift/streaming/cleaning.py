"""S2 : le flux propre.

    dossier d'arrivée ──read_landing──► relevés bruts ──apply_row_rules──► flux propre ──► micro-batchs

Le job Structured Streaming lit les fichiers déposés par le rejoueur (S1) et applique, à chaque
micro-batch, les règles de ligne de la table propre de la phase 1. Aucune règle n'est réécrite ici :
c'est la même fonction (tensift.clean.build.apply_row_rules), sans fenêtre ni passage par .rdd,
donc utilisable telle quelle sur un flux. Le référentiel des barrages est une petite table statique,
jointe au flux (jointure flux–statique, gérée par Spark).

Chaque micro-batch reçu par le traitement a donc les colonnes de la table propre (CLEAN_SCHEMA) :
taux recalculé, taux publié conservé, statut (valide / a_verifier / rejete) et anomalies signalées.
Aucune valeur n'est corrigée, aucun indicateur n'est calculé et rien n'est écrit : les traitements
des étapes suivantes (indicateurs, écriture des résultats) se brancheront sur ces micro-batchs.

Différences connues avec la table propre par lots (build_clean_table) :
  - les règles de doublon (même date et même barrage) ne sont pas appliquées : elles comparent des
    lignes entre elles (fenêtre), ce qu'une règle de ligne ne peut pas faire ;
  - la nullabilité n'est pas imposée (une source de fichiers en flux rend tout nullable, y compris les
    éléments de « anomalies ») ;
    les noms et les types sont ceux de CLEAN_SCHEMA.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..clean.build import apply_row_rules
from ..clean.schema import STATUTS
from .handlers import BatchJournal
from .job import run_available, start_stream
from .source import read_landing

if TYPE_CHECKING:
    from pyspark.sql import DataFrame, SparkSession
    from pyspark.sql.streaming import StreamingQuery

    from .config import StreamingConfig
    from .handlers import BatchHandler


def clean_stream(raw: "DataFrame") -> "DataFrame":
    """Relevés bruts (flux ou lot) → relevés propres : les règles de ligne de la phase 1, inchangées."""
    return apply_row_rules(raw)


def read_clean_stream(spark: "SparkSession", config: "StreamingConfig") -> "DataFrame":
    """Le DataFrame Structured Streaming des relevés propres (non démarré)."""
    return clean_stream(read_landing(spark, config))


def start_clean_stream(spark: "SparkSession", config: "StreamingConfig", handler: "BatchHandler",
                       *, available_now: bool = False) -> "StreamingQuery":
    """Démarre le job : chaque micro-batch transmis au traitement est déjà nettoyé."""
    return start_stream(spark, config, handler, available_now=available_now, transform=clean_stream)


def run_clean_available(spark: "SparkSession", config: "StreamingConfig", handler: "BatchHandler") -> None:
    """Nettoie tous les fichiers déposés, un micro-batch à la fois, puis s'arrête."""
    run_available(spark, config, handler, transform=clean_stream)


@dataclass
class CleanBatchJournal(BatchJournal):
    """Journal technique du flux propre : en plus des lignes et des jours, le nombre de relevés par statut.

    Ce sont des comptes de contrôle qualité, pas des indicateurs métier.
    """

    statuts: dict[int, dict[str, int]] = field(default_factory=dict)

    def __call__(self, batch: "DataFrame", batch_id: int) -> None:
        before = len(self.entries)
        super().__call__(batch, batch_id)
        if len(self.entries) > before:
            counts = Counter({row["statut"]: row["count"] for row in batch.groupBy("statut").count().collect()})
            self.statuts[batch_id] = {statut: counts.get(statut, 0) for statut in STATUTS}

    def total_par_statut(self) -> dict[str, int]:
        return {statut: sum(c[statut] for c in self.statuts.values()) for statut in STATUTS}
