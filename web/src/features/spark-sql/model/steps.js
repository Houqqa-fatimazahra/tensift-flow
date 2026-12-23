/**
 * Les 5 étapes pédagogiques du module, construites à partir des résultats de runSqlPipeline.
 * Chaque étape décrit : ce qu'elle fait, la requête Spark SQL, les tableaux avant / après,
 * les cellules à mettre en évidence et des compteurs calculés (jamais saisis à la main).
 */

import { SQL_SNIPPETS } from "./sqlSnippets.js";

/** Colonnes du format large pour une liste de barrages. */
function wideColumns(dams) {
  return dams.flatMap((dam) => [
    { key: `reserve_${dam.column}`, label: `reserve_${dam.column}`, type: "number" },
    { key: `taux_${dam.column}`, label: `taux_${dam.column}`, type: "number" },
  ]);
}

/** Repère les anomalies dans une ligne brute (format large), pour les surligner. */
function rawIssues(row, dams, isDuplicate) {
  const issues = new Set();
  if (isDuplicate) issues.add("_row");
  for (const dam of dams) {
    const reserve = row[`reserve_${dam.column}`];
    const taux = row[`taux_${dam.column}`];
    if (taux === null) issues.add(`taux_${dam.column}`);
    if (taux !== null && (taux < 0 || taux > 100)) issues.add(`taux_${dam.column}`);
    if (reserve !== null && reserve > dam.capacite_mm3) issues.add(`reserve_${dam.column}`);
  }
  return issues;
}

const LONG_COLUMNS = [
  { key: "date", label: "date", type: "date" },
  { key: "barrage_id", label: "barrage_id", type: "text" },
  { key: "reserve_mm3", label: "reserve_mm3", type: "number" },
  { key: "taux_pct", label: "taux_pct", type: "number" },
];

const DAILY_COLUMNS = [
  { key: "date", label: "date", type: "date" },
  { key: "nb_barrages", label: "nb_barrages", type: "integer" },
  { key: "reserve_totale_mm3", label: "reserve_totale_mm3", type: "number" },
  { key: "capacite_mm3", label: "capacite_mm3", type: "number" },
  { key: "taux_bassin_pct", label: "taux_bassin_pct", type: "number" },
  { key: "variation_mm3", label: "variation_mm3", type: "number" },
];

