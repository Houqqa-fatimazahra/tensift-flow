import { useState } from "react";

import {
  Badge,
  Button,
  Card,
  CardBody,
  CardFooter,
  CardHeader,
  CardMetric,
  Container,
  DataBadge,
  Divider,
  Drawer,
  Grid,
  Kbd,
  LevelBadge,
  Panel,
  Section,
  Split,
  Stack,
  ArrowRightIcon,
  PauseIcon,
  PlayIcon,
} from "../../ui";

import "./DesignSystemPage.css";

/**
 * Catalogue vivant du design system (adresse /design, touche D).
 * Sert de référence pendant le développement : chaque composant y figure avec ses variantes.
 * Les textes affichés ici sont des exemples d'interface, pas des résultats du projet.
 */

const COLORS = [
  { token: "--color-bg", label: "Fond" },
  { token: "--color-surface", label: "Surface" },
  { token: "--color-surface-raised", label: "Surface haute" },
  { token: "--color-text", label: "Texte" },
  { token: "--color-text-muted", label: "Texte secondaire" },
  { token: "--color-data", label: "Donnée réelle" },
  { token: "--color-prediction", label: "Prédiction" },
  { token: "--color-normal", label: "Normal" },
  { token: "--color-watch", label: "Vigilance" },
  { token: "--color-alert", label: "Alerte" },
];

const TYPE_SCALE = [
  { token: "--text-hero", label: "Hero · Space Grotesk", font: "display" },
  { token: "--text-xl", label: "Titre de section · Space Grotesk", font: "display" },
  { token: "--text-lg", label: "Introduction · Inter", font: "body" },
  { token: "--text-md", label: "Texte courant · Inter", font: "body" },
  { token: "--text-sm", label: "Texte secondaire · Inter", font: "body" },
  { token: "--text-xs", label: "Légende · JetBrains Mono", font: "mono" },
];

