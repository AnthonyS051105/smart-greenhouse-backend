from typing import Optional

from pydantic import BaseModel


class SensorReadingIn(BaseModel):
    """Skema sesuai shared/data-contracts.md §1.1. `plot_id` ditambahkan
    (tidak ada di kontrak MQTT asli, yang mengidentifikasi via device_id)
    karena Firestore sensor_readings (§3.4) berelasi ke plot, bukan device
    -- firmware IoT menyertakannya di payload sensor untuk memudahkan
    penulisan langsung tanpa lookup device_id->plot_id di backend."""

    device_id: str
    plot_id: str
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    soil_moisture: Optional[float] = None
    light_intensity: Optional[float] = None


class IrrigationTriggerIn(BaseModel):
    """Body POST /irrigation/trigger (shared/data-contracts.md §4.4)."""

    plot_id: str
    device_id: str
    actuator: str  # "irrigation" | "ventilation"
    action: str    # "open" | "close"
    duration_seconds: Optional[int] = None
