"""Phase 3 : Spark MLlib.

    features.py  M1 : jeu de features (table propre → variables d'entrée, cible, vecteur MLlib), sans entraînement
    training.py  M2 : découpage temporel, régression linéaire MLlib, évaluation contre la référence naïve
    registry.py  M3 : registre versionné des modèles (enregistrement, liste, rechargement sans réentraîner)
    serving.py   M3 : service de prédiction (dernier modèle chargé automatiquement)
    __main__.py  commandes : python -m tensift.ml features | entrainer | predire

Les noms ci-dessous sont importés au premier usage : importer le registre (fichiers JSON) ne charge pas PySpark,
ce qui permet à l'API de lister les modèles sans démarrer Spark.
"""

from importlib import import_module

_EXPORTS = {
    "features": ("DEFAULT_HORIZON_DAYS", "FEATURES_COL", "LABEL_COL", "NUMERIC_FEATURES", "barrage_labels",
                 "build_feature_dataset", "build_feature_table", "feature_names", "feature_pipeline", "feature_report"),
    "training": ("MODEL_PARAMS", "TRAIN_FRACTION", "TemporalSplit", "TrainingResult", "evaluate", "load_model",
                 "predict", "regression", "save_model", "temporal_split", "train_and_evaluate"),
    "registry": ("LoadedModel", "ModelNotFound", "ModelRegistry"),
    "serving": ("PredictionService",),
}
_MODULE_OF = {name: module for module, names in _EXPORTS.items() for name in names}
__all__ = list(sorted(_MODULE_OF))  # noqa: PLE0605 — liste calculée à partir de _EXPORTS


def __getattr__(name):
    if name in _MODULE_OF:
        return getattr(import_module(f".{_MODULE_OF[name]}", __name__), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
