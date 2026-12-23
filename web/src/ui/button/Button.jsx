import { forwardRef } from "react";
import { Link } from "react-router-dom";

import Spinner from "../feedback/Spinner.jsx";
import { cx } from "../cx.js";
import "./Button.css";

/**
 * Bouton du design system. Selon les props, il rend :
 *   - un <Link> interne si `to` est fourni,
 *   - un <a> externe si `href` est fourni,
 *   - un <button> sinon.
 *
 * @param {object} props
 * @param {"primary"|"secondary"|"ghost"|"danger"} [props.variant="secondary"]
 * @param {"sm"|"md"|"lg"} [props.size="md"]
 * @param {React.ReactNode} [props.icon] icône (SVG) affichée avant le texte
 * @param {React.ReactNode} [props.iconAfter] icône affichée après le texte
 * @param {boolean} [props.iconOnly] bouton carré sans texte visible : `aria-label` obligatoire
 * @param {boolean} [props.loading] affiche un indicateur et désactive le bouton
 * @param {boolean} [props.fullWidth]
 */
const Button = forwardRef(function Button(
  {
    variant = "secondary",
    size = "md",
    icon,
    iconAfter,
    iconOnly = false,
    loading = false,
    fullWidth = false,
    disabled,
    to,
    href,
    type = "button",
    className,
    children,
    ...rest
  },
  ref,
) {
  const classes = cx(
    "ui-btn",
    `ui-btn--${variant}`,
    `ui-btn--${size}`,
    iconOnly && "ui-btn--icon-only",
    fullWidth && "ui-btn--full",
    loading && "is-loading",
    className,
  );

  const content = (
    <>
      {loading ? <Spinner size={size === "sm" ? 12 : 16} /> : icon}
      {!iconOnly && <span className="ui-btn__label">{children}</span>}
      {!loading && iconAfter}
    </>
  );

  const isDisabled = disabled || loading;

  if (to) {
    return (
      <Link ref={ref} to={to} className={classes} aria-disabled={isDisabled || undefined} {...rest}>
        {content}
      </Link>
    );
  }

  if (href) {
    return (
      <a ref={ref} href={href} className={classes} target="_blank" rel="noreferrer" {...rest}>
        {content}
      </a>
    );
  }

  return (
    <button ref={ref} type={type} className={classes} disabled={isDisabled} {...rest}>
      {content}
    </button>
  );
});

export default Button;
