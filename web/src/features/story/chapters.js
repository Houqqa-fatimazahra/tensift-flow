/**
 * Contenu des chapitres du Mode Récit.
 * Chaque chapitre répond à une question du jury et correspond à une étape du pipeline (`step`).
 * `stage` (facultatif) : module interactif affiché dans le chapitre (voir STAGES dans StoryPage).
 */
export const CHAPTERS = [
  {
    id: "ouverture",
    number: 0,
    step: null,
    eyebrow: "Bassin du Tensift · Processus décisionnel Big Data",
    title: "Le Tensift a soif.",
    question: "Comment anticiper une pénurie à partir des relevés journaliers des barrages ?",
    points: [
      { title: "5 barrages suivis", text: "Les principales retenues du bassin du Tensift." },
      { title: "Un relevé par jour", text: "Réserve en Mm³ et taux de remplissage en %." },
      { title: "Un objectif", text: "Passer d'un relevé brut à une décision de gestion de l'eau." },
    ],
  },
  {
    id: "collecte",
    number: 1,
    step: "collecte",
    eyebrow: "Chapitre 1 · Collecte",
    title: "D'où vient la donnée ?",
    question: "Des fichiers officiels publiés chaque mois sur le portail national des données ouvertes.",
    points: [
      { title: "Source officielle", text: "Agence du bassin hydraulique de Tensift, sur data.gov.ma (licence ODbL)." },
      { title: "Un fichier Excel par mois", text: "Chaque fichier donne, par jour et par barrage, la réserve et le taux." },
      { title: "Des formats qui varient", text: "Tableau décalé d'un mois à l'autre, valeurs parfois en texte : il faudra contrôler." },
    ],
  },
  {
    id: "streaming",
    number: 2,
    step: "streaming",
    eyebrow: "Chapitre 2 · Spark Structured Streaming",
    title: "La donnée arrive goutte à goutte.",
    question: "Les relevés sont rejoués jour après jour, comme un flux en temps réel.",
    stage: "streaming",
    points: [
      { title: "Flux rejoué", text: "Les fichiers officiels sont redécoupés en un relevé par jour simulé." },
      { title: "Micro-batchs", text: "Spark regroupe les relevés reçus en petits lots traités l'un après l'autre." },
      { title: "Pourquoi le temps réel", text: "Une alerte utile arrive au moment où la donnée arrive, pas un mois après." },
    ],
  },
  {
    id: "sql",
    number: 3,
    step: "sql",
    eyebrow: "Chapitre 3 · Spark SQL",
    title: "On nettoie et on structure.",
    question: "Chaque micro-batch passe par les mêmes transformations SQL.",
    stage: "sql",
    points: [
      { title: "Une ligne par jour et par barrage", text: "Les colonnes par barrage deviennent des lignes (unpivot)." },
      { title: "Dates et contrôles", text: "Conversion des dates, doublons, valeurs manquantes, taux hors limites." },
      { title: "Indicateurs", text: "Réserve totale du bassin, variation journalière, taux moyens." },
    ],
  },
  {
    id: "mllib",
    number: 4,
    step: "mllib",
    eyebrow: "Chapitre 4 · Spark MLlib",
    title: "Peut-on prévoir la suite ?",
    question: "Un modèle apprend l'évolution du taux de remplissage pour estimer celui du lendemain.",
    stage: "mllib",
    points: [
      { title: "Ce qu'il reçoit", text: "Le taux des jours précédents, ses variations, la saison et le barrage." },
      { title: "Ce qu'il apprend", text: "La variation du taux d'un jour à l'autre, par régression linéaire (Spark MLlib)." },
      { title: "Ce qu'il prédit", text: "Le taux du lendemain (J+1), comparé à une prévision naïve sur une période de test." },
    ],
  },
  {
    id: "application",
    number: 5,
    step: "application",
    eyebrow: "Chapitre 5 · Application",
    title: "Le poste de pilotage.",
    question: "Le backend Spark alimente une console utilisable par un gestionnaire de l'eau.",
    points: [
      { title: "Backend Spark", text: "Chaque chiffre affiché est produit par le pipeline, pas par l'interface." },
      { title: "Une vue du bassin", text: "Les 5 barrages, leur niveau et leur tendance, sur un seul écran." },
      { title: "Un détail par barrage", text: "Indicateurs, prévision et fiche action au même endroit." },
    ],
    cta: { label: "Ouvrir la console", to: "/console" },
  },
  {
    id: "decision",
    number: 6,
    step: "decision",
    eyebrow: "Chapitre 6 · Décision",
    title: "Que faut-il faire maintenant ?",
    question: "Chaque barrage reçoit un niveau de vigilance, à partir de la prévision et de seuils paramétrables.",
    stage: "decision",
  },
];
