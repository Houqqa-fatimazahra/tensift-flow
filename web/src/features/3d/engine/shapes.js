/**
 * Géométrie de base : chaque fonction renvoie des faces (listes de sommets 3D) prêtes à dessiner.
 * Les volumes sont posés sur leur base (y = bas de l'objet), ce qui simplifie leur placement sur un sol.
 */

/**
 * Pavé droit posé sur sa base.
 * @param {[number, number, number]} base centre de la face inférieure
 * @param {[number, number, number]} size largeur (x), hauteur (y), profondeur (z)
 * @returns {{ top: number[][], sides: number[][][], bottom: number[][] }}
 */
export function box([cx, by, cz], [w, h, d]) {
  const x0 = cx - w / 2;
  const x1 = cx + w / 2;
  const z0 = cz - d / 2;
  const z1 = cz + d / 2;
  const y1 = by + h;
  return {
    bottom: [[x0, by, z0], [x1, by, z0], [x1, by, z1], [x0, by, z1]],
    top: [[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]],
    sides: [
      [[x0, by, z0], [x1, by, z0], [x1, y1, z0], [x0, y1, z0]],
      [[x1, by, z0], [x1, by, z1], [x1, y1, z1], [x1, y1, z0]],
      [[x1, by, z1], [x0, by, z1], [x0, y1, z1], [x1, y1, z1]],
      [[x0, by, z1], [x0, by, z0], [x0, y1, z0], [x0, y1, z1]],
    ],
  };
}

/** Points d'un cercle horizontal (plan y constant). */
export function circle([cx, y, cz], radius, segments = 12) {
  return Array.from({ length: segments }, (_, i) => {
    const a = (i / segments) * Math.PI * 2;
    return [cx + Math.cos(a) * radius, y, cz + Math.sin(a) * radius];
  });
}

/** Points d'un cercle vertical, perpendiculaire à l'axe z (anneaux d'un tunnel). */
export function ringZ([cx, cy, z], radius, segments = 8, rotation = Math.PI / 8) {
  return Array.from({ length: segments }, (_, i) => {
    const a = rotation + (i / segments) * Math.PI * 2;
    return [cx + Math.cos(a) * radius, cy + Math.sin(a) * radius, z];
  });
}

/**
 * Prisme vertical à base régulière (cylindre facetté) posé sur sa base.
 * @returns {{ top: number[][], sides: number[][][], bottom: number[][] }}
 */
export function prism(base, radius, height, segments = 12) {
  const bottom = circle(base, radius, segments);
  const top = bottom.map(([x, y, z]) => [x, y + height, z]);
  const sides = bottom.map((point, i) => {
    const next = (i + 1) % segments;
    return [point, bottom[next], top[next], top[i]];
  });
  return { bottom, top, sides };
}
