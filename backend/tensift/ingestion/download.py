"""Téléchargement des fichiers officiels.

Chaque fichier est :
  - téléchargé dans un fichier temporaire, puis renommé (jamais de fichier à moitié écrit) ;
  - vérifié : un .xlsx est une archive ZIP, donc commence par « PK » (une page d'erreur HTML est refusée) ;
  - inscrit dans data/raw/manifest.json avec sa taille, son empreinte SHA-256 et la date de téléchargement,
    pour prouver quelle version des données a servi au projet.
"""

from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from ..config import DATASET_URL
from .sources import RESOURCES, Resource

MANIFEST = "manifest.json"
TIMEOUT_S = 60
USER_AGENT = "TensiftFlow/0.1 (projet academique EMSI)"


class DownloadError(RuntimeError):
    """Le fichier n'a pas pu être téléchargé, ou ce n'est pas un classeur Excel."""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def _fetch(resource: Resource, target: Path, opener=urllib.request.urlopen) -> dict:
    request = urllib.request.Request(resource.url, headers={"User-Agent": USER_AGENT})
    partial = target.with_suffix(target.suffix + ".part")
    try:
        with opener(request, timeout=TIMEOUT_S) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise DownloadError(f"{resource.fichier} : réponse HTTP {status}")
            content = response.read()
            last_modified = response.headers.get("Last-Modified") if response.headers else None
    except DownloadError:
        raise
    except Exception as error:  # réseau, délai, DNS…
        raise DownloadError(f"{resource.fichier} : téléchargement impossible ({error})") from error

    if not content.startswith(b"PK"):
        raise DownloadError(f"{resource.fichier} : le contenu reçu n'est pas un classeur Excel (.xlsx)")

    partial.write_bytes(content)
    partial.replace(target)
    return {"last_modified": last_modified}


def download_all(dest: Path, *, force: bool = False, opener=urllib.request.urlopen) -> list[dict]:
    """Télécharge les ressources absentes (ou toutes avec force=True) et met à jour le manifeste.

    Returns:
        les entrées du manifeste, une par fichier.
    """
    dest.mkdir(parents=True, exist_ok=True)
    manifest_path = dest / MANIFEST
    previous = {}
    if manifest_path.exists():
        previous = {entry["fichier"]: entry for entry in json.loads(manifest_path.read_text("utf-8"))["fichiers"]}

    entries = []
    for resource in RESOURCES:
        target = dest / resource.fichier
        entry = previous.get(resource.fichier, {})
        if force or not target.exists():
            info = _fetch(resource, target, opener)
            entry = {
                "telecharge_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "last_modified": info["last_modified"],
            }
        entries.append({
            "fichier": resource.fichier,
            "titre": resource.titre,
            "annee": resource.annee,
            "mois": resource.mois,
            "url": resource.url,
            "octets": target.stat().st_size,
            "sha256": sha256(target),
            "telecharge_le": entry.get("telecharge_le"),
            "last_modified": entry.get("last_modified"),
        })

    manifest_path.write_text(
        json.dumps({"source": DATASET_URL, "licence": "ODbL", "fichiers": entries}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return entries
