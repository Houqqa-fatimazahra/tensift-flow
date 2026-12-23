"""Vues Spark SQL : fichiers, contrat de sortie, résultats recalculés indépendamment, cas limites, export.

Chaque vue est vérifiée sur les données officielles en recalculant le résultat attendu en Python
à partir de la table propre (calcul de référence indépendant du SQL).
"""

import json
from collections import defaultdict
from datetime import date
from statistics import mean

import pytest

from tensift.clean import build_clean_table
from tensift.ingestion.spark_reader import raw_schema, read_raw_dataframe
from tensift.sql import INTERNAL_VIEWS, VIEW_CONTRACTS, export_results, load_views, run_views
from tensift.sql.runner import to_records
from test_clean import TAKERKOUST, YACOUB, raw_row

EXPECTED_VIEWS = [
    "releves_utilisables", "etat_journalier_barrages", "bassin_journalier",
    "agregats_mensuels_barrages", "agregats_mensuels_bassin", "statistiques_barrages", "statistiques_globales",
    "calendrier", "story_mode",
]
# Contrat DAILY_SCHEMA de l'application web (web/src/features/spark-sql/model/contract.js)
FRONTEND_DAILY = ["date", "nb_barrages", "reserve_totale_mm3", "capacite_mm3", "taux_bassin_pct", "variation_mm3"]


# ---------- Fichiers .sql ----------

def test_une_vue_par_fichier_dans_l_ordre_des_dependances():
    views = load_views()
    assert [v.name for v in views] == EXPECTED_VIEWS
    assert [v.order for v in views] == list(range(1, 10))
    assert all(v.description for v in views)  # chaque requête est commentée


def test_chaque_vue_a_un_contrat():
    assert set(VIEW_CONTRACTS) == set(EXPECTED_VIEWS)


def test_fichier_sql_mal_forme_refuse(tmp_path):
    (tmp_path / "01_ma_vue.sql").write_text("CREATE OR REPLACE TEMP VIEW autre_nom AS SELECT 1", "utf-8")
    with pytest.raises(ValueError, match="une seule instruction"):
        load_views(tmp_path)
    (tmp_path / "01_ma_vue.sql").unlink()
    (tmp_path / "vue.sql").write_text("SELECT 1", "utf-8")
    with pytest.raises(ValueError, match="NN_nom_de_vue"):
        load_views(tmp_path)


# ---------- Données officielles ----------

@pytest.fixture(scope="module")
def real(spark, real_files):
    raw, _ = read_raw_dataframe(spark, real_files)
    clean = build_clean_table(raw).cache()
    views = run_views(spark, clean)
    rows = [r for r in clean.collect() if r.statut != "rejete"]
    return {"views": views, "clean": rows, "spark": spark}


def collect(real, name, *order):
    frame = real["views"][name]
    return frame.orderBy(*order).collect() if order else frame.collect()


@pytest.mark.parametrize("name", EXPECTED_VIEWS)
def test_contrat_de_sortie_de_chaque_vue(real, name):
    frame = real["views"][name]
    assert [(f.name, f.dataType.simpleString()) for f in frame.schema.fields] == VIEW_CONTRACTS[name]
    assert frame.count() > 0


def test_bassin_journalier_respecte_le_contrat_du_frontend(real):
    assert real["views"]["bassin_journalier"].columns == FRONTEND_DAILY


def series(real):
    by_dam = defaultdict(list)
    for r in sorted(real["clean"], key=lambda r: r.date):
        by_dam[r.barrage_id].append(r)
    return by_dam


def test_etat_journalier(real):
    rows = collect(real, "etat_journalier_barrages", "barrage_id", "date")
    assert len(rows) == 610
    expected = {}
    for dam, serie in series(real).items():
        for prev, cur in zip([None] + serie, serie):
            ok = prev is not None and (cur.date - prev.date).days == 1
            expected[(dam, cur.date)] = round(cur.reserve_mm3 - prev.reserve_mm3, 3) if ok else None
    for r in rows:
        want = expected[(r.barrage_id, r.date)]
        if want is None:
            assert r.variation_mm3 is None
        else:
            assert r.variation_mm3 == pytest.approx(want)
    lalla = next(r for r in rows if r.barrage_id == "lalla-takerkoust" and r.date == date(2026, 8, 2))
    assert lalla.variation_mm3 == pytest.approx(42.123 - 42.172)
    # rang : 1 = barrage le moins rempli du jour
    day = [r for r in rows if r.date == date(2026, 11, 30)]
    lowest = min(day, key=lambda r: r.taux_pct)
    assert lowest.rang_taux_croissant == 1 and sorted(r.rang_taux_croissant for r in day) == [1, 2, 3, 4, 5]


