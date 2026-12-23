"""Détection de la mise en page d'une feuille de relevés.

Les quatre fichiers publiés ont trois mises en page (voir docs/INGESTION.md) :

    août, septembre   en-tête en A1, noms répétés sur les deux colonnes de chaque barrage, données dès la ligne 4
    octobre           A1 = mois (date), noms fusionnés sur 2 lignes × 2 colonnes, données dès la ligne 5
    novembre          même modèle qu'octobre, décalé d'une ligne et d'une colonne (B2), données dès la ligne 6

Aucune position n'est donc codée en dur. Le lecteur se repère aux libellés :
    « JOUR »                    ligne des libellés et colonne des jours
    « RESERVE » / « TAUX »      les deux colonnes de chaque barrage, à droite de « JOUR »
    « CAPACITÉ NORMALE »        ligne des capacités, au-dessus des libellés
    noms des barrages           première ligne au-dessus des capacités qui nomme chaque colonne « RESERVE »
Une feuille qui ne respecte pas ce modèle est refusée avec un message précis (LayoutError) :
mieux vaut un arrêt explicite qu'une donnée lue dans la mauvaise colonne.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field

from openpyxl.utils import get_column_letter

from .cells import read_day, read_month_cell, read_number


class LayoutError(ValueError):
    """La feuille ne correspond pas au modèle attendu."""


def normalize(text) -> str:
    """Texte comparable : sans accents, en minuscules, espaces (y compris retours à la ligne) réduits."""
    if not isinstance(text, str):
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(without_accents.casefold().split())


def coordinate(row: int, col: int) -> str:
    return f"{get_column_letter(col)}{row}"


class Grid:
    """Valeurs d'une feuille, accès en coordonnées Excel (lignes et colonnes à partir de 1)."""

    def __init__(self, rows: list[tuple]):
        self.rows = [list(row) for row in rows]
        self.height = len(self.rows)
        self.width = max((len(row) for row in self.rows), default=0)

    def get(self, row: int, col: int):
        if 1 <= row <= self.height and 1 <= col <= len(self.rows[row - 1]):
            return self.rows[row - 1][col - 1]
        return None

    def row_is_empty(self, row: int) -> bool:
        return all(value is None or (isinstance(value, str) and not value.strip()) for value in self.rows[row - 1])


@dataclass(frozen=True)
class DamColumns:
    """Les deux colonnes d'un barrage et sa capacité telle qu'écrite dans le fichier."""

    nom_source: str  # nom tel qu'écrit dans le fichier (espaces compris)
    reserve_col: int
    taux_col: int
    capacite_mm3: float | None
    capacite_cellule: str


@dataclass(frozen=True)
class Layout:
    label_row: int
    day_col: int
    capacity_row: int
    name_row: int
    first_data_row: int
    last_data_row: int
    dams: tuple[DamColumns, ...]
    month_from_header: object = None  # date du 1er du mois si l'en-tête la donne (octobre, novembre)
    notes: tuple[str, ...] = field(default_factory=tuple)

    def describe(self) -> dict:
        """Résumé lisible, repris dans le rapport de lecture."""
        return {
            "cellule_jour": coordinate(self.label_row, self.day_col),
            "ligne_noms": self.name_row,
            "ligne_capacites": self.capacity_row,
            "ligne_libelles": self.label_row,
            "lignes_donnees": f"{self.first_data_row}-{self.last_data_row}",
            "barrages": [
                {"nom": d.nom_source.strip(), "reserve": get_column_letter(d.reserve_col), "taux": get_column_letter(d.taux_col)}
                for d in self.dams
            ],
        }


def _find_label(grid: Grid) -> tuple[int, int]:
    for r in range(1, grid.height + 1):
        for c in range(1, grid.width + 1):
            if normalize(grid.get(r, c)) == "jour":
                return r, c
    raise LayoutError("libellé « JOUR » introuvable : la feuille ne ressemble pas à un relevé journalier")


