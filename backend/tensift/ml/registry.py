"""M3 : registre versionné des modèles MLlib entraînés.

    data/processed/modeles/
      v0001/  metadata.json   version, date, horizon, features, paramètres, découpage, métriques, coefficients
              mise_en_forme/  PipelineModel de M1 (indexation des barrages, encodage, assemblage du vecteur)
              regression/     LinearRegressionModel de M2
      v0002/  …

Règles :
  - une version n'est jamais modifiée ni écrasée : chaque entraînement enregistré crée la version suivante ;
  - écriture atomique : la version est préparée dans un dossier temporaire, puis renommée. Une version
    visible est donc toujours complète ; un reste d'écriture interrompue (« .tmp-… ») est ignoré ;
  - la « dernière version » est celle de plus grand numéro ;
  - lister les versions et lire leurs métadonnées ne demande pas Spark (fichiers JSON) : seul le chargement
    des modèles l'utilise.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .training import TrainingResult

METADATA_FILE = "metadata.json"
_VERSION = re.compile(r"^v(\d{4,})$")


class ModelNotFound(Exception):
    """Aucun modèle enregistré, ou version demandée inconnue."""


@dataclass(frozen=True)
class LoadedModel:
    """Un modèle relu depuis le registre, prêt à prédire."""

    version: str
    metadata: dict
    features: Any        # pyspark.ml.PipelineModel (mise en forme de M1)
    regression: Any      # pyspark.ml.regression.LinearRegressionModel (M2)

    @property
    def horizon_days(self) -> int:
        return self.metadata["horizon_jours"]


class ModelRegistry:
    """Accès au dossier des modèles versionnés."""

    def __init__(self, root: Path):
        self.root = Path(root)

    # ---------- Lecture (sans Spark) ----------

    def versions(self) -> list[str]:
        """Versions complètes, de la plus ancienne à la plus récente."""
        if not self.root.exists():
            return []
        found = []
        for path in self.root.iterdir():
            match = _VERSION.match(path.name)
            if match and path.is_dir() and (path / METADATA_FILE).exists():
                found.append((int(match.group(1)), path.name))
        return [name for _, name in sorted(found)]

    def latest(self) -> str | None:
        versions = self.versions()
        return versions[-1] if versions else None

    def resolve(self, version: str | None = None) -> str:
        """La version demandée, ou la dernière ; ModelNotFound si elle n'existe pas."""
        if version is None:
            latest = self.latest()
            if latest is None:
                raise ModelNotFound("aucun modèle enregistré : lancer « python -m tensift.ml entrainer »")
            return latest
        if version not in self.versions():
            raise ModelNotFound(f"version de modèle inconnue : {version}")
        return version

    def metadata(self, version: str | None = None) -> dict:
        version = self.resolve(version)
        return json.loads((self.root / version / METADATA_FILE).read_text("utf-8"))

    # ---------- Écriture ----------

    def save(self, result: "TrainingResult", *, created_at: datetime | None = None) -> str:
        """Enregistre un modèle entraîné sous la version suivante ; renvoie son nom (ex. « v0003 »)."""
        from .training import save_model

        self.root.mkdir(parents=True, exist_ok=True)
        for leftover in self.root.glob(".tmp-*"):
            shutil.rmtree(leftover, ignore_errors=True)
        latest = self.latest()
        number = int(_VERSION.match(latest).group(1)) + 1 if latest else 1
        version = f"v{number:04d}"
        partial = self.root / f".tmp-{version}"
        save_model(result, partial)
        report = result.report()
        metadata = {
            "version": version,
            "cree_le": (created_at or datetime.now(timezone.utc)).isoformat(timespec="seconds").replace("+00:00", "Z"),
            **report,
        }
        (partial / METADATA_FILE).write_text(json.dumps(metadata, ensure_ascii=False, indent=1) + "\n", "utf-8")
        os.replace(partial, self.root / version)
        return version

    # ---------- Chargement (Spark) ----------

    def load(self, version: str | None = None) -> LoadedModel:
        """Relit un modèle sans le réentraîner (la dernière version par défaut)."""
        from .training import load_model

        version = self.resolve(version)
        features, regression = load_model(self.root / version)
        return LoadedModel(version, self.metadata(version), features, regression)
