"""R1 : écriture des résultats du flux, idempotente par numéro de micro-batch.

Après chaque micro-batch, l'état (S3) transmet les vues SQL de la phase 1 sur tout l'historique reçu.
ResultWriter les écrit dans data/results/stream :

    data/results/stream/
      vues/<vue>.json                 les 7 vues exportées, sur tout l'historique reçu (format de la phase 1)
      mesures/batch_NNNNNN.json       mesures du micro-batch N : lignes de etat_journalier_barrages de ses jours
      etat_flux.json                  état du flux : dernier micro-batch écrit, jours couverts, lignes par vue

Écriture idempotente :
  - les vues sont lues une seule fois, par export_results (phase 1) ; les mesures et l'état du flux sont
    tirés de ces exports, sans nouveau calcul Spark ;
  - chaque fichier est écrit en « .tmp » puis renommé (os.replace, atomique) : un fichier n'est jamais
    à moitié écrit ; le dossier vues/ est remplacé en entier par un dossier préparé à côté ;
  - les noms dépendent du numéro de micro-batch, jamais de l'heure : si Spark redonne le micro-batch N
    après une panne, les mêmes fichiers sont réécrits avec le même contenu, rien n'est ajouté ;
  - etat_flux.json est écrit en dernier : il ne désigne un micro-batch que lorsque tout est écrit ;
  - les restes d'une écriture interrompue (dossiers « .tmp » ou « .old ») sont effacés à l'écriture suivante.
Aucune heure, aucun chemin absolu dans les fichiers : deux exécutions sur les mêmes données donnent
des fichiers identiques, octet pour octet, avec ou sans interruption.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from ..sql.runner import export_results

if TYPE_CHECKING:
    from .state import StateUpdate

VIEWS_DIR, MEASURES_DIR, STATUS_FILE = "vues", "mesures", "etat_flux.json"
MEASURES_VIEW = "etat_journalier_barrages"


def measures_file_name(batch_id: int) -> str:
    return f"batch_{batch_id:06d}.json"


def _dump(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1)


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".tmp")
    partial.write_text(text, "utf-8")
    os.replace(partial, path)


def _replace_dir(prepared: Path, target: Path) -> None:
    """Remplace le dossier target par prepared (l'ancien est mis de côté, puis effacé)."""
    old = target.with_name(f".{target.name}.old")
    shutil.rmtree(old, ignore_errors=True)
    if target.exists():
        os.replace(target, old)
    os.replace(prepared, target)
    shutil.rmtree(old, ignore_errors=True)


class ResultWriter:
    """Traitement on_update de StateHandler : écrit les résultats d'un micro-batch dans `directory`."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def __call__(self, update: "StateUpdate") -> None:
        root = self.directory
        root.mkdir(parents=True, exist_ok=True)
        for leftover in list(root.glob(".*.tmp")) + list(root.glob(".*.old")):
            shutil.rmtree(leftover, ignore_errors=True)        # reste d'une écriture interrompue

        # 1. Les vues : un seul export (seule lecture des DataFrames), dans un dossier préparé à côté.
        prepared = root / f".{VIEWS_DIR}_{update.batch_id:06d}.tmp"
        counts = export_results(update.views, prepared)
        daily = json.loads((prepared / f"{MEASURES_VIEW}.json").read_text("utf-8"))

        # 2. Les mesures du micro-batch : lignes de l'état journalier pour ses jours.
        days = {day.isoformat() for day in update.days}
        measures = [row for row in daily if row["date"] in days]
        _write_atomic(root / MEASURES_DIR / measures_file_name(update.batch_id), _dump(measures))

        # 3. Les vues sur tout l'historique remplacent les précédentes.
        _replace_dir(prepared, root / VIEWS_DIR)

        # 4. L'état du flux, en dernier.
        received = sorted({row["date"] for row in daily})
        status = {
            "dernier_micro_batch": update.batch_id,
            "micro_batchs_recus": len(update.batch_ids),
            "jours_du_micro_batch": sorted(days),
            "jours_dans_les_vues": len(received),
            "premier_jour": received[0] if received else None,
            "dernier_jour": received[-1] if received else None,
            "lignes_par_vue": dict(sorted(counts.items())),
            "mesures": f"{MEASURES_DIR}/{measures_file_name(update.batch_id)}",
        }
        _write_atomic(root / STATUS_FILE, _dump(status))
