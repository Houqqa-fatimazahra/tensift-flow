"""Vérifications sur les quatre fichiers officiels de data.gov.ma (ignorées s'ils sont absents)."""

from datetime import date, timedelta

import pytest

from tensift.barrages import BARRAGES
from tensift.ingestion import read_workbooks


@pytest.fixture(scope="module")
def lecture(real_files):
    return read_workbooks(real_files)


def test_quatre_mois_complets(lecture):
    records, reports = lecture
    assert [r.mois for r in reports] == ["2026-08", "2026-09", "2026-10", "2026-11"]
    assert [r.jours for r in reports] == [31, 30, 31, 30]
    assert len(records) == 122 * len(BARRAGES)
    days = sorted({r.date for r in records})
    assert days[0] == date(2026, 8, 1) and days[-1] == date(2026, 11, 30)
    assert all(b - a == timedelta(days=1) for a, b in zip(days, days[1:]))  # aucun jour manquant


def test_trois_mises_en_page_detectees(lecture):
    _, reports = lecture
    assert [r.mise_en_page["cellule_jour"] for r in reports] == ["A3", "A3", "A4", "B5"]
    assert [r.mise_en_page["lignes_donnees"] for r in reports] == ["4-34", "4-33", "5-35", "6-35"]


def test_cinq_barrages_avec_les_capacites_du_referentiel(lecture):
    records, _ = lecture
    capacities = {b.id: b.capacite_mm3 for b in BARRAGES}
    assert {r.barrage_id for r in records} == set(capacities)
    assert all(r.capacite_mm3 == capacities[r.barrage_id] for r in records)


def test_seule_anomalie_le_8_novembre_en_texte(lecture):
    records, reports = lecture
    flagged = [r for r in records if r.anomalies]
    assert len(flagged) == len(BARRAGES)
    assert {r.date for r in flagged} == {date(2026, 11, 8)}
    assert all(r.reserve_mm3 is not None and r.taux_pct is not None for r in flagged)
    yacoub = next(r for r in flagged if r.barrage_id == "yacoub-el-mansour")
    assert (yacoub.reserve_brut, yacoub.reserve_mm3, yacoub.cellule_reserve) == ("47.175", 47.175, "C13")
    assert sum(len(r.anomalies) for r in reports) == len(BARRAGES)


def test_taux_formule_en_aout_septembre_arrondi_ensuite(lecture):
    records, reports = lecture
    assert [r.decimales_max_taux for r in reports] == [14, 15, 2, 2]
    for r in records:
        computed = r.reserve_mm3 / r.capacite_mm3 * 100
        if r.date < date(2026, 10, 1):
            assert r.taux_pct == pytest.approx(computed, abs=1e-9)  # formule =B4/$B$2*100
        else:
            assert abs(r.taux_pct - computed) <= 0.01  # valeur saisie, arrondie à 2 décimales


def test_provenance_de_chaque_valeur(lecture):
    records, _ = lecture
    first = next(r for r in records if r.date == date(2026, 8, 1) and r.barrage_id == "yacoub-el-mansour")
    assert (first.cellule_reserve, first.cellule_taux, first.reserve_mm3) == ("B4", "C4", 49.205)
    assert first.barrage_nom_source == " Yacoub El Mansour"  # espace parasite d'origine conservé
