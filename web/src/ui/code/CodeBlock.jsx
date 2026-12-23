import { useEffect, useState } from "react";

import Button from "../button/Button.jsx";
import "./CodeBlock.css";

/**
 * Bloc de code avec un bouton pour le copier (requêtes Spark SQL, code PySpark).
 * Répond directement à « montrez-nous le code » pendant la soutenance.
 * @param {{ code: string, title?: string }} props
 */
export default function CodeBlock({ code, title = "Code" }) {
  const [copied, setCopied] = useState(false);

  // Le libellé « Copiée » revient à « Copier » après 1,5 s ; le minuteur est annulé si le bloc disparaît.
  useEffect(() => {
    if (!copied) return undefined;
    const id = setTimeout(() => setCopied(false), 1500);
    return () => clearTimeout(id);
  }, [copied]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
    } catch {
      // Presse-papiers indisponible (contexte non sécurisé) : le code reste sélectionnable à la main.
    }
  }

  return (
    <div className="ui-code">
      <div className="ui-code__head">
        <span>{title}</span>
        <Button size="sm" variant="ghost" onClick={copy}>
          {copied ? "Copiée" : "Copier"}
        </Button>
        {/* Annonce la copie aux lecteurs d'écran (le changement de libellé du bouton ne l'est pas toujours) */}
        <span className="sr-only" role="status">
          {copied ? "Code copié dans le presse-papiers" : ""}
        </span>
      </div>
      <pre className="ui-code__code">
        <code>{code}</code>
      </pre>
    </div>
  );
}
