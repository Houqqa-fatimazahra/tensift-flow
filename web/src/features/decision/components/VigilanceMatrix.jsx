import { formatPercent } from "../../../lib/format.js";
import { cx } from "../../../ui";
import { LEVEL_INFO } from "../model/contract.js";
import "./VigilanceMatrix.css";

/**
 * Matrice de vigilance : une ligne par barrage, une colonne par période (aujourd'hui puis prévisions).
 * Chaque cellule affiche le taux et prend la couleur de son niveau. Un clic sur un barrage ouvre sa fiche.
 *
 * @param {{ matrix: ReturnType<typeof import("../model/rules.js").buildMatrix>, selectedId: string|null, onSelect: (id: string) => void }} props
 */
export default function VigilanceMatrix({ matrix, selectedId, onSelect }) {
  return (
    <div className="vigilance" role="region" aria-label="Matrice de vigilance" tabIndex={0}>
      <table className="vigilance__table">
        <thead>
          <tr>
            <th scope="col">Barrage</th>
            {matrix.periods.map((period, index) => (
              <th key={period} scope="col" className={index > 0 ? "is-forecast" : undefined}>
                {period}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matrix.rows.map((row) => (
            <tr key={row.id} className={cx(row.id === selectedId && "is-selected")}>
              <th scope="row">
                <button
                  type="button"
                  className="vigilance__dam"
                  onClick={() => onSelect(row.id)}
                  aria-pressed={row.id === selectedId}
                >
                  {row.name}
                </button>
              </th>
              {row.cells.map((cell) => (
                <td key={cell.period} className={cx("vigilance__cell", `is-${cell.level}`, cell.forecast && "is-forecast")}>
                  <span className="num">{formatPercent(cell.rate)}</span>
                  <span className="sr-only">{LEVEL_INFO[cell.level].label}</span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
