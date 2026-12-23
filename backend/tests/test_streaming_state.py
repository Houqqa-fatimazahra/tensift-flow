"""S3 : état du flux. Le pipeline Structured Streaming doit produire les mêmes résultats SQL que la phase 1.

Méthode : les résultats sont comparés sous leur forme d'export JSON (export_results de la phase 1),
octet pour octet. Référence : le traitement par lots de la phase 1 (build_clean_table puis run_views)
sur exactement les mêmes relevés, et pour l'historique officiel, les exports JSON livrés en phase 1.
Chaque test travaille dans des dossiers temporaires ; rien n'est écrit dans data/.
"""

from datetime import date, timedelta

import pytest

from tensift.clean import build_clean_table
from tensift.config import settings
from tensift.ingestion import read_workbooks
from tensift.ingestion.spark_reader import raw_schema, read_raw_dataframe
from tensift.sql.runner import export_results, run_views
from tensift.streaming import (
    Replayer, ResultWriter, StateHandler, StreamState, StreamingConfig, landing_file_name, run_available,
)
from test_streaming_clean import TAKERKOUST, drop, record

PHASE1_EXPORTS = settings.data.results / "sql"


def exported(results, directory) -> dict[str, bytes]:
    """Exports JSON de la phase 1 ({vue: contenu du fichier}) pour un ensemble de vues."""
    export_results(results, directory)
    return {p.stem: p.read_bytes() for p in sorted(directory.glob("*.json"))}


def batch_reference(spark, config, days, directory) -> dict[str, bytes]:
    """Phase 1 par lots sur les fichiers de ces jours : build_clean_table → run_views → exports."""
    raw = spark.read.schema(raw_schema()).json([str(config.landing_dir / landing_file_name(d)) for d in days])
    return exported(run_views(spark, build_clean_table(raw)), directory)


def day_records(d: date) -> list[dict]:
    """Cinq barrages ne sont pas nécessaires : deux suffisent, avec une valeur à vérifier et une rejetée."""
    rows = [record(d, reserve_mm3=28.0 + d.day / 10, taux_pct=round((28.0 + d.day / 10) / 57.45 * 100, 2)),
            record(d, TAKERKOUST, capacite_mm3=50.82, reserve_mm3=40.0 - d.day / 20, taux_pct=78.0)]
    if d.day == 3:
        rows[1]["reserve_mm3"] = None                           # rejeté : réserve absente
    return rows


@pytest.fixture
def config(tmp_path):
    return StreamingConfig(landing_dir=tmp_path / "landing", checkpoint_dir=tmp_path / "checkpoints",
                           output_dir=tmp_path / "results" / "stream")


# ---------- L'état ----------

def test_chemin_de_l_etat_a_cote_du_point_de_controle(config):
    assert config.state_path == config.checkpoint_dir / "releves_landing_etat"


def test_etat_vide(spark, config):
    state = StreamState(spark, config.state_path)
    assert state.batch_ids() == []
    assert state.raw().columns == raw_schema().fieldNames() and state.raw().count() == 0
    assert state.clean().count() == 0


def test_meme_micro_batch_remplace_jamais_double(spark, config):
    d = date(2026, 8, 1)
    drop(config, d, day_records(d))
    batch = spark.read.schema(raw_schema()).json(str(config.landing_dir))
    state = StreamState(spark, config.state_path)
    state.append(batch, 0)
    state.append(batch, 0)                                       # Spark redonne le micro-batch 0
    assert state.batch_ids() == [0] and state.raw().count() == 2


def test_etat_persistant_puis_efface(spark, config):
    d = date(2026, 8, 1)
    drop(config, d, day_records(d))
    StreamState(spark, config.state_path).append(spark.read.schema(raw_schema()).json(str(config.landing_dir)), 4)
    reopened = StreamState(spark, config.state_path)             # nouveau processus : l'état est sur disque
    assert reopened.batch_ids() == [4] and reopened.raw().count() == 2
    reopened.clear()
    assert reopened.batch_ids() == [] and not config.state_path.exists()


def test_doublons_entre_micro_batchs_detectes_dans_la_table_cumulee(spark, config):
    """La table cumulée est reconstruite par build_clean_table : les règles de doublon s'appliquent à nouveau."""
    d = date(2026, 8, 1)
    drop(config, d, [record(d)])
    drop(config, d + timedelta(days=1), [record(d, cellule_reserve="B99", reserve_mm3=30.0)])  # même jour, autre valeur
    handler = StateHandler(StreamState(spark, config.state_path))
    run_available(spark, config, handler)
    rows = handler.state.clean().collect()
    assert len(rows) == 2 and {r.statut for r in rows} == {"rejete"}
    assert all("doublon_contradictoire" in r.anomalies for r in rows)


