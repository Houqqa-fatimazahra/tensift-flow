"""Lecture des résultats écrits par le pipeline de streaming (R1), sans Spark.

    data/results/stream/
      etat_flux.json                état du flux : dernier micro-batch écrit, jours couverts, lignes par vue
      vues/<vue>.json               vues SQL de la phase 1 sur tout l'historique reçu
      mesures/batch_NNNNNN.json     mesures de chaque micro-batch

L'API ne recalcule rien : elle lit ces fichiers tels qu'ils ont été écrits. Elle n'importe ni PySpark ni le
pipeline (démarrage rapide, aucune session Spark) ; les noms de fichiers ci-dessous sont ceux de
tensift/streaming/writer.py, et un test vérifie qu'ils restent identiques.

Lecture cohérente avec l'écriture (voir docs/STREAMING.md, étape 5) : etat_flux.json est lu en premier ;
si le dossier vues/ est absent pendant son remplacement, la lecture est réessayée brièvement.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

# Noms partagés avec tensift/streaming/writer.py (vérifiés par les tests)
VIEWS_DIR, MEASURES_DIR, STATUS_FILE = "vues", "mesures", "etat_flux.json"
_MEASURES_FILE = re.compile(r"^batch_(\d{6})\.json$")
_VIEW_NAME = re.compile(r"^[a-z0-9_]+$")


class ResultsUnavailable(Exception):
    """Aucun résultat lisible : le flux n'a encore rien écrit, ou une écriture est en cours."""


class NotFound(Exception):
    """Vue ou micro-batch inexistant dans les résultats écrits."""


@dataclass(frozen=True)
class StreamResults:
    """Accès en lecture seule au dossier de résultats du flux."""

    directory: Path
    retries: int = 5
    retry_delay: float = 0.1
    sleep: Callable[[float], None] = time.sleep

    # ---------- État du flux ----------

    def status(self) -> dict:
        """Contenu de etat_flux.json (lu en premier : il ne désigne un micro-batch que lorsque tout est écrit)."""
        path = self.directory / STATUS_FILE
        if not path.exists():
            raise ResultsUnavailable(
                "aucun résultat du flux pour l'instant : démarrer le flux (lecteur du module Streaming, "
                "ou « python -m tensift.streaming rejouer » puis « python -m tensift.streaming demarrer --disponibles »)")
        return self._read_json(path)

    def generated_at(self) -> str:
        """Date d'écriture de etat_flux.json (UTC, ISO 8601) : date de production des résultats servis."""
        mtime = (self.directory / STATUS_FILE).stat().st_mtime
        return datetime.fromtimestamp(mtime, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

    # ---------- Vues ----------

    def view_names(self) -> list[str]:
        self.status()
        return sorted(p.stem for p in self._views_dir().glob("*.json"))

    def view(self, name: str) -> list[dict]:
        """Lignes d'une vue, telles qu'écrites par le pipeline."""
        self.status()
        if not _VIEW_NAME.match(name):
            raise NotFound(f"vue inconnue : {name}")
        path = self._views_dir() / f"{name}.json"
        if not path.exists():
            raise NotFound(f"vue inconnue : {name}")
        return self._read_json(path)

    # ---------- Mesures ----------

    def measure_batches(self) -> list[int]:
        """Numéros des micro-batchs dont les mesures sont écrites, dans l'ordre."""
        self.status()
        folder = self.directory / MEASURES_DIR
        if not folder.exists():
            return []
        found = (_MEASURES_FILE.match(p.name) for p in folder.iterdir())
        return sorted(int(m.group(1)) for m in found if m)

    def measures(self, batch_id: int) -> list[dict]:
        self.status()
        path = self.directory / MEASURES_DIR / f"batch_{batch_id:06d}.json"
        if batch_id < 0 or not path.exists():
            raise NotFound(f"micro-batch inconnu : {batch_id}")
        return self._read_json(path)

    # ---------- Lecture ----------

    def _views_dir(self) -> Path:
        """Le dossier vues/ ; réessaie brièvement s'il est en cours de remplacement par le pipeline."""
        folder = self.directory / VIEWS_DIR
        for _ in range(self.retries):
            if folder.exists():
                return folder
            self.sleep(self.retry_delay)
        if folder.exists():
            return folder
        raise ResultsUnavailable("écriture des vues en cours par le pipeline : réessayer dans un instant")

    def _read_json(self, path: Path):
        try:
            return json.loads(path.read_text("utf-8"))
        except FileNotFoundError as error:   # remplacé entre le test d'existence et la lecture
            raise ResultsUnavailable("écriture en cours par le pipeline : réessayer dans un instant") from error
