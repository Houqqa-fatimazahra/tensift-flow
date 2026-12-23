import { NOT_SPECIFIED } from "../../lib/format.js";
import ResourceState from "../../components/ResourceState.jsx";
import { useDecisionInput } from "../../hooks/data.js";
import { DataBadge, Panel, Split, Stack } from "../../ui";
import DamDecisionCard from "./components/DamDecisionCard.jsx";
import DecisionLegend from "./components/DecisionLegend.jsx";
import DecisionSummary from "./components/DecisionSummary.jsx";
import VigilanceMatrix from "./components/VigilanceMatrix.jsx";
import WhatIfPanel from "./components/WhatIfPanel.jsx";
import { useDecisionPipelineSync } from "./hooks/useDecisionPipelineSync.js";
import { useDecisionScenario } from "./hooks/useDecisionScenario.js";
import "./DecisionModule.css";

/**
 * Module Décision : de la prévision à l'action.
 *
 *   Récapitulatif (bassin, niveaux, priorités)
 *   ┌─────────────────────────────┬──────────────────────┐
 *   │ Matrice de vigilance        │ Fiche du barrage     │
 *   ├─────────────────────────────┼──────────────────────┤
 *   │ Légende (niveaux, données)  │ Scénario « Et si ? » │
 *   └─────────────────────────────┴──────────────────────┘
 *
 * Aucun seuil officiel n'est connu : la matrice utilise les seuils paramétrables du scénario.
 *
 * @param {object} props
 * @param {object} [props.input] barrages, taux, seuils. Absent : chargés par le service Décision (GET /decisions).
 * @param {boolean} [props.active=true] le module pilote le rail seulement quand il est à l'écran
 */
export default function DecisionModule({ input, active = true }) {
  if (input) return <DecisionView input={input} active={active} />;
  return <ConnectedDecision active={active} />;
}

const TITLE = "Aide à la décision";

/** Charge l'entrée via la couche de données, puis affiche le module. */
function ConnectedDecision({ active }) {
  const resource = useDecisionInput();
  return (
    <ResourceState
      resources={[resource]}
      title={TITLE}
      isEmpty={(input) => input.dams.length === 0}
      emptyMessage="Aucun barrage à évaluer."
    >
      {(input) => <DecisionView input={input} active={active} />}
    </ResourceState>
  );
}

/** Module affiché, à partir de données déjà chargées. */
function DecisionView({ input, active }) {
  const scenario = useDecisionScenario(input);

  // Le scénario « Et si ? » est toujours une simulation (seuils choisis, écart hypothétique) : la légende le montre.
  // Le module n'est marqué « Illustratif » que si ses données (taux observés ou prévus) le sont.
  const kindsInUse = [...new Set([input.observedKind, input.forecastKind, "illustrative"])];
  const illustrative = input.observedKind === "illustrative" || input.forecastKind === "illustrative";

  useDecisionPipelineSync({ active, illustrative });

  return (
    <Panel
      title={TITLE}
      subtitle="Niveaux de vigilance et recommandations par barrage"
      actions={illustrative && <DataBadge kind="illustrative" />}
      footer={
        <>
          <span>
            Seuils officiels : {input.officialThresholds.watch === null ? NOT_SPECIFIED : "renseignés"}. Seuils du scénario :
            paramétrables.
          </span>
          <span>
            Horizon affiché : {input.horizonLabels.length > 0 ? input.horizonLabels.join(", ") : "aucune prévision disponible"}
          </span>
        </>
      }
    >
      <Stack gap={5}>
        <DecisionSummary summary={scenario.summary} onSelect={scenario.select} />

        <Split
          asideWidth={380}
          aside={
            <DamDecisionCard
              dam={scenario.selected}
              observedKind={input.observedKind}
              forecastKind={input.forecastKind}
            />
          }
        >
          <Stack gap={3}>
            <div className="decision-legend-inline">
              <DataBadge kind={input.observedKind} />
              <span className="text-muted">Aujourd'hui</span>
              <DataBadge kind={input.forecastKind} />
              <span className="text-muted">Colonnes prévues (pointillés)</span>
            </div>
            <VigilanceMatrix matrix={scenario.matrix} selectedId={scenario.selected?.id ?? null} onSelect={scenario.select} />
          </Stack>
        </Split>

        <Split
          asideWidth={380}
          aside={
            <Panel variant="solid">
              <WhatIfPanel
                thresholds={scenario.thresholds}
                adjustment={scenario.adjustment}
                onThresholdChange={scenario.setThreshold}
                onAdjustmentChange={scenario.setAdjustment}
                onReset={scenario.reset}
                isModified={scenario.isModified}
                officialThresholds={input.officialThresholds}
              />
            </Panel>
          }
        >
          <DecisionLegend thresholds={scenario.thresholds} kindsInUse={kindsInUse} />
        </Split>
      </Stack>
    </Panel>
  );
}
