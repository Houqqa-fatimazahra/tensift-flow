import { cx, space } from "../cx.js";
import "./Layout.css";

/**
 * Primitives de mise en page. Elles portent l'espacement et le responsive,
 * pour que les écrans n'aient presque pas de CSS de positionnement.
 */

/**
 * Conteneur centré à largeur maximale.
 * @param {{ size?: "narrow"|"default"|"full", as?: string }} props
 */
export function Container({ size = "default", as: Tag = "div", className, children, ...rest }) {
  return (
    <Tag className={cx("ui-container", `ui-container--${size}`, className)} {...rest}>
      {children}
    </Tag>
  );
}

/**
 * Empile ses enfants en colonne (ou en ligne avec direction="row").
 * @param {object} props
 * @param {"column"|"row"} [props.direction="column"]
 * @param {number} [props.gap=4] pas d'espacement 0 à 8 (voir tokens.css)
 * @param {"start"|"center"|"end"|"stretch"|"baseline"} [props.align]
 * @param {"start"|"center"|"end"|"between"} [props.justify]
 * @param {boolean} [props.wrap] passe à la ligne si la place manque (direction="row")
 */
export function Stack({
  direction = "column",
  gap = 4,
  align,
  justify,
  wrap = false,
  as: Tag = "div",
  className,
  style,
  children,
  ...rest
}) {
  return (
    <Tag
      className={cx(
        "ui-stack",
        `ui-stack--${direction}`,
        align && `ui-stack--align-${align}`,
        justify && `ui-stack--justify-${justify}`,
        wrap && "ui-stack--wrap",
        className,
      )}
      style={{ "--stack-gap": space(gap), ...style }}
      {...rest}
    >
      {children}
    </Tag>
  );
}

/**
 * Grille fluide : autant de colonnes que la largeur le permet.
 * @param {object} props
 * @param {number} [props.min=220] largeur minimale d'une colonne en px
 * @param {number} [props.gap=4] pas d'espacement 0 à 8
 */
export function Grid({ min = 220, gap = 4, as: Tag = "div", className, style, children, ...rest }) {
  return (
    <Tag
      className={cx("ui-grid", className)}
      style={{ "--grid-min": `${min}px`, "--grid-gap": space(gap), ...style }}
      {...rest}
    >
      {children}
    </Tag>
  );
}

/**
 * Deux zones côte à côte (contenu principal + panneau latéral), empilées sous 900px.
 * @param {object} props
 * @param {React.ReactNode} [props.aside] contenu de la colonne latérale (null : pleine largeur)
 * @param {"left"|"right"} [props.asideSide="right"]
 * @param {number} [props.asideWidth=360] largeur de la colonne latérale en px
 * @param {number} [props.gap=5]
 */
export function Split({ aside, asideSide = "right", asideWidth = 360, gap = 5, className, children }) {
  // Sans colonne latérale, la zone principale prend toute la largeur.
  if (!aside) return <div className={cx("ui-split__main", className)}>{children}</div>;

  return (
    <div
      className={cx("ui-split", `ui-split--aside-${asideSide}`, className)}
      style={{ "--split-aside": `${asideWidth}px`, "--split-gap": space(gap) }}
    >
      <div className="ui-split__main">{children}</div>
      <aside className="ui-split__aside">{aside}</aside>
    </div>
  );
}

/**
 * Section de page avec en-tête (surtitre, titre, introduction).
 * Avec fullHeight, elle occupe au moins un écran : c'est le format d'un chapitre du Récit.
 *
 * @param {object} props
 * @param {React.ReactNode} [props.eyebrow] surtitre (ex. « Chapitre 2 · Streaming »)
 * @param {React.ReactNode} [props.title]
 * @param {React.ReactNode} [props.intro]
 * @param {React.ReactNode} [props.actions]
 * @param {1|2} [props.level=2] niveau du titre : 1 pour le titre principal d'une page (un seul par page)
 * @param {boolean} [props.fullHeight]
 * @param {string} [props.id] ancre de navigation
 */
export function Section({ eyebrow, title, intro, actions, level = 2, fullHeight = false, id, className, children }) {
  const titleId = id ? `${id}-title` : undefined;
  const Heading = level === 1 ? "h1" : "h2";
  return (
    <section
      id={id}
      className={cx("ui-section", fullHeight && "ui-section--full", className)}
      aria-labelledby={title ? titleId : undefined}
    >
      {(eyebrow || title || intro || actions) && (
        <header className="ui-section__header">
          {eyebrow && <p className="ui-section__eyebrow">{eyebrow}</p>}
          {title && (
            <Heading id={titleId} className="ui-section__title">
              {title}
            </Heading>
          )}
          {intro && <p className="ui-section__intro">{intro}</p>}
          {actions && <div className="ui-section__actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

/** Ligne de séparation fine. */
export function Divider({ className }) {
  return <hr className={cx("ui-divider", className)} />;
}
