"""Rejoueur (S1) : ordre chronologique, données inchangées, vitesse, pause, reprise, compatibilité avec le flux.

L'attente et l'horloge sont simulées : aucun test n'attend réellement, et chaque résultat est reproductible.
"""

import json
import threading
from datetime import date, timedelta

import pytest

from tensift.ingestion import read_workbooks
from tensift.ingestion.reader import RawRecord
from tensift.streaming import BatchJournal, ReplayControl, Replayer, SPEED_PRESETS, StreamingConfig, run_available
from tensift.streaming.replayer import group_by_day, record_to_json
from tensift.streaming.source import landing_schema

START = date(2026, 8, 1)


def raw(day: date, dam: str = "yacoub-el-mansour", reserve: float = 40.0, anomalies=()) -> RawRecord:
    return RawRecord(fichier="f.xlsx", feuille="Août_2026", date=day, jour=day.day, barrage_id=dam,
                     barrage_nom_source=dam, capacite_mm3=50.0, reserve_mm3=reserve, taux_pct=reserve * 2,
                     reserve_brut=str(reserve), taux_brut=str(reserve * 2), cellule_reserve="B4", cellule_taux="C4",
                     anomalies=tuple(anomalies))


def days(n: int, dams=("lalla-takerkoust", "yacoub-el-mansour")) -> list[RawRecord]:
    return [raw(START + timedelta(days=i), dam) for i in range(n) for dam in dams]


class FakeTime:
    """Horloge figée et attente simulée : les attentes demandées sont enregistrées, pas exécutées."""

    def __init__(self, now: float = 1_000_000.0):
        self.now, self.sleeps = now, []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


@pytest.fixture
def fake():
    return FakeTime()


@pytest.fixture
def replayer(tmp_path, fake):
    return Replayer(tmp_path / "landing", seconds_per_day=2.0, sleep=fake.sleep, clock=fake.clock)


def files(landing):
    return sorted(p.name for p in landing.iterdir())


# ---------- Ordre et contenu ----------

def test_un_fichier_par_jour_dans_l_ordre_chronologique(replayer):
    shuffled = list(reversed(days(3)))  # relevés fournis dans le désordre
    report = replayer.replay(shuffled)
    assert report.written == [START, START + timedelta(1), START + timedelta(2)] and report.rows == 6
    assert files(replayer.landing_dir) == ["releves_2026-08-01.jsonl", "releves_2026-08-02.jsonl", "releves_2026-08-03.jsonl"]
    mtimes = [(replayer.landing_dir / f).stat().st_mtime for f in files(replayer.landing_dir)]
    assert mtimes == sorted(mtimes) and len(set(mtimes)) == 3  # strictement croissantes, horloge pourtant figée


def test_lignes_au_contrat_et_barrages_tries(replayer):
    replayer.replay([raw(START, "yacoub-el-mansour"), raw(START, "lalla-takerkoust", anomalies=["taux:nombre_stocke_en_texte"])])
    lines = [json.loads(l) for l in (replayer.landing_dir / "releves_2026-08-01.jsonl").read_text("utf-8").splitlines()]
    assert [l["barrage_id"] for l in lines] == ["lalla-takerkoust", "yacoub-el-mansour"]
    assert all(list(l) == landing_schema().fieldNames() for l in lines)  # colonnes et ordre du contrat
    assert lines[0]["date"] == "2026-08-01" and lines[0]["anomalies"] == ["taux:nombre_stocke_en_texte"]


def test_aucun_fichier_temporaire_laisse(replayer):
    replayer.replay(days(2))
    assert not list(replayer.landing_dir.glob("*.tmp"))


def test_rejeu_deterministe_octet_pour_octet(tmp_path, fake):
    contents = []
    for run in ("a", "b"):
        r = Replayer(tmp_path / run, sleep=fake.sleep, clock=fake.clock)
        r.replay(days(3))
        contents.append({p.name: p.read_bytes() for p in (tmp_path / run).iterdir()})
    assert contents[0] == contents[1]


