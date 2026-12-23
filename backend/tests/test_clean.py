"""Table propre : schéma, conversions, règles de validation, stockage. Une règle = au moins un test."""

from datetime import date

import pytest

from tensift.clean import (
    CLEAN_SCHEMA, CLEAN_VIEW, RULES, apply_row_rules, build_clean_table, quality_report,
    read_clean_table, register_view, write_clean_table,
)
from tensift.clean.schema import REJETE, TOLERANCE_TAUX_PCT
from tensift.ingestion.spark_reader import raw_schema, read_raw_dataframe

YACOUB = ("yacoub-el-mansour", " Yacoub El Mansour", 57.45)
TAKERKOUST = ("lalla-takerkoust", "Lalla Takerkoust", 50.82)


def raw_row(day=1, dam=YACOUB, reserve=45.96, taux="auto", capacite="auto", anomalies=(), fichier="f.xlsx", cellule=None):
    """Relevé brut valide par défaut ; chaque argument permet de provoquer une anomalie."""
    capacite = dam[2] if capacite == "auto" else capacite
    if taux == "auto":
        taux = round(reserve / capacite * 100, 2) if reserve is not None and capacite else None
    cell = cellule or f"B{day + 3}"
    return (fichier, "Feuille", date(2026, 10, day), day, dam[0], dam[1], capacite, reserve, taux,
            None if reserve is None else str(reserve), None if taux is None else str(taux),
            cell, cell.replace("B", "C"), list(anomalies))


@pytest.fixture
def clean_of(spark):
    def run(*rows):
        return build_clean_table(spark.createDataFrame(list(rows), raw_schema()))
    return run


def only(frame):
    rows = frame.collect()
    assert len(rows) == 1
    return rows[0]


# ---------- Schéma et colonnes normalisées ----------

def test_schema_unique_et_stable(clean_of):
    frame = clean_of(raw_row())
    assert frame.schema == CLEAN_SCHEMA
    row = only(frame)
    assert (row.annee, row.mois, row.jour) == (2026, 10, 1)
    assert row.barrage_nom == "Yacoub El Mansour"  # nom d'affichage du référentiel, sans l'espace d'origine
    assert row.statut == "valide" and row.anomalies == []


def test_taux_recalcule_et_taux_publie_conserve(clean_of):
    row = only(clean_of(raw_row(reserve=45.96, taux=80.0)))
    assert row.taux_pct == pytest.approx(45.96 / 57.45 * 100)
    assert row.taux_publie_pct == 80.0  # jamais remplacé
    assert row.ecart_taux_pct == pytest.approx(80.0 - 45.96 / 57.45 * 100)


def test_aucune_valeur_publiee_modifiee(clean_of):
    row = only(clean_of(raw_row(reserve=-1.0, taux=999.0, capacite=12.0)))
    assert (row.reserve_mm3, row.taux_publie_pct, row.capacite_mm3) == (-1.0, 999.0, 12.0)


# ---------- Règles de rejet ----------

def test_barrage_inconnu(clean_of):
    row = only(clean_of(raw_row(dam=("barrage-x", "X", 10.0))))
    assert row.statut == REJETE and "barrage_inconnu" in row.anomalies and row.barrage_nom is None


@pytest.mark.parametrize("raw_flag", ["reserve:cellule_vide", "reserve:valeur_illisible", "reserve:formule_sans_valeur"])
def test_reserve_absente(clean_of, raw_flag):
    row = only(clean_of(raw_row(reserve=None, taux=None, anomalies=[raw_flag])))
    assert row.statut == REJETE and row.taux_pct is None
    assert row.anomalies[:1] == [raw_flag]  # signalement du lecteur conservé en tête
    assert "reserve_absente" in row.anomalies


def test_reserve_negative(clean_of):
    row = only(clean_of(raw_row(reserve=-0.5)))
    assert row.statut == REJETE and "reserve_negative" in row.anomalies


