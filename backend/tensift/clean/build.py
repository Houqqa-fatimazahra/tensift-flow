"""Relevés bruts (étape 1) → table propre.

Transformations, toutes visibles dans la table :
  - colonnes calendaires (annee, mois, jour) et nom d'affichage du barrage (référentiel) ;
  - taux recalculé (réserve ÷ capacité × 100) pour tous les mois : août et septembre publient
    un taux par formule en pleine précision, octobre et novembre un taux saisi arrondi à 2 décimales.
    Le taux publié est conservé (taux_publie_pct) et l'écart est contrôlé (ecart_taux_pct).
Aucune valeur publiée n'est modifiée ; les anomalies sont signalées, ligne par ligne.

Deux niveaux de règles :
  - apply_row_rules   règles qui ne regardent qu'une ligne (sans fenêtre ni passage par .rdd) :
                      réutilisables telles quelles sur un flux Structured Streaming ;
  - build_clean_table traitement par lots complet : règles de ligne + détection des doublons
                      sur la clé (date, barrage) + schéma imposé.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pyspark.sql import Window
from pyspark.sql import functions as F

from ..barrages import BARRAGES
from .schema import A_VERIFIER, CLEAN_SCHEMA, REJECTION_CODES, REJETE, TOLERANCE_TAUX_PCT, VALIDE

if TYPE_CHECKING:
    from pyspark.sql import DataFrame


def _referential(spark):
    return spark.createDataFrame(
        [(b.id, b.nom, b.capacite_mm3) for b in BARRAGES],
        "ref_id string, ref_nom string, ref_capacite double",
    )


def _flag(condition, code: str):
    """Code d'anomalie si la condition est vraie, sinon null (retiré ensuite de la liste)."""
    return F.when(condition, F.lit(code))


def _row_flags():
    """Codes des règles qui ne dépendent que de la ligne elle-même."""
    raw_flags = F.col("anomalies")

    def raw_has(kind: str, suffix: str):
        return F.array_contains(raw_flags, f"{kind}:{suffix}")

    ecart = F.col("taux_pct") - F.col("taux_calcule")
    return [
        _flag(F.col("ref_id").isNull(), "barrage_inconnu"),
        _flag(F.col("reserve_mm3").isNull(), "reserve_absente"),
        _flag(F.col("reserve_mm3") < 0, "reserve_negative"),
        _flag(F.col("capacite_mm3").isNull() | (F.col("capacite_mm3") <= 0), "capacite_absente"),
        _flag(F.col("ref_id").isNotNull() & F.col("capacite_mm3").isNotNull()
              & (F.col("capacite_mm3") != F.col("ref_capacite")), "capacite_differente_du_referentiel"),
        _flag(F.col("reserve_mm3") > F.col("capacite_mm3"), "reserve_superieure_capacite"),
        _flag(F.col("taux_pct").isNull(), "taux_publie_absent"),
        _flag(F.abs(ecart) > TOLERANCE_TAUX_PCT + 1e-9, "taux_publie_incoherent"),
        _flag(raw_has("reserve", "nombre_stocke_en_texte") | raw_has("taux", "nombre_stocke_en_texte"),
              "valeur_stockee_en_texte"),
    ]


def _duplicate_flags():
    """Codes des règles de doublon (colonnes calculées par fenêtre dans build_clean_table)."""
    several, same = F.col("occurrences") > 1, F.col("versions") == 1
    return [
        _flag(several & ~same, "doublon_contradictoire"),
        _flag(several & same & (F.col("rang") > 1), "doublon_identique"),
        _flag(several & same & (F.col("rang") == 1), "doublon_conserve"),
    ]


def _prepare(raw: "DataFrame") -> "DataFrame":
    """Ajoute le référentiel (nom, capacité de référence) et le taux recalculé."""
    ref = F.broadcast(_referential(raw.sparkSession))
    return raw.join(ref, raw.barrage_id == ref.ref_id, "left").withColumn("taux_calcule", F.when(
        F.col("reserve_mm3").isNotNull() & (F.col("capacite_mm3") > 0),
        F.col("reserve_mm3") / F.col("capacite_mm3") * 100,
    ))


def _finalize(rows: "DataFrame", flags: list) -> "DataFrame":
    """Statut, anomalies et colonnes finales (ordre et noms de CLEAN_SCHEMA)."""
    validation_codes = F.filter(F.array(*flags), lambda code: code.isNotNull())
    # Les signalements du lecteur (ex. « taux:nombre_stocke_en_texte ») sont conservés tels quels,
    # suivis des codes de validation de cette étape.
    anomalies = F.array_distinct(F.concat(F.col("anomalies"), validation_codes))
    rejected = F.exists(validation_codes, lambda code: code.isin(*REJECTION_CODES))
    statut = F.when(rejected, F.lit(REJETE)).when(F.size(anomalies) > 0, F.lit(A_VERIFIER)).otherwise(F.lit(VALIDE))
    return rows.select(
        F.col("date"),
        F.year("date").alias("annee"),
        F.month("date").alias("mois"),
        F.dayofmonth("date").alias("jour"),
        F.col("barrage_id"),
        F.col("ref_nom").alias("barrage_nom"),
        F.col("capacite_mm3"),
        F.col("reserve_mm3"),
        F.col("taux_calcule").alias("taux_pct"),
        F.col("taux_pct").alias("taux_publie_pct"),
        (F.col("taux_pct") - F.col("taux_calcule")).alias("ecart_taux_pct"),
        statut.alias("statut"),
        anomalies.alias("anomalies"),
        F.col("fichier"),
        F.col("cellule_reserve"),
        F.col("cellule_taux"),
    )


def apply_row_rules(raw: "DataFrame") -> "DataFrame":
    """Règles de ligne seules (sans doublons). Colonnes de CLEAN_SCHEMA ; nullabilité non imposée."""
    return _finalize(_prepare(raw), _row_flags())


def build_clean_table(raw: "DataFrame") -> "DataFrame":
    """Construit la table propre (traitement par lots) à partir des relevés bruts (schéma ingestion.raw_schema)."""
    key = Window.partitionBy("date", "barrage_id")
    rows = (
        _prepare(raw)
        .withColumn("occurrences", F.count(F.lit(1)).over(key))
        .withColumn("rang", F.row_number().over(key.orderBy("fichier", "cellule_reserve")))
        # Nombre de versions différentes (réserve, taux publié) pour la clé : 1 = copies identiques.
        .withColumn("versions", F.size(F.collect_set(F.struct(
            F.coalesce(F.col("reserve_mm3").cast("string"), F.lit("null")),
            F.coalesce(F.col("taux_pct").cast("string"), F.lit("null")),
        )).over(key)))
    )
    clean = _finalize(rows, _row_flags() + _duplicate_flags()).orderBy("date", "barrage_id", "fichier", "cellule_reserve")
    # Schéma imposé : types et nullabilité identiques quelle que soit l'entrée (et vérifiés ligne par ligne).
    return raw.sparkSession.createDataFrame(clean.rdd, CLEAN_SCHEMA)
