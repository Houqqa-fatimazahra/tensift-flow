"""Service de l'application web compilée (web/dist) par l'API : un seul processus, une seule adresse.

Pour la démonstration hors ligne : « npm run build » est fait à l'avance ; le jour J, l'API sert à la fois
/api/… et l'application, sans Node ni serveur de développement. Les appels de l'application vers « /api »
restent sur la même origine : aucun proxy à configurer.

  - un fichier existant de web/dist est servi tel quel (scripts, styles, polices, icône) ;
  - toute autre adresse hors /api renvoie index.html : l'application gère ses routes (/console…) ;
  - une adresse /api inconnue reste une erreur 404 de l'API ;
  - sans web/dist, aucune adresse hors /api n'est servie (404 avec la commande à lancer).
Le dossier peut être changé par la variable TENSIFT_WEB_DIST.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from tensift.config import PROJECT_ROOT

router = APIRouter(include_in_schema=False)


def web_dist() -> Path:
    return Path(os.environ.get("TENSIFT_WEB_DIST", PROJECT_ROOT / "web" / "dist"))


@router.get("/{path:path}")
def web_app(path: str) -> FileResponse:
    if path == "api" or path.startswith("api/"):
        raise HTTPException(status_code=404, detail="route d'API inconnue")
    root = web_dist().resolve()
    index = root / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="application web non compilée : lancer « python lancer.py preparer »")
    candidate = (root / path).resolve()
    if path and candidate.is_file() and root in candidate.parents:
        return FileResponse(candidate)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
