import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";

import ErrorBoundary from "../components/ErrorBoundary.jsx";
import StoryPage from "../features/story/StoryPage.jsx";
import { Container, EmptyState, Spinner } from "../ui";
import AppShell from "./AppShell.jsx";

/*
 * Le Récit est la page d'accueil : il est chargé avec l'application.
 * La Console et le catalogue Design ne sont téléchargés qu'à leur première ouverture,
 * ce qui allège le premier chargement.
 */
const ConsolePage = lazy(() => import("../features/console/ConsolePage.jsx"));
const DesignSystemPage = lazy(() => import("../pages/design/DesignSystemPage.jsx"));

/** Affiché le temps de télécharger une page chargée à la demande (même état que les modules). */
function PageLoading() {
  return (
    <Container>
      <EmptyState tone="loading" title="Chargement de la page…" icon={<Spinner />} />
    </Container>
  );
}

/** Racine de l'application : la coquille commune entoure chaque écran. */
export default function App() {
  const { pathname } = useLocation();
  return (
    <AppShell>
      <ErrorBoundary title="Page" resetKey={pathname}>
        <Suspense fallback={<PageLoading />}>
          <Routes>
            <Route path="/" element={<StoryPage />} />
            <Route path="/console" element={<ConsolePage />} />
            <Route path="/design" element={<DesignSystemPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </ErrorBoundary>
    </AppShell>
  );
}
