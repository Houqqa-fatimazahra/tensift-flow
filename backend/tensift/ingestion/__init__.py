"""Étape 1 du pipeline : collecte et lecture des fichiers Excel officiels.

    sources.py       les quatre ressources publiées sur data.gov.ma
    download.py      téléchargement vérifié (contrôle du format, empreinte SHA-256, manifeste)
    cells.py         lecture d'une cellule : nombre, texte numérique, vide, illisible
    layout.py        détection de la mise en page d'une feuille (aucune position codée en dur)
    reader.py        lecture d'un classeur → relevés bruts au format long + rapport
    spark_reader.py  relevés bruts → DataFrame Spark au schéma fixe RAW_SCHEMA

Cette étape ne nettoie rien : elle restitue fidèlement ce que contiennent les fichiers,
avec la provenance de chaque valeur. Le nettoyage est l'objet de l'étape suivante (table propre).
"""

from .layout import LayoutError
from .reader import RawRecord, WorkbookReport, read_workbook, read_workbooks

__all__ = ["LayoutError", "RawRecord", "WorkbookReport", "read_workbook", "read_workbooks"]
