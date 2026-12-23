"""R1 : écriture des résultats du flux, idempotente par numéro de micro-batch.

Propriété principale : après un arrêt, une panne ou une écriture interrompue, puis une reprise, les fichiers
de data/results/stream sont identiques, octet pour octet, à ceux d'une exécution sans interruption.
Chaque test travaille dans des dossiers temporaires ; rien n'est écrit dans data/.
"""

import json
from dataclasses import replace
from datetime import date, timedelta

import pytest

import tensift.streaming.writer as writer_module
from tensift.streaming import ResultWriter, StateHandler, StreamState, StreamingConfig, run_available
from test_streaming_clean import drop
from test_streaming_state import batch_reference, day_records

DAYS = [date(2026, 8, 30) + timedelta(days=i) for i in range(4)]   # à cheval sur août et septembre


def make_config(root):
    return StreamingConfig(landing_dir=root / "landing", checkpoint_dir=root / "checkpoints",
                           output_dir=root / "results" / "stream")


def pipeline(spark, config, writer=None):
    """État (S3) + écriture (R1), avec de nouveaux objets à chaque appel (comme un nouveau processus)."""
    return StateHandler(StreamState(spark, config.state_path), on_update=writer or ResultWriter(config.output_dir))


def snapshot(directory) -> dict[str, bytes]:
    """Tous les fichiers du dossier, y compris d'éventuels restes cachés, par chemin relatif."""
    return {str(p.relative_to(directory)): p.read_bytes() for p in sorted(directory.rglob("*")) if p.is_file()}


@pytest.fixture
def uninterrupted(spark, tmp_path_factory):
    """Référence : les 4 jours traités d'un seul trait, sans interruption."""
    config = make_config(tmp_path_factory.mktemp("sans_interruption"))
    for d in DAYS:
        drop(config, d, day_records(d))
    run_available(spark, config, pipeline(spark, config))
    return config, snapshot(config.output_dir)


# ---------- Contenu écrit ----------

def test_fichiers_ecrits_apres_chaque_micro_batch(spark, uninterrupted, tmp_path):
    config, files = uninterrupted
    assert sorted(files) == (
        ["etat_flux.json"] + [f"mesures/batch_00000{i}.json" for i in range(4)]
        + [f"vues/{name}.json" for name in ("agregats_mensuels_barrages", "agregats_mensuels_bassin", "bassin_journalier",
                                            "calendrier", "etat_journalier_barrages", "statistiques_barrages", "story_mode")])
    # Les vues écrites sont exactement les exports de la phase 1 sur les mêmes relevés.
    expected = batch_reference(spark, config, DAYS, tmp_path / "lot")
    assert {k[len("vues/"):-len(".json")]: v for k, v in files.items() if k.startswith("vues/")} == expected

    status = json.loads(files["etat_flux.json"])
    assert status == {
        "dernier_micro_batch": 3, "micro_batchs_recus": 4, "jours_du_micro_batch": ["2026-09-02"],
        "jours_dans_les_vues": 4, "premier_jour": "2026-08-30", "dernier_jour": "2026-09-02",
        "lignes_par_vue": status["lignes_par_vue"], "mesures": "mesures/batch_000003.json",
    }
    assert status["lignes_par_vue"]["etat_journalier_barrages"] == 8
    measures = json.loads(files["mesures/batch_000001.json"])
    assert {row["date"] for row in measures} == {"2026-08-31"} and len(measures) == 2


def test_chaque_vue_lue_une_seule_fois_par_micro_batch(spark, tmp_path, monkeypatch):
    """Les vues déjà calculées sont exportées une seule fois ; mesures et état du flux en sont tirés."""
    calls = []
    original = writer_module.export_results
    monkeypatch.setattr(writer_module, "export_results", lambda *a: calls.append(1) or original(*a))
    config = make_config(tmp_path)
    for d in DAYS[:2]:
        drop(config, d, day_records(d))
    run_available(spark, config, pipeline(spark, config))
    assert len(calls) == 2


# ---------- Idempotence : reprise = sans interruption ----------

def test_arret_puis_reprise_fichiers_identiques(spark, uninterrupted, tmp_path):
    _, expected = uninterrupted
    config = make_config(tmp_path)
    for d in DAYS[:2]:
        drop(config, d, day_records(d))
    run_available(spark, config, pipeline(spark, config))        # arrêt après 2 jours
    for d in DAYS[2:]:
        drop(config, d, day_records(d))
    run_available(spark, config, pipeline(spark, config))        # reprise, nouveaux objets
    assert snapshot(config.output_dir) == expected


def test_micro_batch_rejoue_apres_panne_fichiers_identiques(spark, uninterrupted, tmp_path):
    """Panne après l'écriture des résultats du micro-batch 2, avant sa validation par Spark : il est rejoué."""
    _, expected = uninterrupted
    config = make_config(tmp_path)
    for d in DAYS:
        drop(config, d, day_records(d))
    handler, crash = pipeline(spark, config), {"pending": True}

    def fragile(batch, batch_id):
        handler(batch, batch_id)
        if batch_id == 2 and crash["pending"]:
            crash["pending"] = False
            raise RuntimeError("panne simulée")

    with pytest.raises(RuntimeError):
        run_available(spark, config, fragile)
    run_available(spark, config, fragile)
    assert handler.updates == [0, 1, 2, 2, 3]                    # le micro-batch 2 a été écrit deux fois
    assert snapshot(config.output_dir) == expected               # … sans rien ajouter


def test_ecriture_interrompue_puis_reprise_fichiers_identiques(spark, uninterrupted, tmp_path, monkeypatch):
    """Panne au milieu de l'écriture du micro-batch 1 (mesures écrites, vues pas encore remplacées)."""
    _, expected = uninterrupted
    config = make_config(tmp_path)
    for d in DAYS:
        drop(config, d, day_records(d))
    original, crash = writer_module._replace_dir, {"pending": True}

    def fragile_replace(prepared, target):
        if crash["pending"] and prepared.name.startswith(".vues_000001"):
            crash["pending"] = False
            raise OSError("panne simulée pendant l'écriture")
        original(prepared, target)

    monkeypatch.setattr(writer_module, "_replace_dir", fragile_replace)
    with pytest.raises(RuntimeError):
        run_available(spark, config, pipeline(spark, config))
    assert (config.output_dir / ".vues_000001.tmp").exists()       # reste de l'écriture interrompue
    assert json.loads((config.output_dir / "etat_flux.json").read_text())["dernier_micro_batch"] == 0

    run_available(spark, config, pipeline(spark, config))
    assert snapshot(config.output_dir) == expected                 # restes effacés, fichiers identiques


def test_ecrire_deux_fois_le_meme_micro_batch_ne_change_rien(spark, uninterrupted, tmp_path):
    _, expected = uninterrupted
    config = make_config(tmp_path)
    for d in DAYS:
        drop(config, d, day_records(d))
    writer = ResultWriter(config.output_dir)

    def twice(update):
        writer(update)
        writer(replace(update))

    run_available(spark, config, pipeline(spark, config, writer=twice))
    assert snapshot(config.output_dir) == expected