# ---------- Résultats SQL identiques à la phase 1 ----------

def test_resultats_sql_identiques_au_lot_apres_chaque_micro_batch(spark, config, tmp_path):
    """Huit jours à cheval sur deux mois : après chaque micro-batch, les 7 vues exportées = phase 1 sur ces jours."""
    days = [date(2026, 8, 28) + timedelta(days=i) for i in range(8)]
    for d in days:
        drop(config, d, day_records(d))
    captured = {}
    handler = StateHandler(StreamState(spark, config.state_path),
                           on_update=lambda u: captured.__setitem__(u.batch_id, exported(u.views, tmp_path / f"flux{u.batch_id}")))
    run_available(spark, config, handler)

    assert sorted(captured) == list(range(8))
    for batch_id in range(8):
        expected = batch_reference(spark, config, days[:batch_id + 1], tmp_path / f"lot{batch_id}")
        assert len(expected) == 7 and captured[batch_id] == expected


def test_redemarrage_du_processus_sans_perte_de_l_historique(spark, config, tmp_path):
    days = [date(2026, 9, 1) + timedelta(days=i) for i in range(6)]
    for d in days[:3]:
        drop(config, d, day_records(d))
    run_available(spark, config, StateHandler(StreamState(spark, config.state_path)))
    for d in days[3:]:
        drop(config, d, day_records(d))
    restarted = StateHandler(StreamState(spark, config.state_path))  # nouveaux objets, même disque
    run_available(spark, config, restarted)

    assert restarted.updates == [3, 4, 5] and restarted.state.batch_ids() == list(range(6))
    assert exported(restarted.state.views(), tmp_path / "flux") == batch_reference(spark, config, days, tmp_path / "lot")


def test_panne_apres_mise_a_jour_de_l_etat(spark, config, tmp_path):
    """Panne après l'écriture de l'état du micro-batch 1, avant sa validation : il est redonné, l'état reste juste."""
    days = [date(2026, 10, 1) + timedelta(days=i) for i in range(3)]
    for d in days:
        drop(config, d, day_records(d))
    handler, crash = StateHandler(StreamState(spark, config.state_path)), {"pending": True}

    def fragile(batch, batch_id):
        handler(batch, batch_id)
        if batch_id == 1 and crash["pending"]:
            crash["pending"] = False
            raise RuntimeError("panne simulée")

    with pytest.raises(RuntimeError):
        run_available(spark, config, fragile)
    run_available(spark, config, fragile)

    assert handler.updates == [0, 1, 1, 2]                      # le micro-batch 1 a été redonné
    assert handler.state.batch_ids() == [0, 1, 2] and handler.state.raw().count() == 6
    assert exported(handler.state.views(), tmp_path / "flux") == batch_reference(spark, config, days, tmp_path / "lot")


def test_historique_officiel_resultats_identiques_aux_exports_de_la_phase_1(spark, config, tmp_path, real_files):
    """122 jours officiels rejoués, un par micro-batch. Après le 7e jour et la fin d'août : identiques au lot
    sur les mêmes jours. Après le dernier : identiques, octet pour octet, aux exports JSON livrés en phase 1,
    et les vues écrites par R1 (ResultWriter) aussi."""
    records, _ = read_workbooks(real_files)
    Replayer(config.landing_dir, seconds_per_day=0).replay(records)
    checkpoints = {6: date(2026, 8, 7), 30: date(2026, 8, 31), 121: date(2026, 11, 30)}
    captured = {}

    def on_update(update):
        if update.batch_id in checkpoints:
            captured[update.batch_id] = exported(update.views, tmp_path / f"flux{update.batch_id}")
        if update.batch_id == 121:
            ResultWriter(config.output_dir)(update)

    handler = StateHandler(StreamState(spark, config.state_path), on_update=on_update)
    run_available(spark, config, handler)
    assert handler.updates == list(range(122))

    raw, _ = read_raw_dataframe(spark, real_files)
    for batch_id in (6, 30):
        subset = raw.where(raw.date <= checkpoints[batch_id])
        assert captured[batch_id] == exported(run_views(spark, build_clean_table(subset)), tmp_path / f"lot{batch_id}")
    phase1 = {p.stem: p.read_bytes() for p in sorted(PHASE1_EXPORTS.glob("*.json"))}
    assert len(phase1) == 7 and captured[121] == phase1
    written = {p.stem: p.read_bytes() for p in sorted((config.output_dir / "vues").glob("*.json"))}
    assert written == phase1