export function buildSteps(result, source) {
  const { raw, dated, long, quality, daily } = result;
  const { dams, files } = source;

  // Doublons exacts dans les fichiers bruts (même fichier, même date, mêmes valeurs).
  const seenRaw = new Set();
  const rawWithIssues = raw.map((row) => {
    const key = JSON.stringify(row);
    const isDuplicate = seenRaw.has(key);
    seenRaw.add(key);
    return { row, issues: rawIssues(row, dams, isDuplicate) };
  });
  const rawIssueCount = rawWithIssues.reduce((n, r) => n + r.issues.size, 0);
  const dateFormats = new Set(dated.map((row) => row.regle_date));
  const invalidDates = dated.filter((row) => row.date === null).length;
  const variationsNull = daily.filter((row) => row.variation_mm3 === null).length;

  return [
    {
      id: "raw",
      title: "Fichiers bruts",
      summary: "Les fichiers mensuels arrivent tels qu'ils sont publiés : un format large, avec des anomalies.",
      explanation: [
        "Une ligne par jour, deux colonnes par barrage (réserve et taux).",
        `${dateFormats.size} façons d'écrire la date selon le fichier.`,
        "Les cellules surlignées posent problème : elles seront traitées aux étapes suivantes.",
      ],
      sql: SQL_SNIPPETS.raw,
      after: {
        caption: "releves_bruts",
        columns: [
          { key: "fichier", label: "fichier", type: "text" },
          { key: "date_brute", label: "date_brute", type: "text" },
          ...wideColumns(dams),
        ],
        rows: raw,
        cellState: (row, key, index) => {
          const { issues } = rawWithIssues[index];
          if (issues.has("_row")) return "issue";
          if (key === "date_brute") return "focus";
          return issues.has(key) ? "issue" : null;
        },
      },
      stats: [
        { label: "Lignes", value: raw.length },
        { label: "Fichiers", value: files.length },
        { label: "Cellules à contrôler", value: rawIssueCount },
      ],
    },
    {
      id: "dates",
      title: "Conversion des dates",
      summary: "Chaque date brute devient une vraie date, quel que soit son format d'origine.",
      explanation: [
        "Numéro de série Excel (prévu, absent des fichiers officiels) : jours depuis le 30/12/1899 (46327 → 2026-11-01).",
        "Numéro du jour : le mois et l'année sont ceux du fichier.",
        "La règle appliquée est conservée dans la colonne regle_date.",
      ],
      sql: SQL_SNIPPETS.dates,
      before: {
        caption: "releves_bruts",
        columns: [
          { key: "fichier", label: "fichier", type: "text" },
          { key: "date_brute", label: "date_brute", type: "text" },
        ],
        rows: raw,
      },
      after: {
        caption: "releves_dates",
        columns: [
          { key: "date_brute", label: "date_brute", type: "text" },
          { key: "date", label: "date", type: "date" },
          { key: "regle_date", label: "regle_date", type: "text" },
        ],
        rows: dated,
        cellState: (row, key) => (key === "date" ? (row.date ? "changed" : "issue") : null),
      },
      stats: [
        { label: "Dates converties", value: dated.length - invalidDates },
        { label: "Dates invalides", value: invalidDates },
        { label: "Formats rencontrés", value: dateFormats.size },
      ],
    },
    {
      id: "unpivot",
      title: "Unpivot",
      summary: "Le format large devient un format long : une ligne par jour et par barrage.",
      explanation: [
        `Chaque ligne brute donne ${dams.length} lignes, une par barrage.`,
        "Les colonnes reserve_x et taux_x deviennent reserve_mm3 et taux_pct.",
        "C'est le format attendu par Spark SQL et MLlib : une observation par ligne.",
      ],
      sql: SQL_SNIPPETS.unpivot,
      before: {
        caption: "releves_dates",
        columns: [{ key: "date", label: "date", type: "date" }, ...wideColumns(dams)],
        rows: dated,
      },
      after: {
        caption: "releves_long",
        columns: LONG_COLUMNS,
        rows: long,
        cellState: (_, key) => (key === "barrage_id" ? "changed" : null),
        groupBy: "_row",
      },
      stats: [
        { label: "Lignes avant", value: dated.length },
        { label: "Barrages", value: dams.length },
        { label: "Lignes après", value: long.length },
      ],
    },
    {
      id: "quality",
      title: "Contrôles qualité",
      summary: "Chaque ligne est vérifiée : écartée, complétée, signalée ou gardée telle quelle.",
      explanation: [
        "Les règles s'appliquent dans l'ordre affiché.",
        "Un taux manquant est recalculé seulement si la réserve et la capacité sont connues.",
        "Seules les copies en double sortent de la table propre ; une anomalie est signalée « à vérifier », jamais corrigée.",
      ],
      sql: SQL_SNIPPETS.quality,
      report: quality.report,
      after: {
        caption: "releves_long + statut",
        columns: [...LONG_COLUMNS, { key: "statut", label: "statut", type: "status" }],
        rows: quality.rows,
        rowState: (row) => (row.statut === "ok" ? null : row.statut),
      },
      stats: [
        { label: "Lignes contrôlées", value: quality.rows.length },
        { label: "Lignes écartées", value: quality.rows.length - quality.clean.length },
        { label: "Lignes propres", value: quality.clean.length },
      ],
    },
    {
      id: "aggregate",
      title: "Agrégations",
      summary: "La table propre est résumée par jour : les indicateurs du bassin.",
      explanation: [
        "Taux du bassin = réserve totale ÷ capacité totale (pondéré, pas une moyenne de taux).",
        "nb_barrages indique combien de barrages entrent dans chaque total (lignes signalées comprises).",
        `La variation reste vide (${variationsNull} jours) si le jour précédent manque ou si les barrages ne sont pas les mêmes.`,
      ],
      sql: SQL_SNIPPETS.aggregate,
      before: {
        caption: "releves_propres",
        columns: LONG_COLUMNS,
        rows: quality.clean,
      },
      after: {
        caption: "bassin_jour",
        columns: DAILY_COLUMNS,
        rows: daily,
        cellState: (row, key) => {
          if (key === "variation_mm3" && row.variation_mm3 === null) return "muted";
          if (key === "nb_barrages" && row.nb_barrages < dams.length) return "issue";
          return null;
        },
      },
      stats: [
        { label: "Lignes propres", value: quality.clean.length },
        { label: "Jours agrégés", value: daily.length },
        { label: "Variations calculables", value: daily.length - variationsNull },
      ],
    },
  ];
}
