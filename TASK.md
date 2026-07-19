# TASK.md — Smart Greenhouse Backend (FastAPI + Firebase)

Rencana implementasi backend, mengacu ke `Rencana_Development_Smart_Greenhouse_Marketplace.md` (project AI, folder sebelah) dan kondisi scaffold saat ini (hanya `/health` yang jalan, sisanya file kosong).

## Catatan penting sebelum mulai

- **Model ripeness (`fruit-ripeness-transfer-learning.ipynb`)**: PyTorch, tersimpan sebagai checkpoint `.pth` (`state_dict` + `class_names` + `model_name` + `img_size`) di `/kaggle/working/` — **belum ada di repo ini**. Harus didownload dari Kaggle lalu ditaruh di `app/models/`.
- **Model IoT (`iot-agriculture-ml.ipynb`)**: scikit-learn/XGBoost, **belum pernah di-save** (tidak ada `joblib.dump`/`pickle.dump` di notebook). Perlu ditambahkan cell save model dulu sebelum bisa dipakai backend.
- **Mismatch dengan rencana**: dokumen rencana menyebut model irigasi sebagai *regresi* (durasi/volume detik). Notebook aktual adalah **multi-output klasifikasi ON/OFF** untuk 3 aktuator (`Fan_actuator_status`, `Watering_plant_pump_status`, `Water_pump_actuator_status`) dari 7 fitur (`temperature, humidity, water_level, N, P, K, hour`). Endpoint `/plots/{id}/irrigation/recommendation` di rencana mengasumsikan `recommended_duration_sec` — perlu diputuskan: adaptasi response jadi status ON/OFF, atau retrain model regresi. Task di bawah mengikuti kondisi model klasifikasi yang nyata ada, dengan catatan endpoint bisa berubah kalau model regresi baru dibuat.
- Backend **tidak menyimpan data sendiri** — semua data terstruktur ke Firestore, file gambar ke Cloudinary, auth via Firebase Auth (verifikasi token di setiap request), notifikasi via FCM (dikirim dari mobile/Firestore trigger, bukan tanggung jawab backend kecuali disebutkan).

---

## Fase 0 — Setup & Konfigurasi

- [ ] Lengkapi `requirements.txt`: tambah `python-multipart` (upload file), `torch`, `torchvision` (inference ripeness), `scikit-learn`, `xgboost`, `joblib` (inference IoT), `pandas`, `numpy`.
- [ ] Isi `.env.example` lengkap: `FIREBASE_CREDENTIALS` (path service account JSON), `MQTT_BROKER_URL`, `MQTT_USERNAME`, `MQTT_PASSWORD`, `CLOUDINARY_URL`, tambahkan `MQTT_TOPIC_SENSOR_PREFIX`, `MQTT_TOPIC_COMMAND_PREFIX` jika perlu, `MODEL_DIR`.
- [ ] Setup Firebase Admin SDK init di `app/services/firestore_client.py` (baca `FIREBASE_CREDENTIALS`, expose `db` client dan helper `verify_id_token`).
- [ ] Tulis dependency FastAPI `get_current_user` (verifikasi Firebase ID token dari header `Authorization: Bearer <token>`) untuk dipakai semua route yang butuh auth.
- [ ] `app/main.py`: include semua router (`control`, `ai`, `export`), jalankan MQTT subscriber sebagai background task di `startup` event, tambah CORS middleware.

## Fase 1 — Model AI: siapkan artifact

- [ ] Jalankan `fruit-ripeness-transfer-learning.ipynb` sampai selesai, download `fruit_ripeness_<model_name>.pth`, taruh di `app/models/fruit_ripeness.pth`.
- [ ] Tambah cell save di `iot-agriculture-ml.ipynb` (`joblib.dump` per target di `final_models`, plus `StandardScaler`), jalankan, download hasilnya ke `app/models/actuator_fan.joblib`, `actuator_watering_pump.joblib`, `actuator_water_pump.joblib`, `actuator_scaler.joblib`.
- [ ] Dokumentasikan `class_names` aktual hasil training ripeness (ambil dari checkpoint) — update API_DOCS.md dengan label pasti.
- [ ] Tambahkan `app/models/` (file besar `.pth`/`.joblib`) ke strategi penyimpanan: commit langsung jika kecil, atau pakai Git LFS / download-on-deploy dari Cloudinary/GCS jika besar — putuskan sebelum deploy ke Railway.

## Fase 2 — Layer inferensi AI (`app/services/`)

- [ ] `app/services/vision_model.py`: load checkpoint `.pth` sekali saat startup (module-level singleton), fungsi `predict_ripeness(image_bytes) -> {class_name, confidence}` — resize 224x224, normalize ImageNet mean/std, `torch.no_grad()`, softmax untuk confidence.
- [ ] `app/services/actuator_model.py`: load 3 model + scaler sekali saat startup, fungsi `predict_actuators(features: dict) -> {fan, watering_pump, water_pump}` — scale fitur `[temperature, humidity, water_level, N, P, K, hour]`, predict per target.
- [ ] `app/services/cloudinary_client.py`: helper upload image (dari ESP-CAM atau listing) ke Cloudinary, return URL.

