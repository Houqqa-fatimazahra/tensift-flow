/**
 * Extrait brut fictif au format des fichiers officiels (réponse de GET /sql/extrait).
 *
 * Forme réelle, valeurs fictives :
 *   - format large : réserve et taux par barrage, côte à côte ;
 *   - deux formats de date rencontrés dans les fichiers publiés (numéro du jour, numéro de série Excel) ;
 *   - une anomalie de chaque type, pour montrer les contrôles qualité ;
 *   - les mêmes 5 barrages que le référentiel (GET /barrages) et les décisions (GET /decisions).
 */
export const SQL_EXTRACT = {
  libelle: "Extrait fictif au format des fichiers officiels",
  barrages: [
    { id: "demo-a", nom: "Barrage démo A", colonne: "a", capacite_mm3: 50 },
    { id: "demo-b", nom: "Barrage démo B", colonne: "b", capacite_mm3: 20 },
    { id: "demo-c", nom: "Barrage démo C", colonne: "c", capacite_mm3: 60 },
    { id: "demo-d", nom: "Barrage démo D", colonne: "d", capacite_mm3: 35 },
    { id: "demo-e", nom: "Barrage démo E", colonne: "e", capacite_mm3: 15 },
  ],
  fichiers: [
    { nom: "demo_septembre_2026.xlsx", annee: 2026, mois: 9, format_date: "jour" },
    { nom: "demo_novembre_2026.xlsx", annee: 2026, mois: 11, format_date: "serie_excel" },
  ],
  lignes_brutes: [
    { fichier: "demo_septembre_2026.xlsx", date_brute: "1", reserve_a: 41.2, taux_a: 82.4, reserve_b: 13.1, taux_b: 65.5, reserve_c: 45.0, taux_c: 75.0, reserve_d: 30.1, taux_d: 86.0, reserve_e: 4.65, taux_e: 31.0 },
    { fichier: "demo_septembre_2026.xlsx", date_brute: "2", reserve_a: 41.05, taux_a: 82.1, reserve_b: 13.02, taux_b: null, reserve_c: 44.82, taux_c: 74.7, reserve_d: 30.07, taux_d: 85.9, reserve_e: 4.63, taux_e: 30.9 },
    { fichier: "demo_septembre_2026.xlsx", date_brute: "3", reserve_a: 40.9, taux_a: 81.8, reserve_b: 12.95, taux_b: 64.75, reserve_c: 44.7, taux_c: 74.5, reserve_d: 30.03, taux_d: 85.8, reserve_e: 4.62, taux_e: 30.8 },
    { fichier: "demo_septembre_2026.xlsx", date_brute: "3", reserve_a: 40.9, taux_a: 81.8, reserve_b: 12.95, taux_b: 64.75, reserve_c: 44.7, taux_c: 74.5, reserve_d: 30.03, taux_d: 85.8, reserve_e: 4.62, taux_e: 30.8 },
    { fichier: "demo_septembre_2026.xlsx", date_brute: "4", reserve_a: 40.7, taux_a: 81.4, reserve_b: 12.9, taux_b: 64.5, reserve_c: 44.55, taux_c: 74.25, reserve_d: 29.96, taux_d: 85.6, reserve_e: 4.59, taux_e: 30.6 },
    { fichier: "demo_novembre_2026.xlsx", date_brute: "46327", reserve_a: 38.4, taux_a: 76.8, reserve_b: 11.8, taux_b: 59.0, reserve_c: 41.2, taux_c: 68.67, reserve_d: 29.33, taux_d: 83.8, reserve_e: 4.17, taux_e: 27.8 },
    { fichier: "demo_novembre_2026.xlsx", date_brute: "46328", reserve_a: 38.35, taux_a: 76.7, reserve_b: 11.76, taux_b: 58.8, reserve_c: 41.1, taux_c: 104.2, reserve_d: 29.3, taux_d: 83.7, reserve_e: 4.14, taux_e: 27.6 },
    { fichier: "demo_novembre_2026.xlsx", date_brute: "46329", reserve_a: 52.3, taux_a: 76.6, reserve_b: 11.73, taux_b: 58.65, reserve_c: 41.05, taux_c: 68.42, reserve_d: 29.26, taux_d: 83.6, reserve_e: 4.12, taux_e: 27.5 },
    { fichier: "demo_novembre_2026.xlsx", date_brute: "46330", reserve_a: 38.2, taux_a: 76.4, reserve_b: 11.7, taux_b: 58.5, reserve_c: 41.0, taux_c: 68.33, reserve_d: 29.19, taux_d: 83.4, reserve_e: 4.09, taux_e: 27.3 },
  ],
};
