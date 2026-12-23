"""Routes de pilotage du pipeline : état, démarrage, pause, reprise, arrêt, vitesse, réinitialisation, source.

Le pilotage lui-même est dans pipeline.py (PipelineController) ; ce module ne fait que traduire
les commandes HTTP et les erreurs :
    409  commande impossible dans l'état actuel (ex. deuxième démarrage, pause d'un pipeline arrêté)
    422  vitesse invalide
    503  démarrage impossible (fichiers officiels absents, lancement du job Spark impossible)
    500  échec de la commande de réinitialisation
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException

from .pipeline import SPEEDS, CommandFailed, Conflict, PipelineController, Unavailable, _relative
from .results import ResultsUnavailable, StreamResults
from .routes import get_results

router = APIRouter(prefix="/api/streaming", tags=["pilotage du flux"])
_controller: PipelineController | None = None
_LANDING_DAY = re.compile(r"^releves_(\d{4}-\d{2}-\d{2})\.jsonl$")


def get_controller() -> PipelineController:
    """Le pilote unique de l'API (remplaçable dans les tests par app.dependency_overrides)."""
    global _controller
    if _controller is None:
        _controller = PipelineController()
    return _controller


def close_controller() -> None:
    if _controller is not None:
        _controller.close()


def _envelope(data) -> dict:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return {"data": data, "meta": {"source": "spark", "kind": "real", "generated_at": now}}


def _status(controller: PipelineController, results: StreamResults) -> dict:
    state = controller.snapshot()
    try:
        written = results.status()
    except ResultsUnavailable:
        written = None
    processed = written["jours_dans_les_vues"] if written else 0
    total = state["jours_a_rejouer"]
    landing = controller.paths()["landing"]
    deposited = sum(1 for p in landing.glob("releves_*.jsonl") if _LANDING_DAY.match(p.name)) if landing.exists() else 0
    return {
        **state,
        "fichiers_deposes": deposited,
        "dernier_micro_batch": written["dernier_micro_batch"] if written else None,
        "micro_batchs": written["micro_batchs_recus"] if written else 0,
        "dernier_releve": written["dernier_jour"] if written else None,
        "jours_traites": processed,
        "progression": round(processed / total, 4) if total else None,
    }


def _run(action):
    try:
        action()
    except Conflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except Unavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except CommandFailed as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@router.get("/status")
def status(controller: PipelineController = Depends(get_controller),
           results: StreamResults = Depends(get_results)) -> dict:
    """État du pipeline : stopped / running / paused, vitesse, dernier micro-batch, jours traités, progression."""
    return _envelope(_status(controller, results))


@router.post("/start")
def start(controller: PipelineController = Depends(get_controller),
          results: StreamResults = Depends(get_results)) -> dict:
    """Démarre le job Spark et le rejeu (reprend au premier jour non déposé). Refusé s'il tourne déjà."""
    _run(controller.start)
    return _envelope(_status(controller, results))


@router.post("/pause")
def pause(controller: PipelineController = Depends(get_controller),
          results: StreamResults = Depends(get_results)) -> dict:
    """Suspend le rejeu : plus aucun jour n'est déposé ; le job Spark attend les fichiers suivants."""
    _run(controller.pause)
    return _envelope(_status(controller, results))


@router.post("/resume")
def resume(controller: PipelineController = Depends(get_controller),
           results: StreamResults = Depends(get_results)) -> dict:
    """Reprend le rejeu après une pause."""
    _run(controller.resume)
    return _envelope(_status(controller, results))


@router.post("/stop")
def stop(controller: PipelineController = Depends(get_controller),
         results: StreamResults = Depends(get_results)) -> dict:
    """Arrête le rejeu après le jour en cours, puis le job Spark."""
    _run(controller.stop)
    return _envelope(_status(controller, results))


@router.post("/speed")
def speed(vitesse: int | str = Body(..., embed=True, description="1, 2, 5 ou 10 (ou « x1 », « x2 », « x5 », « x10 »)"),
          controller: PipelineController = Depends(get_controller),
          results: StreamResults = Depends(get_results)) -> dict:
    """Change la vitesse du rejeu (pris en compte avant le jour suivant ; conservée pour le prochain démarrage)."""
    value = vitesse
    if isinstance(value, str):
        match = re.fullmatch(r"x?(\d+)", value.strip().lower())
        value = int(match.group(1)) if match else None
    try:
        controller.set_speed(value)
    except ValueError as error:
        raise HTTPException(status_code=422,
                            detail=f"vitesse invalide : {vitesse!r} (valeurs possibles : x{', x'.join(map(str, SPEEDS))})") from error
    return _envelope(_status(controller, results))


@router.post("/reset")
def reset(controller: PipelineController = Depends(get_controller),
          results: StreamResults = Depends(get_results)) -> dict:
    """Réinitialise par « python -m tensift.streaming reinitialiser --oui » : landing, point de contrôle, état,
    résultats. Refusé tant que le pipeline tourne."""
    _run(controller.reset)
    return _envelope(_status(controller, results))


@router.get("/source")
def source(controller: PipelineController = Depends(get_controller),
           results: StreamResults = Depends(get_results)) -> dict:
    """Source du flux et dossiers du pipeline : jours déposés, point de contrôle, état et résultats."""
    from tensift.streaming.state import StreamState

    paths = controller.paths()
    landing = paths["landing"]
    deposited = 0
    for path in sorted(landing.glob("releves_*.jsonl")) if landing.exists() else []:
        if _LANDING_DAY.match(path.name):
            deposited += 1
    try:
        days = [{"date": day.isoformat(), "lignes": rows} for day, rows in controller.dataset_days()]
    except Unavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    try:
        written = results.status()
    except ResultsUnavailable:
        written = None
    return _envelope({
        "libelle": "Relevés officiels data.gov.ma, bassin du Tensift (août à novembre 2026)",
        "note": "Un fichier par jour déposé par le rejoueur dans le dossier d'arrivée, lu par Spark Structured Streaming "
                "(un jour par micro-batch).",
        "jours": days,
        "landing": {"dossier": _relative(landing), "fichiers": deposited},
        "checkpoint": {"dossier": _relative(paths["checkpoint"]), "existe": paths["checkpoint"].exists()},
        "etat": {"dossier": _relative(paths["etat"]), "existe": paths["etat"].exists(),
                 "micro_batchs": len(StreamState(None, paths["etat"]).batch_ids())},
        "resultats": {"dossier": _relative(paths["resultats"]), "existe": written is not None,
                      "dernier_micro_batch": written["dernier_micro_batch"] if written else None},
    })
