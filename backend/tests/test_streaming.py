"""Architecture du streaming : configuration, source, traitement des micro-batchs, point de contrôle.

Aucune logique métier n'est testée ici (voir test_streaming_clean.py) : seulement le comportement du pipeline.
Chaque test travaille dans des dossiers temporaires et n'écrit rien dans data/.
"""

import json
import os
from dataclasses import replace
from datetime import date

import pytest

from tensift.ingestion.spark_reader import raw_schema
from tensift.streaming import (
    BatchJournal, StreamingConfig, landing_file_name, landing_schema, read_landing, run_available, start_stream,
)

DAMS = ("yacoub-el-mansour", "lalla-takerkoust")


def record(day: date, dam: str) -> dict:
    """Un relevé brut valide, au format d'une ligne déposée (mêmes colonnes que raw_schema)."""
    return {
        "fichier": "data_barrages_tensift_aout_2026.xlsx", "feuille": "Août_2026", "date": day.isoformat(),
        "jour": day.day, "barrage_id": dam, "barrage_nom_source": dam, "capacite_mm3": 50.0,
        "reserve_mm3": 40.0, "taux_pct": 80.0, "reserve_brut": "40.0", "taux_brut": "80.0",
        "cellule_reserve": "B4", "cellule_taux": "C4", "anomalies": [],
    }


def drop_day(config: StreamingConfig, day: date, dams=DAMS) -> None:
    """Dépose le fichier d'un jour en respectant le contrat de dépôt (source.py) :
    écriture en .tmp puis renommage, et date de modification strictement croissante d'un jour à l'autre."""
    config.landing_dir.mkdir(parents=True, exist_ok=True)
    target = config.landing_dir / landing_file_name(day)
    partial = target.with_suffix(".tmp")
    partial.write_text("\n".join(json.dumps(record(day, dam), ensure_ascii=False) for dam in dams) + "\n", "utf-8")
    partial.replace(target)
    mtime = 1_800_000_000 + day.toordinal()   # une seconde d'écart par jour : ordre chronologique garanti
    os.utime(target, (mtime, mtime))


@pytest.fixture
def config(tmp_path):
    return StreamingConfig(landing_dir=tmp_path / "landing", checkpoint_dir=tmp_path / "checkpoints",
                           output_dir=tmp_path / "results" / "stream")


# ---------- Configuration ----------

def test_configuration_par_defaut_du_projet(monkeypatch):
    for var in ("TENSIFT_STREAM_QUERY_NAME", "TENSIFT_STREAM_TRIGGER", "TENSIFT_STREAM_MAX_FILES"):
        monkeypatch.delenv(var, raising=False)
    from tensift.config import settings

    cfg = StreamingConfig.from_settings()
    assert cfg.landing_dir == settings.data.landing and cfg.checkpoint_dir == settings.data.checkpoints
    assert cfg.output_dir == settings.data.results / "stream"
    assert (cfg.query_name, cfg.trigger_interval, cfg.max_files_per_trigger) == ("releves_landing", "5 seconds", 1)
    assert cfg.checkpoint_path == settings.data.checkpoints / "releves_landing"


def test_configuration_surchargee_par_l_environnement(monkeypatch):
    monkeypatch.setenv("TENSIFT_STREAM_TRIGGER", "1 minute")
    monkeypatch.setenv("TENSIFT_STREAM_MAX_FILES", "3")
    monkeypatch.setenv("TENSIFT_STREAM_QUERY_NAME", "essai")
    cfg = StreamingConfig.from_settings()
    assert (cfg.trigger_interval, cfg.max_files_per_trigger, cfg.query_name) == ("1 minute", 3, "essai")
    assert cfg.checkpoint_path.name == "essai"


@pytest.mark.parametrize(
    ("change", "message"),
    [({"max_files_per_trigger": 0}, "au moins 1"), ({"trigger_interval": "vite"}, "trigger_interval"),
     ({"query_name": "Requête 1"}, "query_name")],
)
def test_configuration_invalide_refusee(config, change, message):
    with pytest.raises(ValueError, match=message):
        replace(config, **change)


# ---------- Source ----------

def test_contrat_de_la_source_identique_aux_releves_bruts():
    assert landing_schema() == raw_schema()
    assert landing_file_name(date(2026, 8, 1)) == "releves_2026-08-01.jsonl"


