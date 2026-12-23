import { DataTable, Stack } from "../../../ui";
import { PREDICTION_SCHEMA } from "../model/contract.js";
import "./ForecastFlow.css";

/** Chemin d'un relevé, du flux jusqu'à la table des prévisions. */
function flowSteps(trained) {
  return [
    { id: "batch", title: "Relevés du flux", text: "Écrits par Spark après chaque micro-batch" },
    { id: "features", title: "Mêmes features", text: "8 jours consécutifs, dates exactes" },
    { id: "model", title: "Modèle enregistré", text: "Dernière version du registre", pending: !trained },
    { id: "output", title: "Prévisions", text: "Service de prédiction" },
    { id: "decision", title: "Étape Décision", text: "Niveaux de vigilance", next: true },
  ];
}

/**
 * Génération des prévisions : le chemin d'un micro-batch et la table de sortie.
 * La table reste vide sans modèle enregistré ou sans historique suffisant : aucune prévision n'est inventée.
 * @param {{ model: { trained: boolean }, predictions: object[] }} props
 */
export default function ForecastFlow({ model, predictions }) {
  return (
    <Stack gap={5}>
      <ol className="ml-flow" aria-label="Génération des prévisions">
        {flowSteps(model.trained).map((step) => (
          <li
            key={step.id}
            className={["ml-flow__step", step.pending && "is-pending", step.next && "is-next"].filter(Boolean).join(" ")}
          >
            <span className="ml-flow__title">{step.title}</span>
            <span className="ml-flow__text">{step.text}</span>
            {step.pending && <span className="ml-flow__flag">Non entraîné</span>}
          </li>
        ))}
      </ol>

      <DataTable
        caption="previsions"
        columns={PREDICTION_SCHEMA}
        rows={predictions}
        emptyMessage="Aucune prévision : aucun modèle enregistré, aucun relevé du flux, ou moins de 8 jours consécutifs par barrage."
        maxHeight={200}
      />
    </Stack>
  );
}
