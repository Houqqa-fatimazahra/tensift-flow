"""Routes au format des écrans MLlib et Décision de l'application web (web/src/api/schemas.js).

    GET /api/mllib/modele     état du modèle : dernière version du registre, métriques de test (sans Spark)
    GET /api/mllib/previsions prévisions J + h du dernier modèle, sur les derniers relevés écrits par le flux
    GET /api/decisions        taux actuels (réels, flux) et prévus (modèle), seuils de vigilance du scénario

Rien n'est inventé :
  - sans modèle enregistré : « entraine » faux, métriques nulles, aucune prévision ;
  - sans relevés du flux : aucune prévision, aucun barrage dans /decisions ;
  - un barrage sans 8 jours consécutifs d'historique n'a pas de prévision ; /decisions ne montre alors que
    les taux actuels (horizon vide) tant que tous les barrages ne sont pas prévisibles ;
  - seuils officiels : inconnus (null). Seuils du scénario : valeurs de DÉPART du curseur « Et si ? »
    (50 % et 30 % par défaut, réglables par TENSIFT_SEUIL_VIGILANCE et TENSIFT_SEUIL_ALERTE), pas des normes.
Le R² affiché est celui de la VARIATION du taux (le R² du taux, toujours proche de 1, ne juge pas la prévision).
"""

from __future__ import annotations

import os
import threading

from fastapi import APIRouter, Depends, HTTPException

from tensift.barrages import BARRAGES, BARRAGES_PAR_ID
from tensift.ml.registry import ModelNotFound, ModelRegistry

from .model_routes import FLOW_VIEW, ServiceStarting, _envelope, get_registry, prediction_service_ready
from .results import NotFound, ResultsUnavailable, StreamResults
from .routes import get_results

router = APIRouter(prefix="/api", tags=["écrans MLlib et Décision"])
SCENARIO_THRESHOLDS = {
    "vigilance": float(os.environ.get("TENSIFT_SEUIL_VIGILANCE", "50")),
    "alerte": float(os.environ.get("TENSIFT_SEUIL_ALERTE", "30")),
}

_forecast_cache: dict = {"key": None, "value": None}
_forecast_lock = threading.Lock()


def _metrics(values: dict) -> dict:
    return {"rmse": values["rmse"], "mae": values["mae"], "r2": values["r2_variation"]}


def _flow_readings(results: StreamResults):
    """Relevés écrits par le flux (vue etat_journalier_barrages) et état du flux ; (None, None) s'il n'y en a pas."""
    try:
        status = results.status()
        rows = results.view(FLOW_VIEW)
    except (ResultsUnavailable, NotFound):
        return None, None
    return [{"date": r["date"], "barrage_id": r["barrage_id"], "taux_pct": r["taux_pct"], "statut": r.get("statut")}
            for r in rows], status


def _forecast(registry: ModelRegistry, results: StreamResults):
    """Prévision du dernier modèle sur les relevés du flux, gardée tant que le modèle et le flux ne changent pas.

    Returns:
        (résultat du service ou None, relevés du flux ou None)
    """
    readings, status = _flow_readings(results)
    version = registry.latest()
    if readings is None or version is None or not readings:
        return None, readings
    key = (str(registry.root), version, status.get("dernier_micro_batch"), results.generated_at())
    with _forecast_lock:
        if _forecast_cache["key"] == key:
            return _forecast_cache["value"], readings
    try:
        service = prediction_service_ready(registry)
        value = service.predict(readings, version)
    except ServiceStarting as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ModelNotFound:
        return None, readings
    with _forecast_lock:
        _forecast_cache.update(key=key, value=value)
    return value, readings


@router.get("/mllib/modele")
def mllib_model(registry: ModelRegistry = Depends(get_registry)) -> dict:
    """État du modèle au format de l'écran MLlib (dernière version du registre)."""
    try:
        meta = registry.metadata()
    except ModelNotFound:
        empty = {"rmse": None, "mae": None, "r2": None}
        return _envelope({"entraine": False, "modele_retenu": None, "horizon_jours": None, "entraine_le": None,
                          "metriques": empty, "reference_naive": dict(empty)})
    test = meta["metriques_test"]
    return _envelope({
        "entraine": True,
        "modele_retenu": "LinearRegression",
        "horizon_jours": meta["horizon_jours"],
        "entraine_le": meta["cree_le"],
        "metriques": _metrics(test["modele"]),
        "reference_naive": _metrics(test["reference_naive"]),
        "version": meta["version"],
        "decoupage": meta["decoupage"],
    }, modele=meta["version"])


@router.get("/mllib/previsions")
def mllib_predictions(registry: ModelRegistry = Depends(get_registry),
                      results: StreamResults = Depends(get_results)) -> dict:
    """Prévisions du dernier modèle sur les derniers relevés du flux (vide sans modèle ou sans relevés)."""
    forecast, _ = _forecast(registry, results)
    rows = [] if forecast is None else [{
        "date_reference": f["date_base"], "barrage_id": f["barrage_id"], "horizon_j": forecast["horizon_jours"],
        "date_prevue": f["date_cible"], "taux_actuel_pct": f["taux_pct"], "taux_prevu_pct": f["taux_prevu_pct"],
        "modele": forecast["version"],
    } for f in forecast["previsions"]]
    meta = {"modele": forecast["version"]} if forecast else {}
    return _envelope({"lignes": rows, "non_prevus": forecast["non_prevus"] if forecast else []},
                     kind="prediction", **meta)


@router.get("/decisions")
def decisions(registry: ModelRegistry = Depends(get_registry),
              results: StreamResults = Depends(get_results)) -> dict:
    """Entrée de l'écran Décision : taux actuels réels, prévision J + h du modèle, seuils du scénario."""
    forecast, readings = _forecast(registry, results)
    current: dict = {}
    for reading in readings or []:
        if reading["barrage_id"] in BARRAGES_PAR_ID and (
                reading["barrage_id"] not in current or reading["date"] > current[reading["barrage_id"]]["date"]):
            current[reading["barrage_id"]] = reading
    predicted = {f["barrage_id"]: f for f in forecast["previsions"]} if forecast else {}
    complete = bool(current) and all(dam in predicted for dam in current)
    horizon = [f"J+{forecast['horizon_jours']}"] if complete else []
    dams = [{
        "id": b.id, "nom": b.nom, "capacite_mm3": b.capacite_mm3,
        "taux_actuel": current[b.id]["taux_pct"],
        "taux_prevus": [predicted[b.id]["taux_prevu_pct"]] if complete else [],
    } for b in BARRAGES if b.id in current]
    meta = {"modele": forecast["version"]} if forecast else {}
    return _envelope({
        "nature_observations": "real",
        "nature_previsions": "prediction",
        "horizon": horizon,
        "seuils_officiels": {"vigilance": None, "alerte": None, "source": None},
        "seuils_scenario": dict(SCENARIO_THRESHOLDS),
        "barrages": dams,
        "date_observation": max((r["date"] for r in current.values()), default=None),
    }, **meta)
