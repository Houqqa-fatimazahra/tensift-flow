/**
 * Code PySpark réel de chaque étape du pipeline Machine Learning, en extraits courts.
 * Source : backend/tensift/ml/features.py (M1), training.py (M2), registry.py et serving.py (M3).
 */
export const ML_SNIPPETS = {
  input: `# Table propre produite par le pipeline (phase 1), relevés rejetés exclus
propres = read_clean_table(spark, "data/processed/releves_propres")
releves = propres.where(F.col("statut") != "rejete")`,

  features: `from pyspark.sql import Window, functions as F

# Fenêtre par barrage sur le numéro du jour : décalages à la date EXACTE
par_barrage = Window.partitionBy("barrage_id").orderBy("jour_num")
def a(k):  # taux du même barrage exactement k jours plus tôt (k < 0) ou plus tard (k > 0), sinon NULL
    return F.first("taux_pct").over(par_barrage.rangeBetween(k, k))

table = (releves
  .withColumn("variation_1j_pts", F.col("taux_pct") - a(-1))
  .withColumn("variation_3j_pts", F.col("taux_pct") - a(-3))
  .withColumn("variation_7j_pts", F.col("taux_pct") - a(-7))
  .withColumn("ecart_moyenne_7j_pts", ...)      # 7 jours consécutifs exigés
  .withColumn("saison_sin", F.sin(angle_du_jour)).withColumn("saison_cos", F.cos(angle_du_jour))
  .withColumn("cible_taux_pct", a(+1)))         # taux du lendemain`,

  pipeline: `from pyspark.ml import Pipeline
from pyspark.ml.feature import StringIndexerModel, OneHotEncoder, VectorAssembler
from pyspark.ml.regression import LinearRegression

indexer   = StringIndexerModel.from_labels(barrages_du_referentiel, inputCol="barrage_id",
                                           outputCol="barrage_indice")
encoder   = OneHotEncoder(inputCols=["barrage_indice"], outputCols=["barrage_vecteur"])
assembler = VectorAssembler(inputCols=[*FEATURES_NUMERIQUES, "barrage_vecteur"], outputCol="features")
mise_en_forme = Pipeline(stages=[indexer, encoder, assembler])

regression = LinearRegression(labelCol="cible_variation_pts", regParam=0.01, solver="normal")`,

  split: `# Découpage dans le temps, jamais aléatoire
jours = sorted(r.date for r in jeu.select("date").distinct().collect())
coupure = jours[int(len(jours) * 0.75)]

entrainement = jeu.where(F.col("date_cible") < coupure)   # purge : cible avant le test
test         = jeu.where(F.col("date") >= coupure)

modele = regression.fit(entrainement)`,

  metrics: `from pyspark.ml.evaluation import RegressionEvaluator

prevu = (modele.transform(test)
  .withColumn("prediction_taux_pct", F.col("taux_pct") + F.col("prediction_variation_pts"))
  .withColumn("prediction_naive_taux_pct", F.col("taux_pct")))   # référence « demain = aujourd'hui »

for nom in ["rmse", "mae"]:
    RegressionEvaluator(labelCol="cible_taux_pct", predictionCol="prediction_taux_pct",
                        metricName=nom).evaluate(prevu)`,

  forecast: `# Registre versionné, puis service de prédiction (dernier modèle, sans réentraîner)
version = ModelRegistry("data/processed/modeles").save(resultat)    # v0001, v0002…

service = PredictionService(spark, ModelRegistry("data/processed/modeles"))
service.predict(releves_du_flux)    # taux à J + 1, pour le dernier jour de chaque barrage
# API : GET /api/mllib/previsions`,
};
