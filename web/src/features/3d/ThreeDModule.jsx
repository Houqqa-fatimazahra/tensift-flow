import { useMemo, useState } from "react";

import ResourceState from "../../components/ResourceState.jsx";
import { DataBadge, Grid, Panel, Stack } from "../../ui";
import SceneFacts from "./components/SceneFacts.jsx";
import SceneLegend from "./components/SceneLegend.jsx";
import SceneSwitcher from "./components/SceneSwitcher.jsx";
import SceneViewport from "./components/SceneViewport.jsx";
import { SCENE_DATA_HOOKS } from "./hooks/useSceneData.js";
import { getScene, SCENE_IDS } from "./scenes/index.js";
import "./ThreeDModule.css";

/**
 * Module 3D : trois scènes pédagogiques dessinées par un moteur maison (Canvas 2D + perspective).
 *
 * Indépendant des autres modules : il ne lit que la couche de données (services existants)
 * et ne pilote pas le rail du pipeline.
 *
 * @param {object} props
 * @param {"basin"|"tunnel"|"factory"} [props.scene] scène imposée. Absente : les trois, avec un sélecteur.
 * @param {object} [props.input] entrée de scène déjà prête (scenes/inputs.js). Absente : chargée par les services.
 * @param {boolean} [props.active=true] faux quand le module n'est pas à l'écran (l'animation s'arrête)
 */
export default function ThreeDModule({ scene, input, active = true }) {
  const [chosen, setChosen] = useState(SCENE_IDS[0]);
  const sceneId = scene ?? chosen;
  const switcher = scene ? null : <SceneSwitcher value={chosen} onChange={setChosen} />;

  if (input) return <ThreeDView sceneId={sceneId} input={input} active={active} switcher={switcher} />;
  // key : changer de scène remonte le chargement (chaque scène a ses propres ressources).
  return <ConnectedScene key={sceneId} sceneId={sceneId} active={active} switcher={switcher} />;
}

/** Charge les données de la scène via les services, avec les états uniformes. */
function ConnectedScene({ sceneId, active, switcher }) {
  const { resources, toInput, isEmpty, emptyMessage } = SCENE_DATA_HOOKS[sceneId]();
  const scene = getScene(sceneId);
  return (
    <Stack gap={3}>
      {switcher}
      <ResourceState resources={resources} title={scene.title} isEmpty={isEmpty} emptyMessage={emptyMessage}>
        {(...data) => <ThreeDView sceneId={sceneId} input={toInput(...data)} active={active} />}
      </ResourceState>
    </Stack>
  );
}

/** Scène affichée à partir d'une entrée prête. */
function ThreeDView({ sceneId, input, active, switcher = null }) {
  const scene = getScene(sceneId);
  const model = useMemo(() => scene.build(input), [scene, input]);
  const facts = scene.facts(model);

  return (
    <Stack gap={3}>
      {switcher}
      <Panel
        className="three-d"
        title={scene.title}
        subtitle={scene.question}
        actions={
          <div className="three-d__badges">
            <span className="three-d__badge-label">Mise en scène</span>
            <DataBadge kind="illustrative" />
            <span className="three-d__badge-label">Données</span>
            <DataBadge kind={input.kind} />
          </div>
        }
      >
        <Stack gap={5}>
          <SceneViewport scene={scene} model={model} active={active} />
          <Grid min={340} gap={5}>
            <SceneLegend items={scene.legend(model)} />
            <SceneFacts {...facts} />
          </Grid>
        </Stack>
      </Panel>
    </Stack>
  );
}
