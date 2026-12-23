import { useId } from "react";

import { cx } from "../cx.js";
import "./Slider.css";

/**
 * Curseur de réglage (seuil, écart de scénario…), avec libellé et valeur affichée.
 *
 * @param {object} props
 * @param {string} props.label
 * @param {number} props.value
 * @param {number} props.min
 * @param {number} props.max
 * @param {number} [props.step=1]
 * @param {string} [props.unit] unité affichée après la valeur (ex. "%")
 * @param {(value: number) => string} [props.formatValue] affichage personnalisé de la valeur
 * @param {React.ReactNode} [props.hint] aide sous le curseur
 * @param {"data"|"watch"|"alert"|"prediction"} [props.tone="data"] couleur de la partie remplie
 * @param {(value: number) => void} props.onChange
 */
export default function Slider({
  label,
  value,
  min,
  max,
  step = 1,
  unit = "",
  formatValue,
  hint,
  tone = "data",
  onChange,
  className,
}) {
  const id = useId();
  const fill = ((value - min) / (max - min)) * 100;
  const display = formatValue ? formatValue(value) : `${value}${unit ? ` ${unit}` : ""}`;

  return (
    <div className={cx("ui-slider", `ui-slider--${tone}`, className)}>
      <div className="ui-slider__head">
        <label htmlFor={id} className="ui-slider__label">
          {label}
        </label>
        <output htmlFor={id} className="ui-slider__value num">
          {display}
        </output>
      </div>
      <input
        id={id}
        type="range"
        className="ui-slider__input"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        aria-valuetext={display}
        style={{ "--fill": `${fill}%` }}
      />
      {hint && <p className="ui-slider__hint">{hint}</p>}
    </div>
  );
}
