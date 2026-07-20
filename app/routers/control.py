import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.mqtt.subscriber import publish_command
from app.schemas import IrrigationTriggerIn, SensorReadingIn
from app.services.cloudinary_client import upload_image
from app.services.firestore_client import get_current_user, get_db
from app.services.sensor_service import save_sensor_reading

router = APIRouter(tags=["control"])

# Command diabaikan firmware jika diterima setelah waktu ini
# (shared/data-contracts.md §1.2, IOT-FR-12).
COMMAND_EXPIRY_SECONDS = 30


@router.post("/sensors")
def receive_sensor_reading(payload: SensorReadingIn):
    reading_id = save_sensor_reading(payload.model_dump())
    return {"status": "ok", "reading_id": reading_id}


@router.post("/images")
async def receive_image(
    device_id: str = Form(...),
    plot_id: str = Form(...),
    image: UploadFile = File(...),
):
    if not image.content_type or not image.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")

    file_bytes = await image.read()
    image_url = upload_image(file_bytes)

    db = get_db()
    _, doc_ref = db.collection("crop_images").add(
        {
            "device_id": device_id,
            "plot_id": plot_id,
            "image_url": image_url,
            "ripeness_class": None,
            "disease_class": None,
            "confidence_score": None,
            "timestamp": datetime.now(timezone.utc),
        }
    )
    return {"status": "ok", "image_id": doc_ref.id, "image_url": image_url}


@router.post("/irrigation/trigger")
def trigger_irrigation(payload: IrrigationTriggerIn, user: dict = Depends(get_current_user)):
    db = get_db()

    plot_doc = db.collection("plots").document(payload.plot_id).get()
    if not plot_doc.exists:
        raise HTTPException(status_code=404, detail="Plot not found")

    now = datetime.now(timezone.utc)
    command_id = f"cmd-{now.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    expires_at = now + timedelta(seconds=COMMAND_EXPIRY_SECONDS)

    try:
        publish_command(
            payload.device_id,
            {
                "command_id": command_id,
                "timestamp": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "actuator": payload.actuator,
                "action": payload.action,
                "duration_seconds": payload.duration_seconds or 0,
                "expires_at": expires_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "source": "manual",
            },
        )
    except RuntimeError:
        raise HTTPException(status_code=503, detail="MQTT client is not available")

    db.collection("irrigation_events").add(
        {
            "plot_id": payload.plot_id,
            "device_id": payload.device_id,
            "actuator": payload.actuator,
            "action": payload.action,
            "duration_seconds": payload.duration_seconds,
            "trigger_type": "manual",
            "triggered_by": user.get("uid"),
            "timestamp": now,
        }
    )

    return {"status": "triggered", "trigger_type": "manual"}
