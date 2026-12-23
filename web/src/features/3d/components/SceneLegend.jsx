import { DataBadge } from "../../../ui";
import "./SceneLegend.css";

/**
 * Légende d'une scène : chaque élément visuel avec la nature de l'information qu'il porte.
 * @param {{ items: { swatch: "data"|"outline"|"muted", label: string, detail: string, kind: string }[] }} props
 */
export default function SceneLegend({ items }) {
  return (
    <ul className="scene-legend" aria-label="Légende de la scène">
      {items.map((item) => (
        <li key={item.label} className="scene-legend__item">
          <span className={`scene-legend__swatch scene-legend__swatch--${item.swatch}`} aria-hidden="true" />
          <div className="scene-legend__text">
            <span className="scene-legend__label">{item.label}</span>
            <span className="scene-legend__detail">{item.detail}</span>
          </div>
          <DataBadge kind={item.kind} />
        </li>
      ))}
    </ul>
  );
}
