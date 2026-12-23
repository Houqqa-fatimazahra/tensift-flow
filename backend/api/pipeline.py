"""Pilotage du pipeline de streaming par l'API, sans en déplacer la logique.

    API ──fil d'exécution──► Replayer + ReplayControl (tensift.streaming.replayer, inchangés)
     │                         dépose un fichier par jour dans data/landing ; pause, reprise, vitesse, arrêt
     ├──processus séparé──► python -m tensift.streaming demarrer          (job Spark : S2, S3, R1)
     └──processus séparé──► python -m tensift.streaming reinitialiser --oui (mécanisme existant)

Ce module ne contient aucune règle du pipeline : il démarre et arrête les composants existants et
assemble leur état. Spark et Java ne sont utilisés que dans le processus du job, après un démarrage :
tant que le pipeline n'est pas lancé, l'API fonctionne sans Java. Les modules du pipeline (configuration,
rejoueur) sont importés seulement à leur premier usage.

États : stopped → (start) → running ⇄ (pause / resume) paused → (stop) → stopped.
La pause suspend le rejeu (plus aucun jour déposé) ; le job Spark, lui, attend les fichiers suivants.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from tensift.config import PROJECT_ROOT, DataPaths, settings

BACKEND_DIR = Path(__file__).resolve().parents[1]
SPEEDS = (1, 2, 5, 10)                  # mêmes valeurs que SPEED_PRESETS du rejoueur (vérifié par les tests)
STOPPED, RUNNING, PAUSED = "stopped", "running", "paused"


class Conflict(Exception):
    """Commande impossible dans l'état actuel (ex. démarrer un pipeline déjà démarré)."""


class Unavailable(Exception):
    """Le pipeline ne peut pas démarrer (fichiers officiels absents, lancement impossible)."""


class CommandFailed(Exception):
    """Une commande du pipeline a échoué (ex. réinitialisation)."""


def default_records(data: DataPaths) -> list:
    """Relevés bruts officiels, lus comme le fait la commande « rejouer » (ingestion de la phase 1)."""
    from tensift.ingestion import read_workbooks
    from tensift.ingestion.sources import RESOURCES

    paths = [data.raw / r.fichier for r in RESOURCES]
    if not all(p.exists() for p in paths):
        raise Unavailable("fichiers officiels absents : lancer « python -m tensift.ingestion telecharger »")
    records, _ = read_workbooks(paths)
    return records


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.name


