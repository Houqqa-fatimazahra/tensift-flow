"""M1 : jeu de données de features pour MLlib, construit à partir de la table propre (sans entraînement).

    table propre (phase 1) ──relevés non rejetés──► features par (date, barrage) ──Pipeline MLlib──► vecteur
                                                     + cible : taux du même barrage à J + h

Règles :
  - entrée : la table propre (CLEAN_SCHEMA), telle quelle ; les relevés rejetés sont exclus, comme dans les vues
    Spark SQL (releves_utilisables). Les relevés « à vérifier » sont gardés : leur taux recalculé est valide ;
  - chaque feature n'utilise que le jour J et des jours PASSÉS du même barrage (aucune fuite de l'avenir) ;
  - les décalages portent sur des jours EXACTS (fenêtre sur le numéro du jour) : si le jour J−k manque,
    la feature est nulle, jamais remplacée par un autre jour ;
  - une ligne est « exploitable » quand toutes ses features et sa cible existent ; seules ces lignes entrent
    dans le jeu de données MLlib ;
  - déterministe : mêmes entrées → mêmes lignes et mêmes vecteurs, dans le même ordre (date, barrage),
    quel que soit l'ordre des lignes d'entrée. L'encodage des barrages suit le référentiel, pas les données.
Aucun modèle n'est entraîné ici : le Pipeline MLlib ne contient que des transformations (M2 : entraînement).
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from pyspark.ml import Pipeline, PipelineModel
from pyspark.ml.feature import OneHotEncoder, StringIndexerModel, VectorAssembler
from pyspark.sql import Window
from pyspark.sql import functions as F

from ..barrages import BARRAGES
from ..clean.schema import REJETE

if TYPE_CHECKING:
    from pyspark.sql import DataFrame

DEFAULT_HORIZON_DAYS = 1
"""Horizon de la cible par défaut (1 jour) : choix technique de M1, paramétrable ; le choix définitif revient à M2."""

LABEL_COL = "cible_taux_pct"
FEATURES_COL = "features"

# Features numériques, dans l'ordre du vecteur. Toutes en points de taux de remplissage (%), sauf la saison.
NUMERIC_FEATURES = (
    "taux_pct",                # taux du jour J (réserve ÷ capacité × 100, recalculé par la table propre)
    "variation_1j_pts",        # taux(J) − taux(J−1)
    "variation_3j_pts",        # taux(J) − taux(J−3)
    "variation_7j_pts",        # taux(J) − taux(J−7)
    "ecart_moyenne_7j_pts",    # taux(J) − moyenne des taux de J−6 à J (7 jours consécutifs exigés)
    "saison_sin",              # position dans l'année : sin(2π · jour de l'année / 365,25)
    "saison_cos",              # cos(2π · jour de l'année / 365,25)
)
BARRAGE_VECTOR = "barrage_vecteur"   # encodage one-hot du barrage (référence : le dernier par ordre alphabétique)
LAG_DAYS = (1, 3, 7)
WINDOW_DAYS = 7

_DAY = "_jour_num"


def barrage_labels() -> list[str]:
    """Identifiants des barrages du référentiel, triés : ordre fixe de l'encodage, indépendant des données."""
    return sorted(b.id for b in BARRAGES)


def build_feature_table(clean: "DataFrame", horizon_days: int = DEFAULT_HORIZON_DAYS) -> "DataFrame":
    """Features et cible pour chaque relevé non rejeté, avec la colonne « exploitable ».

    Colonnes : date, barrage_id, statut, taux_lag_1/3/7, taux_moyenne_7j, NUMERIC_FEATURES, date_cible,
    cible_taux_pct, cible_variation_pts, exploitable. Lignes triées par (date, barrage_id).
    """
    if horizon_days < 1:
        raise ValueError("horizon_days doit valoir au moins 1")
    rows = (clean.where(F.col("statut") != REJETE)
            .select("date", "barrage_id", "statut", "taux_pct")
            .withColumn(_DAY, F.datediff(F.col("date"), F.lit("1970-01-01").cast("date"))))

    by_dam = Window.partitionBy("barrage_id").orderBy(_DAY)

    def at(offset: int):
        """Taux du même barrage exactement `offset` jours plus tôt (négatif) ou plus tard (positif), sinon null."""
        return F.first("taux_pct").over(by_dam.rangeBetween(offset, offset))

    last7 = by_dam.rangeBetween(-(WINDOW_DAYS - 1), 0)
    table = rows
    for k in LAG_DAYS:
        table = table.withColumn(f"taux_lag_{k}", at(-k))
    table = (
        table
        .withColumn("_n7", F.count("taux_pct").over(last7))
        .withColumn("taux_moyenne_7j", F.when(F.col("_n7") == WINDOW_DAYS, F.avg("taux_pct").over(last7)))
        .withColumn("variation_1j_pts", F.col("taux_pct") - F.col("taux_lag_1"))
        .withColumn("variation_3j_pts", F.col("taux_pct") - F.col("taux_lag_3"))
        .withColumn("variation_7j_pts", F.col("taux_pct") - F.col("taux_lag_7"))
        .withColumn("ecart_moyenne_7j_pts", F.col("taux_pct") - F.col("taux_moyenne_7j"))
        .withColumn("_angle", F.dayofyear("date") * F.lit(2 * math.pi / 365.25))
        .withColumn("saison_sin", F.sin("_angle"))
        .withColumn("saison_cos", F.cos("_angle"))
        .withColumn("date_cible", F.date_add("date", horizon_days))
        .withColumn(LABEL_COL, at(horizon_days))
        .withColumn("cible_variation_pts", F.col(LABEL_COL) - F.col("taux_pct"))
    )
    required = [*NUMERIC_FEATURES, LABEL_COL]
    exploitable = F.lit(True)
    for column in required:
        exploitable = exploitable & F.col(column).isNotNull()
    return (
        table.withColumn("exploitable", exploitable)
        .select("date", "barrage_id", "statut", *(f"taux_lag_{k}" for k in LAG_DAYS), "taux_moyenne_7j",
                *NUMERIC_FEATURES, "date_cible", LABEL_COL, "cible_variation_pts", "exploitable")
        .orderBy("date", "barrage_id")
    )


