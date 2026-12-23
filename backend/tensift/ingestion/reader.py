"""Lecture d'un classeur officiel → relevés bruts au format long, avec un rapport de lecture.

Une ligne par (jour, barrage). Les valeurs sont celles du fichier, converties en nombres
quand elles sont stockées en texte, sans aucune correction. Chaque ligne garde sa provenance
(fichier, feuille, cellules) et ses signalements, pour que l'étape « table propre » décide
de façon traçable de ce qu'il faut corriger ou rejeter.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

import openpyxl

from ..barrages import BARRAGES
from .cells import EMPTY, FORMULA_WITHOUT_VALUE, CellValue, read_day, read_number
from .layout import Grid, Layout, LayoutError, coordinate, detect_layout, normalize

# Signalements propres au lecteur (en plus de ceux de cells.py)
CAPACITY_MISMATCH = "capacite_differente_du_referentiel"
CAPACITY_MISSING = "capacite_absente"

# Mois en français, tels qu'ils apparaissent dans les noms de feuilles et de fichiers
_MONTHS = {
    "janvier": 1, "janv": 1, "fevrier": 2, "fevr": 2, "fev": 2, "mars": 3, "avril": 4, "avr": 4,
    "mai": 5, "juin": 6, "juillet": 7, "juil": 7, "aout": 8, "septembre": 9, "sept": 9, "sep": 9,
    "octobre": 10, "oct": 10, "novembre": 11, "nov": 11, "decembre": 12, "dec": 12,
}

_REFERENTIAL = {normalize(b.nom_source): b for b in BARRAGES}


@dataclass(frozen=True)
class RawRecord:
    """Un relevé brut : la valeur d'un barrage un jour donné, telle que publiée."""

    fichier: str
    feuille: str
    date: date
    jour: int
    barrage_id: str
    barrage_nom_source: str
    capacite_mm3: float | None
    reserve_mm3: float | None
    taux_pct: float | None
    reserve_brut: str | None
    taux_brut: str | None
    cellule_reserve: str
    cellule_taux: str
    anomalies: tuple[str, ...] = ()


@dataclass
class WorkbookReport:
    """Ce que le lecteur a trouvé dans un fichier (sert au contrôle et au rapport de projet)."""

    fichier: str
    feuille: str
    mois: str  # "2026-11"
    source_du_mois: str
    mise_en_page: dict
    jours: int
    releves: int
    decimales_max_taux: int
    anomalies: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _month_from_text(text: str) -> tuple[int, int] | None:
    """« Sept_2026 », « data_barrages_tensift_aout_2026.xlsx » → (2026, 9) / (2026, 8)."""
    words = re.findall(r"[a-z]+|\d{4}", normalize(text).replace("_", " "))
    months = [_MONTHS[w] for w in words if w in _MONTHS]
    years = [int(w) for w in words if w.isdigit() and 2000 <= int(w) <= 2099]
    if len(set(months)) == 1 and len(set(years)) == 1:
        return years[0], months[0]
    return None


def _resolve_month(layout: Layout, sheet: str, filename: str) -> tuple[date, str]:
    """Mois du fichier, à partir de toutes les sources disponibles, qui doivent concorder."""
    candidates = {}
    if layout.month_from_header:
        candidates["en-tête de la feuille"] = (layout.month_from_header.year, layout.month_from_header.month)
    for label, text in (("nom de la feuille", sheet), ("nom du fichier", filename)):
        found = _month_from_text(text)
        if found:
            candidates[label] = found
    if not candidates:
        raise LayoutError(f"{filename} : mois introuvable (ni dans l'en-tête, ni dans la feuille « {sheet} », ni dans le nom)")
    if len(set(candidates.values())) > 1:
        detail = ", ".join(f"{label} = {y}-{m:02d}" for label, (y, m) in candidates.items())
        raise LayoutError(f"{filename} : mois contradictoires ({detail})")
    year, month = next(iter(candidates.values()))
    return date(year, month, 1), " + ".join(candidates)


def _decimals(raw: str | None) -> int:
    if raw is None or "." not in raw or "e" in raw.lower():
        return 0
    return len(raw.split(".")[1].rstrip("0"))


def _load_grid(path: Path, *, formulas: bool) -> tuple[Grid, str]:
    """Charge l'unique feuille du classeur.

    formulas=False : valeurs calculées des formules (numéros de jour « =A5+1 », taux « =B4/$B$2*100 ») ;
    formulas=True  : texte des formules, chargé seulement pour diagnostiquer une cellule vide.
    """
    workbook = openpyxl.load_workbook(path, data_only=not formulas, read_only=True)
    try:
        if len(workbook.sheetnames) != 1:
            raise LayoutError(f"{path.name} : une seule feuille attendue, trouvé {workbook.sheetnames}")
        sheet = workbook.worksheets[0]
        return Grid(list(sheet.iter_rows(values_only=True))), sheet.title
    finally:
        workbook.close()


