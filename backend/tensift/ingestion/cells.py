"""Lecture d'une cellule de données, sans rien inventer.

Les fichiers mélangent des nombres, des nombres stockés en texte (novembre, jour 8 : « 47.175 »)
et des entiers (« 82 » pour 82,00 %). Chaque lecture renvoie la valeur numérique quand elle existe,
le texte d'origine, et le signalement éventuel.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

# Signalements possibles (repris dans la colonne « anomalies » des relevés bruts)
TEXT_NUMBER = "nombre_stocke_en_texte"
EMPTY = "cellule_vide"
UNREADABLE = "valeur_illisible"
# Cellule contenant une formule dont le fichier n'a pas enregistré le résultat (classeur jamais recalculé)
FORMULA_WITHOUT_VALUE = "formule_sans_valeur"

_SPACES = re.compile(r"[\s\u00a0\u202f]+")  # espaces, insécables et fines insécables


@dataclass(frozen=True)
class CellValue:
    value: float | None
    raw: str | None  # représentation d'origine (pour l'audit)
    flag: str | None = None


def read_number(cell) -> CellValue:
    """Nombre d'une cellule : int/float tels quels, texte numérique converti (virgule ou point décimal)."""
    if cell is None or (isinstance(cell, str) and not cell.strip()):
        return CellValue(None, None, EMPTY)
    if isinstance(cell, bool):  # bool est un int en Python : refusé explicitement
        return CellValue(None, str(cell), UNREADABLE)
    if isinstance(cell, (int, float)):
        if isinstance(cell, float) and not math.isfinite(cell):
            return CellValue(None, str(cell), UNREADABLE)
        return CellValue(float(cell), repr(cell))
    if isinstance(cell, str):
        text = _SPACES.sub("", cell).replace(",", ".")
        try:
            number = float(text)
        except ValueError:
            return CellValue(None, cell, UNREADABLE)
        if not math.isfinite(number):
            return CellValue(None, cell, UNREADABLE)
        return CellValue(number, cell, TEXT_NUMBER)
    return CellValue(None, str(cell), UNREADABLE)


def read_day(cell) -> int | None:
    """Numéro du jour (1 à 31) : entier, flottant entier ou texte numérique. None sinon."""
    number = read_number(cell).value
    if number is None or number != int(number):
        return None
    return int(number)


EXCEL_EPOCH = date(1899, 12, 30)


def read_month_cell(cell) -> date | None:
    """Cellule d'en-tête du mois (octobre et novembre) : date Excel affichée « mmm-yy ».

    openpyxl la renvoie en datetime ; si la mise en forme a été perdue, c'est un numéro de série Excel
    (ex. 46296 = 2026-10-01), accepté dans une plage plausible (années 2000 à 2099).
    """
    if isinstance(cell, datetime):
        return cell.date().replace(day=1)
    if isinstance(cell, date):
        return cell.replace(day=1)
    if isinstance(cell, (int, float)) and not isinstance(cell, bool) and 36526 <= cell <= 73050:
        return (EXCEL_EPOCH + timedelta(days=int(cell))).replace(day=1)
    return None
