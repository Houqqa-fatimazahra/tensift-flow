import { SegmentedControl, Stack } from "../../../ui";
import { formatRatio } from "../../../lib/format.js";
import { TRAIN_RATIOS } from "../model/contract.js";
import "./TemporalSplit.css";

const dayFormat = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const formatDay = (iso) => dayFormat.format(new Date(`${iso}T00:00:00Z`));

/**
 * Découpage temporel : une barre « passé → futur » coupée à une date.
 * La part d'entraînement est réglable pour montrer que la coupure reste toujours chronologique.
 *
 * @param {{ split: ReturnType<typeof import("../model/split.js").temporalSplit>, calendarDays: number, ratio: number, onRatioChange: (r: number) => void }} props
 */
export default function TemporalSplit({ split, calendarDays, ratio, onRatioChange }) {
  const { train, test, cutoff } = split;
  const trainShare = train ? train.days / calendarDays : 0;

  return (
    <Stack gap={4}>
      <Stack direction="row" justify="between" wrap gap={3}>
        <span className="text-muted">Part d'entraînement (paramètre proposé)</span>
        <SegmentedControl
          label="Part d'entraînement"
          value={ratio}
          onChange={onRatioChange}
          options={TRAIN_RATIOS.map((value) => ({ value, label: formatRatio(value) }))}
        />
      </Stack>

      <div className="ml-split" role="img" aria-label={`Entraînement : ${train?.days ?? 0} jours, test : ${test?.days ?? 0} jours, coupure le ${cutoff ? formatDay(cutoff) : "non définie"}.`}>
        <div className="ml-split__bar">
          <span className="ml-split__train" style={{ flexGrow: trainShare }} />
          <span className="ml-split__test" style={{ flexGrow: 1 - trainShare }} />
        </div>
        <div className="ml-split__axis">
          <span>Passé</span>
          <span>Futur →</span>
        </div>
      </div>

      <div className="ml-split__legend">
        {train && (
          <div className="ml-split__period is-train">
            <span className="ml-split__name">Entraînement</span>
            <span>
              {formatDay(train.first)} → {formatDay(train.last)}
            </span>
            <span className="num">{train.days} jours</span>
          </div>
        )}
        {cutoff && (
          <div className="ml-split__period is-cutoff">
            <span className="ml-split__name">Coupure</span>
            <span>{formatDay(cutoff)}</span>
          </div>
        )}
        {test && (
          <div className="ml-split__period is-test">
            <span className="ml-split__name">Test</span>
            <span>
              {formatDay(test.first)} → {formatDay(test.last)}
            </span>
            <span className="num">{test.days} jours</span>
          </div>
        )}
      </div>
    </Stack>
  );
}
