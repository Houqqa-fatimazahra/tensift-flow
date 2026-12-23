# Module 3D : scènes pédagogiques

Dossier : `web/src/features/3d/`. Aucune librairie 3D : un moteur maison dessine sur un Canvas 2D avec une projection en perspective.

## Les trois scènes

| Scène | Question | Données (services existants) | Illustratif |
|---|---|---|---|
| `basin` : le bassin en relief | Quelle part de sa capacité chaque barrage contient-il au dernier relevé ? | `GET /barrages` (noms, capacités), `GET /mesures` (dernier `taux_pct` et `reserve_mm3` de chaque barrage) | relief, tracé des oueds, emplacement des barrages |
| `tunnel` : les micro-batchs | Comment Spark Structured Streaming traite-t-il un flux ? | `GET /streaming/source` (journées, lignes), `GET /streaming/status` (état, micro-batchs) | tunnel, cadence du trigger, vitesse |
| `factory` : l'usine Spark | Qui fait quoi dans Spark, et où en est le pipeline ? | `GET /pipeline/status` (états du rail), `GET /barrages` (lots de travail) | nombre d'executors (3), découpage « une tâche par barrage », cadence |

Chaque scène affiche :
- dans le canvas, une mention « … : Illustratif » ;
- dans l'en-tête, deux badges : « Mise en scène : Illustratif » et la nature des données (Réel / Prédiction / Illustratif, lue dans `meta.kind`) ;
- une légende où chaque élément visuel porte son badge ;
- un tableau des valeurs utilisées, lisible sans l'image. Une valeur absente vaut « Non précisé ».

## Architecture

```
features/3d/
├── engine/       moteur : caméra et projection (math3d), couleurs (color, palette = jetons CSS),
│                 formes (shapes), rendu trié du plus loin au plus proche + étiquettes (renderer)
├── scenes/       scènes pures : build(entrée) → modèle, draw(image, modèle, { time }), legend, facts, describe
│                 inputs.js : données adaptées des services → entrée de scène
├── hooks/        useSceneData (services → ressources), useSceneCanvas (boucle, taille, caméra, pause)
├── components/   SceneViewport (canvas + commandes), SceneLegend, SceneFacts, SceneSwitcher
├── preview/      banc d'essai isolé (scenes.html), hors build de l'application
├── ThreeDModule.jsx
└── index.js
```

Règles :
- Le module ne lit que `hooks/data.js` : mêmes services, mêmes contrats et même validation que le reste de l'application. Quand un endpoint passe à Spark, la scène affiche les vraies valeurs, sans modification.
- Il ne pilote pas le rail du pipeline et n'importe aucun autre module.
- L'animation s'arrête quand la scène est hors écran, quand `active` est faux, ou sur le bouton Pause. Avec la préférence « réduire les animations », la scène est figée.
- Commandes : glisser (souris : tourner et incliner ; doigt : tourner), `←` `→` tourner, `+` `−` zoom, « Recentrer ». Les flèches `↑` `↓` restent au Récit.

## Utilisation

```jsx
import ThreeDModule from "../3d";

<ThreeDModule />                          // les trois scènes, avec sélecteur
<ThreeDModule scene="factory" active />   // une scène imposée
<ThreeDModule scene="basin" input={...} /> // entrée déjà prête (toBasinInput…), sans chargement
```

## Intégration prévue (non réalisée à cette étape)

**Récit** (`features/story/`), deux lignes par scène, sans toucher au module :

1. `StoryPage.jsx`, table `STAGES` : `factory: (props) => <ThreeDModule scene="factory" {...props} />` (idem `basin`, `tunnel`).
2. `chapters.js` : donner une clé `stage` au chapitre voulu. Proposition :
   - chapitre 1 (Collecte) → `basin` : on voit d'où viennent les relevés ;
   - chapitre 2 (Streaming) → `tunnel`, avant le module Streaming, pour poser l'idée de micro-batch ;
   - chapitre 5 (Application, backend Spark) → `factory` : ce chapitre n'a pas encore de module.

`Chapter.jsx` transmet déjà `active` : la scène s'anime seulement quand son chapitre est lu.

**Console** (`features/console/`) : un panneau « Vue 3D » avec `<ThreeDModule scene="basin" />` à côté des tuiles, ou `factory` à côté du bandeau d'état.
L'usine lit le même `GET /pipeline/status` que le rail (actualisé toutes les 10 s) : la scène et le rail affichent donc les mêmes états.
