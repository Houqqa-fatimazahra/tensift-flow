import { Badge, Card, CardBody, CardFooter, CardHeader, Grid, Stack } from "../../../ui";
import { BASELINE, METRICS } from "../model/contract.js";
import { formatNumber } from "../../../lib/format.js";
import "./MetricsPanel.css";

const show = (value) => formatNumber(value, "upTo3");

/**
 * Métriques d'évaluation : définition, formule, lecture, et valeur (Non précisé sans entraînement réel).
 * Le tableau final compare le modèle à la référence naïve.
 * @param {{ model: { metrics: Record<string, number|null>, baseline: Record<string, number|null> } }} props
 */
export default function MetricsPanel({ model }) {
  return (
    <Stack gap={5}>
      <Grid as="ul" min={240} gap={3}>
        {METRICS.map((metric) => (
          <Card as="li" key={metric.id} variant="outline" padding="sm" accent="prediction">
            <CardHeader
              title={metric.label}
              subtitle={metric.name}
              actions={
                <Badge tone="prediction" variant="soft" dashed dot={false}>
                  {show(model.metrics[metric.id])}
                </Badge>
              }
            />
            <CardBody>
              <code className="ml-metric__formula">{metric.formula}</code>
              <p className="ml-metric__reading">{metric.reading}</p>
            </CardBody>
            <CardFooter>Calculée sur la période de test uniquement</CardFooter>
          </Card>
        ))}
      </Grid>

      <div className="ml-metric__compare" role="table" aria-label="Comparaison avec la référence naïve">
        <div role="row" className="ml-metric__row ml-metric__row--head">
          <span role="columnheader">Modèle</span>
          {METRICS.map((metric) => (
            <span key={metric.id} role="columnheader">
              {metric.label}
            </span>
          ))}
        </div>
        <div role="row" className="ml-metric__row">
          <span role="cell">Modèle entraîné</span>
          {METRICS.map((metric) => (
            <span key={metric.id} role="cell" className="ml-metric__na">
              {show(model.metrics[metric.id])}
            </span>
          ))}
        </div>
        <div role="row" className="ml-metric__row">
          <span role="cell">
            {BASELINE.label}
            <small>{BASELINE.rule}</small>
          </span>
          {METRICS.map((metric) => (
            <span key={metric.id} role="cell" className="ml-metric__na">
              {show(model.baseline[metric.id])}
            </span>
          ))}
        </div>
      </div>
    </Stack>
  );
}
