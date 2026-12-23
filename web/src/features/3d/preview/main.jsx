/**
 * Banc d'essai du module 3D, ouvert sur http://localhost:5173/scenes.html (npm run dev).
 * Il n'est relié ni au Récit ni à la Console et n'entre pas dans le build de l'application :
 * il sert à mettre au point les scènes de façon isolée, avec les mêmes services que l'application.
 *
 *   /scenes.html                → les trois scènes avec le sélecteur
 *   /scenes.html?scene=factory  → une seule scène
 */
import React from "react";
import ReactDOM from "react-dom/client";
import { MemoryRouter } from "react-router-dom";

import { Container } from "../../../ui";
import ThreeDModule from "../index.js";
import "../../../styles/tokens.css";
import "../../../styles/base.css";

const scene = new URLSearchParams(window.location.search).get("scene") ?? undefined;

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    {/* Les boutons du design system savent rendre des liens : ils ont besoin d'un routeur */}
    <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Container style={{ paddingBlock: "32px" }}>
        <ThreeDModule scene={scene} />
      </Container>
    </MemoryRouter>
  </React.StrictMode>,
);