def _dam_pairs(grid: Grid, label_row: int, day_col: int) -> list[tuple[int, int]]:
    pairs = []
    c = day_col + 1
    while c <= grid.width:
        label = normalize(grid.get(label_row, c))
        if label.startswith("reserve"):
            taux_label = normalize(grid.get(label_row, c + 1))
            if not taux_label.startswith("taux"):
                raise LayoutError(
                    f"colonne {coordinate(label_row, c)} « RESERVE » non suivie d'une colonne « TAUX » "
                    f"(trouvé : {grid.get(label_row, c + 1)!r})"
                )
            pairs.append((c, c + 1))
            c += 2
        elif label:
            raise LayoutError(f"libellé inattendu en {coordinate(label_row, c)} : {grid.get(label_row, c)!r}")
        else:
            c += 1
    if not pairs:
        raise LayoutError(f"aucune colonne « RESERVE » à droite de {coordinate(label_row, day_col)}")
    return pairs


def _find_capacity_row(grid: Grid, label_row: int, day_col: int) -> int:
    for r in range(label_row - 1, 0, -1):
        if normalize(grid.get(r, day_col)).startswith("capacite"):
            return r
    raise LayoutError(f"ligne « CAPACITÉ NORMALE » introuvable au-dessus de la ligne {label_row}")


def _find_name_row(grid: Grid, capacity_row: int, pairs: list[tuple[int, int]]) -> int:
    for r in range(capacity_row - 1, 0, -1):
        names = [grid.get(r, reserve_col) for reserve_col, _ in pairs]
        if all(isinstance(name, str) and name.strip() for name in names):
            return r
    raise LayoutError(f"ligne des noms de barrages introuvable au-dessus de la ligne {capacity_row}")


def detect_layout(grid: Grid) -> Layout:
    """Repère toutes les zones de la feuille. Lève LayoutError si le modèle n'est pas reconnu."""
    label_row, day_col = _find_label(grid)
    pairs = _dam_pairs(grid, label_row, day_col)
    capacity_row = _find_capacity_row(grid, label_row, day_col)
    name_row = _find_name_row(grid, capacity_row, pairs)
    notes = []

    dams = []
    for reserve_col, taux_col in pairs:
        name = grid.get(name_row, reserve_col)
        twin = grid.get(name_row, taux_col)
        # Août et septembre répètent le nom sur la colonne du taux ; octobre et novembre fusionnent les deux cellules.
        if twin is not None and normalize(twin) != normalize(name):
            raise LayoutError(
                f"noms différents pour un même barrage : {coordinate(name_row, reserve_col)}={name!r}, "
                f"{coordinate(name_row, taux_col)}={twin!r}"
            )
        capacity = read_number(grid.get(capacity_row, reserve_col))
        dams.append(DamColumns(name, reserve_col, taux_col, capacity.value, coordinate(capacity_row, reserve_col)))

    # Lignes de données : de la ligne sous les libellés jusqu'à la première ligne vide.
    first = label_row + 1
    last = first - 1
    r = first
    while r <= grid.height and not grid.row_is_empty(r):
        if read_day(grid.get(r, day_col)) is None:
            raise LayoutError(f"numéro de jour illisible en {coordinate(r, day_col)} : {grid.get(r, day_col)!r}")
        last = r
        r += 1
    if last < first:
        raise LayoutError(f"aucune ligne de données sous {coordinate(label_row, day_col)}")
    # Une donnée isolée après une ligne vide serait perdue sans le dire : on refuse.
    for after in range(last + 1, grid.height + 1):
        if not grid.row_is_empty(after):
            raise LayoutError(f"données isolées en ligne {after}, après la ligne vide qui suit le jour {last}")

    month = read_month_cell(grid.get(name_row, day_col))
    if month is None and name_row > 1:
        # En-tête fusionné sur deux lignes : la date peut être sur la ligne du dessus.
        month = read_month_cell(grid.get(name_row - 1, day_col))
    if month is None:
        notes.append("mois absent de l'en-tête : déduit du nom de la feuille ou du fichier")

    return Layout(label_row, day_col, capacity_row, name_row, first, last, tuple(dams), month, tuple(notes))
