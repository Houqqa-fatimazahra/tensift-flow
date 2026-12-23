"""Commande de l'étape 1.

    python -m tensift.ingestion telecharger [--force]   télécharge les 4 fichiers dans data/raw
    python -m tensift.ingestion analyser                 lit les fichiers et affiche le rapport de lecture
    python -m tensift.ingestion analyser --spark         idem, puis charge les relevés dans Spark (aperçu)
    python -m tensift.ingestion analyser --json rapport.json   enregistre le rapport complet
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..config import settings
from .download import DownloadError, download_all
from .layout import LayoutError
from .reader import read_workbooks
from .sources import RESOURCES


def _telecharger(args) -> int:
    try:
        entries = download_all(settings.data.raw, force=args.force)
    except DownloadError as error:
        print(f"Échec : {error}", file=sys.stderr)
        return 1
    for entry in entries:
        print(f"{entry['fichier']:42} {entry['octets']:>9} octets  sha256 {entry['sha256'][:12]}…")
    print(f"Manifeste : {settings.data.raw / 'manifest.json'}")
    return 0


def _analyser(args) -> int:
    paths = [settings.data.raw / r.fichier for r in RESOURCES]
    missing = [p.name for p in paths if not p.exists()]
    if missing:
        print(f"Fichiers absents ({', '.join(missing)}) : lancer d'abord « telecharger ».", file=sys.stderr)
        return 1
    try:
        records, reports = read_workbooks(paths)
    except LayoutError as error:
        print(f"Structure non reconnue : {error}", file=sys.stderr)
        return 1

    for report in reports:
        layout = report.mise_en_page
        print(f"\n{report.fichier}  ({report.mois}, feuille « {report.feuille} »)")
        print(f"  mois lu dans      : {report.source_du_mois}")
        print(f"  « JOUR » en {layout['cellule_jour']} · noms ligne {layout['ligne_noms']} · "
              f"capacités ligne {layout['ligne_capacites']} · données lignes {layout['lignes_donnees']}")
        print(f"  {report.jours} jours, {report.releves} relevés, taux publiés avec jusqu'à {report.decimales_max_taux} décimales")
        for anomaly in report.anomalies:
            print(f"  ! {anomaly['date']} {anomaly['barrage_id']} ({anomaly['cellules']}) : {', '.join(anomaly['signalements'])}")
        for note in report.notes:
            print(f"  · {note}")
    print(f"\nTotal : {len(records)} relevés bruts.")

    if args.json:
        Path(args.json).write_text(json.dumps([r.to_dict() for r in reports], ensure_ascii=False, indent=2), "utf-8")
        print(f"Rapport : {args.json}")

    if args.spark:
        from ..spark_session import get_spark
        from .spark_reader import read_raw_dataframe

        spark = get_spark("ingestion")
        frame, _ = read_raw_dataframe(spark, paths)
        frame.printSchema()
        frame.groupBy("fichier").count().orderBy("fichier").show(truncate=False)
        spark.stop()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tensift.ingestion", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="commande", required=True)
    fetch = commands.add_parser("telecharger", help="télécharger les fichiers officiels")
    fetch.add_argument("--force", action="store_true", help="retélécharger même si les fichiers existent")
    fetch.set_defaults(run=_telecharger)
    analyse = commands.add_parser("analyser", help="lire les fichiers et afficher le rapport")
    analyse.add_argument("--spark", action="store_true", help="charger aussi les relevés dans Spark")
    analyse.add_argument("--json", help="enregistrer le rapport complet dans ce fichier")
    analyse.set_defaults(run=_analyser)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
