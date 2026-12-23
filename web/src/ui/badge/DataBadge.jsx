import Badge from "./Badge.jsx";

/**
 * Nature de l'information affichée. Règle du projet : chaque visuel porte l'un de ces badges.
 */
const KINDS = {
  real: { tone: "data", label: "Donnée réelle", title: "Issue des fichiers officiels data.gov.ma" },
  prediction: {
    tone: "prediction",
    label: "Prédiction",
    title: "Calculée par le modèle Spark MLlib",
    dashed: true,
  },
  illustrative: {
    tone: "neutral",
    label: "Illustratif",
    title: "Mise en scène, pas un résultat du projet",
  },
};

/** @param {{ kind: "real" | "prediction" | "illustrative" }} props */
export default function DataBadge({ kind }) {
  const { label, ...badgeProps } = KINDS[kind];
  return <Badge {...badgeProps}>{label}</Badge>;
}
