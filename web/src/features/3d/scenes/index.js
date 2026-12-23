/**
 * Registre des scènes. Chaque scène est un objet pur :
 *   build(input) → modèle (géométrie calculée une fois)
 *   draw(frame, modèle, { time }) → déclare les primitives d'une image
 *   legend / facts / describe → textes de l'interface et alternative accessible
 */

import { basinScene } from "./basin.js";
import { factoryScene } from "./factory.js";
import { tunnelScene } from "./tunnel.js";

export const SCENES = [basinScene, tunnelScene, factoryScene];

export const SCENE_IDS = SCENES.map((scene) => scene.id);

export function getScene(id) {
  const scene = SCENES.find((s) => s.id === id);
  if (!scene) throw new Error(`Scène 3D inconnue : ${id}`);
  return scene;
}

export { toBasinInput, toFactoryInput, toTunnelInput, combineKinds } from "./inputs.js";
