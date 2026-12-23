import { withAlpha, shade } from "./color.js";
import { faceNormal, project } from "./math3d.js";

/**
 * Rendu d'une image : les scènes déclarent des primitives (faces, lignes, points, étiquettes),
 * le moteur les projette, les trie du plus loin au plus proche (algorithme du peintre) et les dessine.
 *
 * Les étiquettes sont toujours dessinées en dernier, au-dessus de la géométrie,
 * et décalées verticalement quand elles se chevauchent.
 */

/** Direction de la lumière (en haut à gauche, devant) : sert à ombrer les faces. */
const LIGHT = (() => {
  const v = [-0.45, 0.8, -0.4];
  const n = Math.hypot(...v);
  return v.map((c) => c / n);
})();

/** Coefficient d'éclairage d'une face : 0,55 (face à l'ombre) → 1 (face à la lumière). */
export function lightFactor(points) {
  const n = faceNormal(points);
  return 0.55 + 0.45 * Math.abs(n[0] * LIGHT[0] + n[1] * LIGHT[1] + n[2] * LIGHT[2]);
}

const average = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;

/** En dessous de cette largeur (px), les étiquettes passent en version compacte (une ligne). */
export const NARROW_WIDTH = 560;

/**
 * Crée une image à remplir.
 * @param {CanvasRenderingContext2D} ctx
 * @param {{ width: number, height: number }} viewport taille en pixels CSS
 * @param {import("./math3d.js").Camera} camera
 * @param {object} palette voir palette.js
 */
export function createFrame(ctx, viewport, camera, palette) {
  const items = [];
  const labels = [];
  const overlays = [];
  const proj = (point) => project(point, camera, viewport);

  return {
    viewport,
    palette,
    project: proj,

    /**
     * Face pleine.
     * @param {number[][]} points sommets 3D
     * @param {{ fill?: string, stroke?: string, lineWidth?: number, alpha?: number, lit?: boolean, depthBias?: number }} style
     *   lit = ombrer selon l'orientation ; depthBias > 0 recule la face dans l'ordre de dessin
     */
    polygon(points, style) {
      const projected = points.map(proj);
      if (projected.some((p) => !p)) return;
      const fill = style.fill && style.lit ? shade(style.fill, lightFactor(points)) : style.fill;
      items.push({
        depth: average(projected.map((p) => p.depth)) + (style.depthBias ?? 0),
        draw: () => drawPolygon(ctx, projected, { ...style, fill }),
      });
    },

    /**
     * Ligne brisée. Chaque segment est trié séparément : une longue rivière passe ainsi
     * correctement devant ou derrière le relief. Les segments derrière la caméra sont ignorés.
     */
    line(points, style) {
      const projected = points.map(proj);
      for (let i = 1; i < projected.length; i += 1) {
        const a = projected[i - 1];
        const b = projected[i];
        if (!a || !b) continue;
        items.push({
          depth: (a.depth + b.depth) / 2 + (style.depthBias ?? 0),
          draw: () => drawLine(ctx, [a, b], style),
        });
      }
    },

    /** Point dont le rayon est donné en unités du monde (il rapetisse avec la distance). */
    dot(point, radius, style) {
      const p = proj(point);
      if (!p) return;
      items.push({
        depth: p.depth + (style.depthBias ?? 0),
        draw: () => drawDot(ctx, p, Math.max(1, radius * p.scale), style),
      });
    },

    /**
     * Étiquette accrochée à un point 3D, reliée à lui par un trait.
     * @param {string[]} lines la première ligne est en gras
     * @param {{ tone?: string, offset?: number, compact?: string[] }} [style]
     *   compact = version courte sur écran étroit (par défaut : la première ligne seule)
     */
    label(point, lines, style = {}) {
      const p = proj(point);
      if (!p) return;
      const narrow = viewport.width < NARROW_WIDTH;
      labels.push({ anchor: p, lines: narrow ? style.compact ?? [lines[0]] : lines, style });
    },

    /** Mention fixe (ex. ce qui est illustratif) : en haut à gauche, ou en bas sur écran étroit. */
    note(text) {
      const narrow = viewport.width < NARROW_WIDTH;
      overlays.push({ x: 12, y: narrow ? viewport.height - 30 : 12, lines: [text], style: {} });
    },

    /** Dessine tout ce qui a été déclaré. */
    flush() {
      items.sort((a, b) => b.depth - a.depth);
      for (const item of items) item.draw();
      drawLabels(ctx, labels, palette, viewport);
      for (const overlay of overlays) drawTextBlock(ctx, overlay.x, overlay.y, overlay.lines, overlay.style, palette);
      return items.length;
    },
  };
}

/* ───────── Dessin des primitives ───────── */

function tracePath(ctx, points, close) {
  ctx.beginPath();
  ctx.moveTo(points[0].x, points[0].y);
  for (let i = 1; i < points.length; i += 1) ctx.lineTo(points[i].x, points[i].y);
  if (close) ctx.closePath();
}

function drawPolygon(ctx, points, { fill, stroke, lineWidth = 1, alpha = 1 }) {
  tracePath(ctx, points, true);
  ctx.globalAlpha = alpha;
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lineWidth;
    ctx.stroke();
  }
  ctx.globalAlpha = 1;
}

