import { cx } from "../cx.js";
import "./Spinner.css";

/**
 * Indicateur de chargement circulaire. Hérite de la couleur du texte.
 * @param {{ size?: number, label?: string, className?: string }} props
 */
export default function Spinner({ size = 16, label = "Chargement", className }) {
  return (
    <span
      className={cx("ui-spinner", className)}
      style={{ width: size, height: size }}
      role="status"
      aria-label={label}
    />
  );
}
