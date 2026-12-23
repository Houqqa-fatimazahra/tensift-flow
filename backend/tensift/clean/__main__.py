"""Commande de l'étape 2.

    python -m tensift.clean                       construit la table propre et l'écrit dans data/processed
    python -m tensift.clean --json rapport.json   enregistre aussi le rapport de qualité
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..config import settings
from ..ingestion.layout import LayoutError
from ..ingestion.sources import RESOURCES
from ..ingestion.spark_reader import read_raw_dataframe
from ..spark_session import get_spark
from .build import build_clean_table
from .quality import quality_report
from .storage import read_clean_table, write_clean_table

TABLE_DIR = "releves_propres"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tensift.clean", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", help="enregistrer le rapport de qualité dans ce fichier")
    args = parser.parse_args(argv)

    paths = [settings.data.raw / r.fichier for r in RESOURCES]
    if not all(p.exists() for p in paths):
        print("Fichiers absents : lancer d'abord « python -m tensift.ingestion telecharger ».", file=sys.stderr)
        return 1

    spark = get_spark("table-propre")
    try:
        raw, _ = read_raw_dataframe(spark, paths)
        target = settings.data.processed / TABLE_DIR
        write_clean_table(build_clean_table(raw), target)
        stored = read_clean_table(spark, target)
        report = quality_report(stored)
        _print_report(target, stored, report)
    except LayoutError as error:
        print(f"Structure non reconnue : {error}", file=sys.stderr)
        return 1
    finally:
        spark.stop()

    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
        print(f"Rapport : {args.json}")
    return 0


def _print_report(target, stored, report) -> None:
    print(f"Table propre : {target}  ({report['lignes']} lignes, {report['periode']['debut']} → {report['periode']['fin']})")
    print("Statuts :", ", ".join(f"{k} = {v}" for k, v in report["statuts"].items()))
    for rule in report["regles"]:
        if rule["lignes"]:
            print(f"  ! {rule['code']} ({rule['statut']}) : {rule['lignes']} ligne(s)")
    stored.filter("statut != 'valide'").select(
        "date", "barrage_id", "reserve_mm3", "taux_pct", "taux_publie_pct", "statut", "anomalies",
    ).show(truncate=False)
    if report["jours_sans_releve_utilisable"]:
        print("Jours sans relevé utilisable :", report["jours_sans_releve_utilisable"])

if __name__ == "__main__":
    sys.exit(main())
