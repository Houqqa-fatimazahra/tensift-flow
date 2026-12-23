"""Rejoueur de relevés (S1) : rejoue l'historique, jour par jour, dans le dossier d'arrivée.

    data/raw/*.xlsx ──lecteur de la phase 1──► relevés bruts ──► un fichier par jour ──► data/landing/
                                                                 (contrat de dépôt, source.py)

Garanties :
  - ordre chronologique : les jours sont déposés du plus ancien au plus récent ;
  - données inchangées : chaque ligne déposée est le relevé brut tel que lu en phase 1, sérialisé
    de façon déterministe (même contenu, octet pour octet, à chaque rejeu et à toute vitesse) ;
  - contrat de dépôt respecté : écriture en .tmp puis renommage, date de modification strictement
    croissante (y compris par rapport aux fichiers déjà présents) ;
  - reprise : un jour déjà présent dans le dossier d'arrivée n'est jamais redéposé ;
  - la vitesse ne change que l'attente entre deux jours : x1 = `seconds_per_day` secondes par jour simulé,
    x10 = dix fois moins. Pause, reprise de la lecture, arrêt et changement de vitesse passent par ReplayControl.

L'horloge et l'attente sont injectables : les tests rejouent sans attendre réellement.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from itertools import groupby
from pathlib import Path
from typing import Callable, Iterable

from ..ingestion.reader import RawRecord
from .source import landing_file_name, landing_schema

# Vitesses proposées par l'interface (toute vitesse positive est acceptée)
SPEED_PRESETS = (1, 2, 5, 10)
DEFAULT_SECONDS_PER_DAY = 2.0


def record_to_json(record: RawRecord) -> str:
    """Une ligne déposée : les colonnes de raw_schema, dans son ordre, dates au format ISO."""
    values = {name: getattr(record, name) for name in landing_schema().fieldNames()}
    values["date"] = record.date.isoformat()
    values["anomalies"] = list(record.anomalies)
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


def group_by_day(records: Iterable[RawRecord]) -> list[tuple[date, list[RawRecord]]]:
    """Relevés regroupés par jour, jours dans l'ordre chronologique, barrages dans l'ordre de leur identifiant."""
    ordered = sorted(records, key=lambda r: (r.date, r.barrage_id, r.fichier, r.cellule_reserve))
    return [(day, list(rows)) for day, rows in groupby(ordered, key=lambda r: r.date)]


class ReplayControl:
    """Commandes du rejeu, utilisables depuis un autre fil d'exécution (le pilote du pipeline de l'API).

    pause() suspend le dépôt avant le jour suivant, resume() le reprend, stop() l'arrête après le jour en cours,
    set_speed() change la vitesse pour les jours suivants.
    """

    def __init__(self, speed: float = 1):
        self._running = threading.Event()
        self._running.set()
        self._stopped = threading.Event()
        self._lock = threading.Lock()
        self._speed = 1.0
        self.set_speed(speed)

    @property
    def speed(self) -> float:
        with self._lock:
            return self._speed

    def set_speed(self, speed: float) -> None:
        if not isinstance(speed, (int, float)) or isinstance(speed, bool) or speed <= 0:
            raise ValueError(f"vitesse invalide : {speed!r} (nombre strictement positif, ex. {SPEED_PRESETS})")
        with self._lock:
            self._speed = float(speed)

    def pause(self) -> None:
        self._running.clear()

    def resume(self) -> None:
        self._running.set()

    def stop(self) -> None:
        self._stopped.set()
        self._running.set()  # débloque une pause en cours pour que l'arrêt soit pris en compte

    @property
    def paused(self) -> bool:
        return not self._running.is_set()

    @property
    def stopped(self) -> bool:
        return self._stopped.is_set()

    def wait_while_paused(self) -> None:
        self._running.wait()


@dataclass
class ReplayReport:
    """Bilan d'un rejeu."""

    written: list[date] = field(default_factory=list)
    skipped: list[date] = field(default_factory=list)
    rows: int = 0
    stopped_early: bool = False


class Replayer:
    """Dépose les jours de relevés dans le dossier d'arrivée, à la vitesse demandée."""

    def __init__(self, landing_dir: Path, *, seconds_per_day: float = DEFAULT_SECONDS_PER_DAY,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.time):
        if seconds_per_day < 0:
            raise ValueError("seconds_per_day doit être positif ou nul")
        self.landing_dir = Path(landing_dir)
        self.seconds_per_day = seconds_per_day
        self._sleep = sleep
        self._clock = clock

    def delay(self, speed: float) -> float:
        """Attente entre deux jours à cette vitesse (x1 = seconds_per_day)."""
        return self.seconds_per_day / speed

    def _existing(self) -> tuple[set[str], float]:
        """Fichiers de jours déjà déposés et date de modification la plus récente parmi eux."""
        names, latest = set(), 0.0
        if self.landing_dir.exists():
            for path in self.landing_dir.glob("releves_*.jsonl"):
                names.add(path.name)
                latest = max(latest, path.stat().st_mtime)
        return names, latest

    def _drop(self, day: date, rows: list[RawRecord], mtime: float) -> None:
        target = self.landing_dir / landing_file_name(day)
        partial = target.with_name(target.name + ".tmp")
        partial.write_text("".join(record_to_json(r) + "\n" for r in rows), "utf-8")
        partial.replace(target)  # renommage : le fichier n'apparaît que complet
        os.utime(target, (mtime, mtime))

    def replay(self, records: Iterable[RawRecord], control: ReplayControl | None = None, *,
               start: date | None = None, end: date | None = None, max_days: int | None = None,
               on_day: Callable[[date, int], None] | None = None) -> ReplayReport:
        """Rejoue les jours compris entre `start` et `end` (inclus), au plus `max_days` nouveaux jours.

        Args:
            records: relevés bruts (ingestion.read_workbooks)
            control: commandes de rejeu ; par défaut, vitesse x1 sans pause
            on_day: appelé après chaque dépôt avec (jour, nombre de relevés)
        """
        control = control or ReplayControl()
        if max_days is not None and max_days < 1:
            raise ValueError("max_days doit valoir au moins 1")
        self.landing_dir.mkdir(parents=True, exist_ok=True)
        present, last_mtime = self._existing()
        report = ReplayReport()

        days = [(d, rows) for d, rows in group_by_day(records) if (start is None or d >= start) and (end is None or d <= end)]
        for day, rows in days:
            if landing_file_name(day) in present:
                report.skipped.append(day)
                continue
            if max_days is not None and len(report.written) >= max_days:
                break
            if report.written:  # attente entre deux dépôts (aucune avant le premier), à la vitesse du moment
                self._sleep(self.delay(control.speed))
            control.wait_while_paused()
            if control.stopped:
                report.stopped_early = True
                break
            # Date de modification strictement croissante, même si deux dépôts tombent dans la même seconde.
            last_mtime = max(self._clock(), last_mtime + 1.0)
            self._drop(day, rows, last_mtime)
            report.written.append(day)
            report.rows += len(rows)
            if on_day:
                on_day(day, len(rows))
        return report
