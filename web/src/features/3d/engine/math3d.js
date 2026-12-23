/**
 * Mathématiques 3D minimales du moteur : caméra orbitale et projection en perspective.
 *
 * Repère du monde : x vers l'est (droite), y vers le haut, z vers le fond de la scène.
 * La caméra tourne autour d'une cible (lacet = rotation horizontale, tangage = inclinaison vers le bas).
 * Un point est d'abord exprimé dans le repère de la caméra (toView), puis projeté sur l'écran (project).
 */

export const DEG = Math.PI / 180;

/** Distance minimale devant la caméra : un point plus proche n'est pas dessiné. */
export const NEAR = 0.5;

/** Limites de la caméra, communes aux trois scènes. */
export const CAMERA_LIMITS = { pitchMin: 8, pitchMax: 75, zoomMin: 0.6, zoomMax: 1.6 };

/**
 * @typedef {object} Camera
 * @property {number} yaw lacet en degrés (0 = face à la scène)
 * @property {number} pitch tangage en degrés (positif = vue plongeante)
 * @property {number} distance distance à la cible
 * @property {number} fov champ vertical en degrés
 * @property {[number, number, number]} target point visé
 */

/** Crée une caméra avec des valeurs par défaut. @returns {Camera} */
export function createCamera({ yaw = 0, pitch = 25, distance = 20, fov = 45, target = [0, 0, 0] } = {}) {
  return { yaw, pitch, distance, fov, target: [...target] };
}

/** Borne le tangage et le zoom d'une caméra par rapport à sa distance initiale. */
export function clampCamera(camera, baseDistance) {
  const { pitchMin, pitchMax, zoomMin, zoomMax } = CAMERA_LIMITS;
  return {
    ...camera,
    pitch: Math.min(pitchMax, Math.max(pitchMin, camera.pitch)),
    distance: Math.min(baseDistance / zoomMin, Math.max(baseDistance / zoomMax, camera.distance)),
  };
}

/**
 * Point du monde → repère de la caméra (la caméra regarde vers +z).
 * @param {[number, number, number]} point
 * @param {Camera} camera
 * @returns {[number, number, number]}
 */
export function toView(point, camera) {
  const x = point[0] - camera.target[0];
  const y = point[1] - camera.target[1];
  const z = point[2] - camera.target[2];

  // Lacet : rotation autour de l'axe vertical.
  const cy = Math.cos(camera.yaw * DEG);
  const sy = Math.sin(camera.yaw * DEG);
  const x1 = x * cy - z * sy;
  const z1 = x * sy + z * cy;

  // Tangage : la caméra s'élève et regarde vers le bas.
  // Un point au premier plan descend à l'écran, un point en hauteur se rapproche.
  const cp = Math.cos(camera.pitch * DEG);
  const sp = Math.sin(camera.pitch * DEG);
  const y2 = y * cp + z1 * sp;
  const z2 = -y * sp + z1 * cp;

  return [x1, y2, z2 + camera.distance];
}

/**
 * Projection en perspective sur un écran de taille donnée.
 * @returns {{ x: number, y: number, depth: number, scale: number } | null}
 *   scale = nombre de pixels pour une unité du monde à cette profondeur ; null si le point est derrière la caméra
 */
export function project(point, camera, viewport) {
  const view = toView(point, camera);
  if (view[2] < NEAR) return null;
  const focal = viewport.height / 2 / Math.tan((camera.fov * DEG) / 2);
  const scale = focal / view[2];
  return {
    x: viewport.width / 2 + view[0] * scale,
    y: viewport.height / 2 - view[1] * scale,
    depth: view[2],
    scale,
  };
}

/* ───────── Petits utilitaires vectoriels ───────── */

export const lerp = (a, b, t) => a + (b - a) * t;
export const lerp3 = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)];
export const clamp01 = (t) => Math.min(1, Math.max(0, t));
export const easeOutCubic = (t) => 1 - (1 - clamp01(t)) ** 3;
export const easeInOut = (t) => {
  const c = clamp01(t);
  return c < 0.5 ? 2 * c * c : 1 - (-2 * c + 2) ** 2 / 2;
};

/** Normale unitaire d'une face (à partir de ses trois premiers sommets). */
export function faceNormal(points) {
  const [a, b, c] = points;
  const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
  const v = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
  const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
  const length = Math.hypot(n[0], n[1], n[2]) || 1;
  return [n[0] / length, n[1] / length, n[2] / length];
}

/**
 * Point situé à la fraction t (0 → 1) de la longueur d'une ligne brisée.
 * @param {[number, number, number][]} path
 */
export function pointOnPath(path, t) {
  const lengths = [];
  let total = 0;
  for (let i = 1; i < path.length; i += 1) {
    const d = Math.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1], path[i][2] - path[i - 1][2]);
    lengths.push(d);
    total += d;
  }
  let remaining = clamp01(t) * total;
  for (let i = 0; i < lengths.length; i += 1) {
    if (remaining <= lengths[i] || i === lengths.length - 1) {
      return lerp3(path[i], path[i + 1], lengths[i] ? Math.min(1, remaining / lengths[i]) : 0);
    }
    remaining -= lengths[i];
  }
  return path[0];
}
