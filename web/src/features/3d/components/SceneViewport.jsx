import { useState } from "react";

import { useMediaQuery } from "../../../lib/useMediaQuery.js";
import { Button, Kbd, PauseIcon, PlayIcon } from "../../../ui";
import { useSceneCanvas } from "../hooks/useSceneCanvas.js";
import "./SceneViewport.css";

const RotateLeftIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
    <path d="M4 4v6h6" />
    <path d="M5.5 15a7 7 0 1 0 1.6-7.3L4 10" />
  </svg>
);
const RotateRightIcon = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
    <path d="M20 4v6h-6" />
    <path d="M18.5 15a7 7 0 1 1-1.6-7.3L20 10" />
  </svg>
);

/**
 * Zone de rendu d'une scène : canvas interactif et commandes (lecture, rotation, recentrage).
 * Le canvas est une image pour les lecteurs d'écran ; sa description vient de scene.describe.
 *
 * @param {object} props
 * @param {object} props.scene définition de scène
 * @param {object} props.model modèle construit par scene.build
 * @param {boolean} props.active faux quand la scène n'est pas à l'écran : l'animation s'arrête
 */
export default function SceneViewport({ scene, model, active }) {
  const reducedMotion = useMediaQuery("(prefers-reduced-motion: reduce)");
  const [playing, setPlaying] = useState(true);
  const { canvasRef, handlers, rotate, resetView } = useSceneCanvas(scene, model, { playing, active, reducedMotion });
  const animated = !reducedMotion;

  return (
    <div className="scene-viewport">
      <canvas
        ref={canvasRef}
        className="scene-viewport__canvas"
        role="img"
        aria-roledescription="scène 3D interactive"
        aria-label={scene.describe(model)}
        tabIndex={0}
        {...handlers}
      />

      <div className="scene-viewport__controls">
        {animated && (
          <Button
            size="sm"
            variant="ghost"
            iconOnly
            icon={playing ? <PauseIcon /> : <PlayIcon />}
            aria-label={playing ? "Mettre l'animation en pause" : "Reprendre l'animation"}
            aria-pressed={!playing}
            onClick={() => setPlaying((value) => !value)}
          />
        )}
        <Button size="sm" variant="ghost" iconOnly icon={<RotateLeftIcon />} aria-label="Tourner vers la gauche" onClick={() => rotate(15)} />
        <Button size="sm" variant="ghost" iconOnly icon={<RotateRightIcon />} aria-label="Tourner vers la droite" onClick={() => rotate(-15)} />
        <Button size="sm" variant="ghost" onClick={resetView}>
          Recentrer
        </Button>
      </div>

      <p className="scene-viewport__hint">
        Glisser pour tourner · <Kbd>←</Kbd> <Kbd>→</Kbd> tourner · <Kbd>+</Kbd> <Kbd>−</Kbd> zoom
        {!animated && " · Animation figée (préférence « réduire les animations »)"}
      </p>
    </div>
  );
}
