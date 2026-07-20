import json
import logging

import paho.mqtt.client as mqtt

from app.config import (
    MQTT_BROKER_PORT,
    MQTT_BROKER_URL,
    MQTT_COMMAND_TOPIC_TEMPLATE,
    MQTT_PASSWORD,
    MQTT_SENSOR_TOPIC,
    MQTT_USERNAME,
)
from app.services.sensor_service import save_sensor_reading

logger = logging.getLogger(__name__)

_client: mqtt.Client | None = None


def _on_connect(client, userdata, flags, reason_code, properties=None):
    logger.info("MQTT connected (reason_code=%s), subscribing to %s", reason_code, MQTT_SENSOR_TOPIC)
    client.subscribe(MQTT_SENSOR_TOPIC)


def _on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
    except (UnicodeDecodeError, json.JSONDecodeError):
        logger.warning("Ignoring malformed MQTT payload on %s", msg.topic)
        return

    try:
        reading_id = save_sensor_reading(payload)
        logger.info("Stored sensor reading %s from topic %s", reading_id, msg.topic)
    except Exception:
        logger.exception("Failed to store sensor reading from topic %s", msg.topic)


def start_mqtt_client() -> mqtt.Client:
    """Creates, connects, and starts the MQTT client's network loop
    in a background thread. Call once at FastAPI startup."""
    global _client
    if _client is not None:
        return _client

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if MQTT_USERNAME:
        client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
    if MQTT_BROKER_PORT == 8883:
        client.tls_set()
    client.on_connect = _on_connect
    client.on_message = _on_message

    try:
        # connect_async + loop_start: koneksi & reconnect ditangani di
        # background thread oleh paho-mqtt sendiri, tidak memblokir startup
        # FastAPI. connect() sinkron sebelumnya bisa membuat lifespan() gagal
        # (dan seluruh app crash) kalau broker MQTT lambat/tidak responsif.
        client.connect_async(MQTT_BROKER_URL, MQTT_BROKER_PORT)
        client.loop_start()
    except Exception:
        logger.exception("Gagal memulai koneksi MQTT awal, akan tetap dicoba di background")

    _client = client
    return client


def stop_mqtt_client():
    global _client
    if _client is not None:
        _client.loop_stop()
        _client.disconnect()
        _client = None


def publish_command(device_id: str, payload: dict):
    """Publishes an actuator command to greenhouse/{device_id}/command."""
    if _client is None:
        raise RuntimeError("MQTT client is not started")
    topic = MQTT_COMMAND_TOPIC_TEMPLATE.format(device_id=device_id)
    _client.publish(topic, json.dumps(payload))
