"""Ressources officielles du jeu de données « Situation journalière des barrages dans le bassin du Tensift ».

Relevées sur la page du jeu de données (config.DATASET_URL) le 20/12/2026.
Licence : Open Data Commons Open Database License (ODbL).
"""

from __future__ import annotations

from dataclasses import dataclass

_BASE = "https://data.gov.ma/data/dataset/0aff0dd1-3c7e-4e14-9cbf-18782902a6e4/resource"


@dataclass(frozen=True)
class Resource:
    """Un fichier mensuel publié."""

    annee: int
    mois: int
    titre: str  # titre affiché sur data.gov.ma
    url: str

    @property
    def fichier(self) -> str:
        """Nom du fichier enregistré localement (dernier segment de l'URL)."""
        return self.url.rsplit("/", 1)[-1]


RESOURCES: tuple[Resource, ...] = (
    Resource(2026, 8, "data_barrages_tensift_aout_2026.xlsx",
             f"{_BASE}/0b69e96f-6c95-40ff-8c91-3721984b2613/download/data_barrages_tensift_aout_2026.xlsx"),
    Resource(2026, 9, "Data_Barrages_Tensift_Sept_2026.xlsx",
             f"{_BASE}/57580e59-8b9c-4bde-bf9f-2a25107bbf6e/download/data_barrages_tensift_sept_2026.xlsx"),
    Resource(2026, 10, "Data_Barrages_Tensift_Oct_2026.xlsx",
             f"{_BASE}/aae7d44c-6170-45cf-a21a-9a6fde498c3a/download/data_barrages_tensift_oct_2026.xlsx"),
    Resource(2026, 11, "Data_Barrages_Tensift_Nov_2026.xlsx",
             f"{_BASE}/cb8d1d96-b3b6-4141-a8b5-c42e14a38304/download/data_barrages_tensift_nov_2026.xlsx"),
)
