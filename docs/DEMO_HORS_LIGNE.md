# Démonstration hors ligne (I1)

Objectif du plan : **une démo réussie deux fois de suite sans Wi-Fi**, lancée **en une commande**.

## Principe

```
 lancer.py demarrer ──► API FastAPI (127.0.0.1:8000) ──┬─► /api/…  données Spark, pilotage du flux, modèle
                                                        └─► /…     application web compilée (web/dist)
```

- **Un seul processus et une seule adresse.** L'API sert aussi l'application compilée : il n'y a pas besoin de Node ni de serveur de développement le jour J.
- **Aucune ressource Internet.** Les polices sont embarquées dans l'application (`@fontsource`), et les fichiers officiels, la table propre et le modèle sont sur le disque.
- **Spark est lié à 127.0.0.1** (`SPARK_LOCAL_IP`). Sans réseau, le nom de la machine peut ne pas se résoudre.
- **Le flux avance d'un micro-batch par seconde au plus** (`TENSIFT_STREAM_TRIGGER`, rythme de démo).

## Avant le jour J (avec Internet, une seule fois)

| Étape | Commande (Windows : `lancer.cmd …`, Linux et macOS : `./lancer.sh …`) | Ce qu'elle fait |
|---|---|---|
| 1. Installer | `lancer.cmd installer` | Crée `backend\.venv` (Python 3.10 à 3.12 ; Windows : 3.11), ou le recrée s'il a une autre version, installe les dépendances Python, puis les dépendances web (`npm ci`) |
| 2. Préparer | `lancer.cmd preparer` | Table propre (Spark SQL), modèle MLlib enregistré (`v0001`), application web compilée. Ajouter `--forcer` pour tout refaire. |
| 3. Vérifier | `lancer.cmd verifier` | Liste de contrôle, sans réseau (détails plus bas) |

**Prérequis :**
- **Python 3.10 à 3.12, et 3.11 sous Windows** (`py -3.11`, installable par `winget install -e --id Python.Python.3.11`). Sous Windows, avec Python 3.12 et plus, chaque job Spark s'arrête sur « Python worker exited unexpectedly (crashed) » : bug connu de PySpark ([SPARK-53759](https://issues.apache.org/jira/browse/SPARK-53759)), sans correctif dans PySpark 3.5. Constaté sur le PC de démonstration le 22/12/2026, avec Python 3.12.10 et Java 17.
- **Java 17 conseillé** (Temurin), dans le `PATH`.
- **Node.js 18 ou plus**, seulement pour la préparation.
- **Sous Windows : `winutils.exe` et `hadoop.dll`.** Sans eux, Spark calcule mais ne peut écrire aucun fichier (« HADOOP_HOME and hadoop.home.dir are unset »). Les copier depuis le dossier `hadoop-3.3.6/bin` du dépôt communautaire <https://github.com/cdarlint/winutils> (binaires non officiels, mais d'usage courant) vers `outils\hadoop\bin` du projet. Le lanceur les y trouve et règle `HADOOP_HOME` lui-même ; `lancer.cmd verifier` les contrôle. Le dossier `outils/` n'est pas versionné.

## Le jour J (sans réseau)

```powershell
lancer.cmd                     # = lancer.cmd demarrer : vérifie, démarre, ouvre le navigateur
lancer.cmd --reinitialiser     # idem, en rejouant le flux depuis le début (conseillé avant chaque passage)
```

1. Le navigateur s'ouvre sur <http://127.0.0.1:8000>.
2. Dans le Récit, chapitre **Streaming** : choisir x10, puis **Lecture**. Le vrai pipeline Spark démarre.
3. Parcourir **Spark SQL**, **MLlib**, **Décision**, puis la **Console**. Prévisions et décisions apparaissent dès que chaque barrage a 8 jours traités.
4. **Ctrl+C** dans le terminal arrête tout : le rejeu, le job Spark, le service de prédiction et l'API.

**Au premier affichage de MLlib ou de Décision,** Spark démarre en arrière-plan pour la prédiction. L'écran peut afficher « Réessayer » quelques secondes : cliquer, et les données arrivent. La Console réessaie seule.

## Liste de contrôle (`lancer.cmd verifier`)

Chaque point en échec indique la commande qui le corrige.

| Point | Bloquant |
|---|---|
| Environnement Python du backend (`backend\.venv`) | Oui |
| Dépendances : Python 3.10 à 3.12 (Windows : 3.11), PySpark, NumPy, FastAPI, uvicorn, openpyxl | Oui |
| Java (Spark). Java 17 conseillé ; une autre version est signalée. | Oui |
| Les 4 fichiers officiels, avec leurs empreintes SHA-256 conformes au manifeste | Oui |
| Table propre | Oui |
| Modèle MLlib enregistré | Oui |
| Application web compilée | Oui |
| Aucune ressource Internet dans l'application | Oui |
| Port 8000 libre (sinon `--port 8001`) | Oui |

## Vérifié (répétition dans l'environnement de développement)

1. **Lancement :** `python lancer.py demarrer --reinitialiser`, avec Chrome et **toutes les requêtes hors de la machine bloquées**.
2. **Parcours :** Lecture à x10, 13 jours traités, pause, puis Spark SQL, MLlib, Décision et Console.
3. **Résultats :**
   - **0 requête** vers l'extérieur et **0 erreur** de page ;
   - **polices** chargées depuis l'application : Inter, JetBrains Mono, Space Grotesk ;
   - **aucun badge « Illustratif »** sur les écrans de données (seul le scénario « Et si ? » en garde un) ;
   - **arrêt par Ctrl+C :** les 2 processus Java (job Spark, prédiction) s'arrêtent avec l'API.

Test automatique : `backend/tests/test_lanceur.py`, `test_demonstration_en_une_commande`.

## Limites

- **Testé sous Linux, pas sur un vrai PC Windows.** Sous Windows, le lanceur arrête l'API par `CTRL_BREAK_EVENT`, dans son propre groupe de processus. C'est à essayer sur l'ordinateur de soutenance, **deux fois de suite, Wi-Fi coupé**, comme le demande le plan.
- **L'installation demande Internet une fois :** dépendances Python et web. Elle doit être faite avant le jour J.
- **Le premier démarrage de Spark** prend de quelques secondes à 20 s selon la machine.
