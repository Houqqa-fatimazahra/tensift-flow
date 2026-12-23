"""Routes du modèle MLlib (M3) : versions enregistrées et prédictions.

    GET  /api/modele                     métadonnées de la dernière version (sans Spark)
    GET  /api/modele/versions            liste des versions (sans Spark)
    GET  /api/modele/versions/{version}  métadonnées d'une version (sans Spark)
    POST /api/modele/predictions         prévision J + h ; corps { releves?, version? }
         - releves fournis : [{date, barrage_id, taux_pct}] ;
         - releves absents : relevés écrits par le flux (vue etat_journalier_barrages, R1).

L'entraînement reste hors de l'API (python -m tensift.ml entrainer). La prédiction utilise le service de
prédiction (tensift/ml/serving.py), qui charge le dernier modèle enregistré : Spark n'est démarré dans l'API
qu'à la première prédiction (relire un modèle MLlib l'exige) ; les autres routes de l'API n'en dépendent pas.

Erreurs : 404 version inconnue ; 422 relevés invalides ou aucune prévision possible ;
503 aucun modèle enregistré, ou aucun relevé écrit par le flux.
"""

from __future__ import annotations

import threading
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from tensift.config import settings
from tensift.ml.registry import ModelNotFound, ModelRegistry

from .results import NotFound, ResultsUnavailable, StreamResults
from .routes import get_results

router = APIRouter(prefix="/api/modele", tags=["modèle MLlib"])
MODELS_DIR = "modeles"            # même dossier que « python -m tensift.ml entrainer » (tensift/ml/__main__.py)
FLOW_VIEW = "etat_journalier_barrages"

_service = None
_service_lock = threading.Lock()


class Releve(BaseModel):
    date: date
    barrage_id: str
    taux_pct: float = Field(allow_inf_nan=False)


class PredictionRequest(BaseModel):
    releves: list[Releve] | None = Field(None, description="absent : relevés écrits par le flux")
    version: str | None = Field(None, description="absente : dernière version enregistrée")


def get_registry() -> ModelRegistry:
    return ModelRegistry(settings.data.processed / MODELS_DIR)


def get_prediction_service(registry: ModelRegistry):
    """Service de prédiction unique de l'API, créé à la première prédiction (démarre Spark).

    Il suit le registre des routes : si ce dossier change, un nouveau service est créé sur la même session Spark.
    """
    global _service
    with _service_lock:
        if _service is None or _service.registry.root != registry.root:
            from tensift.ml.serving import PredictionService
            from tensift.spark_session import get_spark

            spark = _service.spark if _service is not None else get_spark("prediction")
            _service = PredictionService(spark, registry)
        return _service


class ServiceStarting(Exception):
    """Le service de prédiction démarre (Spark, chargement du modèle) : réessayer dans un instant."""


_warmup: dict = {"thread": None, "error": None, "root": None}


def prediction_service_ready(registry: ModelRegistry, wait: float = 10.0):
    """Le service de prédiction, prêt à prédire avec le dernier modèle.

    Le premier démarrage (session Spark, lecture du modèle) peut dépasser le délai du client web (15 s) :
    il est lancé en arrière-plan, et cette fonction attend au plus `wait` secondes avant de lever
    ServiceStarting. Une erreur de démarrage (Java absent, par exemple) est levée en ServiceStarting avec
    son message, et le démarrage sera retenté à l'appel suivant.
    """
    with _service_lock:
        ready = _service is not None and _service.registry.root == registry.root and _service._cache
        thread = _warmup["thread"]
        if not ready and (thread is None or not thread.is_alive()):
            if _warmup["error"] is not None and _warmup["root"] == registry.root:
                error, _warmup["error"] = _warmup["error"], None
                raise ServiceStarting(f"démarrage du service de prédiction impossible : {error}")

            def start():
                try:
                    get_prediction_service(registry).model()
                except Exception as error:          # noqa: BLE001 — rendu à l'appelant suivant
                    _warmup["error"] = error

            _warmup.update(thread=threading.Thread(target=start, name="demarrage-prediction", daemon=True),
                           error=None, root=registry.root)
            _warmup["thread"].start()
            thread = _warmup["thread"]
    if thread is not None and thread.is_alive():
        thread.join(timeout=wait)
        if thread.is_alive():
            raise ServiceStarting("démarrage du service de prédiction (Spark) en cours : réessayer dans un instant")
    if _warmup["error"] is not None and _warmup["root"] == registry.root:
        error, _warmup["error"] = _warmup["error"], None
        raise ServiceStarting(f"démarrage du service de prédiction impossible : {error}")
    return get_prediction_service(registry)


