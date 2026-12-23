import { cx } from "../cx.js";
import "./EmptyState.css";

/**
 * Message affiché quand une zone n'a rien à montrer (chargement, erreur, aucune donnée).
 * Une seule forme pour tous les cas : le ton change, la mise en page reste la même.
 *
 * @param {object} props
 * @param {"loading"|"error"|"empty"|"info"} [props.tone="empty"]
 * @param {React.ReactNode} props.title
 * @param {React.ReactNode} [props.children] explication
 * @param {React.ReactNode} [props.icon] indicateur visuel (ex. <Spinner />)
 * @param {React.ReactNode} [props.action] bouton (ex. Réessayer)
 */
export default function EmptyState({ tone = "empty", title, children, icon, action, className }) {
  return (
    <div
      className={cx("ui-empty", `ui-empty--${tone}`, className)}
      role={tone === "error" ? "alert" : "status"}
      aria-live="polite"
    >
      {icon && <span className="ui-empty__icon">{icon}</span>}
      <div className="ui-empty__text">
        <p className="ui-empty__title">{title}</p>
        {children && <p className="ui-empty__detail">{children}</p>}
      </div>
      {action && <div className="ui-empty__action">{action}</div>}
    </div>
  );
}
