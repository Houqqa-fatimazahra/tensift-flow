import { Button, Card, CardBody, CardHeader, LevelBadge, Stack, StatList } from "../../ui";
import { formatPercent } from "../../lib/format.js";
import { TREND_LABELS } from "./consoleView.js";
import "./DamDetail.css";

/**
 * Détail d'un barrage : indicateurs et fiche action.
 * Rendu dans la colonne latérale (ordinateur) ou dans un Drawer (mobile).
 * @param {{ dam: object, thresholdOrigin: "official"|"scenario" }} props
 */
export default function DamDetail({ dam, thresholdOrigin }) {
  return (
    <Stack gap={5}>
      <StatList
        items={[
          { label: "Taux de remplissage", value: formatPercent(dam.fillRate), numeric: true },
          { label: "Tendance", value: TREND_LABELS[dam.trend] },
          { label: "Niveau de vigilance", value: <LevelBadge level={dam.level} /> },
        ]}
      />

      <Card variant="outline" accent={dam.level} padding="sm">
        <CardHeader title="Fiche action" subtitle={dam.recommendation.title} />
        <CardBody>
          <ul className="dam-detail__actions">
            {dam.recommendation.actions.map((action) => (
              <li key={action}>{action}</li>
            ))}
          </ul>
        </CardBody>
      </Card>

      <p className="text-muted">
        {thresholdOrigin === "official"
          ? "Niveau calculé avec les seuils officiels."
          : "Seuils officiels : Non précisé. Niveau calculé avec les seuils du scénario (paramétrables)."}
      </p>

      <Button variant="ghost" to="/#decision">
        Comment le niveau est calculé →
      </Button>
    </Stack>
  );
}

/** Message affiché tant qu'aucun barrage n'est sélectionné. */
export function DamDetailEmpty() {
  return (
    <p className="text-muted">
      Choisissez un barrage dans la vue du bassin pour afficher ses indicateurs et sa fiche action.
    </p>
  );
}
