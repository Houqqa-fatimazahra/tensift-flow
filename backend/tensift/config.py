"""Configuration centralisée du projet.

Toutes les valeurs ont une valeur par défaut adaptée à une exécution locale.
Chacune peut être surchargée par une variable d'environnement préfixée TENSIFT_.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# Racine du dépôt : backend/tensift/config.py -> remonter de deux niveaux.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Page officielle du jeu de données (exigée par l'énoncé).
DATASET_URL = (
    "https://data.gov.ma/data/fr/dataset/"
    "situation-journaliere-des-barrages-dans-le-bassin-du-tensift"
)


def _env(name: str, default: str) -> str:
    """Lit une variable TENSIFT_<name>, sinon renvoie la valeur par défaut."""
    return os.environ.get(f"TENSIFT_{name}", default)


@dataclass(frozen=True)
class DataPaths:
    """Emplacements des données, du fichier brut jusqu'aux résultats."""

    root: Path

    @property
    def raw(self) -> Path:
        """Fichiers Excel téléchargés depuis data.gov.ma."""
        return self.root / "raw"

    @property
    def landing(self) -> Path:
        """Dossier d'arrivée surveillé par Structured Streaming."""
        return self.root / "landing"

    @property
    def processed(self) -> Path:
        """Table propre produite par Spark SQL."""
        return self.root / "processed"

    @property
    def results(self) -> Path:
        """Mesures, prévisions et alertes lues par l'API."""
        return self.root / "results"

    @property
    def checkpoints(self) -> Path:
        """Points de contrôle du streaming (reprise sans perte ni doublon)."""
        return self.root / "checkpoints"

    def ensure(self) -> None:
        """Crée les dossiers manquants."""
        for path in (self.raw, self.landing, self.processed, self.results, self.checkpoints):
            path.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class Settings:
    """Paramètres de l'application."""

    data: DataPaths = field(
        default_factory=lambda: DataPaths(Path(_env("DATA_DIR", str(PROJECT_ROOT / "data"))))
    )
    spark_app_name: str = field(default_factory=lambda: _env("SPARK_APP_NAME", "TensiftFlow"))
    # local[*] : Spark utilise tous les cœurs disponibles de la machine.
    spark_master: str = field(default_factory=lambda: _env("SPARK_MASTER", "local[*]"))
    # Origine de l'application web autorisée à appeler l'API (serveur Vite par défaut).
    web_origin: str = field(default_factory=lambda: _env("WEB_ORIGIN", "http://localhost:5173"))


settings = Settings()