def test_evolution_et_moyenne_mobile_dans_l_etat_journalier(real):
    rows = collect(real, "etat_journalier_barrages", "barrage_id", "date")
    for dam, serie in series(real).items():
        mine = [r for r in rows if r.barrage_id == dam]
        assert all(r.taux_moyenne_mobile_7j is None for r in mine[:6])  # moins de 7 jours disponibles
        assert mine[6].taux_moyenne_mobile_7j == pytest.approx(round(mean(r.taux_pct for r in serie[:7]), 2))
        assert mine[-1].variation_depuis_debut_mm3 == pytest.approx(round(serie[-1].reserve_mm3 - serie[0].reserve_mm3, 3))


def test_bassin_journalier(real):
    rows = collect(real, "bassin_journalier", "date")
    assert len(rows) == 122 and all(r.nb_barrages == 5 for r in rows)
    by_day = defaultdict(list)
    for r in real["clean"]:
        by_day[r.date].append(r)
    for r in rows:
        reserve = sum(x.reserve_mm3 for x in by_day[r.date])
        capacity = sum(x.capacite_mm3 for x in by_day[r.date])
        assert r.reserve_totale_mm3 == pytest.approx(round(reserve, 3))
        assert r.taux_bassin_pct == pytest.approx(round(reserve / capacity * 100, 2))  # taux pondéré
    assert rows[0].reserve_totale_mm3 == pytest.approx(49.205 + 42.172 + 9.459 + 20.56 + 50.962)
    assert rows[0].variation_mm3 is None
    assert rows[1].variation_mm3 == pytest.approx(rows[1].reserve_totale_mm3 - rows[0].reserve_totale_mm3, abs=1e-3)


def test_agregats_mensuels(real):
    dams = collect(real, "agregats_mensuels_barrages", "annee", "mois", "barrage_id")
    assert len(dams) == 20 and all(r.complet for r in dams)
    assert [r.jours_dans_le_mois for r in dams if r.barrage_id == "yacoub-el-mansour"] == [31, 30, 31, 30]
    nov = {r.barrage_id: r.nb_a_verifier for r in dams if r.mois == 11}
    assert nov["sidi-mohamed-ben-slimane-el-jazouli"] == 2  # 8 novembre (texte) + 17 novembre (taux)
    assert sum(nov.values()) == 6
    oct_yacoub = next(r for r in dams if r.mois == 10 and r.barrage_id == "yacoub-el-mansour")
    serie = [r for r in series(real)["yacoub-el-mansour"] if r.mois == 10]
    assert oct_yacoub.variation_mm3 == pytest.approx(round(serie[-1].reserve_mm3 - serie[0].reserve_mm3, 3))
    assert oct_yacoub.taux_min_pct == pytest.approx(round(min(r.taux_pct for r in serie), 2))

    basin = collect(real, "agregats_mensuels_bassin", "annee", "mois")
    assert [(r.mois, r.nb_jours) for r in basin] == [(8, 31), (9, 30), (10, 31), (11, 30)]
    daily = collect(real, "bassin_journalier", "date")
    aug = [r for r in daily if r.date.month == 8]
    assert basin[0].taux_bassin_min_pct == min(r.taux_bassin_pct for r in aug)
    assert basin[0].date_taux_min == min(aug, key=lambda r: r.taux_bassin_pct).date