## Fase 3 — Router `control.py` (sensor & aktuator)

- [ ] `POST /sensors` — terima data sensor dari ESP32 gateway (via HTTP atau diteruskan dari MQTT subscriber), simpan ke Firestore `sensor_readings`, return `{status:"ok", reading_id}`.
- [ ] `POST /images` — terima multipart image dari ESP-CAM, upload ke Cloudinary, simpan record awal di `crop_images` (tanpa hasil AI), trigger inferensi vision (langsung atau via `/vision/analyze` internal call), return `{status:"ok", image_id}`.
- [ ] `POST /irrigation/trigger` — auth required (role farmer), publish MQTT command ke `greenhouse/{device_id}/command`, catat `irrigation_events` (`trigger_type:"manual"`), return `{status:"triggered", trigger_type:"manual"}`.

## Fase 4 — Router `ai.py` (inferensi & rekomendasi)

- [ ] `POST /vision/analyze` — terima `image_id` atau file, panggil `vision_model.predict_ripeness`, update `crop_images` di Firestore dengan `ripeness_class`, `confidence_score`, return hasil.
- [ ] `GET /plots/{id}/irrigation/recommendation` — ambil sensor reading terbaru plot dari Firestore, susun fitur `[temperature, humidity, water_level, N, P, K, hour]` (perlu klarifikasi sumber `water_level`/`N`/`P`/`K` — sensor belum tentu kirim ini, cek kompatibilitas dengan hardware ESP32/DHT11/BME280 aktual), panggil `actuator_model.predict_actuators`, return status per aktuator + confidence.
- [ ] `POST /listings/auto-fill-health-score` — auth required (role farmer), ambil `crop_images` terbaru untuk `plot_id`, hitung `health_score` dari `ripeness_class`/`confidence_score`, return `{health_score, source_image_id}` (dipakai mobile untuk prefill form listing sebelum ditulis ke Firestore langsung dari app).

## Fase 5 — Router `export.py`

- [ ] `GET /export/csv?plot_id=` — auth required, query `sensor_readings` by `plot_id` dari Firestore, generate CSV in-memory (pakai `io.StringIO` + `csv` module atau `pandas.DataFrame.to_csv`), return `StreamingResponse` dengan header `Content-Disposition: attachment`.

## Fase 6 — MQTT (`app/mqtt/subscriber.py`)

- [ ] Implementasi `paho-mqtt` client: connect ke `MQTT_BROKER_URL`, subscribe `greenhouse/+/sensor`.
- [ ] Callback `on_message`: parse payload JSON, tulis ke Firestore `sensor_readings` (reuse logic yang sama dengan `POST /sensors` — pertimbangkan taruh logic ini di service bersama).
- [ ] Fungsi `publish_command(device_id, payload)` dipakai oleh `POST /irrigation/trigger`.
- [ ] Jalankan sebagai background task via `asyncio` di FastAPI `startup`, graceful disconnect di `shutdown`.

## Fase 7 — Testing & validasi

- [ ] Unit test service inferensi (vision & actuator) dengan sample image/data dummy, pastikan tidak crash dan output format sesuai kontrak API.
- [ ] Test manual tiap endpoint dengan Postman/httpie termasuk auth header valid & invalid.
- [ ] Test `/export/csv` dengan plot yang punya banyak & nol data.
- [ ] Test MQTT end-to-end pakai broker publik (mis. HiveMQ public / Mosquitto lokal) sebelum hardware asli tersedia.

## Fase 8 — Deploy

- [ ] Pastikan semua env var terisi di Railway dashboard (bukan hardcoded), sesuai checklist rencana Ch. 10–11.
- [ ] Cek `railway.json` startCommand cocok dengan struktur final `app.main:app`.
- [ ] Smoke test `/health` dan satu endpoint tiap router setelah deploy.
- [ ] Update `README.md` (masih kosong) dengan cara run lokal, env var yang dibutuhkan, dan link API_DOCS.md.

---

## Open questions untuk didiskusikan dengan tim

1. Apakah `/plots/{id}/irrigation/recommendation` tetap pakai kontrak `recommended_duration_sec` dari rencana awal, atau diubah ke status ON/OFF per aktuator sesuai model yang benar-benar ada?
2. Fitur `water_level`, `N`, `P`, `K` dibutuhkan model IoT tapi hardware yang disebut di rencana (DHT11 + BME280 + gas sensor) belum tentu mengukur ini — perlu konfirmasi sensor apa yang benar-benar terpasang, atau apakah nilai default/estimasi dipakai.
3. Ukuran file model (`.pth` bisa puluhan-ratusan MB) — commit ke git, Git LFS, atau load dari Cloudinary saat startup?
