# 📗 Libriya — Asisten Layanan Perpustakaan UIN SGD Bandung

> **"Your Library, One Conversation Away."**

**Libriya** adalah chatbot asisten virtual berbasis *Retrieval-Augmented Generation* (RAG) dan model **Gemini** yang dirancang untuk membantu sivitas akademika memperoleh informasi layanan **Pusat Perpustakaan UIN Sunan Gunung Djati Bandung** secara cepat, akurat, dan natural menggunakan bahasa Indonesia sehari-hari (termasuk singkatan dan bahasa *slang*).

---

## 🎯 Ruang Lingkup Layanan

Libriya berfokus secara ketat pada **4 layanan utama** berdasarkan *Panduan Informasi Layanan Perpustakaan UIN SGD Bandung (2023)*:

1. **Peminjaman Buku** — Syarat keanggotaan, identitas KTM, batas maksimal eksemplar, durasi pinjam, perpanjangan, dan langkah transaksi mandiri via mesin *Multi Purpose Station* (MPS).
2. **Pengembalian Buku** — Prosedur pengembalian lewat mesin MPS (Lantai 2) maupun mesin *Bookdrop* 24 jam, ketentuan keterlambatan, denda (SK Rektor), dan sanksi kehilangan koleksi.
3. **Jam Operasional Perpustakaan** — Jadwal layanan hari kerja, akhir pekan (Sabtu), dan hari libur (Minggu).
4. **Lokasi Perpustakaan** — Alamat lengkap kampus, spesifikasi gedung 4 lantai, serta letak ruang sirkulasi dan fasilitas pengembalian mandiri.

---

## ✨ Fitur Utama

- **Pemahaman Bahasa Sehari-hari (*Slang Normalization*):** Prapemrosesan teks untuk mengenali singkatan dan bahasa informal (contoh: *"min"*, *"brp"*, *"minjem"*, *"balikin"*, *"ga"*, *"perpus"*).
- **RAG Berbasis Dokumen Resmi & Metadata Halaman:** Mengambil konteks yang relevan dari pedoman resmi perpustakaan dan menyertakan referensi halaman sumber di setiap jawaban informatif.
- **Anti-Halusinasi & Pembatasan Topik (*Guardrails*):** Menolak secara sopan pertanyaan di luar 4 ruang lingkup layanan perpustakaan dan mengarahkan ke kontak resmi petugas jika informasi tidak tercantum di pedoman.
- **Respons *Streaming* Cepat & Caching:** Menggunakan `@st.cache_resource` dan *streaming token* agar jawaban tampil langsung tanpa *full-page reload* yang mengganggu.
- **Antarmuka Editorial Modern:** Desain bertema *cream* dan *forest green* dengan tipografi *Playfair Display* & *Inter*, dilengkapi riwayat sesi obrolan di *sidebar*, kartu topik cepat, serta *toggle* **Mode Terang / Mode Gelap**.

---

## 🗂️ Struktur Proyek

```text
chatbot-perpus/
├── .streamlit/
│   └── config.toml          # Konfigurasi server & optimasi file watcher
├── data/
│   └── panduan_perpus.txt   # Knowledge base terstruktur ber-metadata halaman PDF
├── .env                     # Konfigurasi GEMINI_API_KEY (tidak di-push ke GitHub)
├── .gitignore               # Daftar file/folder yang dikecualikan dari Git
├── rag_engine.py            # Modul inti AI: normalisasi slang, retrieval, & streaming Gemini
├── api.py                   # Backend REST API menggunakan FastAPI
├── app.py                   # Antarmuka web interaktif menggunakan Streamlit
├── test_libriya.py          # Skrip pengujian otomatis 10 skenario uji
├── requirements.txt         # Daftar dependensi Python
└── README.md                # Dokumentasi proyek
```

---

## 🔄 Alur Kerja Sistem (Flowchart)

### A. Alur Interaksi Pengguna
```mermaid
flowchart TD
    A([Mulai]) --> B[Membuka Aplikasi Libriya]
    B --> C{Pilih Kartu Topik atau Ketik Pertanyaan}
    C --> D[Sistem Menerima Pesan & Simpan ke Session State]
    D --> E[Memproses Pertanyaan via LibriyaEngine]
    E --> F[Menampilkan Jawaban Secara Streaming Real-Time]
    F --> G{Lanjut Percakapan?}
    G -- Ya --> C
    G -- Percakapan Baru --> H[Reset Sesi Aktif & Simpan ke Riwayat Sidebar]
    H --> C
    G -- Tidak --> I([Selesai])
```

### B. Alur Proses AI dan RAG
```mermaid
flowchart TD
    A([User Query]) --> B[Text Preprocessing & Slang Normalization]
    B --> C[Query Understanding & Topic Boosting]
    C --> D[Retrieval dari Knowledge Base Ber-Metadata]
    D --> E{Evaluasi Relevansi & Ruang Lingkup}
    E -- Di Luar 4 Layanan Utama --> F[Penolakan Sopan & Pengalihan Topik]
    E -- Tidak Ada di Pedoman --> G[Info Keterbatasan Dokumen & Kontak Resmi]
    E -- Dokumen Relevan Ditemukan --> H[Context Preparation + 8 Riwayat Chat Terakhir]
    F --> I[LLM Generation Gemini Streaming]
    G --> I
    H --> I
    I --> J{Terjadi Error Sistem?}
    J -- Ya --> K[Tampilkan Pesan Error Ramah]
    J -- Tidak --> L[Grounding & Sitasi Halaman Sumber]
    L --> M([Response ke User])
    K --> M
```

---

## 🚀 Cara Instalasi dan Menjalankan Aplikasi

### 1. Clone Repository
```bash
git clone https://github.com
cd chatbot-perpus
```

### 2. Buat dan Aktifkan Virtual Environment
**Windows (PowerShell / CMD):**
```bash
python -m venv venv
venv\Scripts\activate
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Instal Dependensi
```bash
pip install -r requirements.txt
```

### 4. Konfigurasi API Key
Buat file `.env` di folder utama proyek dan masukkan API Key dari [Google AI Studio](https://google.com):
```env
GEMINI_API_KEY=masukkan_api_key_kamu_di_sini
```

### 5. Jalankan Aplikasi Web (Streamlit)
```bash
streamlit run app.py
```
Aplikasi akan terbuka otomatis di browser pada alamat **`http://localhost:8501`**.

*(Opsional)* Untuk menjalankan backend REST API secara terpisah:
```bash
uvicorn api:app --host 127.0.0.1 --port 8000
```

---

## 🧪 Pengujian Sistem

Untuk menjalankan pengujian otomatis terhadap 10 skenario uji (pertanyaan formal, bahasa *slang*, di luar informasi dokumen, dan di luar ruang lingkup) beserta pengukuran waktu respons:

```bash
python test_libriya.py
```

---

## 📚 Sumber Referensi

- *Panduan Informasi Layanan Perpustakaan UIN Sunan Gunung Djati Bandung (2023)* — Pusat Perpustakaan UIN SGD Bandung, Jl. Raya A.H. Nasution No. 105, Cibiru, Bandung.
