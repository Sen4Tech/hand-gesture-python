# Hand Gesture Python (Bahasa Indonesia)

Aplikasi **pengenalan gesture tangan real-time** menggunakan webcam, OpenCV, dan MediaPipe.

Project ini bisa:
- mengenali beberapa gesture tangan (mis. **FIST**, **PEACE**, **FIVE**, **THUMBS_UP**, dst),
- menampilkan hasil gesture ke layar,
- mengubah gesture menjadi kalimat Bahasa Indonesia dengan **Text-to-Speech (gTTS)**,
- menyimpan cache audio MP3 agar respons berikutnya lebih cepat.

## Fitur Utama

- Deteksi 1 tangan secara real-time dengan MediaPipe Hands.
- Klasifikasi gesture custom berbasis:
  - sudut sendi jari,
  - rasio ekstensi jari,
  - jarak antar ujung jari,
  - zona posisi tangan (contoh: gesture `CHEST`).
- Debounce/stabilisasi gesture agar output tidak mudah “berkedip”.
- Overlay panel teks di jendela video.
- TTS Bahasa Indonesia dengan cache file MP3 (`gtts_cache/`).
- Tombol cepat:
  - `Q` / `Esc`: keluar aplikasi
  - `T`: toggle TTS on/off

## Struktur Project

```text
hand-gesture-python/
├── gesture_intro.py      # aplikasi utama deteksi gesture + TTS
├── tts_diagnostic.py     # script diagnostik TTS (Windows/SAPI/Azure/Google/gTTS)
├── gtts_cache/           # cache audio MP3 hasil gTTS
└── README.md
```

## Gesture yang Didukung

Mapping gesture ke ucapan ada di `SAY_MAP` pada `gesture_intro.py`.

Contoh mapping saat ini:
- `FIST` → “Perkenalkan.”
- `INDEX_ONLY` → “Nama saya.”
- `PEACE` → “Ramzy.”
- `THREE` → “Salam.”
- `FIVE` → “Terima kasih.”
- `CHEST` → “Kenal.”
- `ROCK` → “Anjay.”
- `SHAKA` → “Santai.”
- `THUMBS_UP` → “Mantap.”
- `THUMBS_DOWN` → “Jelek”
- `OK` → “Ok”

> Catatan: Jika ingin mengganti kalimat output, edit dictionary `SAY_MAP` di `gesture_intro.py`.

## Prasyarat

- Python 3.9+ (disarankan)
- Webcam aktif
- Sistem operasi: Windows/Linux/macOS (pengujian terbaik biasanya di Windows untuk audio playback default)

## Instalasi

1. Clone repo:

```bash
git clone <url-repo-anda>
cd hand-gesture-python
```

2. (Opsional tapi disarankan) buat virtual environment:

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate
```

3. Install dependency utama:

```bash
pip install opencv-python mediapipe numpy gTTS playsound==1.2.2
```

## Menjalankan Aplikasi Utama

```bash
python gesture_intro.py
```

Saat jendela kamera terbuka:
- lakukan gesture dengan satu tangan di depan kamera,
- teks hasil akan muncul di panel bawah,
- suara TTS akan diputar jika aktif.

## Menjalankan Diagnostik TTS

Jika audio/TTS bermasalah, jalankan:

```bash
python tts_diagnostic.py
```

Script ini mencoba beberapa backend TTS:
- `pyttsx3` / SAPI (khusus Windows),
- Azure Speech (jika environment variable tersedia),
- Google Cloud TTS (jika credential tersedia),
- gTTS (gratis, online).

### Environment Variable Opsional

Untuk Azure:

```bash
set AZURE_SPEECH_KEY=...
set AZURE_SPEECH_REGION=...
```

Untuk Google Cloud:

```bash
set GOOGLE_APPLICATION_CREDENTIALS=C:\path\service-account.json
```

> Di Linux/macOS gunakan `export` alih-alih `set`.

## Tips Penggunaan

- Gunakan pencahayaan yang cukup.
- Jaga tangan tetap di tengah frame agar landmark stabil.
- Hindari background terlalu ramai.
- Jika gesture sering salah deteksi, perbesar tangan ke kamera agar ukuran tangan memenuhi ambang minimal.

## Konfigurasi Penting (di `gesture_intro.py`)

- `USE_TTS` → aktif/nonaktif TTS default.
- `PROCESS_EVERY_N` → frame skip untuk performa.
- `MIN_HAND_SIZE` → ambang ukuran tangan minimum.
- `ZONE_STABLE_N` → kestabilan khusus gesture zona dada (`CHEST`).
- `SPEAK_COOLDOWN_SEC` → jeda minimum antar suara.

Silakan tune nilai-nilai ini sesuai kamera/perangkat Anda.

## Troubleshooting

### 1) `Module 'mediapipe' not found`
Install ulang dependency:

```bash
pip install mediapipe opencv-python numpy
```

### 2) Webcam tidak terbuka
- Pastikan tidak dipakai aplikasi lain (Zoom/Meet/OBS).
- Coba restart aplikasi.
- Cek izin kamera pada OS.

### 3) TTS tidak bunyi
- Pastikan speaker aktif.
- Cek apakah file MP3 muncul di folder `gtts_cache/`.
- Jalankan `python tts_diagnostic.py` untuk diagnosa lebih detail.

### 4) Deteksi gesture tidak stabil
- Tambah pencahayaan.
- Dekatkan tangan ke kamera.
- Ubah parameter `MIN_HAND_SIZE`, `STABLE_N`, `ZONE_STABLE_N`.

## Lisensi

Belum ditentukan. Silakan tambahkan lisensi (mis. MIT) sesuai kebutuhan project.
