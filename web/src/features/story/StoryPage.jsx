import { useCallback, useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { usePipelineDisplay } from "../../app/PipelineContext.jsx";
import { useActiveSection } from "../../lib/useActiveSection.js";
import { Container } from "../../ui";
import Chapter from "./Chapter.jsx";
import StoryProgress from "./StoryProgress.jsx";
import { CHAPTERS } from "./chapters.js";
import { StreamingModule } from "../streaming";
import { SparkSqlModule } from "../spark-sql";
import { MLlibModule } from "../mllib";
import { DecisionModule } from "../decision";

const CHAPTER_IDS = CHAPTERS.map((chapter) => chapter.id);

/** Modules interactifs affichés dans les chapitres (clé = champ `stage` du chapitre). */
const STAGES = {
  streaming: StreamingModule,
  sql: SparkSqlModule,
  mllib: MLlibModule,
  decision: DecisionModule,
};

/**
 * Mode Récit : le voyage de la donnée en 7 chapitres.
 *
 * Navigation :
 *   - défilement libre ou boutons de fin de chapitre ;
 *   - barre de progression et rail du pipeline (ancres #collecte, #streaming…) ;
 *   - clavier : flèches haut/bas ou J/K pour chapitre précédent/suivant, chiffres 0 à 6 pour y aller.
 */
export default function StoryPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const activeId = useActiveSection(CHAPTER_IDS);

  const activeChapter = CHAPTERS.find((chapter) => chapter.id === activeId);
  usePipelineDisplay({ activeStep: activeChapter?.step ?? null });

  const goTo = useCallback(
    (id) => navigate(`/#${id}`, { replace: location.hash !== "" }),
    [navigate, location.hash],
  );

  // Défile jusqu'au chapitre demandé dans l'adresse (#streaming…), y compris depuis la Console.
  useEffect(() => {
    const id = location.hash.slice(1);
    if (!id) return undefined;
    // Attend une image : la mise en page (hauteur de la barre) doit être calculée avant de défiler.
    const frame = requestAnimationFrame(() =>
      document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }),
    );
    return () => cancelAnimationFrame(frame);
  }, [location.hash, location.key]);

  // Raccourcis clavier propres au Récit.
  useEffect(() => {
    function onKeyDown(event) {
      const tag = event.target.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || event.target.isContentEditable) return;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (document.querySelector('[aria-modal="true"]')) return;

      const index = CHAPTER_IDS.indexOf(activeId);
      let target = null;

      if (event.key === "ArrowDown" || event.key.toLowerCase() === "j") target = CHAPTER_IDS[index + 1];
      if (event.key === "ArrowUp" || event.key.toLowerCase() === "k") target = CHAPTER_IDS[index - 1];
      if (/^[0-6]$/.test(event.key)) target = CHAPTER_IDS[Number(event.key)];

      if (target) {
        event.preventDefault();
        goTo(target);
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeId, goTo]);

  return (
    <>
      <StoryProgress chapters={CHAPTERS} activeId={activeId} onSelect={goTo} />
      <Container as="article">
        {CHAPTERS.map((chapter, index) => (
          <Chapter
            key={chapter.id}
            chapter={chapter}
            previous={CHAPTERS[index - 1] ?? null}
            next={CHAPTERS[index + 1] ?? null}
            onNavigate={goTo}
            Stage={STAGES[chapter.stage]}
            active={chapter.id === activeId}
          />
        ))}
      </Container>
    </>
  );
}
