# API_DOCS.md — Smart Greenhouse Backend

Base URL (dev): `http://localhost:8000`
Base URL (prod): Railway deployment URL (lihat env `RAILWAY_STATIC_URL` / dashboard)

> Status: semua endpoint di bawah **sudah diimplementasikan dan diverifikasi jalan** (lihat `TASK.md` untuk detail testing). Beberapa endpoint belum menerapkan auth/role check — lihat "Ringkasan auth per endpoint" di bawah sebelum deploy ke production.

## Prinsip umum

- Backend ini **bukan** sumber data utama. Data terstruktur (users, listings, orders, chat, reviews) dikelola langsung oleh mobile app via Firebase SDK. Backend FastAPI hanya menangani hal yang butuh **MQTT** atau **inferensi model AI**.
- Endpoint yang butuh auth mewajibkan header:
  ```
  Authorization: Bearer <firebase_id_token>
  ```
  Token diverifikasi via Firebase Admin SDK. Response `401 Unauthorized` jika token tidak valid/kadaluarsa. **Saat ini baru `POST /irrigation/trigger` dan `GET /export/csv` yang menerapkan auth** — lihat tabel ringkasan di bawah. Endpoint lain (`/sensors`, `/images`, `/vision/analyze`, `/plots/{id}/irrigation/recommendation`, `/listings/auto-fill-health-score`) belum memvalidasi token sama sekali; ini perlu ditambahkan sebelum production karena endpoint tersebut menulis/membaca data per-plot tanpa memverifikasi kepemilikan.
- Tidak ada endpoint yang melakukan pengecekan **role** (mis. `farmer` vs `buyer`) — `get_current_user` hanya memverifikasi token valid, tidak membaca custom claim role. `POST /irrigation/trigger` memvalidasi bahwa `plot_id` ada di Firestore, tapi tidak memvalidasi bahwa user yang login adalah pemilik plot tsb.
- Semua response sukses berbentuk JSON kecuali disebutkan lain (mis. `/export/csv`).
- Format error standar:
  ```json
  { "detail": "pesan error" }
  ```

### Ringkasan auth per endpoint

| Endpoint | Auth wajib? |
|---|---|
| `GET /health` | Tidak |
| `POST /sensors` | Tidak |
| `POST /images` | Tidak |
| `POST /irrigation/trigger` | **Ya** (`Authorization: Bearer`) |
| `POST /vision/analyze` | Tidak |
| `GET /plots/{id}/irrigation/recommendation` | Tidak |
| `POST /listings/auto-fill-health-score` | Tidak |
| `GET /export/csv` | **Ya** (`Authorization: Bearer`) |

---

## Health Check

### `GET /health`

Cek status service. Tidak butuh auth.

**Response 200**
```json
{ "status": "ok" }
```

---

## Sensor & Aktuator (`control.py`)

### `POST /sensors`

Tidak butuh auth. Menerima data sensor dari ESP32 gateway (biasanya diteruskan dari broker MQTT, tapi juga tersedia via HTTP langsung untuk testing/fallback). Data ditulis ke Firestore collection `sensor_readings` dengan `timestamp` = waktu server saat request diterima (bukan dari payload).

**Request body** — hanya `plot_id` yang wajib, sisanya opsional (default `null` jika tidak dikirim):
```json
{
  "plot_id": "string",
  "temperature": 28.5,
  "humidity": 65.2,
  "pressure": 1012.3,
  "gas_level": null,
  "water_level": 72.0,
  "N": 40,
  "P": 20,
  "K": 30
}
```
Catatan: `temperature`, `humidity`, `water_level` dipakai `GET /plots/{id}/irrigation/recommendation`. `pressure`, `gas_level`, `N`, `P`, `K` disimpan dan bisa diekspor via `/export/csv`, tapi **tidak dipakai model AI manapun saat ini** — model actuator hanya butuh `temperature`, `humidity`, `water_level` (lihat bagian AI Inference).

**Response 200**
```json
{ "status": "ok", "reading_id": "abc123" }
```

**Errors**
- `422 Unprocessable Entity` — `plot_id` tidak dikirim atau tipe field lain tidak valid (validasi Pydantic).

---

### `POST /images`