# ---------- Vitesse ----------

@pytest.mark.parametrize("speed", SPEED_PRESETS)
def test_la_vitesse_change_l_attente_pas_les_donnees(tmp_path, speed):
    fake = FakeTime()
    r = Replayer(tmp_path / "landing", seconds_per_day=2.0, sleep=fake.sleep, clock=fake.clock)
    r.replay(days(4), ReplayControl(speed))
    assert fake.sleeps == [2.0 / speed] * 3  # aucune attente avant le premier jour
    reference = Replayer(tmp_path / "x1", sleep=fake.sleep, clock=fake.clock)
    reference.replay(days(4), ReplayControl(1))
    for name in files(r.landing_dir):
        assert (r.landing_dir / name).read_bytes() == (reference.landing_dir / name).read_bytes()


def test_changement_de_vitesse_pendant_le_rejeu(replayer, fake):
    control = ReplayControl(1)
    replayer.replay(days(4), control, on_day=lambda day, rows: control.set_speed(10) if day == START + timedelta(1) else None)
    assert fake.sleeps == [2.0, 0.2, 0.2]


@pytest.mark.parametrize("bad", [0, -1, "x5", True])
def test_vitesse_invalide_refusee(bad):
    with pytest.raises(ValueError, match="vitesse invalide"):
        ReplayControl(bad)


# ---------- Pause, arrêt, reprise ----------

def test_arret_apres_le_jour_en_cours(replayer):
    control = ReplayControl()
    report = replayer.replay(days(5), control, on_day=lambda day, rows: control.stop() if day == START + timedelta(1) else None)
    assert report.written == [START, START + timedelta(1)] and report.stopped_early


def test_pause_puis_reprise(tmp_path):
    """Pause demandée après le 1er jour : le rejeu attend, puis reprend sans rien sauter."""
    paused, resumed = threading.Event(), threading.Event()
    control = ReplayControl()

    def sleep(_):
        if not resumed.is_set():
            control.pause()
            paused.set()

    r = Replayer(tmp_path / "landing", sleep=sleep, clock=FakeTime().clock)
    result = {}
    worker = threading.Thread(target=lambda: result.setdefault("report", r.replay(days(3), control)))
    worker.start()
    assert paused.wait(5)
    worker.join(0.3)
    assert worker.is_alive() and files(r.landing_dir) == ["releves_2026-08-01.jsonl"]  # bloqué en pause
    resumed.set()
    control.resume()
    worker.join(5)
    assert not worker.is_alive() and len(result["report"].written) == 3


def test_reprise_sans_redeposer_les_jours_existants(replayer):
    first = replayer.replay(days(5), max_days=2)
    second = replayer.replay(days(5))
    assert first.written == [START, START + timedelta(1)]
    assert second.skipped == first.written and second.written == [START + timedelta(d) for d in (2, 3, 4)]
    third = replayer.replay(days(5))
    assert third.written == [] and len(third.skipped) == 5


def test_reprise_dates_de_modification_toujours_croissantes(replayer, fake):
    replayer.replay(days(2))
    before = max(p.stat().st_mtime for p in replayer.landing_dir.iterdir())
    fake.now -= 10_000  # horloge qui recule (machine différente, fuseau…)
    replayer.replay(days(3))
    new = (replayer.landing_dir / "releves_2026-08-03.jsonl").stat().st_mtime
    assert new > before  # le nouveau jour sera bien lu après les précédents


def test_fenetre_de_dates(replayer):
    report = replayer.replay(days(10), start=START + timedelta(3), end=START + timedelta(5))
    assert report.written == [START + timedelta(d) for d in (3, 4, 5)]


def test_parametres_invalides(tmp_path, replayer):
    with pytest.raises(ValueError, match="seconds_per_day"):
        Replayer(tmp_path, seconds_per_day=-1)
    with pytest.raises(ValueError, match="max_days"):
        replayer.replay(days(2), max_days=0)


# ---------- Vraies données et compatibilité avec le flux ----------

