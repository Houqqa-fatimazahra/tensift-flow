import ResourceState from "../../components/ResourceState.jsx";
import { useMlInput, useModelStatus, usePredictions } from "../../hooks/data.js";
import { Badge, Button, DataBadge, Panel, Stack, Stepper } from "../../ui";
import MlStep from "./components/MlStep.jsx";
import { useMlPipeline } from "./hooks/useMlPipeline.js";
import { useMlPipelineSync } from "./hooks/useMlPipelineSync.js";

const TITLE = "Pipeline Spark MLlib";

/**
 * Module MLlib : le pipeline Machine Learning expliqué pas à pas.
 *   1. Données d'entrée  2. Features  3. Entraînement  4. Validation temporelle  5. Métriques  6. Prévisions
 *
 * Aucun résultat n'est inventé : modèle retenu, horizon, métriques et prévisions viennent du service MLlib
 * (GET /mllib/modele, GET /mllib/previsions) et restent « Non précisé » tant que le modèle n'est pas entraîné.
 *
 * @param {object} props
 * @param {{ input: object, model: object, predictions: object[] }} [props.data]
 *   données déjà chargées. Absent : chargées par les services (table propre, calendrier, modèle, prévisions).
 * @param {boolean} [props.active=true] le module pilote le rail seulement quand il est à l'écran
 */
export default function MLlibModule({ data, active = true }) {
  if (data) return <MLlibView {...data} active={active} />;
  return <ConnectedMLlib active={active} />;
}

/** Charge l'entrée, l'état du modèle et les prévisions via la couche de données. */
function ConnectedMLlib({ active }) {
  const input = useMlInput();
  const model = useModelStatus();
  const predictions = usePredictions();

  return (
    <ResourceState
      resources={[input, model, predictions]}
      title={TITLE}
      isEmpty={(inputData) => inputData.cleanRows.length === 0}
      emptyMessage="La table propre est vide : aucune ligne ne peut servir à construire les features."
    >
      {(inputData, modelData, predictionData) => (
        <MLlibView input={inputData} model={modelData} predictions={predictionData.rows} active={active} />
      )}
    </ResourceState>
  );
}

/** Module affiché, à partir de données déjà chargées. */
function MLlibView({ input, model, predictions, active }) {
  const pipeline = useMlPipeline(input, model, predictions.length);
  const { steps, index, step, isFirst, isLast, goTo, next, previous } = pipeline;
  const illustrative = input.illustrative || model.illustrative;

  useMlPipelineSync({ active, visitedAll: pipeline.visitedAll, illustrative });

  return (
    <Panel
      title={TITLE}
      subtitle={input.label}
      actions={
        <>
          <Badge tone={model.trained ? "data" : "prediction"} variant="soft" dashed={!model.trained}>
            {model.trained ? "Modèle entraîné" : "Modèle non entraîné"}
          </Badge>
          {illustrative && <DataBadge kind="illustrative" />}
        </>
      }
      footer={
        <>
          <span>Métriques et prévisions affichées uniquement après un entraînement réel.</span>
          <span>
            Étape {index + 1} sur {steps.length}
          </span>
        </>
      }
    >
      <Stack gap={5}>
        <Stepper steps={steps} index={index} onSelect={goTo} label="Étapes du pipeline Machine Learning" />

        <MlStep
          step={step}
          trainRatio={pipeline.trainRatio}
          onTrainRatioChange={pipeline.setTrainRatio}
          model={model}
          predictions={predictions}
        />

        <Stack direction="row" justify="between" wrap gap={3}>
          <Button variant="ghost" onClick={previous} disabled={isFirst}>
            ← Étape précédente
          </Button>
          {isLast ? (
            <Button variant="secondary" onClick={() => goTo(0)}>
              Revoir depuis les données d'entrée
            </Button>
          ) : (
            <Button variant="primary" onClick={next}>
              {steps[index + 1].title} →
            </Button>
          )}
        </Stack>
      </Stack>
    </Panel>
  );
}