def test_la_source_est_un_flux(spark, config):
    config.ensure_dirs()
    frame = read_landing(spark, config)
    assert frame.isStreaming
    # mêmes colonnes et mêmes types que le contrat ; Spark rend toutes les colonnes d'une source de fichiers
    # « nullables » (documenté dans source.py) : la nullabilité n'est donc pas comparée
    as_types = lambda schema: [(f.name, f.dataType.simpleString()) for f in schema.fields]
    assert as_types(frame.schema) == as_types(landing_schema())
    assert all(f.nullable for f in frame.schema.fields)


# ---------- Pipeline : micro-batchs et point de contrôle ----------

def test_un_jour_par_micro_batch_dans_l_ordre_chronologique(spark, config):
    for day in (date(2026, 8, 3), date(2026, 8, 1), date(2026, 8, 2)):   # écrits dans le désordre…
        drop_day(config, day)                                              # …mais datés dans l'ordre des jours
    journal = BatchJournal()
    run_available(spark, config, journal)
    assert [(e.rows, e.first_day, e.last_day) for e in journal.entries] == [
        (2, date(2026, 8, 1), date(2026, 8, 1)),
        (2, date(2026, 8, 2), date(2026, 8, 2)),
        (2, date(2026, 8, 3), date(2026, 8, 3)),
    ]
    assert [e.batch_id for e in journal.entries] == [0, 1, 2]


def test_taille_des_micro_batchs_reglable(spark, config):
    for day in (date(2026, 8, 1), date(2026, 8, 2), date(2026, 8, 3)):
        drop_day(config, day)
    journal = BatchJournal()
    run_available(spark, replace(config, max_files_per_trigger=2), journal)
    assert [e.rows for e in journal.entries] == [4, 2]


def test_fichier_en_cours_d_ecriture_ignore(spark, config):
    drop_day(config, date(2026, 8, 1))
    (config.landing_dir / "releves_2026-08-02.tmp").write_text(json.dumps(record(date(2026, 8, 2), DAMS[0])), "utf-8")
    (config.landing_dir / "notes.txt").write_text("pas un relevé", "utf-8")
    journal = BatchJournal()
    run_available(spark, config, journal)
    assert journal.total_rows == 2 and journal.entries[0].last_day == date(2026, 8, 1)


def test_reprise_apres_arret_sans_perte_ni_doublon(spark, config):
    """Le point de contrôle mémorise les fichiers traités : une relance ne traite que les nouveaux."""
    drop_day(config, date(2026, 8, 1))
    drop_day(config, date(2026, 8, 2))
    first = BatchJournal()
    run_available(spark, config, first)
    assert first.total_rows == 4

    again = BatchJournal()
    run_available(spark, config, again)          # rien de nouveau : aucun micro-batch
    assert again.entries == []

    drop_day(config, date(2026, 8, 3))
    resumed = BatchJournal()
    run_available(spark, config, resumed)
    assert [(e.batch_id, e.first_day) for e in resumed.entries] == [(2, date(2026, 8, 3))]  # numérotation reprise


def test_points_de_controle_separes_par_requete(spark, config):
    drop_day(config, date(2026, 8, 1))
    run_available(spark, config, BatchJournal())
    other = BatchJournal()
    run_available(spark, replace(config, query_name="autre_requete"), other)
    assert other.total_rows == 2   # une autre requête repart de zéro, avec son propre point de contrôle
    assert {p.name for p in config.checkpoint_dir.iterdir()} == {"releves_landing", "autre_requete"}


def test_ligne_illisible_arrete_la_requete(spark, config):
    """FAILFAST : une ligne JSON illisible n'est jamais ignorée en silence."""
    config.landing_dir.mkdir(parents=True)
    (config.landing_dir / landing_file_name(date(2026, 8, 1))).write_text("{ ceci n'est pas du JSON\n", "utf-8")
    with pytest.raises(RuntimeError, match="a échoué"):
        run_available(spark, config, BatchJournal())


def test_mode_continu_traite_un_fichier_depose_apres_le_demarrage(spark, config):
    journal = BatchJournal()
    query = start_stream(spark, replace(config, trigger_interval="1 second"), journal)
    try:
        drop_day(config, date(2026, 8, 5))
        query.processAllAvailable()   # attend que le fichier déposé soit traité
        assert [(e.rows, e.first_day) for e in journal.entries] == [(2, date(2026, 8, 5))]
        assert query.isActive
    finally:
        query.stop()
    assert not query.isActive


def test_aucune_ecriture_hors_des_dossiers_configures(spark, config, tmp_path):
    drop_day(config, date(2026, 8, 1))
    run_available(spark, config, BatchJournal())
    assert {p.name for p in tmp_path.iterdir()} == {"landing", "checkpoints"}   # pas de sortie à cette étape
