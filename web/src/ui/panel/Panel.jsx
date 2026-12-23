import { cx } from "../cx.js";
import "./Panel.css";

/**
 * Panneau : zone de travail plus large qu'une carte (bandeau, carte du bassin, détail d'un barrage).
 * Le corps défile si le contenu dépasse la hauteur disponible.
 *
 * @param {object} props
 * @param {React.ReactNode} [props.title]
 * @param {React.ReactNode} [props.subtitle]
 * @param {React.ReactNode} [props.actions] boutons ou badges à droite de l'en-tête
 * @param {React.ReactNode} [props.footer]
 * @param {"glass"|"solid"|"inset"} [props.variant="glass"]
 *   inset = zone en creux, pour un contenu secondaire dans un panneau
 * @param {boolean} [props.flush] corps sans marge interne (pour une carte ou un tableau bord à bord)
 * @param {string} [props.titleId] id du titre, pour aria-labelledby
 */
export default function Panel({
  title,
  subtitle,
  actions,
  footer,
  variant = "glass",
  flush = false,
  titleId,
  as: Tag = "section",
  className,
  children,
  ...rest
}) {
  const hasHeader = title || actions;

  return (
    <Tag
      className={cx("ui-panel", `ui-panel--${variant}`, className)}
      aria-labelledby={title && titleId ? titleId : undefined}
      {...rest}
    >
      {hasHeader && (
        <header className="ui-panel__header">
          <div className="ui-panel__titles">
            {title && (
              <h2 id={titleId} className="ui-panel__title">
                {title}
              </h2>
            )}
            {subtitle && <p className="ui-panel__subtitle">{subtitle}</p>}
          </div>
          {actions && <div className="ui-panel__actions">{actions}</div>}
        </header>
      )}

      <div className={cx("ui-panel__body", flush && "ui-panel__body--flush")}>{children}</div>

      {footer && <footer className="ui-panel__footer">{footer}</footer>}
    </Tag>
  );
}
