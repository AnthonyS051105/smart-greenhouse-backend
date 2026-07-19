from datetime import datetime, timezone

from app.services.firestore_client import get_db


def save_sensor_reading(data: dict) -> str:
    """Writes a sensor reading to Firestore `sensor_readings` and
    returns the new document id. Shared by POST /sensors and the
    MQTT subscriber so both paths store data identically."""
    db = get_db()
    payload = {
        "plot_id": data.get("plot_id"),
        "temperature": data.get("temperature"),
        "humidity": data.get("humidity"),
        "pressure": data.get("pressure"),
        "gas_level": data.get("gas_level"),
        "water_level": data.get("water_level"),
        "N": data.get("N"),
        "P": data.get("P"),
        "K": data.get("K"),
        "timestamp": datetime.now(timezone.utc),
    }
    _, doc_ref = db.collection("sensor_readings").add(payload)
    return doc_ref.id
