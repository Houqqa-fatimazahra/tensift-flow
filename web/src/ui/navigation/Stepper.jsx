import { cx } from "../cx.js";
import "./Stepper.css";

/**
 * Étapes numérotées et cliquables, dans l'ordre d'exécution (traitement Spark SQL, pipeline MLlib…).
 * @param {{ steps: { id: string, title: string }[], index: number, onSelect: (index: number) => void, label: string }} props
 */
export default function Stepper({ steps, index, onSelect, label }) {
  return (
    <ol className="ui-stepper" aria-label={label} style={{ "--stepper-count": steps.length }}>
      {steps.map((step, i) => (
        <li key={step.id}>
          <button
            type="button"
            className={cx("ui-stepper__item", i < index && "is-done", i === index && "is-current")}
            aria-current={i === index ? "step" : undefined}
            onClick={() => onSelect(i)}
          >
            <span className="ui-stepper__number num">{i + 1}</span>
            <span className="ui-stepper__label">{step.title}</span>
          </button>
        </li>
      ))}
    </ol>
  );
}
