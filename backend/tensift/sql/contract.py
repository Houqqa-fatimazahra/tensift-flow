"""Contrat de sortie des vues Spark SQL : nom et type Spark de chaque colonne, dans l'ordre.

Les tests vérifient que chaque vue produit exactement ces colonnes. L'API (étape suivante) et le frontend
s'appuient dessus. `bassin_journalier` reprend à l'identique DAILY_SCHEMA de l'application web.
"""

# Vues intermédiaires : utilisées par d'autres vues, jamais exportées.
#   releves_utilisables   base commune (son contenu utile est déjà dans etat_journalier_barrages)
#   statistiques_globales source de story_mode, qui reprend ses chiffres
INTERNAL_VIEWS = frozenset({"releves_utilisables", "statistiques_globales"})

VIEW_CONTRACTS: dict[str, list[tuple[str, str]]] = {
    "releves_utilisables": [
        ("date", "date"), ("annee", "int"), ("mois", "int"), ("jour", "int"), ("barrage_id", "string"),
        ("barrage_nom", "string"), ("capacite_mm3", "double"), ("reserve_mm3", "double"), ("taux_pct", "double"),
        ("statut", "string"), ("anomalies", "array<string>"),
    ],
    "etat_journalier_barrages": [
        ("date", "date"), ("barrage_id", "string"), ("barrage_nom", "string"), ("capacite_mm3", "double"),
        ("reserve_mm3", "double"), ("taux_pct", "double"), ("variation_mm3", "double"),
        ("variation_taux_pts", "double"), ("variation_depuis_debut_mm3", "double"),
        ("taux_moyenne_mobile_7j", "double"), ("rang_taux_croissant", "int"), ("statut", "string"),
        ("nb_anomalies", "int"),
    ],
    "bassin_journalier": [
        ("date", "date"), ("nb_barrages", "int"), ("reserve_totale_mm3", "double"), ("capacite_mm3", "double"),
        ("taux_bassin_pct", "double"), ("variation_mm3", "double"),
    ],
    "agregats_mensuels_barrages": [
        ("annee", "int"), ("mois", "int"), ("barrage_id", "string"), ("barrage_nom", "string"), ("nb_jours", "int"),
        ("jours_dans_le_mois", "int"), ("complet", "boolean"), ("reserve_debut_mm3", "double"),
        ("reserve_fin_mm3", "double"), ("variation_mm3", "double"), ("taux_moyen_pct", "double"),
        ("taux_min_pct", "double"), ("taux_max_pct", "double"), ("nb_a_verifier", "int"),
    ],
    "agregats_mensuels_bassin": [
        ("annee", "int"), ("mois", "int"), ("nb_jours", "int"), ("reserve_debut_mm3", "double"),
        ("reserve_fin_mm3", "double"), ("variation_mm3", "double"), ("taux_bassin_moyen_pct", "double"),
        ("taux_bassin_min_pct", "double"), ("date_taux_min", "date"), ("taux_bassin_max_pct", "double"),
        ("date_taux_max", "date"),
    ],
    "statistiques_barrages": [
        ("barrage_id", "string"), ("barrage_nom", "string"), ("nb_jours", "int"), ("premier_jour", "date"),
        ("dernier_jour", "date"), ("capacite_mm3", "double"), ("reserve_debut_mm3", "double"),
        ("reserve_fin_mm3", "double"), ("variation_totale_mm3", "double"), ("taux_dernier_pct", "double"),
        ("taux_moyen_pct", "double"), ("taux_min_pct", "double"), ("date_taux_min", "date"),
        ("taux_max_pct", "double"), ("date_taux_max", "date"), ("plus_forte_baisse_mm3", "double"),
        ("date_plus_forte_baisse", "date"),
    ],
    "statistiques_globales": [
        ("date_debut", "date"), ("date_fin", "date"), ("nb_jours", "int"), ("nb_barrages", "int"),
        ("nb_fichiers", "int"), ("nb_releves", "int"), ("nb_valides", "int"), ("nb_a_verifier", "int"),
        ("nb_rejetes", "int"), ("capacite_totale_mm3", "double"), ("reserve_debut_mm3", "double"),
        ("reserve_fin_mm3", "double"), ("variation_reserve_mm3", "double"), ("taux_bassin_debut_pct", "double"),
        ("taux_bassin_fin_pct", "double"), ("evolution_taux_bassin_pts", "double"),
        ("taux_bassin_min_pct", "double"), ("date_taux_bassin_min", "date"), ("taux_bassin_max_pct", "double"),
        ("date_taux_bassin_max", "date"),
    ],
    "calendrier": [
        ("date", "date"), ("annee", "int"), ("mois", "int"), ("jour", "int"), ("nb_releves", "int"),
        ("nb_utilisables", "int"), ("nb_a_verifier", "int"), ("nb_rejetes", "int"), ("complet", "boolean"),
    ],
    "story_mode": [
        ("date_debut", "date"), ("date_fin", "date"), ("nb_jours", "int"), ("nb_barrages", "int"),
        ("nb_fichiers", "int"), ("nb_releves", "int"), ("nb_releves_signales", "int"),
        ("capacite_totale_mm3", "double"), ("taux_bassin_debut_pct", "double"), ("taux_bassin_fin_pct", "double"),
        ("evolution_taux_bassin_pts", "double"), ("reserve_debut_mm3", "double"), ("reserve_fin_mm3", "double"),
        ("variation_reserve_mm3", "double"), ("barrage_le_moins_rempli", "string"),
        ("taux_le_moins_rempli_pct", "double"), ("barrage_le_plus_rempli", "string"),
        ("taux_le_plus_rempli_pct", "double"), ("barrage_plus_forte_baisse", "string"),
        ("plus_forte_baisse_mm3", "double"), ("barrage_plus_forte_hausse", "string"),
        ("plus_forte_hausse_mm3", "double"), ("jour_plus_forte_baisse_bassin", "date"),
        ("plus_forte_baisse_bassin_mm3", "double"),
    ],
}
