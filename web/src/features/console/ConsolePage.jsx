import { useCallback, useMemo, useState } from "react";

import { usePipelineDisplay } from "../../app/PipelineContext.jsx";
import ResourceState from "../../components/ResourceState.jsx";
import { useDecisionInput, usePipelineStatus, useStreamStatus } from "../../hooks/data.js";
import { useMediaQuery } from "../../lib/useMediaQuery.js";
import { Container, DataBadge, Drawer, Grid, Panel, Section, Split, Stack } from "../../ui";
import DamDetail, { DamDetailEmpty } from "./DamDetail.jsx";
import DamTile from "./DamTile.jsx";
import StatusStrip from "./StatusStrip.jsx";
import { thresholdOrigin, toConsoleDams } from "./consoleView.js";
import "./ConsolePage.css";

/** Rafraîchissement de l'état du flux et du pipeline (le backend Spark les fera évoluer en continu). */
const POLL_MS = 10_000;

/**
 * Mode Console : le poste de pilotage.
 *
 *   Bandeau d'état du flux                    ← GET /streaming/status
 *   ┌───────────────────────────┬──────────────────┐
 *   │ Vue du bassin (tuiles)    │ Détail barrage   │  ← GET /decisions
 *   └───────────────────────────┴──────────────────┘
 *   Rail du pipeline                          ← GET /pipeline/status
 *
 * Sous 900 px, le détail s'ouvre dans un Drawer au lieu de la colonne latérale.
 */
export default function ConsolePage() {
  const decision = useDecisionInput();
  const stream = useStreamStatus({ pollMs: POLL_MS });
  const pipeline = usePipelineStatus({ pollMs: POLL_MS });

  // Le rail reflète l'état du pipeline renvoyé par l'API, dès qu'il est disponible.
  usePipelineDisplay({
    statuses: pipeline.data?.statuses ?? null,
    illustrative: pipeline.data?.illustrative ?? false,
  });

  return (
    <Container>
      <Section level={1} title="Poste de pilotage" intro="Vue d'ensemble du bassin et détail de chaque barrage.">
        <ResourceState
          resources={[decision, stream]}
          title="Poste de pilotage"
          isEmpty={(decisionData) => decisionData.dams.length === 0}
          emptyMessage="Aucun barrage renvoyé par le backend."
        >
          {(decisionData, streamData) => <ConsoleContent decision={decisionData} stream={streamData} />}
        </ResourceState>
      </Section>
    </Container>
  );
}

/** Contenu de la Console, une fois les données chargées. */
function ConsoleContent({ decision, stream }) {
  const [selectedId, setSelectedId] = useState(null);
  const isNarrow = useMediaQuery("(max-width: 900px)");

  const dams = useMemo(() => toConsoleDams(decision), [decision]);
  const origin = thresholdOrigin(decision);
  const selected = dams.find((dam) => dam.id === selectedId) ?? null;
  const clearSelection = useCallback(() => setSelectedId(null), []);

  const detailPanel = (
    <Panel
      variant="solid"
      className="console__detail"
      title={selected ? selected.name : "Détail du barrage"}
      subtitle={selected ? "Indicateurs et fiche action" : undefined}
      actions={selected && decision.illustrative ? <DataBadge kind="illustrative" /> : undefined}
    >
      {selected ? <DamDetail dam={selected} thresholdOrigin={origin} /> : <DamDetailEmpty />}
    </Panel>
  );

  return (
    <>
      <Stack gap={5}>
        <StatusStrip stream={stream} illustrative={stream.illustrative} />

        <Split aside={isNarrow ? null : detailPanel} asideWidth={360}>
          <Panel
            title="Vue du bassin"
            subtitle={`${dams.length} barrages`}
            actions={decision.illustrative && <DataBadge kind="illustrative" />}
          >
            <Grid as="ul" min={200} gap={3} className="console__tiles">
              {dams.map((dam) => (
                <li key={dam.id}>
                  <DamTile dam={dam} selected={dam.id === selectedId} onSelect={setSelectedId} />
                </li>
              ))}
            </Grid>
          </Panel>
        </Split>
      </Stack>

      {isNarrow && (
        <Drawer
          open={Boolean(selected)}
          onClose={clearSelection}
          title={selected?.name}
          subtitle="Indicateurs et fiche action"
          actions={decision.illustrative && <DataBadge kind="illustrative" />}
        >
          {selected && <DamDetail dam={selected} thresholdOrigin={origin} />}
        </Drawer>
      )}
    </>
  );
}
