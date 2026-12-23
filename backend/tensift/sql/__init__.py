"""Étape 3 du pipeline : les vues Spark SQL.

    queries/*.sql  une requête par fichier, numérotée dans l'ordre des dépendances
                   (toute la logique de calcul est là, en SQL exécuté par Spark)
    contract.py    colonnes et types attendus de chaque vue, liste des vues internes (non exportées)
    runner.py      charge les fichiers .sql, les exécute dans l'ordre, exporte les vues publiques en JSON
    __main__.py    commande : python -m tensift.sql [--explain vue]

Le code Python ne calcule rien : il lit, exécute et exporte.
"""

from .contract import INTERNAL_VIEWS, VIEW_CONTRACTS
from .runner import QUERIES_DIR, SqlView, export_results, load_views, run_views

__all__ = ["INTERNAL_VIEWS", "QUERIES_DIR", "SqlView", "VIEW_CONTRACTS", "export_results", "load_views", "run_views"]
