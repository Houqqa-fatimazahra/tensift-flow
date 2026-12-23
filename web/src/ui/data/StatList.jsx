import { cx } from "../cx.js";
import "./StatList.css";

/**
 * Liste de valeurs étiquetées (<dl>), avec trois mises en page communes à toute l'application :
 *
 *   rows  : une ligne par valeur, libellé à gauche, valeur à droite (fiches, état du flux) ;
 *   grid  : deux colonnes, libellé au-dessus de la valeur (compteurs d'un micro-batch) ;
 *   tiles : petites tuiles encadrées, valeur mise en avant (compteurs des étapes Spark SQL et MLlib).
 *
 * @param {object} props
 * @param {"rows"|"grid"|"tiles"} [props.layout="rows"]
 * @param {"none"|"dashed"} [props.frame="none"] grid : cadre pointillé autour de chaque valeur
 *   (convention du projet pour une information non renseignée ou paramétrable)
 * @param {{
 *   label: string,
 *   value: React.ReactNode,
 *   numeric?: boolean,              chiffres tabulaires (alignés)
 *   tone?: "data"|"prediction",     couleur de la valeur (tiles)
 * }[]} props.items
 */
export default function StatList({ items, layout = "rows", frame = "none", className }) {
  return (
    <dl className={cx("ui-stats", `ui-stats--${layout}`, frame === "dashed" && "ui-stats--dashed", className)}>
      {items.map((item) => (
        <div key={item.label} className="ui-stats__item">
          <dt className="ui-stats__label">{item.label}</dt>
          <dd className={cx("ui-stats__value", item.numeric && "num", item.tone && `ui-stats__value--${item.tone}`)}>
            {item.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
