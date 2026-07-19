import os

import joblib

from app.config import MODEL_DIR

_scaler = None
_models: dict = {}
_feature_cols: list[str] = []
_target_cols: list[str] = []


def load_actuator_models():
    global _scaler, _models, _feature_cols, _target_cols
    if _models:
        return

    metadata = joblib.load(os.path.join(MODEL_DIR, "actuator_metadata.joblib"))
    _feature_cols = metadata["feature_cols"]
    _target_cols = metadata["target_cols"]

    _scaler = joblib.load(os.path.join(MODEL_DIR, "actuator_scaler.joblib"))
    for target in _target_cols:
        _models[target] = joblib.load(os.path.join(MODEL_DIR, f"actuator_{target}.joblib"))


def predict_actuators(features: dict) -> dict:
    """features must contain all keys in _feature_cols (e.g. tempreature,
    humidity, water_level, hour, minute). Returns {target: "ON"|"OFF"}."""
    if not _models:
        load_actuator_models()

    ordered_values = [[features[col] for col in _feature_cols]]
    scaled = _scaler.transform(ordered_values)

    result = {}
    for target, model in _models.items():
        prediction = model.predict(scaled)[0]
        result[target] = "ON" if prediction == 1 else "OFF"
    return result


def get_feature_cols() -> list[str]:
    if not _feature_cols:
        load_actuator_models()
    return _feature_cols