def close_prediction_service() -> None:
    """À l'arrêt de l'API : arrête la session Spark de prédiction, si elle a été démarrée."""
    global _service
    with _service_lock:
        if _service is not None:
            _service.spark.stop()
            _service = None


def _envelope(data, kind: str = "real", **meta) -> dict:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return {"data": data, "meta": {"source": "spark", "kind": kind, "generated_at": now, **meta}}


def _metadata(registry: ModelRegistry, version: str | None):
    try:
        return registry.metadata(version)
    except ModelNotFound as error:
        raise HTTPException(status_code=503 if version is None else 404, detail=str(error)) from error


@router.get("")
def latest_model(registry: ModelRegistry = Depends(get_registry)) -> dict:
    """Métadonnées de la dernière version : horizon, features, paramètres, découpage, métriques, coefficients."""
    metadata = _metadata(registry, None)
    return _envelope(metadata, modele=metadata["version"])


@router.get("/versions")
def versions(registry: ModelRegistry = Depends(get_registry)) -> dict:
    """Versions enregistrées, de la plus ancienne à la plus récente, avec leurs métriques de test."""
    items = []
    for version in registry.versions():
        meta = registry.metadata(version)
        test = meta["metriques_test"]
        items.append({"version": version, "cree_le": meta["cree_le"], "horizon_jours": meta["horizon_jours"],
                      "rmse_modele": test["modele"]["rmse"], "rmse_reference_naive": test["reference_naive"]["rmse"],
                      "mae_modele": test["modele"]["mae"], "mae_reference_naive": test["reference_naive"]["mae"]})
    return _envelope({"versions": items, "derniere": registry.latest()})


@router.get("/versions/{version}")
def version_metadata(version: str, registry: ModelRegistry = Depends(get_registry)) -> dict:
    metadata = _metadata(registry, version)
    return _envelope(metadata, modele=version)


@router.post("/predictions")
def predictions(request: PredictionRequest | None = None,
                registry: ModelRegistry = Depends(get_registry),
                results: StreamResults = Depends(get_results)) -> dict:
    """Prévoit le taux au jour J + h pour le dernier jour J de chaque barrage des relevés."""
    request = request or PredictionRequest()
    _metadata(registry, request.version)                      # 503 / 404 avant de démarrer Spark
    if request.releves is not None:
        readings, origin = [r.model_dump() for r in request.releves], "requete"
    else:
        try:
            readings = [{"date": r["date"], "barrage_id": r["barrage_id"], "taux_pct": r["taux_pct"],
                         "statut": r.get("statut")} for r in results.view(FLOW_VIEW)]
        except (ResultsUnavailable, NotFound) as error:
            raise HTTPException(status_code=503, detail=f"aucun relevé du flux : {error}") from error
        origin = "flux"
    if not readings:
        raise HTTPException(status_code=422, detail="aucun relevé fourni")
    service = get_prediction_service(registry)
    try:
        result = service.predict(readings, request.version)
    except ModelNotFound as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if not result["previsions"]:
        reasons = " ; ".join(f"{m['barrage_id']} : {m['raison']}" for m in result["non_prevus"])
        raise HTTPException(status_code=422, detail=f"aucune prévision possible ({reasons})")
    return _envelope(result, kind="prediction", modele=result["version"], origine=origin)
