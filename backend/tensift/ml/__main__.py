"""Commande de la phase 3 (MLlib).

    python -m tensift.ml features                    jeu de features M1 → data/processed/features_m1 (Parquet)
    python -m tensift.ml features --horizon 3        cible à J+3 au lieu de J+1
    python -m tensift.ml features --json rapport.json  enregistre aussi le bilan (lignes retenues, exclusions)
    python -m tensift.ml entrainer                   M2 : entraîne la régression, l'évalue contre la référence naïve,
                                                     l'enregistre dans le registre (data/processed/modeles/vNNNN)
    python -m tensift.ml entrainer --json ../docs/mllib_resultats.json   enregistre aussi les résultats
    python -m tensift.ml modeles                     M3 : liste les versions enregistrées (sans Spark)
    python -m tensift.ml predire                     M3 : prévision J + h à partir de la table propre, avec le
                                                     dernier modèle (--version vNNNN pour une autre version)

Entrée : la table propre (data/processed/releves_propres, produite par « python -m tensift.clean »).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..clean.__main__ import TABLE_DIR
from ..clean.storage import read_clean_table
from ..config import settings
from ..spark_session import get_spark
from .features import DEFAULT_HORIZON_DAYS, build_feature_dataset, build_feature_table, feature_report

FEATURES_DIR = "features_m1"
MODELS_DIR = "modeles"


def registry():
    from .registry import ModelRegistry

    return ModelRegistry(settings.data.processed / MODELS_DIR)


def _clean_table(spark):
    return read_clean_table(spark, settings.data.processed / TABLE_DIR)


def _entrainer(args) -> int:
    from .training import train_and_evaluate

    if not (settings.data.processed / TABLE_DIR).exists():
        print("Table propre absente : lancer d'abord « python -m tensift.clean ».", file=sys.stderr)
        return 1
    spark = get_spark("mllib-entrainement")
    try:
        result = train_and_evaluate(_clean_table(spark), args.horizon)
        version = registry().save(result)
        report = result.report()
        split, test = report["decoupage"], report["metriques_test"]
        print(f"Entraînement : du {split['entrainement']['du']} au {split['entrainement']['au']} "
              f"({split['entrainement']['lignes']} lignes) ; test : du {split['test']['du']} au {split['test']['au']} "
              f"({split['test']['lignes']} lignes)")
        for name in ("modele", "reference_naive"):
            m = test[name]
            print(f"  {name:16} MAE {m['mae']:.3f}  RMSE {m['rmse']:.3f}  R² taux {m['r2_taux']:.3f}  "
                  f"R² variation {m['r2_variation']:.3f}")
        print(f"  gain de RMSE du modèle sur la référence naïve : {test['gain_rmse_pct']:.1f} %")
        print(f"Modèle enregistré : version {version} ({settings.data.processed / MODELS_DIR / version})")
        if args.json:
            Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", "utf-8")
    finally:
        spark.stop()
    return 0


def _features(args) -> int:
    source = settings.data.processed / TABLE_DIR
    if not source.exists():
        print("Table propre absente : lancer d'abord « python -m tensift.clean ».", file=sys.stderr)
        return 1
    spark = get_spark("mllib-features")
    try:
        clean = read_clean_table(spark, source)
        dataset, _ = build_feature_dataset(clean, args.horizon)
        target = settings.data.processed / FEATURES_DIR
        dataset.write.mode("overwrite").parquet(str(target))
        report = feature_report(clean, build_feature_table(clean, args.horizon), args.horizon)
        print(f"Jeu de features écrit dans {target}")
        for key, value in report.items():
            print(f"  {key:30} {value}")
        if args.json:
            Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", "utf-8")
    finally:
        spark.stop()
    return 0


def _modeles(_args) -> int:
    reg = registry()
    versions = reg.versions()
    if not versions:
        print("Aucun modèle enregistré : lancer « python -m tensift.ml entrainer ».")
        return 0
    for version in versions:
        meta = reg.metadata(version)
        test = meta["metriques_test"]
        print(f"{version}  {meta['cree_le']}  horizon {meta['horizon_jours']} j  "
              f"RMSE test {test['modele']['rmse']:.3f} (naïve {test['reference_naive']['rmse']:.3f})"
              + ("  ← dernière" if version == versions[-1] else ""))
    return 0


def _predire(args) -> int:
    from .registry import ModelNotFound
    from .serving import PredictionService

    if not (settings.data.processed / TABLE_DIR).exists():
        print("Table propre absente : lancer d'abord « python -m tensift.clean ».", file=sys.stderr)
        return 1
    spark = get_spark("mllib-prediction")
    try:
        rows = _clean_table(spark).where("statut <> 'rejete'").select("date", "barrage_id", "statut", "taux_pct").collect()
        try:
            result = PredictionService(spark, registry()).predict([r.asDict() for r in rows], args.version)
        except ModelNotFound as error:
            print(str(error), file=sys.stderr)
            return 1
        print(f"Modèle {result['version']} (horizon {result['horizon_jours']} j)")
        for f in result["previsions"]:
            print(f"  {f['barrage_id']:38} {f['date_base']} → {f['date_cible']} : {f['taux_pct']:.2f} % → "
                  f"{f['taux_prevu_pct']:.2f} % (variation {f['variation_prevue_pts']:+.3f} pt)")
        for m in result["non_prevus"]:
            print(f"  {m['barrage_id']:38} non prévu : {m['raison']}")
    finally:
        spark.stop()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tensift.ml", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="commande", required=True)
    features = commands.add_parser("features", help="construire le jeu de features M1")
    features.add_argument("--horizon", type=int, default=DEFAULT_HORIZON_DAYS,
                          help=f"horizon de la cible, en jours (défaut {DEFAULT_HORIZON_DAYS})")
    features.add_argument("--json", help="enregistrer le bilan dans ce fichier")
    features.set_defaults(run=_features)
    train = commands.add_parser("entrainer", help="M2 : entraîner et évaluer la régression MLlib")
    train.add_argument("--horizon", type=int, default=DEFAULT_HORIZON_DAYS,
                       help=f"horizon de la cible, en jours (défaut {DEFAULT_HORIZON_DAYS})")
    train.add_argument("--json", help="enregistrer les résultats dans ce fichier")
    train.set_defaults(run=_entrainer)
    models = commands.add_parser("modeles", help="M3 : lister les modèles enregistrés")
    models.set_defaults(run=_modeles)
    forecast = commands.add_parser("predire", help="M3 : prévoir à partir de la table propre avec un modèle enregistré")
    forecast.add_argument("--version", help="version du modèle (défaut : la dernière)")
    forecast.set_defaults(run=_predire)
    args = parser.parse_args(argv)
    if getattr(args, "horizon", 1) < 1:
        parser.error("--horizon doit valoir au moins 1")
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
