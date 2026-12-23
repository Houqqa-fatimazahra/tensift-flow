"""Exécution des vues Spark SQL et export des résultats.

Chaque fichier queries/NN_nom.sql contient une seule instruction « CREATE OR REPLACE TEMP VIEW nom AS … ».
Les fichiers sont exécutés dans l'ordre de leur numéro : une vue peut utiliser les vues précédentes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from ..clean.storage import register_view
from .contract import INTERNAL_VIEWS

if TYPE_CHECKING:
    from pyspark.sql import DataFrame, SparkSession

QUERIES_DIR = Path(__file__).with_name("queries")
_FILE_NAME = re.compile(r"^(\d{2})_([a-z0-9_]+)\.sql$")
_CREATE = re.compile(r"CREATE\s+OR\s+REPLACE\s+TEMP\s+VIEW\s+([a-z0-9_]+)\s+AS\b", re.IGNORECASE)


@dataclass(frozen=True)
class SqlView:
    order: int
    name: str
    path: Path
    sql: str

    @property
    def description(self) -> str:
        """Commentaire d'en-tête du fichier (lignes « -- » avant le CREATE)."""
        lines = []
        for line in self.sql.splitlines():
            if not line.startswith("--"):
                break
            lines.append(line[2:].strip())
        return " ".join(lines)


def load_views(directory: Path = QUERIES_DIR) -> list[SqlView]:
    """Lit et vérifie les fichiers .sql : nom conforme, une seule vue, nom de vue = nom de fichier."""
    views = []
    for path in sorted(directory.glob("*.sql")):
        match = _FILE_NAME.match(path.name)
        if not match:
            raise ValueError(f"{path.name} : nom attendu « NN_nom_de_vue.sql »")
        sql = path.read_text("utf-8").strip().rstrip(";")
        created = _CREATE.findall(sql)
        if created != [match.group(2)]:
            raise ValueError(f"{path.name} : une seule instruction CREATE OR REPLACE TEMP VIEW {match.group(2)} attendue")
        views.append(SqlView(int(match.group(1)), match.group(2), path, sql))
    orders = [v.order for v in views]
    if len(set(orders)) != len(orders):
        raise ValueError("deux fichiers .sql portent le même numéro")
    return views


def run_views(spark: "SparkSession", clean: "DataFrame", views: list[SqlView] | None = None) -> dict[str, "DataFrame"]:
    """Expose la table propre sous « releves_propres », exécute chaque vue et renvoie {nom: DataFrame}."""
    register_view(clean)
    results = {}
    for view in views or load_views():
        spark.sql(view.sql)
        results[view.name] = spark.table(view.name)
    return results


def _json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, list):
        return [_json_value(v) for v in value]
    return value


def to_records(frame: "DataFrame") -> list[dict]:
    """Lignes d'une vue → objets JSON (dates ISO 8601, noms de colonnes conservés)."""
    return [{key: _json_value(value) for key, value in row.asDict().items()} for row in frame.collect()]


# Ordre de tri des exports : déterministe, lisible, identique à chaque exécution
_SORT = {
    "etat_journalier_barrages": ["date", "barrage_id"],
    "bassin_journalier": ["date"],
    "agregats_mensuels_barrages": ["annee", "mois", "barrage_id"], "agregats_mensuels_bassin": ["annee", "mois"],
    "statistiques_barrages": ["barrage_id"], "calendrier": ["date"],
}


def export_results(results: dict[str, "DataFrame"], directory: Path) -> dict[str, int]:
    """Écrit un fichier JSON par vue exportée (tableau d'objets), prêt à être servi tel quel par l'API.

    Les vues internes (INTERNAL_VIEWS) ne sont pas exportées. Les fichiers .json du dossier qui ne
    correspondent plus à une vue exportée (vue supprimée ou devenue interne) sont retirés :
    l'API ne pourra pas servir un résultat périmé.

    Returns:
        {nom de la vue: nombre de lignes exportées}, sans nouveau calcul Spark.
    """
    directory.mkdir(parents=True, exist_ok=True)
    exported = {}
    for name, frame in results.items():
        if name in INTERNAL_VIEWS:
            continue
        ordered = frame.orderBy(*_SORT[name]) if name in _SORT else frame
        records = to_records(ordered)
        (directory / f"{name}.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), "utf-8")
        exported[name] = len(records)
    for stale in directory.glob("*.json"):
        if stale.stem not in exported:
            stale.unlink()
    return exported
