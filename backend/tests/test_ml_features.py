"""M1 : jeu de features MLlib construit à partir de la table propre, sans entraînement.

On vérifie la valeur exacte de chaque feature et de la cible, la règle des jours exacts, l'absence de fuite
de l'avenir, le déterminisme, l'encodage MLlib, et le résultat sur la vraie table propre.
"""

import math
import random
from datetime import date, timedelta

import pytest
from pyspark.ml.feature import OneHotEncoderModel, StringIndexerModel, VectorAssembler

from tensift.barrages import BARRAGES_PAR_ID
from tensift.clean import CLEAN_SCHEMA, build_clean_table
from tensift.ingestion.spark_reader import read_raw_dataframe
from tensift.ml import (
    LABEL_COL, NUMERIC_FEATURES, barrage_labels, build_feature_dataset, build_feature_table, feature_names,
    feature_pipeline, feature_report,
)

START = date(2026, 8, 1)
LALLA, YACOUB = "lalla-takerkoust", "yacoub-el-mansour"


def day(n: int) -> date:
    return START + timedelta(days=n - 1)


def clean_table(spark, rows):
    """Table propre de synthèse (schéma CLEAN_SCHEMA). rows : (n° du jour, barrage, taux[, statut])."""
    data = []
    for i, (n, dam, taux, *rest) in enumerate(rows):
        statut = rest[0] if rest else "valide"
        d = day(n)
        data.append((d, d.year, d.month, d.day, dam, BARRAGES_PAR_ID[dam].nom if dam in BARRAGES_PAR_ID else None,
                     50.0, taux / 2, taux, taux, 0.0, statut, [] if statut == "valide" else ["code"],
                     "f.xlsx", f"B{i}", f"C{i}"))
    return spark.createDataFrame(data, CLEAN_SCHEMA)


def linear(dam=LALLA, days=range(1, 13), start=50.0):
    """Taux = start + n° du jour : chaque feature a une valeur connue à l'avance."""
    return [(n, dam, start + n) for n in days]


def rows_by_day(table, dam=LALLA):
    return {row.date: row for row in table.where(f"barrage_id = '{dam}'").collect()}


# ---------- Valeur des features et de la cible ----------

def test_features_et_cible_d_un_jour(spark):
    table = rows_by_day(build_feature_table(clean_table(spark, linear())))
    row = table[day(8)]                                             # taux 58, historique complet
    assert (row.taux_pct, row.variation_1j_pts, row.variation_3j_pts, row.variation_7j_pts) == (58.0, 1.0, 3.0, 7.0)
    assert row.taux_moyenne_7j == pytest.approx(55.0)               # moyenne de 52 à 58
    assert row.ecart_moyenne_7j_pts == pytest.approx(3.0)
    angle = 2 * math.pi * day(8).timetuple().tm_yday / 365.25
    assert (row.saison_sin, row.saison_cos) == (pytest.approx(math.sin(angle)), pytest.approx(math.cos(angle)))
    assert (row.date_cible, row[LABEL_COL], row.cible_variation_pts) == (day(9), 59.0, 1.0)
    assert row.exploitable


def test_lignes_non_exploitables_en_debut_et_fin(spark):
    table = rows_by_day(build_feature_table(clean_table(spark, linear())))
    assert [table[day(n)].exploitable for n in range(1, 13)] == [False] * 7 + [True] * 4 + [False]
    assert table[day(7)].taux_moyenne_7j == pytest.approx(54.0) and table[day(7)].variation_7j_pts is None
    assert table[day(12)][LABEL_COL] is None                       # J+1 absent


def test_horizon_parametrable(spark):
    table = rows_by_day(build_feature_table(clean_table(spark, linear()), horizon_days=3))
    assert (table[day(8)].date_cible, table[day(8)][LABEL_COL]) == (day(11), 61.0)
    assert [table[day(n)].exploitable for n in (9, 10, 11, 12)] == [True, False, False, False]
    with pytest.raises(ValueError):
        build_feature_table(clean_table(spark, linear()), horizon_days=0)


# ---------- Jours exacts, statuts, absence de fuite ----------

def test_jour_manquant_jamais_remplace_par_un_autre(spark):
    table = rows_by_day(build_feature_table(clean_table(spark, [r for r in linear() if r[0] != 5])))
    assert table[day(6)].variation_1j_pts is None                  # J−1 = jour 5 absent
    assert table[day(8)].variation_3j_pts is None                  # J−3 = jour 5 absent
    assert all(table[day(n)].taux_moyenne_7j is None for n in range(6, 12))   # 7 jours consécutifs impossibles
    assert table[day(4)][LABEL_COL] is None                        # J+1 = jour 5 absent
    assert not any(row.exploitable for row in table.values())


def test_releves_rejetes_exclus_releves_a_verifier_gardes(spark):
    rows = linear()
    rows[4] = (5, LALLA, 55.0, "rejete")
    rows[5] = (6, LALLA, 56.0, "a_verifier")
    table = rows_by_day(build_feature_table(clean_table(spark, rows)))
    assert day(5) not in table                                     # rejeté : comme absent
    assert table[day(7)].variation_1j_pts == 1.0                   # le jour 6 « à vérifier » est utilisé
    assert table[day(6)].statut == "a_verifier"