export default function DesignSystemPage() {
  const [drawerOpen, setDrawerOpen] = useState(false);

  return (
    <Container>
      <Section
        level={1}
        eyebrow="Référence interne"
        title="Design system"
        intro="Jetons, composants de base et primitives de mise en page de Tensift Flow."
      />

      {/* ---------------- Couleurs ---------------- */}
      <Section title="Couleurs" intro="Chaque couleur porte un sens. Aucune n'est décorative.">
        <Grid min={150} gap={3}>
          {COLORS.map(({ token, label }) => (
            <div key={token} className="ds-swatch">
              <span className="ds-swatch__chip" style={{ background: `var(${token})` }} />
              <span className="ds-swatch__label">{label}</span>
              <code className="ds-swatch__token">{token}</code>
            </div>
          ))}
        </Grid>
      </Section>

      {/* ---------------- Typographie ---------------- */}
      <Section title="Typographie">
        <Stack gap={4}>
          {TYPE_SCALE.map(({ token, label, font }) => (
            <div key={token} className="ds-type">
              <code className="ds-type__token">{token}</code>
              <p className={`ds-type__sample ds-type__sample--${font}`} style={{ fontSize: `var(${token})` }}>
                {label}
              </p>
            </div>
          ))}
        </Stack>
      </Section>

      {/* ---------------- Boutons ---------------- */}
      <Section title="Boutons" intro="Une seule action principale par écran.">
        <Stack gap={5}>
          <Stack direction="row" wrap gap={3}>
            <Button variant="primary" iconAfter={<ArrowRightIcon />}>
              Principal
            </Button>
            <Button variant="secondary">Secondaire</Button>
            <Button variant="ghost">Discret</Button>
            <Button variant="danger">Réinitialiser</Button>
          </Stack>
          <Stack direction="row" wrap gap={3} align="center">
            <Button size="sm">Petit</Button>
            <Button size="md">Moyen</Button>
            <Button size="lg">Grand</Button>
            <Button iconOnly aria-label="Lecture" icon={<PlayIcon />} />
            <Button iconOnly aria-label="Pause" icon={<PauseIcon />} variant="ghost" />
          </Stack>
          <Stack direction="row" wrap gap={3}>
            <Button loading>Chargement</Button>
            <Button disabled>Désactivé</Button>
          </Stack>
        </Stack>
      </Section>

      {/* ---------------- Badges ---------------- */}
      <Section title="Badges" intro="Nature de l'information et niveaux de vigilance.">
        <Stack gap={4}>
          <Stack direction="row" wrap gap={2}>
            <DataBadge kind="real" />
            <DataBadge kind="prediction" />
            <DataBadge kind="illustrative" />
          </Stack>
          <Stack direction="row" wrap gap={2}>
            <LevelBadge level="normal" />
            <LevelBadge level="watch" />
            <LevelBadge level="alert" />
          </Stack>
          <Stack direction="row" wrap gap={2}>
            <Badge>Neutre</Badge>
            <Badge tone="data" variant="soft">
              Doux
            </Badge>
            <Badge tone="data" dot={false}>
              Sans point
            </Badge>
            <Badge tone="watch" variant="soft">
              Ton vigilance
            </Badge>
          </Stack>
        </Stack>
      </Section>

      {/* ---------------- Cartes ---------------- */}
      <Section title="Cartes">
        <Grid min={240}>
          <Card>
            <CardHeader title="Carte par défaut" subtitle="Surface pleine" />
            <CardBody>Contenu court qui explique un élément.</CardBody>
          </Card>

          <Card variant="glass" accent="data">
            <CardHeader title="Indicateur mesuré" actions={<DataBadge kind="illustrative" />} />
            <CardMetric value="00,00" unit="Mm³" label="Exemple de mise en forme d'une valeur" />
          </Card>

          <Card variant="glass" accent="prediction">
            <CardHeader title="Indicateur prédit" actions={<DataBadge kind="prediction" />} />
            <CardMetric value="—" unit="Mm³" label="Valeur disponible après l'entraînement" tone="prediction" />
          </Card>

          <Card variant="outline" accent="watch" interactive onClick={() => setDrawerOpen(true)}>
            <CardHeader title="Carte interactive" subtitle="Cliquez pour ouvrir un panneau" actions={<LevelBadge level="watch" />} />
            <CardFooter>
              Ouvre le composant Drawer <ArrowRightIcon />
            </CardFooter>
          </Card>
        </Grid>
      </Section>

      {/* ---------------- Panneaux ---------------- */}
      <Section title="Panneaux" intro="Zones de travail de la Console. Le Drawer s'ouvre depuis la droite (en bas sur mobile).">
        <Split
          aside={
            <Panel variant="solid" title="Panneau latéral" subtitle="Variante solid">
              <Stack gap={3}>
                <p className="text-muted">Colonne latérale du composant Split, empilée sous 900 px.</p>
                <Panel variant="inset">
                  <p className="text-muted">Panneau en creux (inset) pour un contenu secondaire.</p>
                </Panel>
                <Button variant="primary" fullWidth onClick={() => setDrawerOpen(true)}>
                  Ouvrir le Drawer
                </Button>
              </Stack>
            </Panel>
          }
        >
          <Panel
            title="Panneau principal"
            subtitle="Variante glass"
            actions={
              <>
                <Badge tone="data" variant="soft">
                  En-tête avec actions
                </Badge>
                <Button size="sm" variant="ghost">
                  Action
                </Button>
              </>
            }
            footer={
              <>
                <span>Pied de panneau</span>
                <span>
                  Raccourcis : <Kbd>R</Kbd> Récit · <Kbd>C</Kbd> Console · <Kbd>D</Kbd> Design
                </span>
              </>
            }
          >
            <Grid min={160} gap={3}>
              {["Bandeau", "Carte du bassin", "Panneau barrage", "Fiche action"].map((zone) => (
                <Panel key={zone} variant="inset">
                  <p className="text-muted">{zone}</p>
                </Panel>
              ))}
            </Grid>
          </Panel>
        </Split>
      </Section>

      {/* ---------------- Mise en page ---------------- */}
      <Section
        title="Mise en page"
        intro="Container, Stack, Grid, Split et Section portent l'espacement et le responsive."
      >
        <Stack gap={4}>
          <p className="text-muted">Grid : autant de colonnes que la largeur le permet (min. 140 px ici).</p>
          <Grid min={140} gap={2}>
            {Array.from({ length: 8 }, (_, i) => (
              <div key={i} className="ds-cell">
                {i + 1}
              </div>
            ))}
          </Grid>
          <Divider />
          <p className="text-muted">Stack en ligne avec retour à la ligne.</p>
          <Stack direction="row" wrap gap={2}>
            {["Collecte", "Streaming", "Spark SQL", "MLlib", "Application", "Décision"].map((step) => (
              <span key={step} className="ds-cell ds-cell--inline">
                {step}
              </span>
            ))}
          </Stack>
        </Stack>
      </Section>

      <Drawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        title="Drawer"
        subtitle="Panneau coulissant"
        actions={<LevelBadge level="watch" />}
        footer={
          <>
            <Button variant="ghost" onClick={() => setDrawerOpen(false)}>
              Fermer
            </Button>
            <Button variant="primary">Action principale</Button>
          </>
        }
      >
        <Stack gap={4}>
          <p className="text-muted">
            Échap ou un clic sur le fond ferment le panneau. Le focus revient ensuite au bouton d'origine.
          </p>
          <Card variant="outline">
            <CardHeader title="Contenu du panneau" subtitle="Cartes, panneaux, badges…" />
          </Card>
        </Stack>
      </Drawer>
    </Container>
  );
}
