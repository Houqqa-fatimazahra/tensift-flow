import { Component } from "react";

import { Button, EmptyState, Panel } from "../ui";

/**
 * Isole une zone de l'interface : si un composant plante pendant le rendu
 * (donnée inattendue, bug), seule cette zone affiche une erreur, au lieu d'une page blanche.
 * Les erreurs de chargement, elles, sont gérées par ResourceState ; ceci couvre les erreurs de rendu.
 *
 * @param {object} props
 * @param {string} props.title nom de la zone, affiché dans le panneau d'erreur
 * @param {any} [props.resetKey] quand cette valeur change (ex. changement de page), la zone est réessayée
 */
export default class ErrorBoundary extends Component {
  state = { error: null };

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    // Visible dans la console du navigateur pour le diagnostic ; rien n'est envoyé ailleurs.
    console.error(`Erreur d'affichage dans « ${this.props.title} »`, error, info.componentStack);
  }

  componentDidUpdate(previous) {
    if (this.state.error && previous.resetKey !== this.props.resetKey) this.setState({ error: null });
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <Panel title={this.props.title} variant="solid">
        <EmptyState
          tone="error"
          title="Cette partie n'a pas pu s'afficher"
          action={
            <Button size="sm" onClick={() => this.setState({ error: null })}>
              Réessayer
            </Button>
          }
        >
          {this.state.error.message || "Erreur inconnue."} Le reste de l'application reste utilisable.
        </EmptyState>
      </Panel>
    );
  }
}
