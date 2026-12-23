import { Button, EmptyState, Panel, Spinner, Stack } from "../ui";

/**
 * États uniformes d'une zone alimentée par la couche de données.
 *
 *   chargement   → panneau « Chargement des données… »
 *   erreur       → panneau d'erreur avec « Réessayer » (relance seulement les ressources en échec)
 *   vide         → panneau « Aucune donnée » (si isEmpty le dit)
 *   prêt         → contenu ; si une actualisation a échoué, les dernières données restent affichées
 *                  avec un avertissement « Données non actualisées »
 *
 * @param {object} props
 * @param {{ data: any, error: Error|null, loading: boolean, reload: () => void }[]} props.resources
 * @param {string} props.title titre du panneau pendant le chargement, l'erreur ou l'état vide
 * @param {(...data: any[]) => boolean} [props.isEmpty] reçoit les données ; true = rien à afficher
 * @param {string} [props.emptyMessage] explication affichée dans l'état vide
 * @param {(...data: any[]) => React.ReactNode} props.children reçoit les données, dans l'ordre des ressources
 */
export default function ResourceState({ resources, title, isEmpty, emptyMessage, children }) {
  const failed = resources.filter((resource) => resource.error);
  const ready = resources.every((resource) => resource.data);
  const retry = () => failed.forEach((resource) => resource.reload());

  if (!ready) {
    const blocking = failed.find((resource) => !resource.data);
    return (
      <Panel title={title} variant="solid">
        {blocking ? (
          <EmptyState
            tone="error"
            title="Les données n'ont pas pu être chargées"
            action={
              <Button size="sm" onClick={retry}>
                Réessayer
              </Button>
            }
          >
            {blocking.error.message}
          </EmptyState>
        ) : (
          <EmptyState tone="loading" title="Chargement des données…" icon={<Spinner />} />
        )}
      </Panel>
    );
  }

  const data = resources.map((resource) => resource.data);

  if (isEmpty?.(...data)) {
    return (
      <Panel title={title} variant="solid">
        <EmptyState title="Aucune donnée disponible">
          {emptyMessage ?? "Le backend n'a renvoyé aucune ligne pour cette vue."}
        </EmptyState>
      </Panel>
    );
  }

  return (
    <Stack gap={3}>
      {failed.length > 0 && (
        <EmptyState
          tone="info"
          title="Données non actualisées"
          action={
            <Button size="sm" variant="ghost" onClick={retry}>
              Réessayer
            </Button>
          }
        >
          La dernière actualisation a échoué ({failed[0].error.message}). Les valeurs affichées sont les dernières reçues.
        </EmptyState>
      )}
      {children(...data)}
    </Stack>
  );
}
