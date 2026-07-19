from typing import Optional

from pydantic import BaseModel


class SensorReadingIn(BaseModel):
    plot_id: str
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    pressure: Optional[float] = None
    gas_level: Optional[float] = None
    water_level: Optional[float] = None
    N: Optional[float] = None
    P: Optional[float] = None
    K: Optional[float] = None


class IrrigationTriggerIn(BaseModel):
    plot_id: str
    device_id: str
    action: str
    duration_seconds: Optional[int] = None
