"""Schéma de la table propre et catalogue des règles de validation.

C'est le contrat de l'étape : Spark SQL, le streaming, MLlib et l'API liront exactement ces colonnes.
Les noms reprennent ceux déjà attendus par l'application web (date, barrage_id, reserve_mm3, taux_pct,
capacite_mm3), complétés par les colonnes de contrôle.
"""

from __future__ import annotations

from dataclasses import dataclass

from pyspark.sql.types import (
    ArrayType, DateType, DoubleType, IntegerType, StringType, StructField, StructType,
)

# Statuts d'une ligne, du meilleur au pire
VALIDE = "valide"          # utilisable sans réserve
A_VERIFIER = "a_verifier"  # utilisable, mais une anomalie est signalée (valeur conservée telle que publiée)
REJETE = "rejete"          # inutilisable pour les calculs (valeur absente, impossible ou contradictoire)
STATUTS = (VALIDE, A_VERIFIER, REJETE)

# Tolérance entre le taux publié et le taux recalculé : un arrondi à 2 décimales
# produit au plus 0,005 point d'écart. Au-delà, l'arrondi ne suffit pas à expliquer l'écart.
TOLERANCE_TAUX_PCT = 0.005

CLEAN_SCHEMA = StructType([
    # --- Clé et calendrier
    StructField("date", DateType(), False),
    StructField("annee", IntegerType(), False),
    StructField("mois", IntegerType(), False),
    StructField("jour", IntegerType(), False),
    StructField("barrage_id", StringType(), False),
    StructField("barrage_nom", StringType(), True),       # nom d'affichage du référentiel (null si barrage inconnu)
    # --- Mesures
    StructField("capacite_mm3", DoubleType(), True),      # capacité lue dans le fichier
    StructField("reserve_mm3", DoubleType(), True),       # réserve publiée
    StructField("taux_pct", DoubleType(), True),          # réserve ÷ capacité × 100, même calcul pour tous les mois
    StructField("taux_publie_pct", DoubleType(), True),   # taux tel que publié (formule ou valeur arrondie)
    StructField("ecart_taux_pct", DoubleType(), True),    # taux_publie_pct − taux_pct
    # --- Contrôle
    StructField("statut", StringType(), False),
    StructField("anomalies", ArrayType(StringType(), False), False),
    # --- Provenance
    StructField("fichier", StringType(), False),
    StructField("cellule_reserve", StringType(), False),
    StructField("cellule_taux", StringType(), False),
])


@dataclass(frozen=True)
class Rule:
    code: str
    statut: str  # statut imposé à la ligne quand la règle se déclenche
    description: str


RULES: tuple[Rule, ...] = (
    Rule("barrage_inconnu", REJETE, "identifiant absent du référentiel des barrages"),
    Rule("reserve_absente", REJETE, "réserve vide, illisible ou formule sans valeur"),
    Rule("reserve_negative", REJETE, "réserve strictement négative"),
    Rule("capacite_absente", REJETE, "capacité normale absente ou nulle : taux impossible à calculer"),
    Rule("doublon_contradictoire", REJETE, "plusieurs relevés pour (date, barrage) avec des valeurs différentes"),
    Rule("doublon_identique", REJETE, "copie d'un relevé déjà présent ; la première occurrence est conservée"),
    Rule("doublon_conserve", A_VERIFIER, "première occurrence d'un relevé présent plusieurs fois à l'identique"),
    Rule("capacite_differente_du_referentiel", A_VERIFIER, "capacité du fichier différente du référentiel"),
    Rule("reserve_superieure_capacite", A_VERIFIER, "réserve au-dessus de la capacité normale (taux > 100 %)"),
    Rule("taux_publie_absent", A_VERIFIER, "taux publié vide ou illisible ; le taux recalculé reste disponible"),
    Rule("taux_publie_incoherent", A_VERIFIER, f"écart entre taux publié et recalculé > {TOLERANCE_TAUX_PCT} point"),
    Rule("valeur_stockee_en_texte", A_VERIFIER, "nombre publié sous forme de texte, converti par le lecteur"),
)

RULES_BY_CODE = {rule.code: rule for rule in RULES}
REJECTION_CODES = tuple(rule.code for rule in RULES if rule.statut == REJETE)
