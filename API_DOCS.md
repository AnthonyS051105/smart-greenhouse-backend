# API_DOCS.md — Smart Greenhouse Backend

Base URL (dev): `http://localhost:8000`
Base URL (prod): Railway deployment URL (lihat env `RAILWAY_STATIC_URL` / dashboard)

> Status: dokumen ini mendeskripsikan kontrak API yang **direncanakan** — lihat `TASK.md` untuk progres implementasi. Endpoint yang belum diimplementasi ditandai `[TODO]`.

## Prinsip umum

- Backend ini **bukan** sumber data utama. Data terstruktur (users, listings, orders, chat, reviews) dikelola langsung oleh mobile app via Firebase SDK. Backend FastAPI hanya menangani hal yang butuh **MQTT** atau **inferensi model AI**.
- Semua endpoint (kecuali `/health`) mewajibkan header:
  ```
  Authorization: Bearer <firebase_id_token>
  ```
  Token diverifikasi via Firebase Admin SDK. Response `401 Unauthorized` jika token tidak valid/kadaluarsa.
- Semua response sukses berbentuk JSON kecuali disebutkan lain (mis. `/export/csv`).
- Format error standar:
  ```json
  { "detail": "pesan error" }
  ```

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

### `POST /sensors` `[TODO]`

Menerima data sensor dari ESP32 gateway (biasanya diteruskan dari broker MQTT, tapi juga tersedia via HTTP langsung untuk testing/fallback). Data ditulis ke Firestore collection `sensor_readings`.

**Request body**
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
Catatan: `pressure`, `gas_level` berasal dari BME280/sensor gas sesuai hardware di rencana. `water_level`, `N`, `P`, `K` dibutuhkan oleh model rekomendasi aktuator — perlu dikonfirmasi sumber datanya (lihat `TASK.md` open questions).

**Response 200**
```json
{ "status": "ok", "reading_id": "abc123" }
```

---

### `POST /images` `[TODO]`

Menerima upload gambar dari ESP-CAM (multipart/form-data), upload ke Cloudinary, simpan record di Firestore `crop_images`, lalu trigger inferensi vision.

**Request** — `multipart/form-data`
| Field | Tipe | Keterangan |
|---|---|---|
| `plot_id` | string | wajib |
| `file` | file (image/jpeg, image/png) | wajib |

**Response 200**
```json
{ "status": "ok", "image_id": "img_456" }
```

---

### `POST /irrigation/trigger` `[TODO]`

Override manual dari aplikasi petani — mempublish perintah ke MQTT topic `greenhouse/{device_id}/command` dan mencatat `irrigation_events`. Role: `farmer`.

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
- `403 Forbidden` — user bukan role `farmer` atau bukan pemilik plot.
- `404 Not Found` — `plot_id`/`device_id` tidak ditemukan.

---

## AI Inference (`ai.py`)

### `POST /vision/analyze` `[TODO]`

Menjalankan model klasifikasi ripeness (transfer learning, PyTorch) terhadap satu gambar, lalu update Firestore `crop_images`.

**Model:** `fruit_ripeness_<mobilenet_v2|resnet50|efficientnet_b0>.pth` — input **224×224 RGB**, normalisasi ImageNet (`mean=[0.485,0.456,0.406]`, `std=[0.229,0.224,0.225]`). Daftar `class_names` ditentukan oleh dataset training (dynamic dari folder) — **akan diisi setelah checkpoint final tersedia**, lihat `TASK.md` Fase 1.

**Request** — salah satu dari:
- `multipart/form-data` dengan field `file` (upload gambar baru), atau
- JSON `{ "image_id": "img_456" }` (pakai gambar yang sudah ada di `crop_images`)

**Response 200**
```json
{
  "image_id": "img_456",
  "ripeness_class": "string (lihat class_names aktual di TASK.md)",
  "confidence_score": 0.94
}
```

---

### `GET /plots/{id}/irrigation/recommendation` `[TODO]`

Mengembalikan rekomendasi status aktuator (kipas, pompa penyiram, pompa air) berdasarkan sensor reading terbaru dari plot tsb.

**Model:** multi-output classifier (Random Forest / XGBoost per target, dipilih via tuning), scikit-learn — **klasifikasi ON/OFF**, bukan regresi durasi. Input 7 fitur setelah scaling: `temperature, humidity, water_level, N, P, K, hour`.

> Catatan kontrak: dokumen rencana awal proyek menyebut endpoint ini mengembalikan `recommended_duration_sec` (model regresi). Model yang benar-benar dilatih adalah klasifikasi ON/OFF 3 aktuator. Response di bawah mengikuti model aktual — didiskusikan ulang bila regresi durasi tetap dibutuhkan (lihat `TASK.md`).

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
    "fan": "ON",
    "watering_pump": "OFF",
    "water_pump": "ON"
  },
  "generated_at": "2026-07-19T10:00:00Z"
}
```

**Errors**
- `404 Not Found` — tidak ada sensor reading untuk plot ini.

---

### `POST /listings/auto-fill-health-score` `[TODO]`

Menghitung `health_score` dari hasil inferensi vision terbaru pada suatu plot, untuk prefill form pembuatan listing di mobile app (listing sendiri ditulis langsung ke Firestore oleh mobile, bukan oleh endpoint ini). Role: `farmer`.

**Request body**
```json
{ "plot_id": "string" }
```

**Response 200**
```json
{
  "health_score": 87,
  "source_image_id": "img_456"
}
```

**Errors**
- `404 Not Found` — belum ada `crop_images` dengan hasil analisis untuk plot ini.

---

## Export (`export.py`)

### `GET /export/csv` `[TODO]`

Export riwayat sensor reading suatu plot ke file CSV.

**Query params**
| Param | Tipe | Wajib | Keterangan |
|---|---|---|---|
| `plot_id` | string | ya | ID plot |
| `start_date` | string (ISO date) | tidak | filter mulai tanggal |
| `end_date` | string (ISO date) | tidak | filter sampai tanggal |

**Response 200** — `Content-Type: text/csv`, header `Content-Disposition: attachment; filename="sensor_readings_{plot_id}.csv"`
```csv
timestamp,temperature,humidity,pressure,gas_level,water_level,N,P,K
2026-07-19T08:00:00Z,28.5,65.2,1012.3,,72.0,40,20,30
```

---

## Referensi Firestore Collections (dibaca/ditulis backend)

| Collection | Ditulis oleh backend saat |
|---|---|
| `sensor_readings` | `POST /sensors`, MQTT subscriber |
| `crop_images` | `POST /images`, `POST /vision/analyze` |
| `irrigation_events` | `POST /irrigation/trigger` |

Collection lain (`users`, `farms`, `plots`, `listings`, `orders`, `chat_messages`, `reviews`) dikelola langsung oleh mobile app via Firebase SDK — backend hanya **membaca** sebagian (mis. `plots` untuk validasi kepemilikan) bila diperlukan.

## MQTT Topics

| Topic | Arah | Payload |
|---|---|---|
| `greenhouse/{device_id}/sensor` | device → backend | JSON sensor reading (lihat `POST /sensors`) |
| `greenhouse/{device_id}/command` | backend → device | JSON perintah aktuator, dipublish dari `POST /irrigation/trigger` |
