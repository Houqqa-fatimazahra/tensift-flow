import { formatPercent } from "../../../lib/format.js";
import { LevelBadge } from "../../../ui";
import { LEVELS } from "../model/contract.js";
import "./DecisionSummary.css";

/**
 * Panneau récapitulatif : situation du bassin aujourd'hui et sur l'horizon, barrages prioritaires.
 * @param {{ summary: ReturnType<typeof import("../model/rules.js").summarize>, onSelect: (id: string) => void }} props
 */
export default function DecisionSummary({ summary, onSelect }) {
  const { now, horizon, basinRate, priorities, newCrossings } = summary;

  return (
    <div className="decision-summary">
      <div className="decision-summary__block">
        <span className="decision-summary__label">Taux du bassin aujourd'hui</span>
        <span className="decision-summary__big num">
          {formatPercent(basinRate)}
        </span>
        <span className="decision-summary__hint">Pondéré par la capacité</span>
      </div>

      <div className="decision-summary__block">
        <span className="decision-summary__label">Barrages par niveau</span>
        <table className="decision-summary__counts">
          <thead>
            <tr>
              <th scope="col">
                <span className="sr-only">Période</span>
              </th>
              {LEVELS.map((level) => (
                <th key={level} scope="col">
                  <LevelBadge level={level} variant="outline" />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Aujourd'hui</th>
              {LEVELS.map((level) => (
                <td key={level} className="num">
                  {now[level]}
                </td>
              ))}
            </tr>
            <tr>
              <th scope="row">Sur l'horizon</th>
              {LEVELS.map((level) => (
                <td key={level} className="num">
                  {horizon[level]}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>

      <div className="decision-summary__block decision-summary__block--wide">
        <span className="decision-summary__label">Barrages prioritaires</span>
        {priorities.length === 0 ? (
          <p className="decision-summary__hint">Aucun barrage sous un seuil sur l'horizon.</p>
        ) : (
          <ol className="decision-summary__priorities">
            {priorities.map((row) => (
              <li key={row.id}>
                <button type="button" onClick={() => onSelect(row.id)}>
                  {row.name}
                </button>
                <LevelBadge level={row.worst} />
              </li>
            ))}
          </ol>
        )}
        {newCrossings.length > 0 && (
          <p className="decision-summary__hint">
            {newCrossings.length} barrage{newCrossings.length > 1 ? "s" : ""} aujourd'hui « Normal » franchi
            {newCrossings.length > 1 ? "ssent" : "t"} un seuil sur l'horizon.
          </p>
        )}
      </div>
    </div>
  );
}
