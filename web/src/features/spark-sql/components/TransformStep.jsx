import { CodeBlock, DataTable, Stack, StatList } from "../../../ui";
import { formatInteger } from "../../../lib/format.js";
import QualityReport from "./QualityReport.jsx";
import "./TransformStep.css";

/**
 * Contenu d'une étape : explication et compteurs, tables avant / après, rapport qualité, requête.
 * La clé `step.id` sur les tableaux rejoue l'animation des cellules transformées à chaque changement d'étape.
 *
 * @param {{ step: ReturnType<typeof import("../model/steps.js").buildSteps>[number] }} props
 */
export default function TransformStep({ step }) {
  return (
    <Stack gap={5}>
      <div className="sql-step__intro">
        <div>
          <h3 className="sql-step__title">{step.title}</h3>
          <p className="sql-step__summary">{step.summary}</p>
          <ul className="sql-step__points">
            {step.explanation.map((point) => (
              <li key={point}>{point}</li>
            ))}
          </ul>
        </div>

        <StatList layout="tiles" items={step.stats.map((stat) => ({ label: stat.label, value: formatInteger(stat.value), numeric: true, tone: "data" }))} />
      </div>

      {step.report && <QualityReport report={step.report} />}

      <div className={step.before ? "sql-step__tables" : undefined}>
        {step.before && (
          <>
            <DataTable key={`${step.id}-before`} {...step.before} />
            <span className="sql-step__arrow" aria-hidden="true">
              →
            </span>
          </>
        )}
        <DataTable key={`${step.id}-after`} {...step.after} />
      </div>

      <CodeBlock code={step.sql} title="Requête Spark SQL (version pédagogique)" />
    </Stack>
  );
}
