import { useEffect, useLayoutEffect, useRef } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ROUTES } from "./routes.js";
import { PipelineProvider } from "./PipelineContext.jsx";
import ModeSwitch from "../components/ModeSwitch.jsx";
import BackendStatus from "../components/BackendStatus.jsx";
import PipelineRail from "../components/PipelineRail.jsx";
import "./AppShell.css";

const SWITCH_ROUTES = ROUTES.filter((route) => route.inSwitch);

/**
 * Coquille commune à tous les écrans :
 *   - barre supérieure : marque, bascule Récit / Console, état du backend ;
 *   - zone de contenu (largeur gérée par chaque écran avec <Container>) ;
 *   - rail du pipeline, fixé en bas de l'écran.
 * Gère aussi les raccourcis clavier globaux (R, C, D).
 */
export default function AppShell({ children }) {
  const navigate = useNavigate();
  const barRef = useRef(null);

  // La hauteur réelle de la barre (une ou deux lignes selon l'écran) est publiée dans --bar-height :
  // les éléments collants (barre de progression du Récit, détail de la Console) se placent juste dessous.
  // useLayoutEffect : la valeur est posée avant les effets des écrans (ex. défilement vers une ancre).
  useLayoutEffect(() => {
    const bar = barRef.current;
    if (!bar) return undefined;
    document.documentElement.style.setProperty("--bar-height", `${bar.offsetHeight}px`);
    const observer = new ResizeObserver(([entry]) => {
      const height = Math.round(entry.borderBoxSize?.[0]?.blockSize ?? bar.offsetHeight);
      document.documentElement.style.setProperty("--bar-height", `${height}px`);
    });
    observer.observe(bar);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    function onKeyDown(event) {
      // On ignore les raccourcis pendant la saisie et quand une touche de modification est enfoncée.
      const tag = event.target.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || event.target.isContentEditable) return;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      // Un panneau modal ouvert garde la main sur le clavier.
      if (document.querySelector('[aria-modal="true"]')) return;

      const key = event.key.toLowerCase();
      const route = ROUTES.find((r) => r.shortcut?.toLowerCase() === key);
      if (route) navigate(route.path);
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [navigate]);

  return (
    <PipelineProvider>
      <div className="shell">
        <a className="shell__skip" href="#contenu">
          Aller au contenu
        </a>

        <header ref={barRef} className="shell__bar">
          <Link className="shell__brand" to="/" aria-label="Tensift Flow, accueil">
            <span className="shell__logo" aria-hidden="true" />
            <span className="shell__name">Tensift Flow</span>
          </Link>

          <ModeSwitch routes={SWITCH_ROUTES} />

          <BackendStatus />
        </header>

        <main id="contenu" className="shell__content">
          {children}
        </main>

        <PipelineRail />
      </div>
    </PipelineProvider>
  );
}
