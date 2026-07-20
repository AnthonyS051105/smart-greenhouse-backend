from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

import requests
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.services.actuator_model import predict_actuators
from app.services.firestore_client import get_db
from app.services.vision_model import predict_ripeness

router = APIRouter(tags=["ai"])

SERVER_TIMEZONE = ZoneInfo("Asia/Jakarta")

# Trained actuator model's feature_cols use the sensor CSV's original
# (typo'd) column name "tempreature" — map from our Firestore field
# "temperature" to that name when building the model input. "water_level"
# is populated from the IoT hardware's actual "soil_moisture" field (same
# physical quantity, see app/services/sensor_service.py) since the trained
# model's feature name predates the IoT sensor swap documented in
# shared/Architecture.md ADR-07.
SENSOR_FIELD_TO_MODEL_FEATURE = {
    "tempreature": "temperature",
    "humidity": "humidity",
    "water_level": "water_level",
}


@router.post("/vision/analyze")
async def analyze_vision(
    file: Optional[UploadFile] = File(default=None),
    image_id: Optional[str] = Form(default=None),
):
    if file is None and image_id is None:
        raise HTTPException(status_code=400, detail="Provide either 'file' or 'image_id'")

    db = get_db()
    image_doc_ref = None

    if file is not None:
        image_bytes = await file.read()
    else:
        image_doc_ref = db.collection("crop_images").document(image_id)
        image_doc = image_doc_ref.get()
        if not image_doc.exists:
            raise HTTPException(status_code=404, detail="image_id not found")
        image_url = image_doc.to_dict().get("image_url")
        response = requests.get(image_url, timeout=10)
        response.raise_for_status()
        image_bytes = response.content

    result = predict_ripeness(image_bytes)

    if image_doc_ref is not None:
        image_doc_ref.update(
            {
                "ripeness_class": result["ripeness_class"],
                "confidence_score": result["confidence_score"],
            }
        )

    return {"image_id": image_id, **result}


@router.get("/plots/{plot_id}/irrigation/recommendation")
def get_irrigation_recommendation(plot_id: str):
    db = get_db()

    readings = (
        db.collection("sensor_readings")
        .where("plot_id", "==", plot_id)
        .order_by("timestamp", direction="DESCENDING")
        .limit(1)
        .get()
    )
    if not readings:
        raise HTTPException(status_code=404, detail="No sensor reading found for this plot")

    reading = readings[0].to_dict()

    missing = [
        field
        for field in ("temperature", "humidity", "water_level")
        if reading.get(field) is None
    ]
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Latest sensor reading is missing required field(s): {', '.join(missing)}",
        )

    now = datetime.now(SERVER_TIMEZONE)
    model_features = {
        "tempreature": reading["temperature"],
        "humidity": reading["humidity"],
        "water_level": reading["water_level"],
        "hour": now.hour,
        "minute": now.minute,
    }

    recommendation = predict_actuators(model_features)

    return {
        "plot_id": plot_id,
        "based_on_reading_id": readings[0].id,
        "recommendation": recommendation,
        "generated_at": now.isoformat(),
    }


RIPENESS_HEALTH_SCORE = {
    "Ripe": 100,
    "Unripe": 70,
    "Overipe": 40,
}


@router.post("/listings/auto-fill-health-score")
def auto_fill_health_score(plot_id: str = Form(...)):
    db = get_db()

    images = (
        db.collection("crop_images")
        .where("plot_id", "==", plot_id)
        .where("ripeness_class", "!=", None)
        .order_by("ripeness_class")
        .order_by("timestamp", direction="DESCENDING")
        .limit(1)
        .get()
    )
    if not images:
        raise HTTPException(
            status_code=404, detail="No analyzed crop image found for this plot"
        )

    image_doc = images[0]
    data = image_doc.to_dict()
    ripeness_class = data["ripeness_class"]
    confidence = data.get("confidence_score", 1.0)

    base_score = RIPENESS_HEALTH_SCORE.get(ripeness_class, 50)
    health_score = round(base_score * confidence)

    return {"health_score": health_score, "source_image_id": image_doc.id}
