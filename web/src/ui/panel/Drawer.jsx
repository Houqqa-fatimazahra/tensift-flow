import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";

import Button from "../button/Button.jsx";
import { cx } from "../cx.js";
import "./Drawer.css";

/**
 * Panneau coulissant (ex. détail d'un barrage dans la Console).
 * Sur ordinateur il glisse depuis la droite ; sur mobile il monte depuis le bas.
 * Échap ou un clic sur le fond le ferment ; le focus revient ensuite à l'élément d'origine.
 *
 * @param {object} props
 * @param {boolean} props.open
 * @param {() => void} props.onClose
 * @param {React.ReactNode} props.title
 * @param {React.ReactNode} [props.subtitle]
 * @param {React.ReactNode} [props.actions]
 * @param {React.ReactNode} [props.footer]
 * @param {"md"|"lg"} [props.width="md"]
 */
export default function Drawer({
  open,
  onClose,
  title,
  subtitle,
  actions,
  footer,
  width = "md",
  children,
}) {
  const panelRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;

    const previouslyFocused = document.activeElement;
    panelRef.current?.focus();

    function onKeyDown(event) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKeyDown);

    // Empêche la page de défiler derrière le panneau.
    const { overflow } = document.body.style;
    document.body.style.overflow = "hidden";

    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = overflow;
      previouslyFocused?.focus?.();
    };
  }, [open, onClose]);

  if (!open) return null;

  return createPortal(
    <div className="ui-drawer">
      <div className="ui-drawer__backdrop" onClick={onClose} aria-hidden="true" />
      <aside
        ref={panelRef}
        className={cx("ui-drawer__panel", `ui-drawer__panel--${width}`)}
        role="dialog"
        aria-modal="true"
        aria-labelledby="ui-drawer-title"
        tabIndex={-1}
      >
        <header className="ui-drawer__header">
          <div className="ui-drawer__titles">
            <h2 id="ui-drawer-title" className="ui-drawer__title">
              {title}
            </h2>
            {subtitle && <p className="ui-drawer__subtitle">{subtitle}</p>}
          </div>
          <div className="ui-drawer__actions">
            {actions}
            <Button variant="ghost" size="sm" iconOnly aria-label="Fermer" onClick={onClose} icon={<CloseIcon />} />
          </div>
        </header>

        <div className="ui-drawer__body">{children}</div>

        {footer && <footer className="ui-drawer__footer">{footer}</footer>}
      </aside>
    </div>,
    document.body,
  );
}

function CloseIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  );
}
