import { SegmentedControl } from "../../../ui";
import { SCENES } from "../scenes/index.js";

const OPTIONS = SCENES.map((scene) => ({ value: scene.id, label: scene.shortTitle }));

/** Choix de la scène affichée (quand le module montre les trois). */
export default function SceneSwitcher({ value, onChange }) {
  return <SegmentedControl options={OPTIONS} value={value} onChange={onChange} label="Scène 3D affichée" />;
}