@pytest.fixture(scope="module")
def real_records(real_files):
    records, _ = read_workbooks(real_files)
    return records


def test_historique_officiel_122_jours_dans_l_ordre(tmp_path, real_records):
    fake = FakeTime()
    report = Replayer(tmp_path / "landing", sleep=fake.sleep, clock=fake.clock).replay(real_records, ReplayControl(10))
    assert len(report.written) == 122 and report.rows == 610
    assert report.written == sorted(report.written) and report.written[0] == START
    assert report.written[-1] == date(2026, 11, 30)
    assert len(fake.sleeps) == 121


def test_le_flux_relit_exactement_les_releves_rejoues(spark, tmp_path, real_records):
    """Rejeu de 4 jours (dont le 8/11 et ses valeurs en texte) puis lecture par le pipeline : rien n'est modifié."""
    config = StreamingConfig(landing_dir=tmp_path / "landing", checkpoint_dir=tmp_path / "checkpoints",
                             output_dir=tmp_path / "out")
    picked = [r for r in real_records if r.date in {date(2026, 8, 1), date(2026, 8, 2), date(2026, 11, 7), date(2026, 11, 8)}]
    Replayer(config.landing_dir, seconds_per_day=0).replay(picked)

    seen = []

    def collect(batch, batch_id):
        seen.append((batch_id, sorted(batch.collect(), key=lambda r: r.barrage_id)))

    run_available(spark, config, collect)
    assert [rows[0].date for _, rows in seen] == [date(2026, 8, 1), date(2026, 8, 2), date(2026, 11, 7), date(2026, 11, 8)]
    expected = {(r.date, r.barrage_id): r for r in picked}
    for _, rows in seen:
        for row in rows:
            source = expected[(row.date, row.barrage_id)]
            assert row.reserve_mm3 == source.reserve_mm3 and row.taux_pct == source.taux_pct
            assert (row.reserve_brut, row.cellule_reserve) == (source.reserve_brut, source.cellule_reserve)
            assert tuple(row.anomalies) == source.anomalies
    nov8 = [row for _, rows in seen for row in rows if row.date == date(2026, 11, 8)]
    assert all("reserve:nombre_stocke_en_texte" in row.anomalies for row in nov8)


def test_rejeu_puis_flux_en_plusieurs_fois(spark, tmp_path, real_records):
    """Rejeu partiel, lecture, suite du rejeu, lecture : chaque jour est lu une seule fois."""
    config = StreamingConfig(landing_dir=tmp_path / "landing", checkpoint_dir=tmp_path / "checkpoints",
                             output_dir=tmp_path / "out", max_files_per_trigger=50)
    replayer = Replayer(config.landing_dir, seconds_per_day=0)
    journal = BatchJournal()
    replayer.replay(real_records, max_days=30)
    run_available(spark, config, journal)
    replayer.replay(real_records)
    run_available(spark, config, journal)
    assert journal.total_rows == 610
    assert (journal.entries[0].first_day, journal.entries[-1].last_day) == (START, date(2026, 11, 30))


def test_record_to_json_et_group_by_day_purs():
    records = [raw(START + timedelta(1)), raw(START)]
    grouped = group_by_day(records)
    assert [d for d, _ in grouped] == [START, START + timedelta(1)]
    assert record_to_json(records[0]) == record_to_json(records[0])  # sérialisation stable
    assert json.loads(record_to_json(records[0]))["date"] == "2026-08-02"


# ---------- Garanties sur l'historique officiel complet ----------
# Ces trois tests reprennent, dans le dépôt, les vérifications faites lors de la revue du rejoueur.