@dataclass
class PipelineController:
    """Un seul pipeline par API ; toutes les commandes passent par un verrou."""

    data: DataPaths = field(default_factory=lambda: settings.data)
    config: Any = None                                   # StreamingConfig ; par défaut celle du projet
    seconds_per_day: float | None = None                 # x1 ; par défaut celle du rejoueur (2 s)
    launcher: Callable[..., Any] = subprocess.Popen      # lance le job Spark
    runner: Callable[..., Any] = subprocess.run          # lance la réinitialisation
    load_records: Callable[[DataPaths], list] = default_records
    sleep: Callable[[float], None] | None = None         # attente du rejoueur (tests)
    stop_timeout: float = 30.0
    extra_env: dict = field(default_factory=dict)        # variables passées aux processus du pipeline

    def __post_init__(self):
        self._lock = threading.RLock()
        self._state = STOPPED
        self._speed = 1
        self._process = None
        self._control = None
        self._thread = None
        self._report = None
        self._days_total: int | None = None
        self._deposited = 0
        self._error: str | None = None
        self._log = None
        self._records = None                 # relevés officiels, lus une seule fois (lecture lente des classeurs)
        self._records_error: Exception | None = None
        self._records_lock = threading.Lock()
        self._records_ready = threading.Event()
        self._loading = False

    # ---------- Composants du pipeline (importés au premier usage) ----------

    def _config(self):
        if self.config is None:
            from tensift.streaming.config import StreamingConfig
            self.config = StreamingConfig.from_settings()
        return self.config

    def _env(self) -> dict:
        return {**os.environ, "TENSIFT_DATA_DIR": str(self.data.root), **self.extra_env}

    def _command(self, *args: str) -> list[str]:
        return [sys.executable, "-m", "tensift.streaming", *args]

    # ---------- Relevés officiels (lus une fois, en arrière-plan) ----------

    def preload(self) -> None:
        """Lance la lecture des fichiers officiels en arrière-plan (au démarrage de l'API).

        Elle prend plusieurs secondes (classeurs Excel) : faite pendant une requête, elle dépasserait le délai
        du client web. Les routes qui en ont besoin répondent « lecture en cours » (503) tant qu'elle n'est pas finie.
        """
        with self._records_lock:
            if self._records_ready.is_set() or self._loading:
                return
            self._loading = True
        threading.Thread(target=self._load, name="lecture-fichiers-officiels", daemon=True).start()

    def _load(self) -> None:
        try:
            records = self.load_records(self.data)
            with self._records_lock:
                self._records, self._records_error = records, None
        except Exception as error:                      # noqa: BLE001 — renvoyé tel quel aux appelants
            with self._records_lock:
                self._records_error = error
        finally:
            with self._records_lock:
                self._loading = False
            self._records_ready.set()

    def records(self, *, wait: float = 10.0) -> list:
        """Relevés bruts officiels (cache). Lance la lecture si besoin et attend au plus `wait` secondes
        (moins que le délai du client web, 15 s) ; au-delà, Unavailable : « lecture en cours »."""
        if not self._records_ready.is_set():
            self.preload()
            if not self._records_ready.wait(timeout=wait):
                raise Unavailable("lecture des fichiers officiels en cours (quelques secondes au premier démarrage) : "
                                  "réessayer dans un instant")
        with self._records_lock:
            if self._records_error is not None:
                error, self._records_error = self._records_error, None
                self._records_ready.clear()             # nouvelle tentative au prochain appel
                if isinstance(error, Unavailable):
                    raise error
                raise Unavailable(f"lecture des fichiers officiels impossible : {error}") from error
            return self._records

    def dataset_days(self) -> list[tuple]:
        """Jours à rejouer (ceux des fichiers officiels), avec leur nombre de relevés, dans l'ordre."""
        counts: dict = {}
        for record in self.records():
            counts[record.date] = counts.get(record.date, 0) + 1
        return sorted(counts.items())

    # ---------- Commandes ----------

    def start(self) -> None:
        with self._lock:
            self._refresh()
            if self._state != STOPPED:
                raise Conflict(f"le pipeline est déjà démarré (état : {self._state})")
            from tensift.streaming.replayer import DEFAULT_SECONDS_PER_DAY, ReplayControl, Replayer

            records = self.records()
            days = {r.date for r in records}
            config = self._config()
            replayer = Replayer(config.landing_dir,
                                seconds_per_day=DEFAULT_SECONDS_PER_DAY if self.seconds_per_day is None else self.seconds_per_day,
                                **({"sleep": self.sleep} if self.sleep else {}))
            try:
                log = (config.checkpoint_dir / "pipeline_api.log")
                log.parent.mkdir(parents=True, exist_ok=True)
                self._log = log.open("w", encoding="utf-8")
                kwargs = {"cwd": str(BACKEND_DIR), "env": self._env(), "stdout": self._log, "stderr": subprocess.STDOUT}
                if os.name == "nt":
                    kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
                self._process = self.launcher(self._command("demarrer"), **kwargs)
            except OSError as error:
                self._close_log()
                raise Unavailable(f"impossible de lancer le job Spark : {error}") from error

            self._control = ReplayControl(self._speed)
            self._days_total, self._deposited, self._report, self._error = len(days), 0, None, None
            self._thread = threading.Thread(target=self._replay, args=(replayer, records, self._control),
                                            name="rejoueur", daemon=True)
            self._state = RUNNING
            self._thread.start()

    def _replay(self, replayer, records, control) -> None:
        def on_day(_day, _rows):
            with self._lock:
                self._deposited += 1
        try:
            report = replayer.replay(records, control, on_day=on_day)
            with self._lock:
                self._report = report
        except Exception as error:                      # noqa: BLE001 — signalé dans l'état, jamais ignoré
            with self._lock:
                self._error = f"rejeu interrompu : {error}"

    def pause(self) -> None:
        with self._lock:
            self._refresh()
            if self._state != RUNNING:
                raise Conflict(f"pause impossible : le pipeline n'est pas en marche (état : {self._state})")
            self._control.pause()
            self._state = PAUSED

    def resume(self) -> None:
        with self._lock:
            self._refresh()
            if self._state != PAUSED:
                raise Conflict(f"reprise impossible : le pipeline n'est pas en pause (état : {self._state})")
            self._control.resume()
            self._state = RUNNING

    def set_speed(self, speed) -> None:
        if isinstance(speed, bool) or speed not in SPEEDS:
            raise ValueError(f"vitesse invalide : {speed!r} (valeurs possibles : {', '.join(map(str, SPEEDS))})")
        with self._lock:
            self._speed = int(speed)
            if self._control is not None and self._state != STOPPED:
                self._control.set_speed(self._speed)

    def stop(self) -> None:
        with self._lock:
            self._refresh()
            if self._state == STOPPED:
                raise Conflict("le pipeline est déjà arrêté")
            self._shutdown()

    def _shutdown(self) -> None:
        """Arrête le rejeu (après le jour en cours), puis le job Spark.

        Le job reçoit d'abord une interruption (Ctrl+C, que la commande « demarrer » traite en arrêtant la
        requête) ; sous Windows ou s'il ne s'arrête pas à temps, il est terminé. Dans tous les cas, le point de
        contrôle et l'écriture idempotente (R1) garantissent une reprise sans perte ni doublon.
        """
        if self._control is not None:
            self._control.stop()
        if self._thread is not None:
            self._thread.join(timeout=self.stop_timeout)
        process = self._process
        if process is not None and process.poll() is None:
            try:
                process.send_signal(signal.SIGINT if os.name != "nt" else signal.CTRL_BREAK_EVENT)
                process.wait(timeout=self.stop_timeout)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=self.stop_timeout)
        self._state, self._process, self._thread = STOPPED, None, None
        self._close_log()

    def _close_log(self) -> None:
        if self._log is not None:
            self._log.close()
            self._log = None

    def reset(self) -> None:
        """Réinitialisation par le mécanisme existant : landing, point de contrôle, état et résultats vidés."""
        with self._lock:
            self._refresh()
            if self._state != STOPPED:
                raise Conflict("réinitialisation impossible pendant que le pipeline tourne : l'arrêter d'abord")
            done = self.runner(self._command("reinitialiser", "--oui"), cwd=str(BACKEND_DIR), env=self._env(),
                               capture_output=True, text=True, timeout=120)
            if done.returncode != 0:
                raise CommandFailed(f"la réinitialisation a échoué (code {done.returncode}) : "
                                    f"{(done.stderr or done.stdout or '').strip()[-300:]}")
            self._deposited, self._report, self._error = 0, None, None

    def close(self) -> None:
        """À l'arrêt de l'API : ne laisse aucun job Spark orphelin."""
        with self._lock:
            if self._state != STOPPED:
                self._shutdown()

    # ---------- État ----------

    def _refresh(self) -> None:
        """Détecte un job Spark arrêté de lui-même (erreur) : l'état passe à « stopped », l'erreur est signalée."""
        process = self._process
        if self._state != STOPPED and process is not None and process.poll() is not None:
            code = process.returncode
            self._error = f"le job Spark s'est arrêté (code {code}) : voir {_relative(self._config().checkpoint_dir / 'pipeline_api.log')}"
            self._process = None
            self._shutdown()

    def snapshot(self) -> dict:
        with self._lock:
            self._refresh()
            return {
                "etat": self._state, "vitesse": self._speed,
                "jours_deposes": self._deposited, "jours_a_rejouer": self._days_total if self._days_total is not None
                else (len({r.date for r in self._records}) if self._records is not None else None),
                "rejeu_termine": self._report is not None, "erreur": self._error,
            }

    def paths(self) -> dict:
        config = self._config()
        return {"landing": config.landing_dir, "checkpoint": config.checkpoint_path,
                "etat": config.state_path, "resultats": config.output_dir}