@pytest.mark.parametrize("capacite", [None, 0.0])
def test_capacite_absente_ou_nulle(clean_of, capacite):
    row = only(clean_of(raw_row(capacite=capacite, taux=80.0, anomalies=["capacite_absente"] if capacite is None else [])))
    assert row.statut == REJETE and row.taux_pct is None
    assert row.anomalies.count("capacite_absente") == 1  # signalé une fois, même s'il vient aussi du lecteur


def test_doublon_contradictoire_rejette_toutes_les_versions(clean_of):
    frame = clean_of(raw_row(reserve=45.0, cellule="B4"), raw_row(reserve=46.0, fichier="g.xlsx", cellule="B4"))
    rows = frame.collect()
    assert len(rows) == 2  # aucune ligne supprimée
    assert all(r.statut == REJETE and "doublon_contradictoire" in r.anomalies for r in rows)


def test_doublon_identique_garde_la_premiere_occurrence(clean_of):
    frame = clean_of(raw_row(fichier="a.xlsx"), raw_row(fichier="b.xlsx"))
    first, second = frame.orderBy("fichier").collect()
    assert first.statut == "a_verifier" and first.anomalies == ["doublon_conserve"]
    assert second.statut == REJETE and second.anomalies == ["doublon_identique"]


# ---------- Règles « à vérifier » (valeur conservée) ----------

def test_capacite_differente_du_referentiel(clean_of):
    row = only(clean_of(raw_row(capacite=60.0, anomalies=["capacite_differente_du_referentiel"])))
    assert row.statut == "a_verifier" and row.capacite_mm3 == 60.0
    assert row.anomalies == ["capacite_differente_du_referentiel"]


def test_reserve_superieure_a_la_capacite(clean_of):
    row = only(clean_of(raw_row(reserve=60.0)))
    assert row.statut == "a_verifier" and "reserve_superieure_capacite" in row.anomalies
    assert row.taux_pct > 100  # pas de plafonnement


def test_taux_publie_absent(clean_of):
    row = only(clean_of(raw_row(taux=None, anomalies=["taux:cellule_vide"])))
    assert row.statut == "a_verifier" and row.taux_pct is not None
    assert row.anomalies == ["taux:cellule_vide", "taux_publie_absent"]


def test_tolerance_d_arrondi_du_taux(clean_of):
    computed = 45.96 / 57.45 * 100
    inside = only(clean_of(raw_row(taux=round(computed, 2))))
    outside = only(clean_of(raw_row(taux=computed + TOLERANCE_TAUX_PCT + 0.004)))
    assert inside.statut == "valide"
    assert outside.statut == "a_verifier" and outside.anomalies == ["taux_publie_incoherent"]


def test_valeur_stockee_en_texte(clean_of):
    row = only(clean_of(raw_row(anomalies=["reserve:nombre_stocke_en_texte", "taux:nombre_stocke_en_texte"])))
    assert row.statut == "a_verifier"
    assert row.anomalies == ["reserve:nombre_stocke_en_texte", "taux:nombre_stocke_en_texte", "valeur_stockee_en_texte"]


def test_chaque_regle_du_catalogue_est_appliquee(clean_of):
    """Garde-fou : une règle ajoutée au catalogue sans être implémentée fait échouer ce test."""
    frame = clean_of(
        raw_row(day=1, dam=("barrage-x", "X", 10.0)),
        raw_row(day=2, reserve=None, taux=None),
        raw_row(day=3, reserve=-1.0),
        raw_row(day=4, capacite=None, taux=80.0),
        raw_row(day=5, reserve=45.0), raw_row(day=5, reserve=46.0, fichier="g.xlsx"),
        raw_row(day=6, fichier="a.xlsx"), raw_row(day=6, fichier="b.xlsx"),
        raw_row(day=7, capacite=60.0),
        raw_row(day=8, reserve=58.0),
        raw_row(day=9, taux=None),
        raw_row(day=10, taux=50.0),
        raw_row(day=11, anomalies=["taux:nombre_stocke_en_texte"]),
    )
    seen = {code for row in frame.collect() for code in row.anomalies}
    assert {rule.code for rule in RULES} <= seen


