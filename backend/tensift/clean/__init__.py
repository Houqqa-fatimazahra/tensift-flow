"""Étape 2 du pipeline : la table propre (« releves_propres »).

    schema.py   schéma Spark unique de la table, statuts et catalogue des règles de validation
    build.py    relevés bruts → table propre (conversions, colonnes normalisées, validations)
    quality.py  rapport de qualité : comptes par règle et par statut, jours absents
    storage.py  écriture et relecture Parquet (schéma imposé), vue temporaire pour Spark SQL

Règle du projet : aucune anomalie n'est corrigée en silence. Chaque ligne garde ses valeurs publiées,
reçoit un statut (valide, a_verifier, rejete) et la liste de ses anomalies.
"""

from .build import apply_row_rules, build_clean_table
from .quality import quality_report
from .schema import CLEAN_SCHEMA, RULES, STATUTS
from .storage import CLEAN_VIEW, read_clean_table, register_view, write_clean_table

__all__ = [
    "CLEAN_SCHEMA", "CLEAN_VIEW", "RULES", "STATUTS", "apply_row_rules",
    "build_clean_table", "quality_report", "read_clean_table", "register_view", "write_clean_table",
]