def _digest(folder):
    """Empreinte SHA-256 du flux déposé : noms et contenus des fichiers, dans l'ordre des noms."""
    import hashlib

    h = hashlib.sha256()
    for path in sorted(folder.glob("releves_*.jsonl")):
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def test_historique_officiel_identique_aux_quatre_vitesses_et_a_chaque_execution(tmp_path, real_records):
    """Déterminisme complet : même flux, octet pour octet, à x1, x2, x5, x10, et quel que soit l'ordre d'entrée."""
    digests, waits = {}, {}
    for speed in SPEED_PRESETS:
        fake = FakeTime()
        Replayer(tmp_path / f"x{speed}", seconds_per_day=2.0, sleep=fake.sleep, clock=fake.clock).replay(
            real_records, ReplayControl(speed))
        digests[speed], waits[speed] = _digest(tmp_path / f"x{speed}"), fake.sleeps
    assert len(set(digests.values())) == 1                        # les données ne dépendent pas de la vitesse
    for speed in SPEED_PRESETS:
        assert waits[speed] == [2.0 / speed] * 121                # seul le rythme change

    fake = FakeTime(now=5_000_000.0)                              # autre exécution : autre horloge, entrée inversée
    Replayer(tmp_path / "bis", sleep=fake.sleep, clock=fake.clock).replay(list(reversed(real_records)))
    assert _digest(tmp_path / "bis") == digests[1]


def test_flux_complet_122_micro_batchs_sans_perte_ni_doublon(spark, tmp_path, real_records):
    """Historique officiel rejoué puis lu par le flux, un jour par micro-batch."""
    config = StreamingConfig(landing_dir=tmp_path / "landing", checkpoint_dir=tmp_path / "checkpoints",
                             output_dir=tmp_path / "out")                      # max_files_per_trigger = 1
    Replayer(config.landing_dir, seconds_per_day=0).replay(real_records)
    batches = []
    run_available(spark, config, lambda batch, batch_id: batches.append(
        (batch_id, [(r.date, r.barrage_id) for r in batch.collect()])))

    assert [batch_id for batch_id, _ in batches] == list(range(122))
    assert all(len({day for day, _ in rows}) == 1 and len(rows) == 5 for _, rows in batches)
    days_in_order = [rows[0][0] for _, rows in batches]
    assert days_in_order == sorted(days_in_order) and days_in_order[0] == START and days_in_order[-1] == date(2026, 11, 30)
    keys = [key for _, rows in batches for key in rows]
    assert len(keys) == 610 and set(keys) == {(r.date, r.barrage_id) for r in real_records}


def test_reprise_apres_panne_au_milieu_d_un_micro_batch(spark, tmp_path, real_records):
    """Panne après le traitement du micro-batch 2, avant sa validation par Spark.

    À la reprise, Spark redonne ce micro-batch avec le même numéro (garantie « au moins une fois ») :
    aucun relevé n'est perdu, et un traitement qui range ses résultats par numéro de micro-batch
    (comme devra le faire l'écriture des résultats, R1) ne compte aucun doublon.
    """
    config = StreamingConfig(landing_dir=tmp_path / "landing", checkpoint_dir=tmp_path / "checkpoints",
                             output_dir=tmp_path / "out")
    Replayer(config.landing_dir, seconds_per_day=0).replay(real_records, max_days=5)
    deliveries, by_batch, crash = [], {}, {"pending": True}

    def fragile(batch, batch_id):
        rows = [(r.date, r.barrage_id) for r in batch.collect()]
        deliveries.append(batch_id)
        by_batch[batch_id] = rows                    # rangé par numéro : une nouvelle livraison remplace l'ancienne
        if batch_id == 2 and crash["pending"]:
            crash["pending"] = False
            raise RuntimeError("panne simulée après le traitement")

    with pytest.raises(RuntimeError, match="a échoué"):
        run_available(spark, config, fragile)
    assert deliveries == [0, 1, 2]

    run_available(spark, config, fragile)            # reprise avec le même point de contrôle
    assert deliveries == [0, 1, 2, 2, 3, 4]          # le micro-batch 2 est redonné une fois, sous le même numéro
    keys = [key for rows in by_batch.values() for key in rows]
    assert len(keys) == 25 and len(set(keys)) == 25  # 5 jours × 5 barrages : ni perte ni doublon
