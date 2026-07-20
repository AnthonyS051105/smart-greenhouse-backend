from datetime import datetime, timezone

from app.services.firestore_client import get_db


def save_sensor_reading(data: dict) -> str:
    """Writes a sensor reading to Firestore `sensor_readings` and
    returns the new document id. Shared by POST /sensors and the
    MQTT subscriber so both paths store data identically.

    Fields follow shared/data-contracts.md §1.1/§3.4 (device_id, plot_id,
    temperature, humidity, soil_moisture, light_intensity). `water_level`
    is additionally stored as an alias of `soil_moisture` -- same physical
    quantity (soil moisture %) -- because the already-trained actuator
    model (app/services/actuator_model.py) was fit with a feature literally
    named "water_level" and retraining is out of scope here."""
    db = get_db()
    soil_moisture = data.get("soil_moisture")
    payload = {
        "device_id": data.get("device_id"),
        "plot_id": data.get("plot_id"),
        "temperature": data.get("temperature"),
        "humidity": data.get("humidity"),
        "soil_moisture": soil_moisture,
        "light_intensity": data.get("light_intensity"),
        "water_level": soil_moisture,
        "timestamp": datetime.now(timezone.utc),
    }
    _, doc_ref = db.collection("sensor_readings").add(payload)
    return doc_ref.id
