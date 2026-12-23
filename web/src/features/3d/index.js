/**
 * Module 3D : point d'entrée public.
 *   <ThreeDModule />                     les trois scènes, avec sélecteur
 *   <ThreeDModule scene="factory" />     une scène imposée (chapitre du Récit, Console)
 */
export { default } from "./ThreeDModule.jsx";
export { default as ThreeDModule } from "./ThreeDModule.jsx";
export { SCENES, SCENE_IDS, getScene } from "./scenes/index.js";
export { toBasinInput, toTunnelInput, toFactoryInput } from "./scenes/inputs.js";
