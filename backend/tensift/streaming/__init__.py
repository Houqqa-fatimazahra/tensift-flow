"""Phase 2 : pipeline Spark Structured Streaming (architecture).

    config.py    paramètres du flux : dossiers, déclencheur, taille des micro-batchs, point de contrôle
    source.py    la source : fichiers JSON Lines d'un jour, déposés dans le dossier d'arrivée (data/landing)
    handlers.py  ce qui est fait de chaque micro-batch (interface BatchHandler, journal technique par défaut)
    replayer.py  rejoueur (S1) : rejoue l'historique jour par jour dans le dossier d'arrivée, à vitesse réglable
    cleaning.py  flux propre (S2) : applique à chaque micro-batch les règles de ligne de la table propre
    state.py     état du flux (S3) : historique cumulé, table propre cumulée et vues SQL de la phase 1
    writer.py    écriture des résultats (R1) : vues, mesures et état du flux, idempotente par micro-batch
    job.py       assemble source → traitement → point de contrôle, et démarre la requête de streaming
    __main__.py  commande : python -m tensift.streaming

Le pipeline lit les relevés, les nettoie (statut et anomalies, aucune valeur corrigée) et garde
l'historique cumulé, sur lequel il prépare les vues SQL de la phase 1, puis écrit les résultats
dans data/results/stream, que lisent l'API et le service de prédiction MLlib.
"""

from .cleaning import CleanBatchJournal, clean_stream, read_clean_stream, run_clean_available, start_clean_stream
from .config import StreamingConfig
from .handlers import BatchHandler, BatchInfo, BatchJournal
from .job import run_available, start_stream
from .replayer import SPEED_PRESETS, ReplayControl, Replayer, ReplayReport
from .state import StateHandler, StateUpdate, StreamState
from .writer import ResultWriter
from .source import landing_file_name, landing_schema, read_landing

__all__ = [
    "BatchHandler", "BatchInfo", "BatchJournal", "CleanBatchJournal", "ReplayControl", "ReplayReport", "Replayer", "SPEED_PRESETS",
    "StreamingConfig",
    "clean_stream", "landing_file_name", "landing_schema", "read_clean_stream", "read_landing", "run_available",
    "run_clean_available", "start_clean_stream", "start_stream", "StateHandler", "StateUpdate", "StreamState",
    "ResultWriter",
]
