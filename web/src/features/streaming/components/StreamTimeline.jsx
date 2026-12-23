import { memo, useMemo } from "react";

import { formatDay, formatMonth } from "../../../lib/format.js";
import "./StreamTimeline.css";

/**
 * Frise des journées du dataset, regroupées par mois.
 * Chaque case est une journée : traitée (pleine), en cours (lumineuse) ou à venir (vide).
 *
 * @param {{ days: { date: string }[], processed: number, current: number[] }} props
 *   processed : nombre de journées déjà traitées (depuis le début de la frise)
 *   current   : indices des journées du micro-batch en cours
 */
function StreamTimeline({ days, processed, current }) {
  // Regroupement par mois calculé une seule fois : la liste des jours ne change pas pendant la lecture.
  const months = useMemo(() => {
    const groups = [];
    days.forEach((day, index) => {
      const key = day.date.slice(0, 7);
      if (groups.at(-1)?.key !== key) groups.push({ key, label: formatMonth(day.date), items: [] });
      groups.at(-1).items.push({ ...day, index });
    });
    return groups;
  }, [days]);

  const currentSet = new Set(current);

  return (
    <figure className="stream-timeline">
      <div
        className="stream-timeline__months"
        role="img"
        aria-label={`Frise des journées : ${processed} traitées sur ${days.length}.`}
      >
        {months.map((month) => (
          <div key={month.key} className="stream-timeline__month">
            <div className="stream-timeline__days">
              {month.items.map((day) => {
                const state = currentSet.has(day.index) ? "current" : day.index < processed ? "done" : "pending";
                return (
                  <span
                    key={day.date}
                    className={`stream-timeline__day is-${state}`}
                    title={formatDay(day.date)}
                  />
                );
              })}
            </div>
            <span className="stream-timeline__label">{month.label}</span>
          </div>
        ))}
      </div>

      <figcaption className="stream-timeline__legend">
        <span className="stream-timeline__key is-done">Traitée</span>
        <span className="stream-timeline__key is-current">Micro-batch en cours</span>
        <span className="stream-timeline__key is-pending">À venir</span>
      </figcaption>
    </figure>
  );
}

export default memo(StreamTimeline);
