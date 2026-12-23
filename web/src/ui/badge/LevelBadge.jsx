import Badge from "./Badge.jsx";

/** Niveaux de vigilance utilisés dans toute l'application. */
const LEVELS = {
  normal: { tone: "normal", label: "Normal" },
  watch: { tone: "watch", label: "Vigilance" },
  alert: { tone: "alert", label: "Alerte" },
};

/** @param {{ level: "normal" | "watch" | "alert", variant?: "outline" | "soft" }} props */
export default function LevelBadge({ level, variant = "soft" }) {
  const { tone, label } = LEVELS[level];
  return (
    <Badge tone={tone} variant={variant}>
      {label}
    </Badge>
  );
}
