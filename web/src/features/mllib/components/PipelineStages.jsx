import { Card, CardBody, CardHeader, Grid, Stack } from "../../../ui";
import { MODEL_CANDIDATES } from "../model/contract.js";
import "./PipelineStages.css";

/** Étapes du Pipeline Spark ML, dans l'ordre d'exécution. */
const STAGES = [
  { id: "indexer", name: "StringIndexer", role: "barrage_id → numéro" },
  { id: "encoder", name: "OneHotEncoder", role: "numéro → barrage_vec" },
  { id: "assembler", name: "VectorAssembler", role: "features → un seul vecteur" },
  { id: "regressor", name: "Régresseur", role: "vecteur → réserve prévue", model: true },
];

/**
 * Pipeline Spark ML (fit puis transform) et modèles candidats.
 * Le modèle retenu n'est pas affiché tant qu'aucun entraînement réel n'a eu lieu.
 * @param {{ model: { chosenModel: string|null } }} props
 */
export default function PipelineStages({ model }) {
  return (
    <Stack gap={5}>
      <ol className="ml-pipeline" aria-label="Étapes du Pipeline Spark ML">
        {STAGES.map((stage) => (
          <li key={stage.id} className={stage.model ? "ml-pipeline__stage is-model" : "ml-pipeline__stage"}>
            <code className="ml-pipeline__name">{stage.model ? model.chosenModel ?? stage.name : stage.name}</code>
            <span className="ml-pipeline__role">{stage.role}</span>
            {stage.model && !model.chosenModel && <span className="ml-pipeline__note">Modèle : Non précisé</span>}
          </li>
        ))}
      </ol>

      <div>
        <h4 className="ml-subtitle">Modèles candidats</h4>
        <Grid as="ul" min={240} gap={3}>
          {MODEL_CANDIDATES.map((model) => (
            <Card as="li" key={model.id} variant="outline" padding="sm">
              <CardHeader title={<code className="ml-pipeline__name">{model.label}</code>} as="div" />
              <CardBody>
                <p>{model.strength}</p>
                <p className="ml-pipeline__limit">Limite : {model.limit}</p>
              </CardBody>
            </Card>
          ))}
        </Grid>
      </div>
    </Stack>
  );
}
