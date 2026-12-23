import { cx } from "../cx.js";
import "./Badge.css";

/**
 * Pastille d'étiquette.
 *
 * @param {object} props
 * @param {"neutral"|"data"|"prediction"|"normal"|"watch"|"alert"} [props.tone="neutral"]
 *   le ton porte un sens : data = réel, prediction = prédit, normal/watch/alert = vigilance
 * @param {"outline"|"soft"} [props.variant="outline"]
 * @param {boolean} [props.dot=true] point coloré avant le texte
 * @param {boolean} [props.dashed] bordure pointillée (convention pour la prédiction)
 */
export default function Badge({
  tone = "neutral",
  variant = "outline",
  dot = true,
  dashed = false,
  className,
  children,
  ...rest
}) {
  return (
    <span
      className={cx(
        "ui-badge",
        `ui-badge--${tone}`,
        `ui-badge--${variant}`,
        dot && "ui-badge--dot",
        dashed && "ui-badge--dashed",
        className,
      )}
      {...rest}
    >
      {children}
    </span>
  );
}