def test_aucune_fuite_de_l_avenir(spark):
    """Changer les jours au-delà de J + h ne change ni les features ni la cible du jour J."""
    base = rows_by_day(build_feature_table(clean_table(spark, linear())))
    changed = [(n, dam, taux * 3 if n >= 10 else taux) for n, dam, taux in linear()]
    other = rows_by_day(build_feature_table(clean_table(spark, changed)))
    assert other[day(8)] == base[day(8)]                           # J = 8, cible J+1 = 9 : intacts
    assert other[day(9)][LABEL_COL] != base[day(9)][LABEL_COL]     # la cible de J = 9 est bien le jour 10


# ---------- Déterminisme ----------

def test_deterministe_quel_que_soit_l_ordre_des_lignes(spark):
    rows = linear(LALLA) + linear(YACOUB, start=70.0)
    shuffled = rows[:]
    random.Random(4).shuffle(shuffled)
    first, _ = build_feature_dataset(clean_table(spark, rows))
    second, _ = build_feature_dataset(clean_table(spark, shuffled).repartition(3))
    assert first.collect() == second.collect()
    keys = [(r.date, r.barrage_id) for r in first.collect()]
    assert keys == sorted(keys)


# ---------- Vecteur MLlib ----------

def test_vecteur_mllib_dans_l_ordre_documente(spark):
    dataset, _ = build_feature_dataset(clean_table(spark, linear(LALLA) + linear(YACOUB, start=70.0)))
    names = feature_names()
    assert names[:len(NUMERIC_FEATURES)] == list(NUMERIC_FEATURES) and len(names) == 11
    assert barrage_labels() == sorted(barrage_labels()) and len(barrage_labels()) == 5
    for row in dataset.collect():
        vector = row.features.toArray().tolist()
        assert len(vector) == 11
        assert vector[:7] == [row[name] for name in NUMERIC_FEATURES]
        one_hot = vector[7:]
        if row.barrage_id == YACOUB:                               # dernier par ordre alphabétique : référence
            assert one_hot == [0.0, 0.0, 0.0, 0.0]
        else:
            assert one_hot[barrage_labels().index(row.barrage_id)] == 1.0 and sum(one_hot) == 1.0


def test_pipeline_sans_modele_entraine_et_encodage_independant_des_donnees(spark):
    stages = feature_pipeline().getStages()
    assert isinstance(stages[0], StringIndexerModel) and stages[0].labels == barrage_labels()
    assert isinstance(stages[2], VectorAssembler)
    _, model = build_feature_dataset(clean_table(spark, linear(LALLA)))   # un seul barrage dans les mesures
    assert [type(s) for s in model.stages] == [StringIndexerModel, OneHotEncoderModel, VectorAssembler]
    assert model.stages[1].categorySizes == [5]                    # taille fixée par le référentiel


def test_barrage_inconnu_refuse(spark):
    rows = linear(LALLA) + [(n, "barrage-inconnu", 40.0 + n) for n in range(1, 13)]
    dataset, _ = build_feature_dataset(clean_table(spark, rows))
    with pytest.raises(Exception, match="(?i)unseen|barrage-inconnu"):
        dataset.collect()


# ---------- Bilan et vraie table propre ----------

def test_bilan_des_exclusions(spark):
    clean = clean_table(spark, linear() + [(13, LALLA, 63.0, "rejete")])
    report = feature_report(clean, build_feature_table(clean), 1)
    assert (report["lignes_table_propre"], report["lignes_rejetees_exclues"], report["lignes_exploitables"]) == (13, 1, 4)
    assert (report["exclues_sans_historique_7j"], report["exclues_sans_cible"]) == (7, 1)
    assert (report["premier_jour_exploitable"], report["dernier_jour_exploitable"]) == ("2026-08-08", "2026-08-11")


def test_vraie_table_propre(spark, real_files):
    raw, _ = read_raw_dataframe(spark, real_files)
    clean = build_clean_table(raw)
    dataset, _ = build_feature_dataset(clean)
    rows = dataset.collect()
    assert len(rows) == 570
    assert {r.barrage_id for r in rows} == set(barrage_labels())
    assert all(sum(1 for r in rows if r.barrage_id == dam) == 114 for dam in barrage_labels())
    assert (min(r.date for r in rows), max(r.date for r in rows)) == (date(2026, 8, 8), date(2026, 11, 29))
    # La cible est exactement le taux de la table propre du même barrage, le lendemain.
    taux = {(r.date, r.barrage_id): r.taux_pct for r in clean.collect()}
    assert all(r[LABEL_COL] == taux[(r.date + timedelta(days=1), r.barrage_id)] for r in rows)
    assert all(r.taux_pct == taux[(r.date, r.barrage_id)] for r in rows)
    assert all(all(math.isfinite(v) for v in r.features.toArray()) for r in rows)
    report = feature_report(clean, build_feature_table(clean), 1)
    assert (report["lignes_exploitables"], report["exclues_sans_historique_7j"], report["exclues_sans_cible"]) == (570, 35, 5)
