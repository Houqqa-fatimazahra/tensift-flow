import { useNavigate } from "react-router-dom";

import { PIPELINE_STEPS, STEP_STATUS_LABELS } from "../app/pipeline.js";
import { usePipelineState } from "../app/PipelineContext.jsx";
import { Badge, cx } from "../ui";
import "./PipelineRail.css";

/**
 * Rail du pipeline, visible sur tous les écrans.
 * Un clic sur une étape ouvre le chapitre correspondant du Récit.
 * - Récit : l'étape du chapitre lu est mise en avant.
 * - Console : chaque étape affiche son état (voyant).
 */
export default function PipelineRail() {
  const navigate = useNavigate();
  const { activeStep, statuses, illustrative } = usePipelineState();

  return (
    <nav className="rail" aria-label="Étapes du pipeline Big Data">
      {illustrative && (
        <Badge className="rail__flag" variant="soft">
          Illustratif
        </Badge>
      )}

      <ol className="rail__steps">
        {PIPELINE_STEPS.map((step, index) => {
          const status = statuses?.[step.id];
          const isActive = activeStep === step.id;
          const statusLabel = status ? STEP_STATUS_LABELS[status] : null;

          return (
            <li key={step.id} className="rail__item">
              {index > 0 && <span className="rail__link" aria-hidden="true" />}
              <button
                type="button"
                className={cx("rail__step", isActive && "is-active", status && `status-${status}`)}
                onClick={() => navigate(`/#${step.id}`)}
                aria-current={isActive ? "step" : undefined}
                title={`${step.label} : ${step.short}${statusLabel ? ` (${statusLabel})` : ""}`}
              >
                <span className="rail__dot" aria-hidden="true" />
                <span className="rail__label">{step.label}</span>
                {statusLabel && <span className="sr-only">{statusLabel}</span>}
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
