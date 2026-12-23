import { Card, CardFooter, CardHeader, CardMetric, LevelBadge } from "../../ui";
import { formatRate } from "../../lib/format.js";
import { TREND_LABELS } from "./consoleView.js";

/**
 * Tuile d'un barrage dans la vue du bassin. Cliquable : ouvre le détail.
 * @param {{ dam: object, selected: boolean, onSelect: (id: string) => void }} props
 */
export default function DamTile({ dam, selected, onSelect }) {
  return (
    <Card
      variant={selected ? "default" : "glass"}
      accent={dam.level}
      interactive
      onClick={() => onSelect(dam.id)}
      aria-pressed={selected}
      className={selected ? "is-selected" : undefined}
    >
      <CardHeader title={dam.name} actions={<LevelBadge level={dam.level} />} as="h3" />
      <CardMetric value={formatRate(dam.fillRate)} unit="%" label="Taux de remplissage" tone="text" />
      <CardFooter>Tendance : {TREND_LABELS[dam.trend]}</CardFooter>
    </Card>
  );
}
