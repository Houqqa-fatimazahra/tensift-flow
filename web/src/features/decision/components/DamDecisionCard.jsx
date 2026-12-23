import { formatMm3, formatPercent } from "../../../lib/format.js";
import { Card, CardBody, CardHeader, DataBadge, LevelBadge, Stack, StatList } from "../../../ui";
import { RECOMMENDATIONS } from "../model/contract.js";
import "./DamDecisionCard.css";

/** Valeur chiffrée suivie du badge qui dit sa nature. */
const withBadge = (value, badge) => (
  <>
    <span className="num">{value}</span>
    {badge}
  </>
);

/**
 * Fiche détaillée d'un barrage : situation, prévision, niveau retenu et recommandations.
 * Chaque valeur porte le badge de sa nature (réel, prédiction ou illustratif).
 *
 * @param {{ dam: object|null, observedKind: string, forecastKind: string }} props
 */
export default function DamDecisionCard({ dam, observedKind, forecastKind }) {
  if (!dam) {
    return (
      <Card variant="outline">
        <CardHeader title="Fiche barrage" />
        <CardBody>Choisissez un barrage dans la matrice pour afficher sa fiche et ses recommandations.</CardBody>
      </Card>
    );
  }

  const recommendation = RECOMMENDATIONS[dam.worst];
  const reserve = (dam.current.rate / 100) * dam.capacite_mm3;

  return (
    <Card variant="default" accent={dam.worst} className="dam-decision">
      <CardHeader title={dam.name} subtitle="Fiche de décision" actions={<LevelBadge level={dam.worst} />} />

      <StatList
        items={[
          { label: "Capacité normale", value: withBadge(formatMm3(dam.capacite_mm3), <DataBadge kind={observedKind} />) },
          {
            label: "Taux aujourd'hui",
            value: withBadge(formatPercent(dam.current.rate), <LevelBadge level={dam.current.level} variant="outline" />),
          },
          { label: "Réserve estimée", value: withBadge(formatMm3(reserve), <DataBadge kind={observedKind} />) },
          { label: "Taux prévu le plus bas", value: withBadge(formatPercent(dam.minForecast), <DataBadge kind={forecastKind} />) },
          {
            label: "Premier franchissement de seuil",
            value: dam.firstCrossing ?? (dam.current.level === "normal" ? "Aucun sur l'horizon" : "Déjà sous un seuil"),
          },
        ]}
      />

      <Stack gap={2} className="dam-decision__reco">
        <p className="dam-decision__reco-title">Recommandation : {recommendation.title}</p>
        <ul>
          {recommendation.actions.map((action) => (
            <li key={action}>{action}</li>
          ))}
        </ul>
        <p className="dam-decision__reco-note">
          Recommandation type selon le niveau le plus critique de l'horizon, à valider par le gestionnaire de l'eau.
        </p>
      </Stack>
    </Card>
  );
}
