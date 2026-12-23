/**
 * Transformations du module Spark SQL, en fonctions pures.
 * Chacune reproduit en JavaScript ce que fera la requête Spark SQL correspondante (sqlSnippets.js),
 * pour que les tableaux affichés soient calculés et jamais écrits à la main.
 */

import { QUALITY_RULES } from "./contract.js";

/** Jours entre l'origine des dates Excel (30/12/1899) et l'époque Unix (01/01/1970). */
const EXCEL_EPOCH_OFFSET = 25569;
const DAY_MS = 86_400_000;

const round2 = (value) => Math.round(value * 100) / 100;
const pad2 = (n) => String(n).padStart(2, "0");

/** 46327 -> "2026-11-01" */
export function excelSerialToIso(serial) {
  return new Date((serial - EXCEL_EPOCH_OFFSET) * DAY_MS).toISOString().slice(0, 10);
}

/**
 * Convertit une date brute selon le format du fichier.
 * @returns {{ date: string|null, rule: "serie_excel"|"jour"|"invalide" }}
 */
export function parseRawDate(raw, file) {
  const value = String(raw).trim();
  if (/^\d{5}$/.test(value)) return { date: excelSerialToIso(Number(value)), rule: "serie_excel" };
  if (/^\d{1,2}$/.test(value)) return { date: `${file.year}-${pad2(file.month)}-${pad2(Number(value))}`, rule: "jour" };
  return { date: null, rule: "invalide" };
}

/** Étape 1 : ajoute la colonne `date` (ISO) à chaque ligne brute. */
export function convertDates(rawRows, files) {
  const filesByName = Object.fromEntries(files.map((file) => [file.name, file]));
  return rawRows.map((row, index) => {
    const { date, rule } = parseRawDate(row.date_brute, filesByName[row.fichier]);
    return { _row: index + 1, ...row, date, regle_date: rule };
  });
}

/** Étape 2 : format large → format long (une ligne par jour et par barrage). */
export function unpivot(datedRows, dams) {
  return datedRows.flatMap((row) =>
    dams.map((dam) => ({
      _row: row._row,
      fichier: row.fichier,
      date: row.date,
      barrage_id: dam.id,
      reserve_mm3: row[`reserve_${dam.column}`],
      taux_pct: row[`taux_${dam.column}`],
      capacite_mm3: dam.capacite_mm3,
    })),
  );
}

/**
 * Étape 3 : contrôles qualité, appliqués dans l'ordre de QUALITY_RULES.
 * Chaque ligne reçoit un statut : ok | removed (doublon) | completed (taux recalculé) | flagged (à vérifier).
 * Comme la table propre du backend, une anomalie est signalée, jamais corrigée : la ligne reste dans la table.
 * @returns {{ rows: object[], clean: object[], report: { rule: object, count: number }[] }}
 */
export function runQualityChecks(longRows) {
  const seen = new Set();
  const counts = Object.fromEntries(QUALITY_RULES.map((rule) => [rule.id, 0]));

  const rows = longRows.map((row) => {
    const key = `${row.date}|${row.barrage_id}`;
    if (seen.has(key)) {
      counts.duplicate += 1;
      return { ...row, statut: "removed", regle: "duplicate" };
    }
    seen.add(key);

    let checked = { ...row, statut: "ok", regle: null };

    if (checked.taux_pct === null && checked.reserve_mm3 !== null && checked.capacite_mm3) {
      counts.missing_rate += 1;
      checked = {
        ...checked,
        taux_pct: round2((checked.reserve_mm3 / checked.capacite_mm3) * 100),
        statut: "completed",
        regle: "missing_rate",
      };
    }

    if (checked.taux_pct < 0 || checked.taux_pct > 100) {
      counts.rate_out_of_range += 1;
      return { ...checked, statut: "flagged", regle: "rate_out_of_range" };
    }

    if (checked.reserve_mm3 > checked.capacite_mm3) {
      counts.reserve_over_capacity += 1;
      return { ...checked, statut: "flagged", regle: "reserve_over_capacity" };
    }

    return checked;
  });

  return {
    rows,
    clean: rows.filter((row) => row.statut !== "removed"),
    report: QUALITY_RULES.map((rule) => ({ rule, count: counts[rule.id] })),
  };
}

/**
 * Étape 4 : agrégation par jour.
 * Le taux du bassin est pondéré par la capacité (réserve totale ÷ capacité totale), pas une moyenne de taux.
 * La variation n'est calculée que d'un jour au jour suivant ET avec les mêmes barrages valides :
 * sinon la différence mélangerait des périmètres différents (valeur null).
 */
export function aggregateDaily(cleanRows) {
  const byDate = new Map();
  for (const row of cleanRows) {
    const day = byDate.get(row.date) ?? { date: row.date, dams: [], reserve: 0, capacite: 0 };
    day.dams.push(row.barrage_id);
    day.reserve += row.reserve_mm3;
    day.capacite += row.capacite_mm3;
    byDate.set(row.date, day);
  }

  const days = [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));

  return days.map((day, index) => {
    const previous = days[index - 1];
    const consecutive = previous && Date.parse(day.date) - Date.parse(previous.date) === DAY_MS;
    const samePerimeter = previous && previous.dams.slice().sort().join() === day.dams.slice().sort().join();

    return {
      date: day.date,
      nb_barrages: day.dams.length,
      reserve_totale_mm3: round2(day.reserve),
      capacite_mm3: round2(day.capacite),
      taux_bassin_pct: round2((day.reserve / day.capacite) * 100),
      variation_mm3: consecutive && samePerimeter ? round2(day.reserve - previous.reserve) : null,
    };
  });
}

/**
 * Remplace l'agrégation calculée dans le navigateur par les lignes de la vue Spark SQL (bassin_journalier,
 * GET /sql/bassin-jour) pour les journées de l'extrait. Sans lignes Spark, le résultat est inchangé.
 * Seules les journées déjà traitées par le pipeline apparaissent.
 *
 * @param {ReturnType<typeof runSqlPipeline>} result
 * @param {object[]|undefined} sparkDaily lignes au format DAILY_SCHEMA
 */
export function withSparkDaily(result, sparkDaily) {
  if (!sparkDaily) return result;
  const days = new Set(result.dated.map((row) => row.date).filter(Boolean));
  const daily = sparkDaily.filter((row) => days.has(row.date)).sort((a, b) => a.date.localeCompare(b.date));
  return { ...result, daily };
}

/** Enchaîne toutes les étapes et renvoie chaque résultat intermédiaire. */
export function runSqlPipeline(source) {
  const dated = convertDates(source.rawRows, source.files);
  const long = unpivot(dated, source.dams);
  const quality = runQualityChecks(long);
  const daily = aggregateDaily(quality.clean);
  return { raw: source.rawRows, dated, long, quality, daily };
}
