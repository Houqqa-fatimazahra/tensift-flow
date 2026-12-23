import ResourceState from "../../components/ResourceState.jsx";
import { useStreamSource } from "../../hooks/data.js";
import { DataBadge, Grid, Panel, Stack } from "../../ui";
import MicroBatchPanel from "./components/MicroBatchPanel.jsx";
import StreamPlayer from "./components/StreamPlayer.jsx";
import StreamStatusPanel from "./components/StreamStatusPanel.jsx";
import StreamTimeline from "./components/StreamTimeline.jsx";
import { useStreamPipelineSync } from "./hooks/useStreamPipelineSync.js";
import { useStreamingLive } from "./hooks/useStreamingLive.js";
import { useStreamingSimulation } from "./hooks/useStreamingSimulation.js";

const TITLE = "Simulation Spark Structured Streaming";
const LIVE_TITLE = "Spark Structured Streaming";

/**
 * Module Streaming : Spark Structured Streaming, réel ou simulé.
 *
 * Assemble le lecteur, la frise des journées, le micro-batch courant et l'état du flux,
 * et synchronise le rail du pipeline (Collecte → Streaming → Spark SQL).
 *   - source réelle (backend Spark) : le lecteur pilote le vrai flux par l'API (useStreamingLive) ;
 *   - source illustrative ou fournie en propriété : simulation pédagogique dans le navigateur.
 *
 * @param {object} props
 * @param {object} [props.source] journées à rejouer. Absent : chargées par le service streaming (GET /streaming/source).
 * @param {boolean} [props.active=true] le module pilote le rail seulement quand il est à l'écran
 */
export default function StreamingModule({ source, active = true }) {
  if (source) return <StreamingView source={source} active={active} />;
  return <ConnectedStreaming active={active} />;
}

/** Charge la source via la couche de données, puis affiche le module. */
function ConnectedStreaming({ active }) {
  const resource = useStreamSource();
  return (
    <ResourceState
      resources={[resource]}
      title={TITLE}
      isEmpty={(source) => source.days.length === 0}
      emptyMessage="Aucune journée à rejouer : le jeu de données ne contient aucun jour."
    >
      {(source) =>
        source.illustrative ? <StreamingView source={source} active={active} /> : <LiveStreamingView source={source} active={active} />
      }
    </ResourceState>
  );
}

/** Flux simulé, à partir d'une source déjà chargée. */
function StreamingView({ source, active }) {
  const { view, timeline, controls } = useStreamingSimulation(source, active);
  useStreamPipelineSync(view, source.illustrative, active);
  return <StreamingPanel title={TITLE} source={source} view={view} timeline={timeline} controls={controls} />;
}

/** Flux réel : état et commandes passent par l'API du backend Spark. */
function LiveStreamingView({ source, active }) {
  const { view, timeline, controls, status, error } = useStreamingLive(source, active);
  useStreamPipelineSync(view ?? { status: "idle", phaseIndex: null, speed: 1 }, false, active && Boolean(view));

  if (!view) {
    return (
      <ResourceState resources={[status]} title={LIVE_TITLE}>
        {() => null}
      </ResourceState>
    );
  }
  return (
    <StreamingPanel title={LIVE_TITLE} source={source} view={view} timeline={timeline} controls={controls} error={error} />
  );
}

/** Panneau du module (identique pour le flux réel et le flux simulé). */
function StreamingPanel({ title, source, view, timeline, controls, error = null }) {
  return (
    <Panel
      title={title}
      subtitle={source.label}
      actions={source.illustrative && <DataBadge kind="illustrative" />}
      footer={<span>{error ? `Erreur : ${error}` : source.note}</span>}
    >
      <Stack gap={5}>
        <StreamPlayer status={view.status} speed={view.speed} controls={controls} />
        <StreamTimeline days={source.days} processed={timeline.processed} current={timeline.current} />
        <Grid min={400} gap={4}>
          <MicroBatchPanel view={view} />
          <StreamStatusPanel view={view} />
        </Grid>
      </Stack>
    </Panel>
  );
}
