import { CodeBlock, DataTable, Stack, StatList } from "../../../ui";
import { formatInteger } from "../../../lib/format.js";
import FeatureCatalog from "./FeatureCatalog.jsx";
import ForecastFlow from "./ForecastFlow.jsx";
import MetricsPanel from "./MetricsPanel.jsx";
import PipelineStages from "./PipelineStages.jsx";
import TemporalSplit from "./TemporalSplit.jsx";
import "./MlStep.css";

/**
 * Contenu d'une étape du pipeline ML : explication et compteurs, visuel propre à l'étape, code PySpark.
 *
 * @param {object} props
 * @param {ReturnType<typeof import("../model/steps.js").buildMlSteps>[number]} props.step
 * @param {number} props.trainRatio part d'entraînement (étape « Validation temporelle »)
 * @param {(ratio: number) => void} props.onTrainRatioChange
 * @param {object} props.model état du modèle (adaptateur toModelStatus)
 * @param {object[]} props.predictions lignes de prévisions (adaptateur toPredictions)
 */
export default function MlStep({ step, trainRatio, onTrainRatioChange, model, predictions }) {
  return (
    <Stack gap={5}>
      <div className="ml-step__intro">
        <div>
          <h3 className="ml-step__title">{step.title}</h3>
          <p className="ml-step__summary">{step.summary}</p>
          <ul className="ml-step__points">
            {step.explanation.map((point) => (
              <li key={point}>{point}</li>
            ))}
          </ul>
        </div>

        <StatList
          layout="tiles"
          items={step.stats.map((stat) => {
            const numeric = typeof stat.value === "number";
            return { label: stat.label, value: numeric ? formatInteger(stat.value) : stat.value, numeric, tone: numeric ? "data" : "prediction" };
          })}
        />
      </div>

      {step.kind === "features" && <FeatureCatalog features={step.catalog} target={step.target} />}
      {step.kind === "pipeline" && <PipelineStages model={model} />}
      {step.kind === "split" && (
        <TemporalSplit
          split={step.split}
          calendarDays={step.calendarDays}
          ratio={trainRatio}
          onRatioChange={onTrainRatioChange}
        />
      )}
      {step.kind === "metrics" && <MetricsPanel model={model} />}
      {step.kind === "forecast" && <ForecastFlow model={model} predictions={predictions} />}

      {step.table && <DataTable key={step.id} {...step.table} />}

      <CodeBlock code={step.code} title="Code PySpark (extrait du backend)" />
    </Stack>
  );
}
