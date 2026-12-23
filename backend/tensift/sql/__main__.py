"""Commande de l'étape 3.

    python -m tensift.sql                         exécute toutes les vues sur data/processed/releves_propres
                                                  et écrit les résultats dans data/results/sql/*.json
    python -m tensift.sql --explain bassin_journalier   affiche le plan d'exécution Spark d'une vue
"""

from __future__ import annotations

import argparse
import sys

from ..clean.__main__ import TABLE_DIR
from ..clean.storage import read_clean_table
from ..config import settings
from ..spark_session import get_spark
from .runner import export_results, load_views, run_views


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tensift.sql", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--explain", metavar="VUE", help="afficher le plan d'exécution de cette vue")
    args = parser.parse_args(argv)

    table = settings.data.processed / TABLE_DIR
    if not table.exists():
        print("Table propre absente : lancer d'abord « python -m tensift.clean ».", file=sys.stderr)
        return 1

    spark = get_spark("spark-sql")
    try:
        results = run_views(spark, read_clean_table(spark, table))
        if args.explain:
            if args.explain not in results:
                print(f"Vue inconnue : {args.explain}. Vues : {', '.join(results)}", file=sys.stderr)
                return 1
            results[args.explain].explain(mode="formatted")
            return 0
        target = settings.data.results / "sql"
        exported = export_results(results, target)
        # Les comptes viennent de l'export : aucun calcul Spark supplémentaire.
        for view in load_views():
            detail = f"{exported[view.name]:>5} lignes" if view.name in exported else "  vue interne, non exportée"
            print(f"{view.order:02d} {view.name:28} {detail}")
        print(f"Résultats : {target}")
    finally:
        spark.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
