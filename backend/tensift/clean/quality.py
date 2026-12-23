"""Rapport de qualité de la table propre (aucune donnée modifiée : uniquement des comptes)."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from pyspark.sql import functions as F

from ..barrages import BARRAGES
from .schema import RULES, STATUTS

if TYPE_CHECKING:
    from pyspark.sql import DataFrame


def quality_report(clean: "DataFrame") -> dict:
    """Comptes par statut et par anomalie, période couverte et jours absents par barrage."""
    total = clean.count()
    by_status = {row["statut"]: row["count"] for row in clean.groupBy("statut").count().collect()}
    by_flag = {
        row["code"]: row["count"]
        for row in clean.select(F.explode("anomalies").alias("code")).groupBy("code").count().collect()
    }
    bounds = clean.agg(F.min("date").alias("debut"), F.max("date").alias("fin")).first()

    missing = {}
    if bounds["debut"] is not None:
        expected = {bounds["debut"] + timedelta(days=i) for i in range((bounds["fin"] - bounds["debut"]).days + 1)}
        present = {}
        for row in clean.filter(F.col("statut") != "rejete").select("barrage_id", "date").distinct().collect():
            present.setdefault(row["barrage_id"], set()).add(row["date"])
        for dam in BARRAGES:
            absent = sorted(expected - present.get(dam.id, set()))
            if absent:
                missing[dam.id] = [d.isoformat() for d in absent]

    return {
        "lignes": total,
        "periode": {
            "debut": bounds["debut"].isoformat() if bounds["debut"] else None,
            "fin": bounds["fin"].isoformat() if bounds["fin"] else None,
        },
        "statuts": {statut: by_status.get(statut, 0) for statut in STATUTS},
        "anomalies": dict(sorted(by_flag.items())),
        "regles": [
            {"code": rule.code, "statut": rule.statut, "description": rule.description,
             "lignes": by_flag.get(rule.code, 0)}
            for rule in RULES
        ],
        # Jours sans relevé utilisable (absent ou rejeté), par barrage : signalés, jamais comblés.
        "jours_sans_releve_utilisable": missing,
    }
