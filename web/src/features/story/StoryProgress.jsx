import { cx } from "../../ui";
import "./StoryProgress.css";

/**
 * Barre de progression du Récit : un segment par chapitre, sous la barre supérieure.
 * Un clic sur un segment amène au chapitre.
 *
 * @param {{ chapters: { id: string, number: number, title: string }[], activeId: string|null, onSelect: (id: string) => void }} props
 */
export default function StoryProgress({ chapters, activeId, onSelect }) {
  const activeIndex = chapters.findIndex((chapter) => chapter.id === activeId);

  return (
    <nav className="story-progress" aria-label="Chapitres du récit">
      {chapters.map((chapter, index) => (
        <button
          key={chapter.id}
          type="button"
          className={cx(
            "story-progress__segment",
            index < activeIndex && "is-read",
            index === activeIndex && "is-current",
          )}
          onClick={() => onSelect(chapter.id)}
          aria-current={index === activeIndex ? "true" : undefined}
          aria-label={`Chapitre ${chapter.number} : ${chapter.title}`}
          title={`${chapter.number} · ${chapter.title}`}
        />
      ))}
    </nav>
  );
}