Tidak butuh auth. Menerima upload gambar dari ESP-CAM (multipart/form-data), upload ke Cloudinary, simpan record di Firestore `crop_images` dengan `ripeness_class`/`disease_class`/`confidence_score` = `null`. **Tidak otomatis trigger inferensi vision** — panggil `POST /vision/analyze` dengan `image_id` hasil endpoint ini secara terpisah untuk mengisi hasil analisis.

**Request** — `multipart/form-data`
| Field | Tipe | Keterangan |
|---|---|---|
| `plot_id` | string | wajib |
| `file` | file, `content_type` harus diawali `image/` | wajib |

**Response 200**
```json
{ "status": "ok", "image_id": "img_456" }
```

**Errors**
- `400 Bad Request` — `file` tidak ada atau `content_type` bukan `image/*`.
- `422 Unprocessable Entity` — `plot_id` tidak dikirim.

---

### `POST /irrigation/trigger`

Auth wajib. Override manual dari aplikasi petani — mempublish perintah ke MQTT topic `greenhouse/{device_id}/command` dan mencatat `irrigation_events` (dengan `triggered_by` = `uid` dari token). Tidak ada pengecekan role atau kepemilikan plot — endpoint hanya memvalidasi `plot_id` ada di Firestore.

**Request body**
```json
{
  "plot_id": "string",
  "device_id": "string",
  "action": "irrigation_on",
  "duration_seconds": 30
}
```

**Response 200**
```json
{ "status": "triggered", "trigger_type": "manual" }
```

**Errors**
- `401 Unauthorized` — token tidak ada/tidak valid.
- `404 Not Found` — `plot_id` tidak ditemukan di Firestore.
- `503 Service Unavailable` — MQTT client belum siap/gagal connect.

---

## AI Inference (`ai.py`)

### `POST /vision/analyze`

Tidak butuh auth. Menjalankan model klasifikasi ripeness (transfer learning, PyTorch) terhadap satu gambar, lalu (jika dipanggil dengan `image_id`) update Firestore `crop_images`.

**Model:** `fruit_ripeness_efficientnet_b0.pth` — input **224×224 RGB**, normalisasi ImageNet (`mean=[0.485,0.456,0.406]`, `std=[0.229,0.224,0.225]`). `class_names`: **`Overipe`, `Ripe`, `Unripe`** (urutan sesuai checkpoint).

**Request** — `multipart/form-data`, salah satu dari:
- Field `file` (upload gambar baru — hasil TIDAK ditulis ke Firestore, hanya dikembalikan), atau
- Field `image_id` (pakai gambar yang sudah ada di `crop_images`; hasil DITULIS ke dokumen tsb)

**Response 200**
```json
{
  "image_id": "img_456",
  "ripeness_class": "Ripe",
  "confidence_score": 0.94
}
```
`image_id` bernilai `null` bila request memakai `file` langsung tanpa `image_id`.

**Errors**
- `400 Bad Request` — tidak ada `file` maupun `image_id` yang dikirim.
- `404 Not Found` — `image_id` tidak ditemukan di `crop_images`.

---

### `GET /plots/{id}/irrigation/recommendation`

Tidak butuh auth. Mengembalikan rekomendasi status ON/OFF untuk 2 aktuator berdasarkan sensor reading **terbaru** dari plot tsb (diambil dari Firestore `sensor_readings`, diurutkan `timestamp` descending).

**Model:** 2 classifier terpisah (Random Forest / XGBoost, dipilih otomatis via tuning saat training) dari `iot-agriculture-ml.ipynb` — **klasifikasi ON/OFF**, bukan regresi durasi. Hanya memprediksi **`Fan_actuator_status`** dan **`Water_pump_actuator_status`** (model untuk `Watering_plant_pump_status` belum ada/tidak dilatih).

**5 fitur input** (di-scale dengan `StandardScaler` sebelum masuk model), sumber tiap fitur:
| Fitur model | Sumber |
|---|---|
| `tempreature` *(nama field model, bukan typo backend)* | `temperature` dari sensor reading terbaru plot |
| `humidity` | `humidity` dari sensor reading terbaru plot |
| `water_level` | `water_level` dari sensor reading terbaru plot (soil moisture) |
| `hour` | jam saat ini di **server** (timezone `Asia/Jakarta`), bukan dari request/client |
| `minute` | menit saat ini di **server** (timezone `Asia/Jakarta`), bukan dari request/client |

