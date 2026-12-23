from datetime import date, datetime

from tensift.ingestion.cells import EMPTY, TEXT_NUMBER, UNREADABLE, read_day, read_month_cell, read_number


def test_nombres_natifs():
    assert read_number(47.175).value == 47.175
    assert read_number(82).value == 82.0  # entier publié pour « 82,00 % »
    assert read_number(47.175).flag is None


def test_nombre_stocke_en_texte_point_ou_virgule():
    for text, expected in (("47.175", 47.175), ("47,175", 47.175), (" 47.175 ", 47.175), ("1\u00a0234,5", 1234.5)):
        value = read_number(text)
        assert (value.value, value.flag, value.raw) == (expected, TEXT_NUMBER, text)
    assert read_number("46.520").value == 46.52  # zéro final d'origine (novembre, jour 8)


def test_vide_et_illisible():
    assert read_number(None).flag == EMPTY
    assert read_number("   ").flag == EMPTY
    assert read_number("n.d.").flag == UNREADABLE and read_number("n.d.").value is None
    assert read_number(True).flag == UNREADABLE
    assert read_number(float("nan")).flag == UNREADABLE


def test_numero_de_jour():
    assert read_day(3) == 3 and read_day(3.0) == 3 and read_day("3") == 3
    assert read_day(3.5) is None and read_day("x") is None and read_day(None) is None


def test_cellule_du_mois():
    assert read_month_cell(datetime(2026, 11, 1)) == date(2026, 11, 1)
    assert read_month_cell(46296) == date(2026, 10, 1)  # numéro de série Excel si la mise en forme est perdue
    assert read_month_cell(31) is None and read_month_cell("Bassin") is None