def test_statistiques_barrages(real):
    rows = {r.barrage_id: r for r in collect(real, "statistiques_barrages")}
    assert len(rows) == 5
    for dam, serie in series(real).items():
        stat = rows[dam]
        assert (stat.premier_jour, stat.dernier_jour, stat.nb_jours) == (date(2026, 8, 1), date(2026, 11, 30), 122)
        assert stat.taux_dernier_pct == pytest.approx(round(serie[-1].taux_pct, 2))
        lowest = min(serie, key=lambda r: r.taux_pct)
        assert (stat.taux_min_pct, stat.date_taux_min) == (pytest.approx(round(lowest.taux_pct, 2)), lowest.date)
        drops = [(b.reserve_mm3 - a.reserve_mm3, b.date) for a, b in zip(serie, serie[1:])]
        worst = min(drops)
        assert stat.plus_forte_baisse_mm3 == pytest.approx(round(worst[0], 3)) and stat.date_plus_forte_baisse == worst[1]


def test_statistiques_globales(real):
    (row,) = collect(real, "statistiques_globales")
    assert (row.date_debut, row.date_fin, row.nb_jours) == (date(2026, 8, 1), date(2026, 11, 30), 122)
    assert (row.nb_barrages, row.nb_fichiers, row.nb_releves) == (5, 4, 610)
    assert (row.nb_valides, row.nb_a_verifier, row.nb_rejetes) == (604, 6, 0)
    assert row.capacite_totale_mm3 == pytest.approx(201.94)
    daily = collect(real, "bassin_journalier", "date")
    assert row.taux_bassin_debut_pct == daily[0].taux_bassin_pct and row.taux_bassin_fin_pct == daily[-1].taux_bassin_pct
    assert row.variation_reserve_mm3 == pytest.approx(daily[-1].reserve_totale_mm3 - daily[0].reserve_totale_mm3, abs=1e-3)


def test_calendrier(real):
    rows = collect(real, "calendrier", "date")
    assert len(rows) == 122 and all(r.complet and r.nb_releves == 5 for r in rows)
    assert {r.date for r in rows if r.nb_a_verifier} == {date(2026, 11, 8), date(2026, 11, 17)}


def test_story_mode(real):
    (story,) = collect(real, "story_mode")
    stats = {r.barrage_id: r for r in collect(real, "statistiques_barrages")}
    lowest = min(stats.values(), key=lambda r: r.taux_dernier_pct)
    assert (story.barrage_le_moins_rempli, story.taux_le_moins_rempli_pct) == (lowest.barrage_nom, lowest.taux_dernier_pct)
    biggest_drop = min(stats.values(), key=lambda r: r.variation_totale_mm3)
    assert story.barrage_plus_forte_baisse == biggest_drop.barrage_nom
    assert story.nb_releves_signales == 6
    daily = [r for r in collect(real, "bassin_journalier", "date") if r.variation_mm3 is not None]
    worst = min(daily, key=lambda r: r.variation_mm3)
    assert (story.jour_plus_forte_baisse_bassin, story.plus_forte_baisse_bassin_mm3) == (worst.date, worst.variation_mm3)


# ---------- Cas limites (données de synthèse) ----------

@pytest.fixture
def views_of(spark):
    def run(*rows):
        clean = build_clean_table(spark.createDataFrame(list(rows), raw_schema()))
        return run_views(spark, clean)
    return run


def test_trou_dans_les_releves(views_of):
    views = views_of(raw_row(day=1, reserve=45.0), raw_row(day=3, reserve=44.0))
    etat = views["etat_journalier_barrages"].orderBy("date").collect()
    assert [r.variation_mm3 for r in etat] == [None, None]  # pas de variation « journalière » sur 2 jours
    cal = views["calendrier"].orderBy("date").collect()
    assert [(r.date.day, r.nb_releves, r.complet) for r in cal] == [(1, 1, True), (2, 0, False), (3, 1, True)]


def test_lignes_rejetees_exclues_et_perimetre_controle(views_of):
    views = views_of(
        raw_row(day=1, reserve=45.0), raw_row(day=1, dam=TAKERKOUST, reserve=40.0),
        raw_row(day=2, reserve=44.0), raw_row(day=2, dam=TAKERKOUST, reserve=-1.0),  # rejetée
        raw_row(day=3, reserve=43.0), raw_row(day=3, dam=TAKERKOUST, reserve=39.0),
    )
    basin = views["bassin_journalier"].orderBy("date").collect()
    assert [r.nb_barrages for r in basin] == [2, 1, 2]
    assert [r.variation_mm3 for r in basin] == [None, None, None]  # le périmètre change chaque jour
    (stats,) = views["statistiques_globales"].collect()
    assert (stats.nb_releves, stats.nb_rejetes) == (6, 1)
    cal = {r.date.day: r for r in views["calendrier"].collect()}
    assert (cal[2].nb_utilisables, cal[2].nb_rejetes, cal[2].complet) == (1, 1, False)


