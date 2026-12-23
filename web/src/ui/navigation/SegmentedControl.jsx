import { cx } from "../cx.js";
import "./SegmentedControl.css";

/**
 * Choix exclusif entre quelques options courtes (vitesse, ratio, période…).
 *
 * @param {object} props
 * @param {{ value: any, label: string }[]} props.options
 * @param {any} props.value option sélectionnée
 * @param {(value: any) => void} props.onChange
 * @param {string} props.label nom du choix, lu par les lecteurs d'écran
 */
export default function SegmentedControl({ options, value, onChange, label, className }) {
  return (
    <div className={cx("ui-segmented", className)} role="radiogroup" aria-label={label}>
      {options.map((option) => (
        <button
          key={String(option.value)}
          type="button"
          role="radio"
          aria-checked={option.value === value}
          className={cx("ui-segmented__option", option.value === value && "is-selected")}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
