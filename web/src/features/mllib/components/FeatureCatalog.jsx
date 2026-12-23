import { Badge, Card, CardBody, CardFooter, CardHeader, Grid } from "../../../ui";
import "./FeatureCatalog.css";

const KIND_LABELS = { direct: "Colonne directe", computed: "Calculée", encoded: "Encodée" };

/**
 * Catalogue des features : nom technique, rôle et transformation Spark, puis la cible à prédire.
 * @param {{ features: object[], target: object }} props
 */
export default function FeatureCatalog({ features, target }) {
  return (
    <Grid as="ul" min={230} gap={3}>
      {features.map((feature) => (
        <Card as="li" key={feature.id} variant="outline" padding="sm">
          <CardHeader
            title={<code className="feature-name">{feature.label}</code>}
            as="div"
            actions={
              <Badge variant="soft" dot={false}>
                {KIND_LABELS[feature.kind]}
              </Badge>
            }
          />
          <CardBody>{feature.description}</CardBody>
          <CardFooter>
            <code className="feature-spark">{feature.spark}</code>
          </CardFooter>
        </Card>
      ))}

      <Card as="li" variant="outline" padding="sm" accent="prediction">
        <CardHeader
          title={<code className="feature-name feature-name--target">{target.label}</code>}
          as="div"
          actions={
            <Badge tone="prediction" variant="soft" dot={false}>
              Cible
            </Badge>
          }
        />
        <CardBody>{target.description} Horizon réel : Non précisé.</CardBody>
      </Card>
    </Grid>
  );
}