def feature_pipeline() -> Pipeline:
    """Pipeline MLlib de mise en forme (aucun estimateur entraîné sur les mesures) :

    StringIndexerModel (barrage → indice, ordre du référentiel) → OneHotEncoder (indice → vecteur)
    → VectorAssembler (NUMERIC_FEATURES + vecteur du barrage → « features »).
    """
    indexer = StringIndexerModel.from_labels(barrage_labels(), inputCol="barrage_id", outputCol="barrage_indice",
                                             handleInvalid="error")
    encoder = OneHotEncoder(inputCols=["barrage_indice"], outputCols=[BARRAGE_VECTOR], dropLast=True)
    assembler = VectorAssembler(inputCols=[*NUMERIC_FEATURES, BARRAGE_VECTOR], outputCol=FEATURES_COL,
                                handleInvalid="error")
    return Pipeline(stages=[indexer, encoder, assembler])


def feature_names() -> list[str]:
    """Nom de chaque composante du vecteur « features », dans l'ordre."""
    return [*NUMERIC_FEATURES, *(f"barrage={dam}" for dam in barrage_labels()[:-1])]


def build_feature_dataset(clean: "DataFrame", horizon_days: int = DEFAULT_HORIZON_DAYS) -> tuple["DataFrame", PipelineModel]:
    """Jeu de données MLlib : lignes exploitables, vecteur « features » et cible « cible_taux_pct ».

    Renvoie aussi le PipelineModel, pour appliquer exactement la même mise en forme au flux (M3).

    Returns:
        (DataFrame : date, barrage_id, statut, NUMERIC_FEATURES, features, date_cible, cible_taux_pct,
         cible_variation_pts ; triées par (date, barrage_id)), PipelineModel
    """
    table = build_feature_table(clean, horizon_days).where("exploitable")
    # Ajusté sur un tableau VIDE : la taille de l'encodage vient des métadonnées de l'indexeur (5 barrages du
    # référentiel), aucune valeur mesurée n'est lue. Le résultat ne dépend donc pas des données.
    model = feature_pipeline().fit(table.limit(0))
    dataset = (model.transform(table)
               .select("date", "barrage_id", "statut", *NUMERIC_FEATURES, FEATURES_COL, "date_cible", LABEL_COL,
                       "cible_variation_pts")
               .orderBy("date", "barrage_id"))
    return dataset, model



def feature_report(clean: "DataFrame", table: "DataFrame", horizon_days: int) -> dict:
    """Bilan du jeu de features : lignes retenues et raisons d'exclusion (comptes calculés, rien d'estimé).

    « sans_historique_7j » : au moins une feature manque (moins de 7 jours d'historique exact) ;
    « sans_cible » : le jour J + h n'existe pas. Une ligne peut manquer des deux.
    """
    total = clean.count()
    rejected = clean.where(F.col("statut") == REJETE).count()
    missing_history = F.lit(False)
    for column in NUMERIC_FEATURES:
        missing_history = missing_history | F.col(column).isNull()
    counts = table.agg(
        F.count("*").alias("non_rejetes"),
        F.sum(F.col("exploitable").cast("int")).alias("exploitables"),
        F.sum(missing_history.cast("int")).alias("sans_historique_7j"),
        F.sum(F.col(LABEL_COL).isNull().cast("int")).alias("sans_cible"),
        F.min(F.when(F.col("exploitable"), F.col("date"))).alias("premier_jour"),
        F.max(F.when(F.col("exploitable"), F.col("date"))).alias("dernier_jour"),
    ).first()
    per_dam = {row["barrage_id"]: row["n"] for row in
               table.where("exploitable").groupBy("barrage_id").agg(F.count("*").alias("n")).collect()}
    return {
        "horizon_jours": horizon_days,
        "cible": LABEL_COL,
        "features": feature_names(),
        "lignes_table_propre": total,
        "lignes_rejetees_exclues": rejected,
        "lignes_non_rejetees": counts["non_rejetes"],
        "lignes_exploitables": counts["exploitables"] or 0,
        "exclues_sans_historique_7j": counts["sans_historique_7j"] or 0,
        "exclues_sans_cible": counts["sans_cible"] or 0,
        "premier_jour_exploitable": counts["premier_jour"].isoformat() if counts["premier_jour"] else None,
        "dernier_jour_exploitable": counts["dernier_jour"].isoformat() if counts["dernier_jour"] else None,
        "exploitables_par_barrage": dict(sorted(per_dam.items())),
    }
