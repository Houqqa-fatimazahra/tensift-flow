import { useEffect, useState } from "react";

/**
 * Indique si une media query CSS est vérifiée, et se met à jour au redimensionnement.
 * const isNarrow = useMediaQuery("(max-width: 900px)");
 */
export function useMediaQuery(query) {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches);

  useEffect(() => {
    const media = window.matchMedia(query);
    const onChange = () => setMatches(media.matches);
    onChange();
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, [query]);

  return matches;
}
