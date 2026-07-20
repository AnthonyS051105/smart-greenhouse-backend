import os

from dotenv import load_dotenv

load_dotenv()

FIREBASE_CREDENTIALS = os.getenv("FIREBASE_CREDENTIALS", "")
FIREBASE_CREDENTIALS_JSON = os.getenv("FIREBASE_CREDENTIALS_JSON", "")
MQTT_BROKER_URL = os.getenv("MQTT_BROKER_URL", "")
MQTT_BROKER_PORT = int(os.getenv("MQTT_BROKER_PORT", "1883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")
MQTT_SENSOR_TOPIC = os.getenv("MQTT_SENSOR_TOPIC", "greenhouse/+/sensor")
MQTT_COMMAND_TOPIC_TEMPLATE = os.getenv(
    "MQTT_COMMAND_TOPIC_TEMPLATE", "greenhouse/{device_id}/command"
)
CLOUDINARY_URL = os.getenv("CLOUDINARY_URL", "")
MODEL_DIR = os.getenv("MODEL_DIR", "app/models")
