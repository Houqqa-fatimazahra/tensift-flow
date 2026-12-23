"""Point d'entrée de l'API.

Lancement (depuis le dossier backend) :
    uvicorn api.main:app --reload --port 8000

Routes de lecture des résultats du pipeline Spark (barrages, état du flux, vues, mesures) : routes.py.
Routes de pilotage du pipeline (état, démarrage, pause, reprise, arrêt, vitesse, réinitialisation) : streaming_routes.py.
Routes au format exact du contrat de l'application web (calendrier, bassin-jour, extrait, pipeline) : contract_routes.py.
Routes du modèle MLlib (versions enregistrées, prédictions) : model_routes.py.
Routes au format des écrans MLlib et Décision (modèle, prévisions, décisions) : mllib_routes.py.
Les prévisions et alertes (MLlib) auront leur propre routeur, ajouté ici avec app.include_router(...).
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from tensift import __version__
from tensift.barrages import BARRAGES, capacite_totale_mm3
from tensift.config import DATASET_URL, settings

from .contract_routes import router as contract_router
from .mllib_routes import router as mllib_router
from .webapp import router as webapp_router
from .model_routes import close_prediction_service
from .model_routes import router as model_router
from .routes import router as results_router
from .streaming_routes import close_controller, get_controller
from .streaming_routes import router as streaming_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Au démarrage : crée l'arborescence data/ si elle n'existe pas encore. À l'arrêt : arrête le pipeline."""
    settings.data.ensure()
    get_controller().preload()          # lecture des fichiers officiels en arrière-plan (lente)
    yield
    close_controller()
    close_prediction_service()


app = FastAPI(
    title="Tensift Flow API",
    version=__version__,
    description="Backend Spark de l'application d'aide à la décision sur les barrages du Tensift.",
    lifespan=lifespan,
)

# Autorise l'application web à appeler l'API pendant le développement.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


app.include_router(results_router)
app.include_router(streaming_router)
app.include_router(contract_router)
app.include_router(model_router)
app.include_router(mllib_router)


@app.get("/api/health", tags=["système"])
def health() -> dict:
    """État de l'API, utilisé par l'interface pour afficher le statut du backend."""
    return {"status": "ok", "version": __version__}


@app.get("/api/meta", tags=["système"])
def meta() -> dict:
    """Informations générales sur le projet et sa source de données."""
    return {
        "projet": "Tensift Flow",
        "source": {
            "nom": "Situation journalière des barrages dans le bassin du Tensift",
            "producteur": "Agence du bassin hydraulique de Tensift",
            "url": DATASET_URL,
            "licence": "ODbL",
        },
        "barrages": [b.to_dict() for b in BARRAGES],
        "capacite_totale_mm3": capacite_totale_mm3(),
    }


# En dernier : l'application web compilée (web/dist) sur toutes les adresses hors /api (démo hors ligne).
app.include_router(webapp_router)