def test_regles_de_ligne_utilisables_sans_fenetre(spark):
    """apply_row_rules : mêmes colonnes, sans détection de doublons (préparation du streaming)."""
    raw = spark.createDataFrame([raw_row(), raw_row()], raw_schema())
    frame = apply_row_rules(raw)
    assert frame.columns == CLEAN_SCHEMA.fieldNames()
    assert [r.statut for r in frame.collect()] == ["valide", "valide"]


# ---------- Rapport, stockage, Spark SQL ----------

def test_rapport_de_qualite_et_jours_absents(clean_of):
    frame = clean_of(raw_row(day=1), raw_row(day=3), raw_row(day=1, dam=TAKERKOUST, reserve=-1.0),
                     raw_row(day=2, dam=TAKERKOUST), raw_row(day=3, dam=TAKERKOUST))
    report = quality_report(frame)
    assert report["lignes"] == 5 and report["statuts"] == {"valide": 4, "a_verifier": 0, "rejete": 1}
    assert report["periode"] == {"debut": "2026-10-01", "fin": "2026-10-03"}
    missing = report["jours_sans_releve_utilisable"]
    assert missing["yacoub-el-mansour"] == ["2026-10-02"]          # jour absent
    assert missing["lalla-takerkoust"] == ["2026-10-01"]           # jour présent mais rejeté
    assert next(r for r in report["regles"] if r["code"] == "reserve_negative")["lignes"] == 1


def test_parquet_relu_avec_le_meme_schema_et_vue_sql(spark, clean_of, tmp_path):
    frame = clean_of(raw_row(day=1), raw_row(day=2, dam=TAKERKOUST))
    write_clean_table(frame, tmp_path / "releves_propres")
    stored = read_clean_table(spark, tmp_path / "releves_propres")
    assert stored.schema == CLEAN_SCHEMA
    assert sorted(stored.collect()) == sorted(frame.collect())
    assert register_view(stored) == CLEAN_VIEW
    assert spark.sql(f"SELECT COUNT(*) AS n FROM {CLEAN_VIEW} WHERE statut = 'valide'").first().n == 2


# ---------- Vraies données ----------

@pytest.fixture(scope="module")
def real_clean(spark, real_files):
    raw, _ = read_raw_dataframe(spark, real_files)
    return build_clean_table(raw).cache()


def test_table_propre_des_fichiers_officiels(real_clean):
    report = quality_report(real_clean)
    assert real_clean.schema == CLEAN_SCHEMA
    assert report["lignes"] == 610
    assert report["periode"] == {"debut": "2026-08-01", "fin": "2026-11-30"}
    assert report["statuts"] == {"valide": 604, "a_verifier": 6, "rejete": 0}
    assert report["jours_sans_releve_utilisable"] == {}
    assert real_clean.select("date", "barrage_id").distinct().count() == 610


def test_anomalies_reelles_signalees_et_non_corrigees(real_clean):
    flagged = real_clean.filter("statut = 'a_verifier'").collect()
    text = [r for r in flagged if "valeur_stockee_en_texte" in r.anomalies]
    assert {r.date for r in text} == {date(2026, 11, 8)} and len(text) == 5
    (truncated,) = [r for r in flagged if "taux_publie_incoherent" in r.anomalies]
    assert (truncated.date, truncated.barrage_id) == (date(2026, 11, 17), "sidi-mohamed-ben-slimane-el-jazouli")
    assert truncated.taux_publie_pct == 73.11                       # valeur publiée conservée
    assert truncated.taux_pct == pytest.approx(9.001 / 12.31 * 100)  # 73,119… : l'arrondi donnerait 73,12


def test_taux_recalcule_coherent_avec_les_taux_publies(real_clean):
    rows = real_clean.collect()
    assert all(r.taux_pct == pytest.approx(r.reserve_mm3 / r.capacite_mm3 * 100) for r in rows)
    aug_sep = [r for r in rows if r.mois in (8, 9)]
    assert all(abs(r.ecart_taux_pct) < 1e-9 for r in aug_sep)  # formules : écart nul