def read_workbook(path: Path | str) -> tuple[list[RawRecord], WorkbookReport]:
    """Lit un classeur officiel. Lève LayoutError si sa structure n'est pas reconnue."""
    path = Path(path)
    grid, sheet_name = _load_grid(path, formulas=False)

    try:
        layout = detect_layout(grid)
        first_of_month, month_source = _resolve_month(layout, sheet_name, path.name)
    except LayoutError as error:
        # Chaque message d'erreur commence par le nom du fichier, une seule fois.
        if str(error).startswith(f"{path.name} :"):
            raise
        raise LayoutError(f"{path.name} : {error}") from error

    days_in_month = calendar.monthrange(first_of_month.year, first_of_month.month)[1]
    report_anomalies: list[dict] = []
    records: list[RawRecord] = []

    # Chaque nom du fichier doit correspondre à un barrage du référentiel : sinon, arrêt explicite.
    dams = []
    for dam in layout.dams:
        ref = _REFERENTIAL.get(normalize(dam.nom_source))
        if ref is None:
            raise LayoutError(f"{path.name} : barrage inconnu du référentiel : {dam.nom_source!r}")
        dams.append((dam, ref))

    # Texte des formules, chargé une seule fois et seulement si une cellule de données est vide :
    # il permet de distinguer une vraie cellule vide d'une formule jamais calculée.
    formula_grid = None

    def diagnose(value: CellValue, row: int, col: int) -> CellValue:
        nonlocal formula_grid
        if value.flag != EMPTY:
            return value
        if formula_grid is None:
            formula_grid, _ = _load_grid(path, formulas=True)
        formula = formula_grid.get(row, col)
        if isinstance(formula, str) and formula.startswith("="):
            return CellValue(None, formula, FORMULA_WITHOUT_VALUE)
        return value

    days_seen = []
    for row in range(layout.first_data_row, layout.last_data_row + 1):
        day = read_day(grid.get(row, layout.day_col))
        if not 1 <= day <= days_in_month:
            raise LayoutError(f"{path.name} : jour {day} hors du mois ({coordinate(row, layout.day_col)})")
        days_seen.append(day)
        for dam, ref in dams:
            reserve = diagnose(read_number(grid.get(row, dam.reserve_col)), row, dam.reserve_col)
            taux = diagnose(read_number(grid.get(row, dam.taux_col)), row, dam.taux_col)
            flags = []
            for kind, value in (("reserve", reserve), ("taux", taux)):
                if value.flag:
                    flags.append(f"{kind}:{value.flag}")
            if dam.capacite_mm3 is None:
                flags.append(CAPACITY_MISSING)
            elif dam.capacite_mm3 != ref.capacite_mm3:
                flags.append(CAPACITY_MISMATCH)
            record = RawRecord(
                fichier=path.name,
                feuille=sheet_name,
                date=first_of_month.replace(day=day),
                jour=day,
                barrage_id=ref.id,
                barrage_nom_source=dam.nom_source,
                capacite_mm3=dam.capacite_mm3,
                reserve_mm3=reserve.value,
                taux_pct=taux.value,
                reserve_brut=reserve.raw,
                taux_brut=taux.raw,
                cellule_reserve=coordinate(row, dam.reserve_col),
                cellule_taux=coordinate(row, dam.taux_col),
                anomalies=tuple(flags),
            )
            records.append(record)
            if flags:
                report_anomalies.append({
                    "date": record.date.isoformat(),
                    "barrage_id": ref.id,
                    "cellules": f"{record.cellule_reserve}:{record.cellule_taux}",
                    "valeurs_brutes": [record.reserve_brut, record.taux_brut],
                    "signalements": list(flags),
                })

    # Contrôles de complétude, signalés mais non bloquants (le nettoyage en décidera)
    notes = list(layout.notes)
    duplicates = sorted({d for d in days_seen if days_seen.count(d) > 1})
    missing = sorted(set(range(1, days_in_month + 1)) - set(days_seen))
    if duplicates:
        notes.append(f"jours en double : {duplicates}")
    if missing:
        notes.append(f"jours absents : {missing}")
    if days_seen != sorted(days_seen):
        notes.append("jours non triés dans le fichier")

    report = WorkbookReport(
        fichier=path.name,
        feuille=sheet_name,
        mois=f"{first_of_month:%Y-%m}",
        source_du_mois=month_source,
        mise_en_page=layout.describe(),
        jours=len(days_seen),
        releves=len(records),
        decimales_max_taux=max((_decimals(r.taux_brut) for r in records), default=0),
        anomalies=report_anomalies,
        notes=notes,
    )
    return records, report


def read_workbooks(paths) -> tuple[list[RawRecord], list[WorkbookReport]]:
    """Lit plusieurs classeurs, triés par mois. Refuse deux fichiers couvrant le même mois."""
    all_records, reports = [], []
    for path in sorted(Path(p) for p in paths):
        records, report = read_workbook(path)
        if any(previous.mois == report.mois for previous in reports):
            raise LayoutError(f"deux fichiers pour le mois {report.mois} (dont {report.fichier})")
        all_records.extend(records)
        reports.append(report)
    reports.sort(key=lambda r: r.mois)
    all_records.sort(key=lambda r: (r.date, r.barrage_id))
    return all_records, reports
