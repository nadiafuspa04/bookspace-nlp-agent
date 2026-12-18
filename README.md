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


- *Panduan Informasi Layanan Perpustakaan UIN Sunan Gunung Djati Bandung (2023)* — Pusat Perpustakaan UIN SGD Bandung, Jl. Raya A.H. Nasution No. 105, Cibiru, Bandung.