def test_moyenne_mobile_interrompue_par_un_trou(views_of):
    rows = [raw_row(day=d, reserve=40.0 + d) for d in range(1, 9) if d != 4]  # 7 relevés, jour 4 absent
    evo = views_of(*rows)["etat_journalier_barrages"].orderBy("date").collect()
    assert all(r.taux_moyenne_mobile_7j is None for r in evo)  # jamais 7 jours consécutifs


def test_mois_incomplet_signale(views_of):
    months = views_of(raw_row(day=1), raw_row(day=2))["agregats_mensuels_barrages"].collect()
    assert [(r.nb_jours, r.jours_dans_le_mois, r.complet) for r in months] == [(2, 31, False)]


# ---------- Export ----------

def test_export_json_pret_pour_le_frontend(real, tmp_path):
    exported = export_results(real["views"], tmp_path)
    public = [name for name in EXPECTED_VIEWS if name not in INTERNAL_VIEWS]
    assert sorted(exported) == sorted(public)
    assert sorted(p.stem for p in tmp_path.glob("*.json")) == sorted(public)
    assert exported["bassin_journalier"] == 122 and exported["story_mode"] == 1  # comptes issus de l'export
    daily = json.loads((tmp_path / "bassin_journalier.json").read_text("utf-8"))
    assert len(daily) == 122 and list(daily[0]) == FRONTEND_DAILY
    assert daily[0]["date"] == "2026-08-01" and daily[0]["variation_mm3"] is None
    assert [d["date"] for d in daily] == sorted(d["date"] for d in daily)
    story = json.loads((tmp_path / "story_mode.json").read_text("utf-8"))
    assert len(story) == 1 and story[0]["nb_releves"] == 610
    flagged = real["views"]["releves_utilisables"].filter("statut = 'a_verifier'").orderBy("date", "barrage_id").limit(1)
    record = to_records(flagged)[0]  # la conversion JSON gère aussi les listes (anomalies)
    assert record["date"] == "2026-11-08" and isinstance(record["anomalies"], list) and record["anomalies"]


def test_vues_internes_non_exportees_et_fichiers_perimes_retires(real, tmp_path):
    assert INTERNAL_VIEWS == {"releves_utilisables", "statistiques_globales"}
    for stale in ("evolution_barrages", "releves_utilisables", "statistiques_globales"):
        (tmp_path / f"{stale}.json").write_text("[]", "utf-8")  # restes d'un export précédent
    (tmp_path / "notes.txt").write_text("à garder", "utf-8")
    export_results(real["views"], tmp_path)
    names = {p.name for p in tmp_path.iterdir()}
    assert not names & {"evolution_barrages.json", "releves_utilisables.json", "statistiques_globales.json"}
    assert "notes.txt" in names  # seuls les .json périmés sont retirés


def test_vue_03_fusionnee_dans_la_vue_02():
    names = [v.name for v in load_views()]
    assert "evolution_barrages" not in names and "evolution_barrages" not in VIEW_CONTRACTS
    columns = [c for c, _ in VIEW_CONTRACTS["etat_journalier_barrages"]]
    assert {"variation_mm3", "variation_depuis_debut_mm3", "taux_moyenne_mobile_7j"} <= set(columns)


# ---------- Départage déterministe des égalités ----------

def test_egalite_reelle_date_du_taux_max_la_plus_ancienne(real):
    """Données officielles : le taux maximal de Sidi Mohamed Ben Slimane El Jazouli est atteint 5 jours."""
    dam = "sidi-mohamed-ben-slimane-el-jazouli"
    serie = series(real)[dam]
    top = max(round(r.taux_pct, 2) for r in serie)
    tied = sorted(r.date for r in serie if round(r.taux_pct, 2) == top)
    assert len(tied) == 5
    stats = next(r for r in collect(real, "statistiques_barrages") if r.barrage_id == dam)
    assert stats.date_taux_max == tied[0]


