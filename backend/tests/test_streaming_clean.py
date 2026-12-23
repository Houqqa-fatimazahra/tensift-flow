"""S2 : job Structured Streaming qui nettoie le flux déposé par le rejoueur.

On vérifie que chaque micro-batch reçoit les relevés propres, obtenus avec exactement les règles de ligne
de la phase 1 (apply_row_rules), que rien n'est corrigé ni écrit, et que le flux propre des données
officielles est identique à la table propre par lots. Chaque test travaille dans des dossiers temporaires.
"""

import json
import os
from datetime import date

import pytest

from tensift.clean import CLEAN_SCHEMA, apply_row_rules, build_clean_table
from tensift.ingestion import read_workbooks
from tensift.ingestion.spark_reader import raw_schema, read_raw_dataframe
from tensift.streaming import (
    CleanBatchJournal, Replayer, StreamingConfig, landing_file_name, read_clean_stream, run_available,
    run_clean_available,
)

YACOUB, TAKERKOUST = "yacoub-el-mansour", "lalla-takerkoust"


def record(day: date, dam: str = YACOUB, **values) -> dict:
    """Un relevé brut au format d'une ligne déposée ; valeurs par défaut cohérentes (Yacoub El Mansour, capacité du référentiel)."""
    base = {
        "fichier": "data_barrages_tensift_aout_2026.xlsx", "feuille": "Août_2026", "date": day.isoformat(),
        "jour": day.day, "barrage_id": dam, "barrage_nom_source": dam, "capacite_mm3": 57.45,
        "reserve_mm3": 28.725, "taux_pct": 50.0, "reserve_brut": "28.725", "taux_brut": "50.0",
        "cellule_reserve": f"B{day.day + 3}", "cellule_taux": f"C{day.day + 3}", "anomalies": [],
    }
    base.update(values)
    return base


def drop(config: StreamingConfig, day: date, records: list[dict]) -> None:
    """Dépose le fichier d'un jour selon le contrat de dépôt (.tmp puis renommage, mtime croissant)."""
    config.landing_dir.mkdir(parents=True, exist_ok=True)
    target = config.landing_dir / landing_file_name(day)
    partial = target.with_suffix(".tmp")
    partial.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), "utf-8")
    partial.replace(target)
    mtime = 1_800_000_000 + day.toordinal()
    os.utime(target, (mtime, mtime))


def as_dicts(rows) -> list[dict]:
    return sorted((r.asDict() for r in rows), key=lambda d: (d["date"], d["barrage_id"], d["fichier"], d["cellule_reserve"]))


class Collect:
    """Traitement de test : garde les relevés propres reçus, par numéro de micro-batch."""

    def __init__(self):
        self.batches: dict[int, list] = {}

    def __call__(self, batch, batch_id):
        self.batches[batch_id] = batch.collect()

    @property
    def rows(self):
        return [row for rows in self.batches.values() for row in rows]


@pytest.fixture
def config(tmp_path):
    return StreamingConfig(landing_dir=tmp_path / "landing", checkpoint_dir=tmp_path / "checkpoints",
                           output_dir=tmp_path / "results" / "stream")


# ---------- Le DataFrame du flux propre ----------

def test_dataframe_structured_streaming_aux_colonnes_de_la_table_propre(spark, config):
    config.ensure_dirs()
    stream = read_clean_stream(spark, config)
    assert stream.isStreaming
    # Noms et types de CLEAN_SCHEMA ; la nullabilité (y compris celle des éléments de « anomalies ») n'est pas imposée.
    assert [(f.name, f.dataType.simpleString()) for f in stream.schema] == [
        (f.name, f.dataType.simpleString()) for f in CLEAN_SCHEMA]


def test_sans_transformation_le_flux_reste_brut(spark, config):
    """Le paramètre transform est optionnel : sans lui, le comportement de l'architecture (étape 1) est inchangé."""
    drop(config, date(2026, 8, 1), [record(date(2026, 8, 1))])
    seen = Collect()
    run_available(spark, config, seen)
    assert seen.rows[0].__fields__ == raw_schema().fieldNames()


# ---------- Règles de ligne appliquées à chaque micro-batch ----------

def test_regles_de_ligne_appliquees_a_chaque_micro_batch(spark, config):
    d1, d2 = date(2026, 8, 1), date(2026, 8, 2)
    drop(config, d1, [
        record(d1),                                                                # valide
        record(d1, "barrage-inconnu", cellule_reserve="Z9"),                       # rejeté
        record(d1, TAKERKOUST, capacite_mm3=None, taux_pct=None),                  # rejeté : capacité absente
    ])
    drop(config, d2, [
        record(d2, reserve_mm3=None, taux_pct=None),                               # rejeté : réserve absente
        record(d2, TAKERKOUST, capacite_mm3=50.82, reserve_mm3=40.0, taux_pct=78.71,
               anomalies=["reserve:nombre_stocke_en_texte"]),                      # à vérifier : texte
    ])
    seen = Collect()
    run_clean_available(spark, config, seen)

    assert sorted(seen.batches) == [0, 1]
    first = {(r.barrage_id, r.cellule_reserve): r for r in seen.batches[0]}
    assert {r.date for r in seen.batches[0]} == {d1} and {r.date for r in seen.batches[1]} == {d2}

    ok = first[(YACOUB, "B4")]
    assert (ok.statut, ok.anomalies, ok.barrage_nom, ok.taux_publie_pct) == ("valide", [], "Yacoub El Mansour", 50.0)
    assert ok.taux_pct == pytest.approx(50.0)
    assert first[("barrage-inconnu", "Z9")].statut == "rejete"
    assert "barrage_inconnu" in first[("barrage-inconnu", "Z9")].anomalies
    assert "capacite_absente" in first[(TAKERKOUST, "B4")].anomalies

    second = {r.barrage_id: r for r in seen.batches[1]}
    assert second[YACOUB].statut == "rejete" and "reserve_absente" in second[YACOUB].anomalies
    texte = second[TAKERKOUST]
    assert texte.statut == "a_verifier"
    assert texte.anomalies == ["reserve:nombre_stocke_en_texte", "valeur_stockee_en_texte"]
    assert texte.reserve_mm3 == 40.0 and texte.taux_publie_pct == 78.71            # valeurs publiées conservées
    assert texte.taux_pct == pytest.approx(40.0 / 50.82 * 100)                    # taux recalculé


