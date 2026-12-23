import { NavLink } from "react-router-dom";

import { Kbd } from "../ui";
import "./ModeSwitch.css";

/**
 * Bascule entre les deux espaces de l'application (Récit / Console).
 * @param {{ routes: { path: string, label: string, description: string, shortcut?: string }[] }} props
 */
export default function ModeSwitch({ routes }) {
  return (
    <nav className="mode-switch" aria-label="Changer d'espace">
      {routes.map((route) => (
        <NavLink
          key={route.path}
          to={route.path}
          end={route.path === "/"}
          className={({ isActive }) => `mode-switch__item${isActive ? " is-active" : ""}`}
          title={route.shortcut ? `${route.description} (touche ${route.shortcut})` : route.description}
        >
          {route.label}
          {route.shortcut && <Kbd>{route.shortcut}</Kbd>}
        </NavLink>
      ))}
    </nav>
  );
}