def test_egalites_departagees_par_la_date_la_plus_ancienne(views_of):
    # même taux les jours 2, 4 et 6 (minimum) et les jours 3 et 5 (maximum), même baisse les jours 3 et 5
    reserves = {1: 45.0, 2: 40.0, 3: 50.0, 4: 40.0, 5: 50.0, 6: 40.0}
    views = views_of(*(raw_row(day=d, reserve=r) for d, r in reserves.items()))
    (stats,) = views["statistiques_barrages"].collect()
    assert stats.date_taux_min == date(2026, 10, 2)
    assert stats.date_taux_max == date(2026, 10, 3)
    assert stats.plus_forte_baisse_mm3 == pytest.approx(-10.0)
    assert stats.date_plus_forte_baisse == date(2026, 10, 4)  # baisses égales les jours 4 et 6
    (month,) = views["agregats_mensuels_bassin"].collect()
    assert (month.date_taux_min, month.date_taux_max) == (date(2026, 10, 2), date(2026, 10, 3))
    (glob,) = views["statistiques_globales"].collect()
    assert (glob.date_taux_bassin_min, glob.date_taux_bassin_max) == (date(2026, 10, 2), date(2026, 10, 3))


def test_variation_nulle_jamais_choisie_comme_plus_forte_baisse(views_of):
    """Le premier jour n'a pas de variation (NULL) : il ne doit jamais être pris pour la plus forte baisse."""
    views = views_of(raw_row(day=1, reserve=45.0), raw_row(day=2, reserve=45.5), raw_row(day=3, reserve=45.2))
    (stats,) = views["statistiques_barrages"].collect()
    assert stats.date_plus_forte_baisse == date(2026, 10, 3)
    (story,) = views["story_mode"].collect()
    assert story.jour_plus_forte_baisse_bassin == date(2026, 10, 3)


def test_egalite_entre_barrages_departagee_par_l_identifiant(views_of):
    # même taux final (80 %) pour les deux barrages, et même variation totale (0 : ni baisse, ni hausse)
    views = views_of(
        raw_row(day=1, dam=YACOUB, reserve=45.96), raw_row(day=2, dam=YACOUB, reserve=45.96),
        raw_row(day=1, dam=TAKERKOUST, reserve=40.656), raw_row(day=2, dam=TAKERKOUST, reserve=40.656),
    )
    (story,) = views["story_mode"].collect()
    # « lalla-takerkoust » < « yacoub-el-mansour » : le plus petit identifiant l'emporte, pour chaque extrême
    assert story.barrage_le_moins_rempli == story.barrage_le_plus_rempli == "Lalla Takerkoust"
    assert story.barrage_plus_forte_baisse is None and story.barrage_plus_forte_hausse is None


def test_egalite_de_baisse_et_de_hausse_entre_barrages_departagee_par_l_identifiant(views_of):
    # même baisse totale (−1 Mm³) pour deux barrages, puis même hausse totale (+1 Mm³)
    down = views_of(
        raw_row(day=1, dam=YACOUB, reserve=45.0), raw_row(day=2, dam=YACOUB, reserve=44.0),
        raw_row(day=1, dam=TAKERKOUST, reserve=40.0), raw_row(day=2, dam=TAKERKOUST, reserve=39.0),
    )["story_mode"].first()
    assert (down.barrage_plus_forte_baisse, down.plus_forte_baisse_mm3) == ("Lalla Takerkoust", pytest.approx(-1.0))
    up = views_of(
        raw_row(day=1, dam=YACOUB, reserve=44.0), raw_row(day=2, dam=YACOUB, reserve=45.0),
        raw_row(day=1, dam=TAKERKOUST, reserve=39.0), raw_row(day=2, dam=TAKERKOUST, reserve=40.0),
    )["story_mode"].first()
    assert (up.barrage_plus_forte_hausse, up.plus_forte_hausse_mm3) == ("Lalla Takerkoust", pytest.approx(1.0))


