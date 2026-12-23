"""Les trois mises en page réelles, reproduites, et les cas de refus."""

from datetime import date

import pytest

from conftest import build_workbook
from tensift.barrages import BARRAGES
from tensift.ingestion import LayoutError, read_workbook, read_workbooks

EXPECTED = {
    # style : (mois, cellule « JOUR », première ligne de données)
    "aout": (8, "A3", 4),
    "oct": (10, "A4", 5),
    "nov": (11, "B5", 6),
}


@pytest.mark.parametrize("style", ["aout", "oct", "nov"])
def test_chaque_mise_en_page_est_lue(tmp_path, style):
    month, label_cell, first_row = EXPECTED[style]
    names = {8: "Août_2026", 10: "Oct_2026", 11: "Nov_2026"}
    path = build_workbook(tmp_path / f"data_barrages_tensift_{names[month][:4].lower()}_2026.xlsx",
                          style=style, month=month, sheet=names[month])
    records, report = read_workbook(path)

    days = {8: 31, 10: 31, 11: 30}[month]
    assert report.jours == days and len(records) == days * len(BARRAGES)
    assert report.mise_en_page["cellule_jour"] == label_cell
    assert report.mise_en_page["lignes_donnees"] == f"{first_row}-{first_row + days - 1}"
    assert records[0].date == date(2026, month, 1)
    assert {r.barrage_id for r in records} == {b.id for b in BARRAGES}
    assert report.anomalies == []


def test_mois_deduit_du_nom_de_feuille_quand_l_en_tete_ne_le_donne_pas(tmp_path):
    path = build_workbook(tmp_path / "releve.xlsx", style="aout", month=9, sheet="Sept_2026")
    _, report = read_workbook(path)
    assert report.mois == "2026-09" and report.source_du_mois == "nom de la feuille"


def test_mois_contradictoires_refuses(tmp_path):
    path = build_workbook(tmp_path / "data_barrages_tensift_oct_2026.xlsx", style="oct", month=10, sheet="Nov_2026")
    with pytest.raises(LayoutError, match="mois contradictoires"):
        read_workbook(path)


def test_valeurs_texte_et_vides_signalees_sans_etre_corrigees(tmp_path):
    def cell(day, dam, kind, value):
        if day == 8:
            return f"{value:.3f}" if kind == "reserve" else str(value)  # comme novembre, jour 8
        if day == 9 and dam == 0 and kind == "taux":
            return None
        return value

    path = build_workbook(tmp_path / "Nov_2026.xlsx", style="nov", month=11, sheet="Nov_2026", cell=cell)
    records, report = read_workbook(path)
    day8 = [r for r in records if r.jour == 8]
    assert all("reserve:nombre_stocke_en_texte" in r.anomalies for r in day8)
    assert all(isinstance(r.reserve_mm3, float) for r in day8)
    missing = next(r for r in records if r.jour == 9 and r.barrage_id == BARRAGES[0].id)
    assert missing.taux_pct is None and "taux:cellule_vide" in missing.anomalies
    assert len(report.anomalies) == len(BARRAGES) + 1


def test_capacite_differente_du_referentiel_signalee(tmp_path):
    def extra(ws, lay):
        ws.cell(lay["cap_row"], lay["col0"] + 1, 60.0)

    path = build_workbook(tmp_path / "Oct_2026.xlsx", style="oct", sheet="Oct_2026", extra=extra)
    records, _ = read_workbook(path)
    first = [r for r in records if r.barrage_id == BARRAGES[0].id]
    assert all(r.capacite_mm3 == 60.0 and "capacite_differente_du_referentiel" in r.anomalies for r in first)


