import { useCallback, useEffect, useRef } from "react";

import { clampCamera, createCamera, createFrame, readPalette } from "../engine/index.js";

const ROTATE_STEP = 12; // degrés par appui sur ← / →
const ZOOM_STEP = 1.12;

/**
 * Anime une scène dans un <canvas> : taille adaptée à l'écran (et à la densité de pixels),
 * boucle d'animation, rotation de la caméra à la souris, au doigt (horizontal) et au clavier.
 *
 * L'animation s'arrête d'elle-même quand :
 *   - playing est faux (bouton Pause) ou active est faux (chapitre hors écran, onglet caché) ;
 *   - le canvas sort de l'écran ;
 *   - l'utilisateur demande moins de mouvement : la scène est alors figée sur scene.stillTime.
 * Une image est quand même redessinée à chaque changement (taille, caméra, données).
 *
 * @param {object} scene    définition de scène (scenes/*.js)
 * @param {object} model    modèle construit par scene.build
 * @param {{ playing: boolean, active: boolean, reducedMotion: boolean }} options
 */
export function useSceneCanvas(scene, model, { playing, active, reducedMotion }) {
  const canvasRef = useRef(null);
  const state = useRef({
    camera: createCamera(scene.camera),
    time: 0,
    visible: true,
    pending: 0,
    palette: null,
    size: { width: 0, height: 0 },
  });
  const flags = useRef({ playing, active, reducedMotion });
  flags.current = { playing, active, reducedMotion };

  const shouldAnimate = () => {
    const { playing: p, active: a, reducedMotion: r } = flags.current;
    return p && a && !r && state.current.visible;
  };

  /** Dessine une image. */
  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    const s = state.current;
    if (!canvas || !s.size.width) return;
    const ctx = canvas.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, s.size.width, s.size.height);

    const time = flags.current.reducedMotion ? scene.stillTime : s.time;
    // Les scènes sont cadrées en 16/9 ; sur un écran plus étroit, la caméra recule pour tout garder dans le cadre.
    const fit = Math.max(1, (16 / 9 / (s.size.width / s.size.height)) ** 0.55);
    const camera = {
      ...s.camera,
      distance: s.camera.distance * fit,
      yaw: s.camera.yaw + (flags.current.reducedMotion ? 0 : scene.orbit?.(time) ?? 0),
    };
    s.palette ??= readPalette(canvas);
    const frame = createFrame(ctx, s.size, camera, s.palette);
    scene.draw(frame, model, { time });
    frame.flush();
  }, [scene, model]);

  /** Demande une image ; la boucle continue tant que l'animation est permise. */
  const schedule = useCallback(() => {
    const s = state.current;
    if (s.pending) return;
    let last = performance.now();
    const tick = (now) => {
      s.pending = 0;
      if (shouldAnimate()) s.time += Math.min(now - last, 100) / 1000;
      last = now;
      draw();
      if (shouldAnimate()) s.pending = requestAnimationFrame(tick);
    };
    s.pending = requestAnimationFrame(tick);
  }, [draw]);

  // Nouvelle scène : caméra et temps reviennent au départ.
  useEffect(() => {
    state.current.camera = createCamera(scene.camera);
    state.current.time = 0;
  }, [scene]);

  // Toute modification d'état ou de données redessine (et relance la boucle si besoin).
  useEffect(() => {
    schedule();
  }, [schedule, playing, active, reducedMotion]);

  // Taille du canvas = taille affichée × densité de pixels
  useEffect(() => {
    const canvas = canvasRef.current;
    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      state.current.size = { width: rect.width, height: rect.height };
      canvas.width = Math.round(rect.width * dpr);
      canvas.height = Math.round(rect.height * dpr);
      schedule();
    };
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [schedule]);

  // Pause hors écran
  useEffect(() => {
    const canvas = canvasRef.current;
    const observer = new IntersectionObserver(([entry]) => {
      state.current.visible = entry.isIntersecting;
      if (entry.isIntersecting) schedule();
    });
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [schedule]);

  // Arrêt propre de la boucle au démontage (et remise à zéro : un remontage doit pouvoir la relancer)
  useEffect(
    () => () => {
      cancelAnimationFrame(state.current.pending);
      state.current.pending = 0;
    },
    [],
  );

  /* ───────── Caméra ───────── */

  const moveCamera = useCallback(
    (change) => {
      const s = state.current;
      s.camera = clampCamera(change(s.camera), scene.camera.distance);
      schedule();
    },
    [scene, schedule],
  );

  const rotate = useCallback((degrees) => moveCamera((c) => ({ ...c, yaw: c.yaw + degrees })), [moveCamera]);
  const zoom = useCallback((factor) => moveCamera((c) => ({ ...c, distance: c.distance / factor })), [moveCamera]);
  const resetView = useCallback(() => moveCamera(() => createCamera(scene.camera)), [moveCamera, scene]);

  // Glisser : horizontal = tourner autour, vertical = incliner (souris uniquement ; au doigt, la page défile).
  const drag = useRef(null);
  const onPointerDown = (event) => {
    drag.current = { x: event.clientX, y: event.clientY, mouse: event.pointerType === "mouse" };
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const onPointerMove = (event) => {
    if (!drag.current) return;
    const dx = event.clientX - drag.current.x;
    const dy = event.clientY - drag.current.y;
    drag.current.x = event.clientX;
    drag.current.y = event.clientY;
    moveCamera((c) => ({ ...c, yaw: c.yaw - dx * 0.35, pitch: drag.current.mouse ? c.pitch + dy * 0.25 : c.pitch }));
  };
  const onPointerUp = () => {
    drag.current = null;
  };

  // Clavier (canvas focalisé). Les flèches haut/bas restent au Récit (navigation entre chapitres).
  const onKeyDown = (event) => {
    const actions = {
      ArrowLeft: () => rotate(ROTATE_STEP),
      ArrowRight: () => rotate(-ROTATE_STEP),
      "+": () => zoom(ZOOM_STEP),
      "=": () => zoom(ZOOM_STEP),
      "-": () => zoom(1 / ZOOM_STEP),
    };
    const action = actions[event.key];
    if (!action) return;
    event.preventDefault();
    event.stopPropagation();
    action();
  };

  return {
    canvasRef,
    handlers: { onPointerDown, onPointerMove, onPointerUp, onPointerCancel: onPointerUp, onKeyDown },
    rotate,
    zoom,
    resetView,
  };
}
