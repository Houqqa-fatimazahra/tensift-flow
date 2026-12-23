import ResourceState from "../../components/ResourceState.jsx";
import { useBasinDaily, useSqlExtract } from "../../hooks/data.js";
import { Button, DataBadge, Panel, Stack, Stepper } from "../../ui";
import TransformStep from "./components/TransformStep.jsx";
import { useSqlPipeline } from "./hooks/useSqlPipeline.js";
import { useSqlPipelineSync } from "./hooks/useSqlPipelineSync.js";

const TITLE = "Traitement Spark SQL";

/** Rafraîchissement des agrégats Spark pendant que le module est à l'écran (le flux les écrit au fil des jours). */
const DAILY_POLL_MS = 5000;

/**
 * Module Spark SQL : visualisation pas à pas du nettoyage et des transformations.
 *   1. Fichiers bruts  2. Conversion des dates  3. Unpivot  4. Contrôles qualité  5. Agrégations
 *
 * @param {object} props
 * @param {object} [props.source] extrait brut et référentiel. Absent : chargés par le service SQL (GET /sql/extrait),
 *   avec les agrégats Spark par jour (GET /sql/bassin-jour) affichés à l'étape « Agrégations ».
 * @param {boolean} [props.active=true] le module pilote le rail seulement quand il est à l'écran
 */
export default function SparkSqlModule({ source, active = true }) {
  if (source) return <SparkSqlView source={source} active={active} />;
  return <ConnectedSparkSql active={active} />;
}

/**
 * Charge l'extrait, puis affiche le module. Les agrégats Spark (GET /sql/bassin-jour) sont suivis à part :
 * tant que le flux n'a rien écrit, les étapes sur l'extrait s'affichent et l'étape « Agrégations » attend.
 */
function ConnectedSparkSql({ active }) {
  const resource = useSqlExtract();
  const daily = useBasinDaily({ pollMs: active ? DAILY_POLL_MS : 0 });
  return (
    <ResourceState
      resources={[resource]}
      title={TITLE}
      isEmpty={(source) => source.rawRows.length === 0 || source.dams.length === 0}
      emptyMessage="Aucune ligne brute à transformer."
    >
      {(source) => <SparkSqlView source={source} daily={daily.data} sparkPending={!daily.data} active={active} />}
    </ResourceState>
  );
}

/** Module affiché, à partir d'un extrait (et éventuellement des agrégats Spark) déjà chargés. */
function SparkSqlView({ source, daily, sparkPending = false, active }) {
  // Extrait réel sans agrégats Spark encore écrits : l'étape « Agrégations » reste vide plutôt que calculée ici.
  const sparkRows = daily?.rows ?? (source.illustrative || !sparkPending ? undefined : []);
  const pipeline = useSqlPipeline(source, sparkRows);
  const { steps, index, step, isFirst, isLast, goTo, next, previous } = pipeline;
  const illustrative = source.illustrative || Boolean(daily?.illustrative);

  useSqlPipelineSync({ active, visitedAll: pipeline.visitedAll, illustrative });

  return (
    <Panel
      title={TITLE}
      subtitle={source.label}
      actions={illustrative && <DataBadge kind="illustrative" />}
      footer={
        <>
          <span>
            Barrages : {source.dams.map((dam) => `${dam.column} = ${dam.name}`).join(" · ")}
            {sparkPending && !source.illustrative && " · Agrégations : en attente des résultats du flux Spark"}
          </span>
          <span>
            Étape {index + 1} sur {steps.length}
          </span>
        </>
      }
    >
      <Stack gap={5}>
        <Stepper steps={steps} index={index} onSelect={goTo} label="Étapes du traitement Spark SQL" />

        <TransformStep step={step} />

        <Stack direction="row" justify="between" wrap gap={3}>
          <Button variant="ghost" onClick={previous} disabled={isFirst}>
            ← Étape précédente
          </Button>
          {isLast ? (
            <Button variant="secondary" onClick={() => goTo(0)}>
              Revoir depuis les fichiers bruts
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
