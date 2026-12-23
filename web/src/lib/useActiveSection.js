import { useEffect, useState } from "react";

/**
 * Renvoie l'id de la section actuellement au centre de l'écran.
 * Utilisé par le Récit pour la barre de progression et le rail.
 *
 * @param {string[]} ids ids des sections, dans l'ordre de la page
 * @returns {string|null}
 */
export function useActiveSection(ids) {
  const [activeId, setActiveId] = useState(ids[0] ?? null);
  const key = ids.join("|");

  useEffect(() => {
    const elements = ids.map((id) => document.getElementById(id)).filter(Boolean);
    if (elements.length === 0) return undefined;

    // Une section est « active » quand elle traverse la bande centrale de l'écran.
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((entry) => entry.isIntersecting);
        if (visible.length > 0) setActiveId(visible[0].target.id);
      },
      { rootMargin: "-45% 0px -45% 0px" },
    );

    elements.forEach((element) => observer.observe(element));
    return () => observer.disconnect();
    // `key` résume `ids` : on ne réabonne que si la liste change vraiment.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return activeId;
}
