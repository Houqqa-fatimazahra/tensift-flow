import { Card, CardBody, CardHeader, DataBadge, Grid, LevelBadge, Stack } from "../../../ui";
import { DATA_KINDS, LEVEL_INFO, LEVELS } from "../model/contract.js";
import "./DecisionLegend.css";

/**
 * Légende : les trois niveaux avec les seuils en vigueur dans le scénario,
 * et les trois natures de données avec celles réellement utilisées en ce moment.
 *
 * @param {{ thresholds: { watch: number, alert: number }, kindsInUse: string[] }} props
 */
export default function DecisionLegend({ thresholds, kindsInUse }) {
  const ranges = {
    normal: `≥ ${thresholds.watch} %`,
    watch: `${thresholds.alert} % à ${thresholds.watch} %`,
    alert: `< ${thresholds.alert} %`,
  };

  return (
    <Stack gap={4}>
      <Grid as="ul" min={200} gap={3}>
        {LEVELS.map((level) => (
          <Card as="li" key={level} variant="outline" padding="sm" accent={level}>
            <CardHeader title={<LevelBadge level={level} />} as="div" actions={<span className="legend-range num">{ranges[level]}</span>} />
            <CardBody>{LEVEL_INFO[level].rule} (seuils du scénario, paramétrables).</CardBody>
          </Card>
        ))}
      </Grid>

      <ul className="legend-kinds">
        {Object.entries(DATA_KINDS).map(([kind, description]) => (
          <li key={kind} className={kindsInUse.includes(kind) ? "is-used" : undefined}>
            <DataBadge kind={kind} />
            <span>{description}</span>
            <span className="legend-kinds__state">{kindsInUse.includes(kind) ? "Utilisé ici" : "Pas encore disponible"}</span>
          </li>
        ))}
      </ul>
    </Stack>
  );
}
