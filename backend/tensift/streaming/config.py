"""Paramètres du pipeline de streaming.

Les dossiers viennent de la configuration centrale (tensift.config.settings.data) ; les réglages du flux
ont une valeur par défaut et peuvent être surchargés par des variables d'environnement TENSIFT_STREAM_*.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from ..config import settings

_INTERVAL = re.compile(r"^\d+ (second|seconds|minute|minutes)$")


@dataclass(frozen=True)
class StreamingConfig:
    """Tout ce dont la requête de streaming a besoin, en un seul objet (facile à remplacer dans les tests)."""

    landing_dir: Path
    """Dossier d'arrivée surveillé : un fichier JSON Lines par jour de relevés."""

    checkpoint_dir: Path
    """Point de contrôle Spark : mémorise les fichiers déjà traités (reprise sans perte ni doublon)."""

    output_dir: Path
    """Sorties du flux (vues, mesures, état du flux), écrites après chaque micro-batch (R1, writer.py)."""

    query_name: str = "releves_landing"
    """Nom de la requête, visible dans Spark et dans le chemin du point de contrôle."""

    trigger_interval: str = "5 seconds"
    """Fréquence de déclenchement d'un micro-batch en mode continu (ex. « 5 seconds », « 1 minute »)."""

    max_files_per_trigger: int = 1
    """Nombre maximal de fichiers lus par micro-batch : 1 = un jour de relevés par micro-batch."""

    file_glob: str = "releves_*.jsonl"
    """Seuls ces fichiers sont lus : un fichier en cours d'écriture (*.tmp) est ignoré."""

    def __post_init__(self):
        if self.max_files_per_trigger < 1:
            raise ValueError("max_files_per_trigger doit valoir au moins 1")
        if not _INTERVAL.match(self.trigger_interval):
            raise ValueError(f"trigger_interval invalide : {self.trigger_interval!r} (ex. « 5 seconds »)")
        if not re.fullmatch(r"[a-z0-9_]+", self.query_name):
            raise ValueError(f"query_name invalide : {self.query_name!r} (minuscules, chiffres, _)")

    @property
    def checkpoint_path(self) -> Path:
        """Point de contrôle propre à cette requête : deux requêtes ne partagent jamais le même."""
        return self.checkpoint_dir / self.query_name

    @property
    def state_path(self) -> Path:
        """État du flux (S3) : relevés bruts déjà reçus, à côté du point de contrôle de la même requête."""
        return self.checkpoint_dir / f"{self.query_name}_etat"

    @classmethod
    def from_settings(cls) -> "StreamingConfig":
        """Configuration par défaut du projet, surchargée par les variables TENSIFT_STREAM_*."""
        data = settings.data
        return cls(
            landing_dir=data.landing,
            checkpoint_dir=data.checkpoints,
            output_dir=data.results / "stream",
            query_name=os.environ.get("TENSIFT_STREAM_QUERY_NAME", "releves_landing"),
            trigger_interval=os.environ.get("TENSIFT_STREAM_TRIGGER", "5 seconds"),
            max_files_per_trigger=int(os.environ.get("TENSIFT_STREAM_MAX_FILES", "1")),
        )

    def ensure_dirs(self) -> None:
        """Crée le dossier d'arrivée et le dossier des points de contrôle s'ils manquent."""
        self.landing_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