> Catatan kontrak: rencana awal proyek menyebut endpoint ini mengembalikan `recommended_duration_sec` (model regresi) untuk 3 aktuator. Model yang benar-benar dilatih adalah klasifikasi ON/OFF untuk 2 aktuator dengan 5 fitur di atas. Response di bawah mengikuti model aktual.

**Path params**
| Param | Tipe | Keterangan |
|---|---|---|
| `id` | string | `plot_id` |

**Response 200**
```json
{
  "plot_id": "string",
  "based_on_reading_id": "abc123",
  "recommendation": {
    "Fan_actuator_status": "ON",
    "Water_pump_actuator_status": "OFF"
  },
  "generated_at": "2026-07-20T10:00:00+07:00"
}
```

**Errors**
- `404 Not Found` — tidak ada sensor reading untuk plot ini.
- `422 Unprocessable Entity` — sensor reading terbaru ada tapi field `temperature`/`humidity`/`water_level`-nya `null`/kosong.

---

### `POST /listings/auto-fill-health-score`

Tidak butuh auth. Menghitung `health_score` dari hasil inferensi vision terbaru pada suatu plot, untuk prefill form pembuatan listing di mobile app (listing sendiri ditulis langsung ke Firestore oleh mobile, bukan oleh endpoint ini).

**Formula:** `health_score = round(base_score[ripeness_class] * confidence_score)`, dengan `base_score`: `Ripe=100`, `Unripe=70`, `Overipe=40`. Jika `ripeness_class` di luar 3 nilai ini, `base_score` default `50`. Jika `confidence_score` dokumen bernilai `null`, dipakai `1.0`.

**Request** — `multipart/form-data`
| Field | Tipe | Keterangan |
|---|---|---|
| `plot_id` | string | wajib |

**Response 200**
```json
{
  "health_score": 87,
  "source_image_id": "img_456"
}
```

**Errors**
- `404 Not Found` — belum ada `crop_images` dengan `ripeness_class` terisi (hasil `/vision/analyze`) untuk plot ini.

---

## Export (`export.py`)

### `GET /export/csv`

Auth wajib. Export riwayat sensor reading suatu plot ke file CSV. Tidak ada pengecekan kepemilikan plot — user manapun yang login bisa export data plot manapun asalkan tahu `plot_id`.

**Query params**
| Param | Tipe | Wajib | Keterangan |
|---|---|---|---|
| `plot_id` | string | ya | ID plot |
| `start_date` | string (ISO 8601, mis. `2026-07-01T00:00:00`) | tidak | filter `timestamp >=` |
| `end_date` | string (ISO 8601) | tidak | filter `timestamp <=` |

**Response 200** — `Content-Type: text/csv`, header `Content-Disposition: attachment; filename="sensor_readings_{plot_id}.csv"`
```csv
timestamp,temperature,humidity,pressure,gas_level,water_level,N,P,K
2026-07-19T08:00:00Z,28.5,65.2,1012.3,,72.0,40,20,30
```

**Errors**
- `401 Unauthorized` — token tidak ada/tidak valid.
- `400 Bad Request` — `start_date`/`end_date` bukan format ISO 8601 yang valid (`datetime.fromisoformat` gagal parse).

---

## Referensi Firestore Collections (dibaca/ditulis backend)

| Collection | Ditulis oleh backend saat | Dibaca oleh backend saat |
|---|---|---|
| `sensor_readings` | `POST /sensors`, MQTT subscriber (`on_message`) | `GET /plots/{id}/irrigation/recommendation`, `GET /export/csv` |
| `crop_images` | `POST /images`, `POST /vision/analyze` (jika pakai `image_id`) | `POST /vision/analyze` (jika pakai `image_id`), `POST /listings/auto-fill-health-score` |
| `irrigation_events` | `POST /irrigation/trigger` | — |
| `plots` | — | `POST /irrigation/trigger` (hanya cek dokumen ada, tidak validasi kepemilikan) |

Collection lain (`users`, `farms`, `listings`, `orders`, `chat_messages`, `reviews`) dikelola langsung oleh mobile app via Firebase SDK — backend tidak membaca/menulisnya.

## MQTT Topics

| Topic | Arah | Payload |
|---|---|---|
| `greenhouse/{device_id}/sensor` | device → backend | JSON sensor reading (lihat `POST /sensors`) |
| `greenhouse/{device_id}/command` | backend → device | JSON perintah aktuator, dipublish dari `POST /irrigation/trigger` |