function drawLine(ctx, points, { stroke, lineWidth = 1, alpha = 1, dash }) {
  tracePath(ctx, points, false);
  ctx.globalAlpha = alpha;
  ctx.strokeStyle = stroke;
  ctx.lineWidth = lineWidth;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  if (dash) ctx.setLineDash(dash);
  ctx.stroke();
  if (dash) ctx.setLineDash([]);
  ctx.globalAlpha = 1;
}

function drawDot(ctx, p, radius, { fill, alpha = 1, glow }) {
  ctx.globalAlpha = alpha;
  if (glow) {
    ctx.fillStyle = withAlpha(fill, 0.25);
    ctx.beginPath();
    ctx.arc(p.x, p.y, radius * 2.4, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = fill;
  ctx.beginPath();
  ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
  ctx.fill();
  ctx.globalAlpha = 1;
}

/* ───────── Étiquettes ───────── */

const LABEL_PAD_X = 8;
const LABEL_PAD_Y = 5;
const LINE_HEIGHT = 15;

function measureBlock(ctx, lines, palette) {
  let width = 0;
  lines.forEach((line, i) => {
    ctx.font = i === 0 ? `600 12px ${palette.fontBody}` : `400 11px ${palette.fontMono}`;
    width = Math.max(width, ctx.measureText(line).width);
  });
  return { width: width + LABEL_PAD_X * 2, height: lines.length * LINE_HEIGHT + LABEL_PAD_Y * 2 - 2 };
}

const overlaps = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

function drawLabels(ctx, labels, palette, viewport) {
  const placed = [];
  // Les plus proches d'abord : ils gardent leur place, les plus lointains se décalent.
  const ordered = [...labels].sort((a, b) => a.anchor.depth - b.anchor.depth);
  const boxes = [];

  for (const { anchor, lines, style } of ordered) {
    const { width, height } = measureBlock(ctx, lines, palette);
    // offset > 0 : étiquette au-dessus du point ; offset < 0 : en dessous.
    const offset = style.offset ?? 18;
    const below = offset < 0;
    let rect = {
      x: anchor.x - width / 2,
      y: anchor.y - offset - height,
      w: width,
      h: height,
    };
    if (below) rect.y = anchor.y + Math.max(8, -offset - height);
    rect.x = Math.min(viewport.width - width - 4, Math.max(4, rect.x));
    // En cas de chevauchement, on s'éloigne du point (vers le haut, ou vers le bas pour une étiquette basse).
    for (let tries = 0; tries < 5 && placed.some((other) => overlaps(rect, other)); tries += 1) {
      rect = { ...rect, y: rect.y + (below ? height + 4 : -height - 4) };
    }
    rect.y = Math.min(viewport.height - height - 4, Math.max(4, rect.y));
    // Plus de place au-dessus (bord du cadre) : on essaie sous le point.
    if (!below && placed.some((other) => overlaps(rect, other))) {
      rect = { ...rect, y: anchor.y + 12 };
      for (let tries = 0; tries < 5 && placed.some((other) => overlaps(rect, other)); tries += 1) {
        rect = { ...rect, y: rect.y + height + 4 };
      }
    }
    placed.push(rect);
    boxes.push({ rect, anchor, lines, style });
  }

  // Dessin du plus lointain au plus proche, pour que les plus proches restent lisibles.
  for (const { rect, anchor, lines, style } of boxes.reverse()) {
    const tone = style.tone ?? palette.lineStrong;
    ctx.strokeStyle = withAlpha(tone, 0.8);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(anchor.x, anchor.y);
    ctx.lineTo(anchor.x, rect.y > anchor.y ? rect.y : rect.y + rect.h);
    ctx.stroke();
    ctx.fillStyle = tone;
    ctx.beginPath();
    ctx.arc(anchor.x, anchor.y, 2.5, 0, Math.PI * 2);
    ctx.fill();
    drawTextBlock(ctx, rect.x, rect.y, lines, { ...style, boxed: true, width: rect.w, height: rect.h }, palette);
  }
}

/** Bloc de texte, encadré ou non. La première ligne sert de titre. */
function drawTextBlock(ctx, x, y, lines, style, palette) {
  const { width, height } = style.width ? style : measureBlock(ctx, lines, palette);
  if (style.boxed !== false) {
    ctx.fillStyle = palette.glass;
    ctx.strokeStyle = withAlpha(style.tone ?? palette.lineStrong, 0.9);
    ctx.lineWidth = 1;
    ctx.beginPath();
    roundRect(ctx, x, y, width, height, 6);
    ctx.fill();
    ctx.stroke();
  }
  ctx.textBaseline = "top";
  ctx.textAlign = "left";
  lines.forEach((line, i) => {
    ctx.font = i === 0 ? `600 12px ${palette.fontBody}` : `400 11px ${palette.fontMono}`;
    ctx.fillStyle = i === 0 ? palette.text : palette.muted;
    ctx.fillText(line, x + LABEL_PAD_X, y + LABEL_PAD_Y + i * LINE_HEIGHT);
  });
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}
