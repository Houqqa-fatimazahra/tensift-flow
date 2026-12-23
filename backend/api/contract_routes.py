"""Routes au format exact du contrat de l'application web (web/src/api/contract.js).

Le frontend appelle déjà ces chemins ; ces routes servent les données réelles sous la forme qu'il attend,
sans rien recalculer :
    GET /api/mesures/calendrier  { jours }      jours couverts par les fichiers officiels
    GET /api/sql/bassin-jour     { lignes }     vue Spark SQL bassin_journalier (= DAILY_SCHEMA du frontend)
    GET /api/sql/extrait         { libelle, barrages, fichiers, lignes_brutes }  extrait RÉEL des fichiers officiels
    GET /api/pipeline/status     { etapes }     voyant de chaque étape du pipeline, d'après son état réel
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from tensift.barrages import BARRAGES
from tensift.ml.registry import ModelRegistry

from .model_routes import get_registry
from .pipeline import PAUSED, RUNNING, PipelineController, Unavailable
from .results import ResultsUnavailable, StreamResults
from .routes import _envelope as _results_envelope
from .routes import _read, get_results
from .streaming_routes import get_controller

router = APIRouter(prefix="/api", tags=["contrat de l'application web"])

# Journées de l'extrait affiché par le module Spark SQL (choix d'affichage) : début du premier fichier, et
# début novembre, où les valeurs du 8 sont publiées sous forme de texte (signalées par le pipeline).
EXTRACT_DAYS = ("2026-08-01", "2026-08-02", "2026-08-03", "2026-11-07", "2026-11-08", "2026-11-09")
_COLUMNS = "abcde"


def _envelope(data) -> dict:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return {"data": data, "meta": {"source": "spark", "kind": "real", "generated_at": now}}


def _records(controller: PipelineController) -> list:
    try:
        return controller.records()
    except Unavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get("/mesures/calendrier")
def calendrier(controller: PipelineController = Depends(get_controller)) -> dict:
    """Jours couverts par les fichiers officiels (ceux que le rejoueur déposera)."""
    try:
        days = controller.dataset_days()
    except Unavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return _envelope({"jours": [day.isoformat() for day, _ in days]})


@router.get("/sql/bassin-jour")
def bassin_jour(results: StreamResults = Depends(get_results)) -> dict:
    """La vue Spark SQL bassin_journalier, telle qu'écrite par le pipeline (colonnes de DAILY_SCHEMA)."""
    status = _read(results.status)
    return _results_envelope(results, {"lignes": _read(lambda: results.view("bassin_journalier"))}, status)


@router.get("/sql/extrait")
def extrait(controller: PipelineController = Depends(get_controller)) -> dict:
    """Extrait réel des fichiers officiels au format large (réserve et taux par barrage, côte à côte).

    Les valeurs sont celles lues par l'ingestion de la phase 1, sans correction ; la date brute est le numéro
    du jour, tel qu'écrit dans la colonne JOUR des fichiers.
    """
    columns = {b.id: _COLUMNS[i] for i, b in enumerate(BARRAGES)}
    rows: dict = {}
    files: dict = {}
    for record in _records(controller):
        if record.date.isoformat() not in EXTRACT_DAYS:
            continue
        files[record.fichier] = {"nom": record.fichier, "annee": record.date.year, "mois": record.date.month,
                                 "format_date": "jour"}
        row = rows.setdefault((record.date, record.fichier), {"fichier": record.fichier, "date_brute": str(record.jour)})
        column = columns.get(record.barrage_id)
        if column:
            row[f"reserve_{column}"] = record.reserve_mm3
            row[f"taux_{column}"] = record.taux_pct
    return _envelope({
        "libelle": f"Extrait réel des fichiers officiels data.gov.ma ({len(rows)} journées)",
        "barrages": [{"id": b.id, "nom": b.nom, "colonne": columns[b.id], "capacite_mm3": b.capacite_mm3} for b in BARRAGES],
        "fichiers": sorted(files.values(), key=lambda f: (f["annee"], f["mois"])),
        "lignes_brutes": [rows[key] for key in sorted(rows)],
    })


@router.get("/pipeline/status")
def pipeline_status(controller: PipelineController = Depends(get_controller),
                    results: StreamResults = Depends(get_results),
                    registry: ModelRegistry = Depends(get_registry)) -> dict:
    """Voyant de chaque étape, d'après l'état réel : fichiers officiels, pilote du flux, résultats écrits,
    modèle enregistré.

    MLlib est « done » dès qu'une version du modèle est enregistrée. Décision suit Spark SQL (les décisions
    ont besoin du modèle et des relevés écrits par le flux).
    """
    from tensift.ingestion.sources import RESOURCES

    state = controller.snapshot()["etat"]
    try:
        results.status()
        written = True
    except ResultsUnavailable:
        written = False
    collected = all((controller.data.raw / r.fichier).exists() for r in RESOURCES)
    streaming = "active" if state == RUNNING else "paused" if state == PAUSED else "done" if written else "idle"
    sql = ("active" if state == RUNNING else "done") if written else "idle"
    trained = registry.latest() is not None
    return _envelope({"etapes": {
        "collecte": "done" if collected else "idle",
        "streaming": streaming,
        "sql": sql,
        "mllib": "done" if trained else "idle",
        "application": "active",
        "decision": sql if trained else "idle",
    }})
