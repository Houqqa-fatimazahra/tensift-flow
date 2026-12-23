import { Button, PauseIcon, PlayIcon, RestartIcon, StopIcon } from "../../../ui";
import { SPEEDS, STREAM_STATUS } from "../model/constants.js";
import "./StreamPlayer.css";

/**
 * Commandes du flux : lecture / pause / reprise, arrêt, rejouer, vitesse.
 * Composant d'affichage : il ne connaît que l'état reçu et les commandes à appeler.
 *
 * @param {{ status: string, speed: number, controls: ReturnType<typeof import("../hooks/useStreamingSimulation.js").useStreamingSimulation>["controls"] }} props
 */
export default function StreamPlayer({ status, speed, controls }) {
  const isPlaying = status === STREAM_STATUS.PLAYING;
  const isPaused = status === STREAM_STATUS.PAUSED;
  const isFinished = status === STREAM_STATUS.FINISHED;
  const canStop = isPlaying || isPaused;

  // Le bouton principal change de rôle selon l'état du flux.
  let primary;
  if (isPlaying) primary = { label: "Pause", icon: <PauseIcon />, onClick: controls.pause };
  else if (isPaused) primary = { label: "Reprendre", icon: <PlayIcon />, onClick: controls.resume };
  else if (status === STREAM_STATUS.STOPPED)
    primary = { label: "Relancer", icon: <PlayIcon />, onClick: controls.play, hint: "Reprend au dernier micro-batch terminé" };
  else primary = { label: "Lecture", icon: <PlayIcon />, onClick: controls.play };

  return (
    <div className="stream-player" role="group" aria-label="Lecteur du flux">
      <div className="stream-player__transport">
        <Button
          variant="primary"
          icon={primary.icon}
          onClick={primary.onClick}
          disabled={isFinished}
          title={primary.hint}
          className="stream-player__main"
        >
          {primary.label}
        </Button>
        <Button icon={<StopIcon />} onClick={controls.stop} disabled={!canStop}>
          Stop
        </Button>
        <Button
          variant="ghost"
          icon={<RestartIcon />}
          onClick={controls.restart}
          disabled={status === STREAM_STATUS.IDLE}
        >
          Rejouer depuis le début
        </Button>
      </div>

      <div className="stream-player__speed" role="radiogroup" aria-label="Vitesse de lecture">
        {SPEEDS.map((value) => (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={speed === value}
            className={`stream-player__speed-option${speed === value ? " is-selected" : ""}`}
            onClick={() => controls.setSpeed(value)}
          >
            x{value}
          </button>
        ))}
      </div>
    </div>
  );
}
