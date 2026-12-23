import { NOT_SPECIFIED } from "../../../lib/format.js";
import { Button, DataBadge, Slider, Stack, StatList } from "../../../ui";
import { ADJUSTMENT_RANGE, THRESHOLD_RANGE } from "../model/contract.js";
import "./WhatIfPanel.css";

const signed = (value) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value)} pts`;

/**
 * Scénario « Et si ? » (Illustratif) : seuils modifiables et écart appliqué aux taux prévus.
 * Les seuils officiels restent affichés à côté : inconnus, ils valent « Non précisé ».
 *
 * @param {object} props
 * @param {{ watch: number, alert: number }} props.thresholds
 * @param {number} props.adjustment
 * @param {(key: "watch"|"alert", value: number) => void} props.onThresholdChange
 * @param {(value: number) => void} props.onAdjustmentChange
 * @param {() => void} props.onReset
 * @param {boolean} props.isModified
 * @param {{ watch: number|null, alert: number|null }} props.officialThresholds null = « Non précisé »
 */
export default function WhatIfPanel({
  thresholds,
  adjustment,
  onThresholdChange,
  onAdjustmentChange,
  onReset,
  isModified,
  officialThresholds,
}) {
  const official = (value) => (value === null ? NOT_SPECIFIED : `${value} %`);

  return (
    <Stack gap={5} className="what-if">
      <div className="what-if__head">
        <div>
          <h3 className="what-if__title">Et si ?</h3>
          <p className="what-if__intro">Modifiez les seuils pour voir comment la matrice et les recommandations changent.</p>
        </div>
        <DataBadge kind="illustrative" />
      </div>

      <StatList
        layout="grid"
        frame="dashed"
        items={[
          { label: "Seuil officiel de vigilance", value: official(officialThresholds.watch) },
          { label: "Seuil officiel d'alerte", value: official(officialThresholds.alert) },
        ]}
      />

      <Slider
        label="Seuil de vigilance (paramétrable)"
        tone="watch"
        value={thresholds.watch}
        min={THRESHOLD_RANGE.min}
        max={THRESHOLD_RANGE.max}
        step={THRESHOLD_RANGE.step}
        unit="%"
        hint="Sous ce taux, un barrage passe en vigilance."
        onChange={(value) => onThresholdChange("watch", value)}
      />
      <Slider
        label="Seuil d'alerte (paramétrable)"
        tone="alert"
        value={thresholds.alert}
        min={THRESHOLD_RANGE.min}
        max={THRESHOLD_RANGE.max}
        step={THRESHOLD_RANGE.step}
        unit="%"
        hint={`Sous ce taux, un barrage passe en alerte. Toujours au moins ${THRESHOLD_RANGE.minGap} points sous la vigilance.`}
        onChange={(value) => onThresholdChange("alert", value)}
      />
      <Slider
        label="Écart sur les taux prévus"
        tone="prediction"
        value={adjustment}
        min={ADJUSTMENT_RANGE.min}
        max={ADJUSTMENT_RANGE.max}
        step={ADJUSTMENT_RANGE.step}
        formatValue={signed}
        hint="Et si la réserve évoluait moins bien (−) ou mieux (+) que prévu ? S'applique aux seules colonnes prévues."
        onChange={onAdjustmentChange}
      />

      <Button variant="ghost" onClick={onReset} disabled={!isModified}>
        Revenir aux valeurs de départ
      </Button>
    </Stack>
  );
}