def test_resultats_identiques_quel_que_soit_l_ordre_et_le_partitionnement(spark):
    """Mêmes extrêmes datés si l'on inverse l'ordre des lignes et change le nombre de partitions."""
    reserves = {1: 45.0, 2: 40.0, 3: 50.0, 4: 40.0, 5: 50.0, 6: 40.0}
    rows = [raw_row(day=d, reserve=r) for d, r in reserves.items()]
    columns = ["date_taux_min", "date_taux_max", "date_plus_forte_baisse"]
    outcomes = set()
    original = spark.conf.get("spark.sql.shuffle.partitions")
    try:
        for partitions, ordered in (("1", rows), ("7", rows[::-1]), ("3", rows[2:] + rows[:2])):
            spark.conf.set("spark.sql.shuffle.partitions", partitions)
            frame = spark.createDataFrame(ordered, raw_schema()).repartition(int(partitions))
            views = run_views(spark, build_clean_table(frame))
            outcomes.add(tuple(views["statistiques_barrages"].select(*columns).first()))
    finally:
        spark.conf.set("spark.sql.shuffle.partitions", original)
    assert outcomes == {(date(2026, 10, 2), date(2026, 10, 3), date(2026, 10, 4))}


# ---------- Hausse et baisse : jamais affichées si elles n'existent pas ----------

def test_aucune_baisse_valeurs_vides(views_of):
    """Barrage qui ne fait que monter : pas de « plus forte baisse », ni par barrage ni pour le bassin."""
    views = views_of(raw_row(day=1, reserve=44.0), raw_row(day=2, reserve=44.5), raw_row(day=3, reserve=45.0))
    (stats,) = views["statistiques_barrages"].collect()
    assert stats.plus_forte_baisse_mm3 is None and stats.date_plus_forte_baisse is None
    (story,) = views["story_mode"].collect()
    assert (story.barrage_plus_forte_baisse, story.plus_forte_baisse_mm3) == (None, None)
    assert (story.jour_plus_forte_baisse_bassin, story.plus_forte_baisse_bassin_mm3) == (None, None)
    assert (story.barrage_plus_forte_hausse, story.plus_forte_hausse_mm3) == ("Yacoub El Mansour", pytest.approx(1.0))


def test_aucune_hausse_valeurs_vides(views_of):
    """Barrage qui ne fait que baisser : pas de « plus forte hausse »."""
    views = views_of(raw_row(day=1, reserve=45.0), raw_row(day=2, reserve=44.5), raw_row(day=3, reserve=44.0))
    (story,) = views["story_mode"].collect()
    assert (story.barrage_plus_forte_hausse, story.plus_forte_hausse_mm3) == (None, None)
    assert (story.barrage_plus_forte_baisse, story.plus_forte_baisse_mm3) == ("Yacoub El Mansour", pytest.approx(-1.0))
    assert story.jour_plus_forte_baisse_bassin == date(2026, 10, 2)  # baisses égales : la date la plus ancienne


def test_donnees_officielles_aucune_hausse_sur_la_periode(real):
    """Aucun barrage n'a monté entre le 01/08 et le 30/11 : la « plus forte hausse » reste vide."""
    (story,) = collect(real, "story_mode")
    assert all(r.variation_totale_mm3 < 0 for r in collect(real, "statistiques_barrages"))
    assert (story.barrage_plus_forte_hausse, story.plus_forte_hausse_mm3) == (None, None)
    assert story.plus_forte_baisse_mm3 < 0 and story.plus_forte_baisse_bassin_mm3 < 0


# ---------- Barrages inconnus : hors des comptes de barrages ----------

def test_barrage_inconnu_ne_compte_pas_dans_les_barrages(views_of):
    """Une ligne d'un barrage inconnu (rejetée par la table propre) ne rend aucun jour incomplet."""
    views = views_of(raw_row(day=1), raw_row(day=2), raw_row(day=1, dam=("barrage-x", "X", 10.0)))
    cal = views["calendrier"].orderBy("date").collect()
    assert [(r.date.day, r.nb_utilisables, r.complet) for r in cal] == [(1, 1, True), (2, 1, True)]
    assert (cal[0].nb_releves, cal[0].nb_rejetes) == (2, 1)  # la ligne rejetée reste comptée comme relevé
    (glob,) = views["statistiques_globales"].collect()
    assert (glob.nb_barrages, glob.nb_releves, glob.nb_rejetes) == (1, 3, 1)
    assert views["story_mode"].first().nb_barrages == 1
