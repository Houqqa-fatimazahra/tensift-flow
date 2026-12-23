"""Fixtures partagées des tests du backend."""

from __future__ import annotations

import calendar
import shutil
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from tensift.barrages import BARRAGES  # noqa: E402
from tensift.config import PROJECT_ROOT  # noqa: E402

RAW_DIR = PROJECT_ROOT / "data" / "raw"

LABEL_RESERVE = "RESERVE (Mm3)"
LABEL_TAUX = "TAUX DE REMPLISSAGE\n ( % )"
LABEL_CAPACITY = "CAPACITÉ NORMALE\n(Mm³)"


@pytest.fixture(scope="session")
def real_files() -> list[Path]:
    """Les quatre fichiers officiels (téléchargés par « python -m tensift.ingestion telecharger »)."""
    from tensift.ingestion.sources import RESOURCES

    paths = [RAW_DIR / r.fichier for r in RESOURCES]
    if not all(p.exists() for p in paths):
        pytest.skip("fichiers officiels absents : lancer « python -m tensift.ingestion telecharger »")
    return paths


@pytest.fixture(scope="session")
def spark():
    """Session Spark locale minimale ; ignorée si PySpark ou Java manquent."""
    pytest.importorskip("pyspark")
    if shutil.which("java") is None:
        pytest.skip("Java introuvable : Spark ne peut pas démarrer")
    from pyspark.sql import SparkSession

    session = (
        SparkSession.builder.master("local[1]").appName("tests-tensift")
        .config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "1")
        .config("spark.sql.session.timeZone", "UTC").getOrCreate()
    )
    yield session
    session.stop()


def build_workbook(path: Path, *, style: str, year: int = 2026, month: int = 10, sheet: str | None = None,
                   days: int | None = None, cell=None, extra=None) -> Path:
    """Classeur de synthèse reproduisant l'une des mises en page réelles.

    style :
      "aout"  en-tête en A1, noms répétés sur les deux colonnes, taux en formules (août, septembre)
      "oct"   A1 = date du mois, noms fusionnés (2 lignes × 2 colonnes), données ligne 5 (octobre)
      "nov"   comme « oct », décalé d'une ligne et d'une colonne (novembre)
    cell(day, dam_index, kind) : valeur à écrire (kind = "reserve" ou "taux"), pour simuler des anomalies.
    extra(ws, layout) : modification libre de la feuille après construction.
    """
    days = days or calendar.monthrange(year, month)[1]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet or f"Feuille_{year}"
    row0, col0 = {"aout": (1, 1), "oct": (1, 1), "nov": (2, 2)}[style]

    if style == "aout":
        name_row, cap_row, label_row = row0, row0 + 1, row0 + 2
        ws.cell(name_row, col0, "Bassin")
    else:
        name_row, cap_row, label_row = row0, row0 + 2, row0 + 3
        ws.cell(name_row, col0, datetime(year, month, 1)).number_format = "mmm-yy"
        ws.merge_cells(start_row=row0, start_column=col0, end_row=row0 + 1, end_column=col0)
    ws.cell(cap_row, col0, LABEL_CAPACITY)
    ws.cell(label_row, col0, "JOUR")

    for i, dam in enumerate(BARRAGES):
        c = col0 + 1 + 2 * i
        name = (" " if i == 0 else "") + dam.nom_source  # espace parasite réel devant le premier nom
        ws.cell(name_row, c, name)
        ws.cell(cap_row, c, dam.capacite_mm3)
        if style == "aout":
            ws.cell(name_row, c + 1, name)
            ws.cell(cap_row, c + 1, dam.capacite_mm3)
        else:
            ws.merge_cells(start_row=name_row, start_column=c, end_row=name_row + 1, end_column=c + 1)
            ws.merge_cells(start_row=cap_row, start_column=c, end_row=cap_row, end_column=c + 1)
        ws.cell(label_row, c, LABEL_RESERVE)
        ws.cell(label_row, c + 1, LABEL_TAUX)

    for d in range(1, days + 1):
        r = label_row + d
        ws.cell(r, col0, d)
        for i, dam in enumerate(BARRAGES):
            c = col0 + 1 + 2 * i
            reserve = round(dam.capacite_mm3 * (0.8 - 0.001 * d), 3)
            taux = round(reserve / dam.capacite_mm3 * 100, 2)
            if cell:
                reserve = cell(d, i, "reserve", reserve)
                taux = cell(d, i, "taux", taux)
            ws.cell(r, c, reserve)
            ws.cell(r, c + 1, taux)

    if extra:
        extra(ws, {"row0": row0, "col0": col0, "label_row": label_row, "name_row": name_row, "cap_row": cap_row})
    wb.save(path)
    return path
