/**
 * Réponse fictive de GET /decisions.
 *
 * Barrages, capacités, taux actuels et taux prévus : fictifs. Les taux prévus ne sont PAS des sorties
 * du modèle (non entraîné). Seuils officiels inconnus : null. Seuils du scénario : valeurs de départ
 * du « Et si ? », pas des normes. L'horizon de 4 semaines est un choix d'affichage.
 */
export const DECISIONS = {
  nature_observations: "illustrative",
  nature_previsions: "illustrative",
  horizon: ["S+1", "S+2", "S+3", "S+4"],
  seuils_officiels: { vigilance: null, alerte: null, source: null },
  seuils_scenario: { vigilance: 50, alerte: 30 },
  barrages: [
    { id: "demo-a", nom: "Barrage démo A", capacite_mm3: 50, taux_actuel: 78, taux_prevus: [76, 74, 72, 70] },
    { id: "demo-b", nom: "Barrage démo B", capacite_mm3: 20, taux_actuel: 61, taux_prevus: [58, 55, 52, 49] },
    { id: "demo-c", nom: "Barrage démo C", capacite_mm3: 60, taux_actuel: 44, taux_prevus: [41, 38, 35, 32] },
    { id: "demo-d", nom: "Barrage démo D", capacite_mm3: 35, taux_actuel: 83, taux_prevus: [83, 82, 82, 81] },
    { id: "demo-e", nom: "Barrage démo E", capacite_mm3: 15, taux_actuel: 27, taux_prevus: [25, 23, 21, 19] },
  ],
};
