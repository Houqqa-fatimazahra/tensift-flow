/**
 * Écrans de l'application.
 * Ajouter un écran = ajouter une entrée ici ; la navigation et les raccourcis la lisent.
 * `inSwitch: false` garde l'écran accessible par son adresse sans l'afficher dans la bascule.
 */
export const ROUTES = [
  {
    path: "/",
    label: "Récit",
    description: "Le voyage de la donnée, de la collecte à la décision",
    shortcut: "R",
    inSwitch: true,
  },
  {
    path: "/console",
    label: "Console",
    description: "Le poste de pilotage des barrages",
    shortcut: "C",
    inSwitch: true,
  },
  {
    path: "/design",
    label: "Design system",
    description: "Catalogue des composants de l'interface",
    shortcut: "D",
    inSwitch: false,
  },
];
