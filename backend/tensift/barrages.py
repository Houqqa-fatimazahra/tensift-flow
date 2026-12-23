"""Référentiel des barrages du jeu de données.

Valeurs relevées dans les fichiers officiels (ligne « CAPACITÉ NORMALE (Mm³) »)
de la situation journalière des barrages du bassin du Tensift, août à novembre 2026.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Barrage:
    """Un barrage du bassin du Tensift."""

    id: str
    # Nom tel qu'il apparaît dans les en-têtes des fichiers Excel (sans espaces superflus).
    nom_source: str
    # Nom affiché dans l'application.
    nom: str
    capacite_mm3: float

    def to_dict(self) -> dict:
        return asdict(self)


BARRAGES: tuple[Barrage, ...] = (
    Barrage("yacoub-el-mansour", "Yacoub El Mansour", "Yacoub El Mansour", 57.45),
    Barrage("lalla-takerkoust", "Lalla Takerkoust", "Lalla Takerkoust", 50.82),
    Barrage(
        "sidi-mohamed-ben-slimane-el-jazouli",
        "Sd Mohamed Ben Slimane El Jazouli",
        "Sidi Mohamed Ben Slimane El Jazouli",
        12.31,
    ),
    Barrage("abou-el-abbass-sebti", "Abou El Abess Sebti", "Abou El Abbass Sebti", 22.37),
    Barrage("moulay-abderrahmane", "Bge My abdrhmane", "Moulay Abderrahmane", 58.99),
)

# Accès rapide par identifiant.
BARRAGES_PAR_ID: dict[str, Barrage] = {b.id: b for b in BARRAGES}


def capacite_totale_mm3() -> float:
    """Capacité normale cumulée des barrages suivis (Mm³)."""
    return round(sum(b.capacite_mm3 for b in BARRAGES), 2)