def test_jour_manquant_signale(tmp_path):
    def extra(ws, lay):
        ws.delete_rows(lay["label_row"] + 5)  # supprime le jour 5

    path = build_workbook(tmp_path / "Oct_2026.xlsx", style="oct", sheet="Oct_2026", extra=extra)
    _, report = read_workbook(path)
    assert report.jours == 30 and "jours absents : [5]" in report.notes


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (lambda ws, lay: ws.cell(lay["label_row"], lay["col0"], "DATE"), "JOUR"),
        (lambda ws, lay: ws.cell(lay["name_row"], lay["col0"] + 3, "Barrage inconnu"), "inconnu du référentiel"),
        (lambda ws, lay: ws.cell(lay["label_row"], lay["col0"] + 2, "VOLUME"), "non suivie"),
        (lambda ws, lay: ws.cell(lay["label_row"] + 3, lay["col0"], "trois"), "jour illisible"),
        (lambda ws, lay: ws.cell(lay["label_row"] + 40, lay["col0"], 99), "données isolées"),
        (lambda ws, lay: ws.cell(lay["label_row"] + 1, lay["col0"], 32), "hors du mois"),
    ],
    ids=["sans-libelle-jour", "barrage-inconnu", "colonne-taux-absente", "jour-texte", "donnee-isolee", "jour-32"],
)
def test_structures_non_reconnues_refusees(tmp_path, extra, message):
    path = build_workbook(tmp_path / "Oct_2026.xlsx", style="oct", sheet="Oct_2026", extra=extra)
    with pytest.raises(LayoutError, match=message):
        read_workbook(path)


def test_deux_fichiers_pour_le_meme_mois_refuses(tmp_path):
    a = build_workbook(tmp_path / "a_oct_2026.xlsx", style="oct", sheet="Oct_2026")
    b = build_workbook(tmp_path / "b_oct_2026.xlsx", style="oct", sheet="Oct_2026")
    with pytest.raises(LayoutError, match="deux fichiers pour le mois 2026-10"):
        read_workbooks([a, b])


def test_formule_sans_valeur_calculee_signalee(tmp_path):
    """Classeur jamais recalculé (ex. écrit par un script) : la formule est conservée, aucune valeur inventée."""
    formula = "=B5/$B$3*100"

    def extra(ws, lay):
        ws.cell(lay["label_row"] + 1, lay["col0"] + 2, formula)  # taux du premier barrage, jour 1

    path = build_workbook(tmp_path / "Oct_2026.xlsx", style="oct", sheet="Oct_2026", extra=extra)
    records, report = read_workbook(path)
    first = next(r for r in records if r.jour == 1 and r.barrage_id == BARRAGES[0].id)
    assert first.taux_pct is None
    assert first.taux_brut == formula
    assert first.anomalies == ("taux:formule_sans_valeur",)
    assert len(report.anomalies) == 1


def test_formules_chargees_seulement_si_une_cellule_est_vide(tmp_path, monkeypatch):
    """Sans cellule vide, le texte des formules n'est jamais chargé (pas de seconde lecture du fichier)."""
    from tensift.ingestion import reader

    original = reader._load_grid
    loads = []

    def spy(path, *, formulas):
        loads.append(formulas)
        return original(path, formulas=formulas)

    monkeypatch.setattr(reader, "_load_grid", spy)
    read_workbook(build_workbook(tmp_path / "Oct_2026.xlsx", style="oct", sheet="Oct_2026"))
    assert loads == [False]


def test_capacite_absente_signalee(tmp_path):
    def extra(ws, lay):
        ws.cell(lay["cap_row"], lay["col0"] + 1).value = None

    path = build_workbook(tmp_path / "Oct_2026.xlsx", style="oct", sheet="Oct_2026", extra=extra)
    records, _ = read_workbook(path)
    first = [r for r in records if r.barrage_id == BARRAGES[0].id]
    assert all(r.capacite_mm3 is None for r in first)
    assert all(r.anomalies == ("capacite_absente",) for r in first)  # et non « différente du référentiel »


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (lambda ws, lay: ws.cell(lay["label_row"], lay["col0"], "DATE"), "libellé « JOUR »"),  # erreur de layout.py
        (None, "mois contradictoires"),  # erreur déjà préfixée par reader.py
    ],
    ids=["erreur-de-mise-en-page", "erreur-deja-prefixee"],
)
def test_message_d_erreur_prefixe_une_seule_fois(tmp_path, extra, message):
    sheet = "Oct_2026" if extra else "Nov_2026"
    path = build_workbook(tmp_path / "data_barrages_tensift_oct_2026.xlsx", style="oct", sheet=sheet, extra=extra)
    with pytest.raises(LayoutError) as caught:
        read_workbook(path)
    text = str(caught.value)
    assert text.startswith("data_barrages_tensift_oct_2026.xlsx : ")
    assert text.count("data_barrages_tensift_oct_2026.xlsx") == 1
    assert message in text