def test_micro_batch_identique_aux_regles_de_ligne_par_lots(spark, config):
    """Le flux ne réécrit aucune règle : chaque micro-batch = apply_row_rules sur les mêmes relevés en lot."""
    days = [date(2026, 9, d) for d in (1, 2, 3)]
    by_day = {d: [record(d), record(d, TAKERKOUST, capacite_mm3=50.82, reserve_mm3=55.0, taux_pct=99.0)] for d in days}
    for d in days:
        drop(config, d, by_day[d])
    seen = Collect()
    run_clean_available(spark, config, seen)

    for batch_id, d in enumerate(days):
        raw = spark.read.schema(raw_schema()).json(str(config.landing_dir / landing_file_name(d)))
        assert as_dicts(seen.batches[batch_id]) == as_dicts(apply_row_rules(raw).collect())


def test_aucune_valeur_corrigee_et_rien_n_est_ecrit(spark, config):
    d = date(2026, 10, 5)
    drop(config, d, [record(d, reserve_mm3=80.0, taux_pct=12.0)])        # réserve > capacité, taux incohérent
    seen = Collect()
    run_clean_available(spark, config, seen)
    row = seen.rows[0]
    assert (row.reserve_mm3, row.capacite_mm3, row.taux_publie_pct) == (80.0, 57.45, 12.0)
    assert {"reserve_superieure_capacite", "taux_publie_incoherent"} <= set(row.anomalies)
    assert not config.output_dir.exists() or not any(config.output_dir.iterdir())


def test_doublons_non_detectes_dans_le_flux(spark, config):
    """Limite documentée : les règles de doublon comparent des lignes entre elles et restent propres au lot."""
    d = date(2026, 8, 1)
    drop(config, d, [record(d), record(d, cellule_reserve="B99")])
    seen = Collect()
    run_clean_available(spark, config, seen)
    assert [r.statut for r in seen.rows] == ["valide", "valide"]


# ---------- Reprise et journal ----------

def test_reprise_du_flux_propre_sans_perte_ni_doublon(spark, config):
    days = [date(2026, 11, d) for d in (1, 2, 3, 4)]
    for d in days[:2]:
        drop(config, d, [record(d), record(d, TAKERKOUST, capacite_mm3=50.82, reserve_mm3=40.0, taux_pct=78.71)])
    seen = Collect()
    run_clean_available(spark, config, seen)
    for d in days[2:]:
        drop(config, d, [record(d), record(d, TAKERKOUST, capacite_mm3=50.82, reserve_mm3=40.0, taux_pct=78.71)])
    run_clean_available(spark, config, seen)                     # relance avec le même point de contrôle

    assert sorted(seen.batches) == [0, 1, 2, 3]
    keys = [(r.date, r.barrage_id) for r in seen.rows]
    assert len(keys) == 8 and len(set(keys)) == 8


def test_journal_du_flux_propre_compte_les_statuts(spark, config):
    d1, d2 = date(2026, 8, 1), date(2026, 8, 2)
    drop(config, d1, [record(d1), record(d1, TAKERKOUST, capacite_mm3=50.82, reserve_mm3=40.0, taux_pct=70.0)])
    drop(config, d2, [record(d2, reserve_mm3=None, taux_pct=None)])
    journal = CleanBatchJournal()
    run_clean_available(spark, config, journal)
    assert [(e.batch_id, e.rows, e.first_day) for e in journal.entries] == [(0, 2, d1), (1, 1, d2)]
    assert journal.statuts == {0: {"valide": 1, "a_verifier": 1, "rejete": 0},
                               1: {"valide": 0, "a_verifier": 0, "rejete": 1}}
    assert journal.total_par_statut() == {"valide": 1, "a_verifier": 1, "rejete": 1}


# ---------- Données officielles ----------

def test_flux_propre_officiel_identique_a_la_table_propre_par_lots(spark, config, real_files):
    """Rejeu des 122 jours officiels → flux propre : mêmes 610 relevés, colonne par colonne, que la phase 1."""
    records, _ = read_workbooks(real_files)
    Replayer(config.landing_dir, seconds_per_day=0).replay(records)
    seen, journal = Collect(), CleanBatchJournal()

    def handler(batch, batch_id):
        seen(batch, batch_id)
        journal(batch, batch_id)

    run_clean_available(spark, config, handler)

    raw, _ = read_raw_dataframe(spark, real_files)
    expected = as_dicts(build_clean_table(raw).collect())
    assert sorted(seen.batches) == list(range(122))
    assert as_dicts(seen.rows) == expected
    assert journal.total_par_statut() == {"valide": 604, "a_verifier": 6, "rejete": 0}
