-- Relevés utilisables pour les calculs : toute la table propre, sauf les lignes rejetées.
-- Les lignes « a_verifier » sont gardées : leurs valeurs publiées sont conservées et leurs anomalies signalées.
-- Toutes les vues suivantes partent de celle-ci : la règle d'exclusion n'existe qu'à un seul endroit.
CREATE OR REPLACE TEMP VIEW releves_utilisables AS
SELECT date, annee, mois, jour, barrage_id, barrage_nom, capacite_mm3, reserve_mm3, taux_pct, statut, anomalies
FROM releves_propres
WHERE statut <> 'rejete'
