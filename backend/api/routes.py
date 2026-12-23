"""Routes de lecture des résultats du pipeline Spark : barrages, état du flux, vues, mesures.

Chaque réponse suit l'enveloppe attendue par l'application web (web/src/api/contract.js) :

    { "data": <contenu>, "meta": { "source": "spark", "kind": "real", "generated_at": "…Z", ... } }

Rien n'est recalculé : les données viennent du référentiel des barrages et des fichiers écrits par le
pipeline dans data/results/stream. Codes d'erreur : 404 (vue, micro-batch ou barrage inconnu),
503 (le flux n'a encore rien écrit, ou une écriture est en cours).
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from tensift.barrages import BARRAGES, BARRAGES_PAR_ID
from tensift.config import settings

from .results import NotFound, ResultsUnavailable, StreamResults

router = APIRouter(prefix="/api")


def get_results() -> StreamResults:
    """Dossier des résultats du flux (remplaçable dans les tests par app.dependency_overrides)."""
    return StreamResults(settings.data.results / "stream")


def _envelope(results: StreamResults, data, status: dict | None = None) -> dict:
    status = status if status is not None else results.status()
    return {"data": data, "meta": {
        "source": "spark", "kind": "real", "generated_at": results.generated_at(),
        "micro_batch": status["dernier_micro_batch"],
    }}


def _read(action):
    try:
        return action()
    except ResultsUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except NotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


# ---------- Barrages ----------

@router.get("/barrages", tags=["référentiel"])
def barrages() -> dict:
    """Les 5 barrages suivis : identifiant, nom affiché, nom dans les fichiers officiels, capacité normale."""
    return {"data": [{"id": b.id, "nom": b.nom, "nom_source": b.nom_source, "capacite_mm3": b.capacite_mm3}
                     for b in BARRAGES],
            "meta": {"source": "spark", "origine": "referentiel", "kind": "real", "generated_at": None}}


# ---------- État du flux ----------

@router.get("/flux/etat", tags=["flux"])
def flux_etat(results: StreamResults = Depends(get_results)) -> dict:
    """Contenu de etat_flux.json : dernier micro-batch écrit, jours couverts, lignes par vue."""
    status = _read(results.status)
    return _envelope(results, status, status)


# ---------- Vues ----------

@router.get("/vues", tags=["vues"])
def vues(results: StreamResults = Depends(get_results)) -> dict:
    """Vues SQL disponibles et nombre de lignes de chacune."""
    status = _read(results.status)
    names = _read(results.view_names)
    counts = status.get("lignes_par_vue", {})
    return _envelope(results, [{"nom": name, "lignes": counts.get(name)} for name in names], status)


@router.get("/vues/{nom}", tags=["vues"])
def vue(nom: str, results: StreamResults = Depends(get_results)) -> dict:
    """Lignes d'une vue SQL de la phase 1, sur tout l'historique reçu par le flux."""
    status = _read(results.status)
    return _envelope(results, {"vue": nom, "lignes": _read(lambda: results.view(nom))}, status)


# ---------- Mesures ----------

@router.get("/mesures", tags=["mesures"])
def mesures(
    barrage: str | None = Query(None, description="identifiant du barrage"),
    barrage_id: str | None = Query(None, description="synonyme de « barrage » (nom utilisé par l'application web)"),
    depuis: date | None = Query(None, description="premier jour inclus (AAAA-MM-JJ)"),
    jusqua: date | None = Query(None, description="dernier jour inclus (AAAA-MM-JJ)"),
    results: StreamResults = Depends(get_results),
) -> dict:
    """Mesures de tous les micro-batchs écrits, dans l'ordre, avec filtres facultatifs."""
    barrage = barrage or barrage_id
    if barrage is not None and barrage not in BARRAGES_PAR_ID:
        raise HTTPException(status_code=404, detail=f"barrage inconnu : {barrage}")
    status = _read(results.status)
    rows = []
    for batch_id in _read(results.measure_batches):
        for row in _read(lambda: results.measures(batch_id)):
            if barrage is not None and row["barrage_id"] != barrage:
                continue
            if depuis is not None and row["date"] < depuis.isoformat():
                continue
            if jusqua is not None and row["date"] > jusqua.isoformat():
                continue
            rows.append({**row, "micro_batch": batch_id})
    return _envelope(results, {"lignes": rows}, status)


@router.get("/mesures/micro-batchs", tags=["mesures"])
def micro_batchs(results: StreamResults = Depends(get_results)) -> dict:
    """Micro-batchs dont les mesures sont écrites : numéro, jours et nombre de lignes."""
    status = _read(results.status)
    items = []
    for batch_id in _read(results.measure_batches):
        rows = _read(lambda: results.measures(batch_id))
        items.append({"micro_batch": batch_id, "jours": sorted({r["date"] for r in rows}), "lignes": len(rows)})
    return _envelope(results, items, status)


@router.get("/mesures/micro-batchs/{batch_id}", tags=["mesures"])
def micro_batch(batch_id: int, results: StreamResults = Depends(get_results)) -> dict:
    """Mesures d'un seul micro-batch."""
    status = _read(results.status)
    return _envelope(results, {"micro_batch": batch_id, "lignes": _read(lambda: results.measures(batch_id))}, status)
