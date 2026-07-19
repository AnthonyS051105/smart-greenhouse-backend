from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.mqtt.subscriber import publish_command
from app.schemas import IrrigationTriggerIn, SensorReadingIn
from app.services.cloudinary_client import upload_image
from app.services.firestore_client import get_current_user, get_db
from app.services.sensor_service import save_sensor_reading

router = APIRouter(tags=["control"])


@router.post("/sensors")
def receive_sensor_reading(payload: SensorReadingIn):
    reading_id = save_sensor_reading(payload.model_dump())
    return {"status": "ok", "reading_id": reading_id}


@router.post("/images")
async def receive_image(plot_id: str = Form(...), file: UploadFile = File(...)):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")

    file_bytes = await file.read()
    image_url = upload_image(file_bytes)

    db = get_db()
    _, doc_ref = db.collection("crop_images").add(
        {
            "plot_id": plot_id,
            "image_url": image_url,
            "ripeness_class": None,
            "disease_class": None,
            "confidence_score": None,
            "timestamp": datetime.now(timezone.utc),
        }
    )
    return {"status": "ok", "image_id": doc_ref.id}


@router.post("/irrigation/trigger")
def trigger_irrigation(payload: IrrigationTriggerIn, user: dict = Depends(get_current_user)):
    db = get_db()

    plot_doc = db.collection("plots").document(payload.plot_id).get()
    if not plot_doc.exists:
        raise HTTPException(status_code=404, detail="Plot not found")

    try:
        publish_command(
            payload.device_id,
            {"action": payload.action, "duration_seconds": payload.duration_seconds},
        )
    except RuntimeError:
        raise HTTPException(status_code=503, detail="MQTT client is not available")

    db.collection("irrigation_events").add(
        {
            "plot_id": payload.plot_id,
            "device_id": payload.device_id,
            "action": payload.action,
            "duration_seconds": payload.duration_seconds,
            "trigger_type": "manual",
            "triggered_by": user.get("uid"),
            "timestamp": datetime.now(timezone.utc),
        }
    )

    return {"status": "triggered", "trigger_type": "manual"}
