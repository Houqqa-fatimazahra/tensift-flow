import { memo } from "react";

import Badge from "../badge/Badge.jsx";
import { formatNumber } from "../../lib/format.js";
import { cx } from "../cx.js";
import "./DataTable.css";


/** Libellés et tons des statuts (colonne de type "status"). */
const STATUS_BADGES = {
  ok: { label: "OK", tone: "neutral" },
  removed: { label: "Doublon écarté", tone: "neutral", dashed: true },
  completed: { label: "Complété", tone: "watch" },
  flagged: { label: "À vérifier", tone: "watch" },
  rejected: { label: "Rejeté", tone: "alert" },
};

/** Affiche une valeur selon le type de sa colonne. NULL reste visible : c'est une information. */
function renderValue(value, type) {
  if (value === null || value === undefined) return <span className="ui-table__null">NULL</span>;
  if (type === "number") return formatNumber(value, 2);
  if (type === "status") {
    const badge = STATUS_BADGES[value];
    return (
      <Badge tone={badge.tone} variant="soft" dashed={badge.dashed}>
        {badge.label}
      </Badge>
    );
  }
  return String(value);
}

/**
 * Tableau de données à la manière d'une vue Spark (noms de colonnes techniques, NULL explicites).
 * Partagé par les modules Spark SQL et MLlib.
 *
 * @param {object} props
 * @param {string} props.caption nom de la vue (ex. "releves_long")
 * @param {{ key: string, label: string, type: "text"|"number"|"integer"|"date"|"status" }[]} props.columns
 * @param {object[]} props.rows
 * @param {(row, index) => string|null} [props.rowState] removed | completed | flagged | rejected
 * @param {(row, key, index) => string|null} [props.cellState] changed | issue | focus | muted
 * @param {string} [props.groupBy] colonne dont chaque valeur alterne le fond (ex. lignes issues d'une même ligne brute)
 * @param {number} [props.maxHeight=320]
 * @param {string} [props.emptyMessage] texte affiché quand la vue ne contient aucune ligne
 */
function DataTable({ caption, columns, rows, rowState, cellState, groupBy, maxHeight = 320, emptyMessage = "Aucune ligne" }) {
  let group = 0;
  let previousGroupValue;

  return (
    <div className="ui-table">
      <div className="ui-table__head">
        <code className="ui-table__caption">{caption}</code>
        <span className="ui-table__count">
          {rows.length} ligne{rows.length > 1 ? "s" : ""}
        </span>
      </div>

      <div className="ui-table__scroll" style={{ maxHeight }} tabIndex={0} role="region" aria-label={`Vue ${caption}`}>
        <table>
          <thead>
            <tr>
              {columns.map((column) => (
                <th key={column.key} className={cx(isNumeric(column.type) && "is-numeric")} scope="col">
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td className="ui-table__empty" colSpan={columns.length}>
                  {emptyMessage}
                </td>
              </tr>
            )}
            {rows.map((row, index) => {
              if (groupBy && row[groupBy] !== previousGroupValue) {
                group += 1;
                previousGroupValue = row[groupBy];
              }
              const state = rowState?.(row, index);
              return (
                <tr
                  key={index}
                  className={cx(state && `is-${state}`, groupBy && group % 2 === 0 && "is-alt")}
                >
                  {columns.map((column) => {
                    const cell = cellState?.(row, column.key, index);
                    return (
                      <td
                        key={column.key}
                        className={cx(isNumeric(column.type) && "is-numeric", cell && `is-${cell}`)}
                      >
                        {renderValue(row[column.key], column.type)}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function isNumeric(type) {
  return type === "number" || type === "integer";
}

export default memo(DataTable);
