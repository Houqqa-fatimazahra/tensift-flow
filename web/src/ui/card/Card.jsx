import { cx } from "../cx.js";
import "./Card.css";

/**
 * Carte : bloc de contenu autonome (un barrage, un indicateur, une étape).
 *
 * @param {object} props
 * @param {"default"|"glass"|"outline"} [props.variant="default"]
 * @param {"none"|"data"|"prediction"|"normal"|"watch"|"alert"} [props.accent="none"]
 *   fine barre colorée à gauche pour relier la carte à un sens (ex. niveau de vigilance)
 * @param {boolean} [props.interactive] carte cliquable : survol, focus clavier, Entrée / Espace déclenchent onClick
 * @param {"sm"|"md"|"lg"} [props.padding="md"]
 * @param {keyof JSX.IntrinsicElements} [props.as="div"] balise HTML rendue (ex. "li", "article")
 */
export function Card({
  variant = "default",
  accent = "none",
  interactive = false,
  padding = "md",
  as: Tag = "div",
  className,
  children,
  onClick,
  ...rest
}) {
  // Une carte interactive qui n'est pas un vrai <button> doit rester utilisable au clavier.
  const keyboardProps =
    interactive && Tag !== "button"
      ? {
          role: "button",
          tabIndex: 0,
          onKeyDown: (event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              onClick?.(event);
            }
          },
        }
      : {};

  return (
    <Tag
      className={cx(
        "ui-card",
        `ui-card--${variant}`,
        `ui-card--pad-${padding}`,
        accent !== "none" && `ui-card--accent ui-card--accent-${accent}`,
        interactive && "ui-card--interactive",
        className,
      )}
      onClick={onClick}
      {...keyboardProps}
      {...rest}
    >
      {children}
    </Tag>
  );
}

/**
 * En-tête de carte : titre, sous-titre facultatif et zone d'actions (badges, boutons).
 * @param {{ title: React.ReactNode, subtitle?: React.ReactNode, actions?: React.ReactNode, as?: string }} props
 */
export function CardHeader({ title, subtitle, actions, as: Heading = "h3", className }) {
  return (
    <header className={cx("ui-card__header", className)}>
      <div className="ui-card__titles">
        <Heading className="ui-card__title">{title}</Heading>
        {subtitle && <p className="ui-card__subtitle">{subtitle}</p>}
      </div>
      {actions && <div className="ui-card__actions">{actions}</div>}
    </header>
  );
}

/** Corps de la carte. */
export function CardBody({ className, children }) {
  return <div className={cx("ui-card__body", className)}>{children}</div>;
}

/** Pied de carte, séparé par une ligne fine. */
export function CardFooter({ className, children }) {
  return <footer className={cx("ui-card__footer", className)}>{children}</footer>;
}

/**
 * Indicateur chiffré mis en avant dans une carte.
 * @param {{ value: React.ReactNode, unit?: string, label?: string, tone?: "data"|"prediction"|"text" }} props
 */
export function CardMetric({ value, unit, label, tone = "data" }) {
  return (
    <div className={cx("ui-card__metric", `ui-card__metric--${tone}`)}>
      <p className="ui-card__metric-value">
        <span className="num">{value}</span>
        {unit && <span className="ui-card__metric-unit">{unit}</span>}
      </p>
      {label && <p className="ui-card__metric-label">{label}</p>}
    </div>
  );
}
