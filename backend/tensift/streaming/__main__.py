"""Commande du pipeline de streaming.

    python -m tensift.streaming config                affiche la configuration effective
    python -m tensift.streaming rejouer --vitesse 5    rejoue l'historique jour par jour dans le dossier d'arrivée
    python -m tensift.streaming demarrer --disponibles nettoie les fichiers déjà déposés, puis s'arrête
    python -m tensift.streaming demarrer               écoute et nettoie le dossier d'arrivée en continu (Ctrl+C pour arrêter)
    python -m tensift.streaming reinitialiser --oui    vide le dossier d'arrivée, le point de contrôle, l'état et les résultats du flux

À cette étape, chaque micro-batch est nettoyé et journalisé (S2 : nombre de relevés, jours couverts,
relevés par statut), puis ajouté à l'état du flux (S3) : la table propre cumulée et les vues SQL de la
phase 1 sont reconstruites sur tout l'historique reçu, puis écrites dans data/results/stream (R1).
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import date

from ..spark_session import get_spark
from .config import StreamingConfig
from .cleaning import CleanBatchJournal, clean_stream
from .job import run_available, start_stream
from .replayer import DEFAULT_SECONDS_PER_DAY, SPEED_PRESETS, ReplayControl, Replayer
from .state import StateHandler, StreamState
from .writer import ResultWriter


class _PrintingJournal(CleanBatchJournal):
    """Journal qui affiche aussi chaque micro-batch dans la console."""

    def __call__(self, batch, batch_id):
        before = len(self.entries)
        super().__call__(batch, batch_id)
        for info in self.entries[before:]:
            statuts = ", ".join(f"{n} {s}" for s, n in self.statuts[info.batch_id].items())
            print(f"micro-batch {info.batch_id} : {info.rows} relevés, du {info.first_day} au {info.last_day} ({statuts})",
                  flush=True)


def _config(_args, config: StreamingConfig) -> int:
    for name in ("landing_dir", "checkpoint_path", "state_path", "output_dir", "query_name", "trigger_interval",
                 "max_files_per_trigger", "file_glob"):
        print(f"{name:22} {getattr(config, name)}")
    return 0


def _demarrer(args, config: StreamingConfig) -> int:
    spark = get_spark("streaming")
    journal = _PrintingJournal()

    writer = ResultWriter(config.output_dir)

    def write_results(update):
        writer(update)                           # R1 : vues, mesures et état du flux, par numéro de micro-batch
        print(f"   état cumulé : {len(update.batch_ids)} micro-batch(s) ; résultats écrits dans {config.output_dir}",
              flush=True)

    state = StateHandler(StreamState(spark, config.state_path), on_update=write_results)

    def handler(batch, batch_id):
        journal(clean_stream(batch), batch_id)   # S2 : statuts du micro-batch
        state(batch, batch_id)                   # S3 : état cumulé, table propre et vues reconstruites

    try:
        if args.disponibles:
            run_available(spark, config, handler)
        else:
            print(f"Écoute de {config.landing_dir} (micro-batch toutes les {config.trigger_interval}) — Ctrl+C pour arrêter")
            query = start_stream(spark, config, handler)
            try:
                query.awaitTermination()
            except KeyboardInterrupt:
                query.stop()
        totals = ", ".join(f"{n} {s}" for s, n in journal.total_par_statut().items())
        print(f"{len(journal.entries)} micro-batch(s), {journal.total_rows} relevés ({totals}).")
    finally:
        spark.stop()
    return 0


def _rejouer(args, config: StreamingConfig) -> int:
    from ..config import settings
    from ..ingestion import read_workbooks
    from ..ingestion.sources import RESOURCES

    paths = [settings.data.raw / r.fichier for r in RESOURCES]
    if not all(p.exists() for p in paths):
        print("Fichiers absents : lancer d'abord « python -m tensift.ingestion telecharger ».", file=sys.stderr)
        return 1
    records, _ = read_workbooks(paths)
    replayer = Replayer(config.landing_dir, seconds_per_day=args.secondes_par_jour)
    control = ReplayControl(args.vitesse)
    print(f"Rejeu vers {config.landing_dir} à x{args.vitesse:g} ({replayer.delay(args.vitesse):g} s par jour) — Ctrl+C pour arrêter")
    try:
        report = replayer.replay(records, control, start=args.depuis, end=args.jusqua, max_days=args.jours,
                                 on_day=lambda day, rows: print(f"déposé : {day} ({rows} relevés)", flush=True))
    except KeyboardInterrupt:
        print("Rejeu interrompu : relancer la même commande reprend au jour suivant.")
        return 0
    print(f"{len(report.written)} jour(s) déposé(s), {report.rows} relevés ; {len(report.skipped)} jour(s) déjà présent(s), ignoré(s).")
    return 0


def _reinitialiser(args, config: StreamingConfig) -> int:
    files = sorted(config.landing_dir.glob("releves_*.jsonl*")) if config.landing_dir.exists() else []
    print(f"À supprimer : {len(files)} fichier(s) de relevés dans {config.landing_dir},"
          f" le point de contrôle {config.checkpoint_path}" + (" (absent)" if not config.checkpoint_path.exists() else "")
          + f", l'état {config.state_path}" + (" (absent)" if not config.state_path.exists() else "")
          + f" et les résultats {config.output_dir}" + (" (absents)" if not config.output_dir.exists() else ""))
    if not args.oui:
        print("Rien n'a été supprimé : ajouter --oui pour confirmer.")
        return 1
    for path in files:
        path.unlink()
    shutil.rmtree(config.checkpoint_path, ignore_errors=True)
    shutil.rmtree(config.state_path, ignore_errors=True)
    shutil.rmtree(config.output_dir, ignore_errors=True)
    print("Dossier d'arrivée, point de contrôle, état et résultats du flux réinitialisés.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tensift.streaming", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="commande", required=True)
    commands.add_parser("config", help="afficher la configuration effective").set_defaults(run=_config)
    start = commands.add_parser("demarrer", help="démarrer la requête de streaming")
    start.add_argument("--disponibles", action="store_true", help="traiter les fichiers présents puis s'arrêter")
    start.set_defaults(run=_demarrer)
    replay = commands.add_parser("rejouer", help="rejouer l'historique dans le dossier d'arrivée")
    replay.add_argument("--vitesse", type=float, default=1, help=f"facteur de vitesse, ex. {', '.join(map(str, SPEED_PRESETS))} (défaut 1)")
    replay.add_argument("--secondes-par-jour", type=float, default=DEFAULT_SECONDS_PER_DAY,
                        help=f"durée d'un jour simulé à x1 (défaut {DEFAULT_SECONDS_PER_DAY:g} s)")
    replay.add_argument("--depuis", type=date.fromisoformat, help="premier jour à rejouer (AAAA-MM-JJ)")
    replay.add_argument("--jusqua", type=date.fromisoformat, help="dernier jour à rejouer (AAAA-MM-JJ)")
    replay.add_argument("--jours", type=int, help="nombre maximal de nouveaux jours à déposer")
    replay.set_defaults(run=_rejouer)
    reset = commands.add_parser("reinitialiser", help="vider le dossier d'arrivée et le point de contrôle")
    reset.add_argument("--oui", action="store_true", help="confirmer la suppression")
    reset.set_defaults(run=_reinitialiser)
    args = parser.parse_args(argv)
    return args.run(args, StreamingConfig.from_settings())


if __name__ == "__main__":
    sys.exit(main())
