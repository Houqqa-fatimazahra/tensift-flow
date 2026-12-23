import { Badge, Card, CardBody, CardHeader, Grid } from "../../../ui";

/** Couleur associée à ce que devient la ligne (écartée, complétée, signalée). */
const OUTCOME_STYLES = {
  removed: { tone: "neutral", accent: "none" },
  completed: { tone: "watch", accent: "watch" },
  flagged: { tone: "watch", accent: "watch" },
};

/**
 * Rapport des contrôles qualité : une carte par règle, avec le nombre de lignes concernées.
 * Une règle sans ligne concernée reste neutre.
 * @param {{ report: { rule: object, count: number }[] }} props
 */
export default function QualityReport({ report }) {
  return (
    <Grid as="ul" min={220} gap={3}>
      {report.map(({ rule, count }) => {
        const style = count > 0 ? OUTCOME_STYLES[rule.outcome] : { tone: "neutral", accent: "none" };
        return (
          <Card as="li" key={rule.id} variant="outline" padding="sm" accent={style.accent}>
            <CardHeader
              title={rule.label}
              actions={
                <Badge tone={style.tone} variant="soft" dot={false}>
                  {count} ligne{count > 1 ? "s" : ""}
                </Badge>
              }
            />
            <CardBody>
              {rule.description} <strong>{rule.action}</strong>
            </CardBody>
          </Card>
        );
      })}
    </Grid>
  );
}
