/**
 * Lecture de l'enveloppe commune { data, meta }.
 * Chaque adaptateur en tire la nature des données, qui pilote les badges Réel / Prédiction / Illustratif.
 */
export function readMeta(meta) {
  return {
    source: meta.source, // "spark" | "mock"
    kind: meta.kind, // "real" | "prediction" | "illustrative"
    illustrative: meta.kind === "illustrative",
    generatedAt: meta.generated_at ?? null,
  };
}
