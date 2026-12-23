import ErrorBoundary from "../../components/ErrorBoundary.jsx";
import { Button, Card, CardBody, CardHeader, Grid, Section, Stack } from "../../ui";
import "./Chapter.css";

/**
 * Un chapitre du Récit : en-tête (surtitre, titre, question), puis ses points clés.
 * Le chapitre d'ouverture affiche son titre en grand (h1).
 *
 * @param {object} props
 * @param {import("./chapters.js").CHAPTERS[number]} props.chapter
 * @param {{ id: string, title: string } | null} props.previous
 * @param {{ id: string, title: string } | null} props.next
 * @param {(id: string) => void} props.onNavigate
 * @param {React.ComponentType<{ active: boolean }>} [props.Stage] module interactif du chapitre (ex. StreamingModule)
 * @param {boolean} [props.active] chapitre actuellement à l'écran (le module pilote alors le rail)
 */
export default function Chapter({ chapter, previous, next, onNavigate, Stage, active = false }) {
  const isOpening = chapter.number === 0;

  return (
    <Section
      fullHeight
      id={chapter.id}
      eyebrow={chapter.eyebrow}
      title={isOpening ? undefined : chapter.title}
      intro={isOpening ? undefined : chapter.question}
      className="chapter"
    >
      {isOpening && (
        <Stack gap={4}>
          <h1 className="chapter__hero">{chapter.title}</h1>
          <p className="chapter__hero-question">{chapter.question}</p>
        </Stack>
      )}

      {chapter.points && (
        <Grid as="ul" min={240}>
          {chapter.points.map((point) => (
            <Card as="li" key={point.title} variant="glass">
              <CardHeader title={point.title} as={isOpening ? "h2" : "h3"} />
              <CardBody>{point.text}</CardBody>
            </Card>
          ))}
        </Grid>
      )}

      {Stage && (
        <ErrorBoundary title={chapter.title}>
          <Stage active={active} />
        </ErrorBoundary>
      )}


      <div className="chapter__nav">
        {chapter.cta && (
          <Button variant="primary" size="lg" to={chapter.cta.to}>
            {chapter.cta.label}
          </Button>
        )}
        {previous && (
          <Button variant="ghost" onClick={() => onNavigate(previous.id)}>
            ← {previous.title}
          </Button>
        )}
        {next && (
          <Button variant={isOpening ? "primary" : "secondary"} size={isOpening ? "lg" : "md"} onClick={() => onNavigate(next.id)}>
            {isOpening ? "Suivre la donnée" : next.title} →
          </Button>
        )}
      </div>
    </Section>
  );
}
