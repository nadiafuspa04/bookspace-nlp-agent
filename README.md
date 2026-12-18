
# 📗 BOOKSPACE — NLP Agent Layanan Perpustakaan UIN SGD Bandung

**"Your Space, Your Knowledge."**

BOOKSPACE adalah implementasi Natural Language Processing (NLP) Agent berbahasa Indonesia yang dibangun menggunakan Python, Pre-trained Transformer (indobenchmark/indobert-base-p1), dan arsitektur Retrieval-Augmented Generation (RAG) untuk membantu mahasiswa serta sivitas akademika mengakses informasi layanan dan katalog koleksi Pusat Perpustakaan UIN Sunan Gunung Djati Bandung secara real-time.

## 🧠 Desain & Arsitektur NLP Agent

Berbeda dengan chatbot berbasis aturan statis, BOOKSPACE menerapkan alur pemrosesan bahasa alami (end-to-end NLP pipeline) yang terdiri dari empat tahapan utama:
1. Text Preprocessing & Slang Normalization
	• Melakukan case folding, pembersihan karakter non-alfanumerik, tokenisasi, dan normalisasi bahasa informal/singkatan mahasiswa (seperti "minjem", "balikin", "brp", "gmn", "perpus", "cariin") menjadi bentuk baku sebelum diproses model.

3. Pre-trained Transformer Intent Classification (indobenchmark/indobert-base-p1)
	• Menggunakan tokenisasi WordPiece dan ekstraksi representasi vektor [CLS] dari pre-trained model IndoBERT untuk menghitung kemiripan semantik (cosine similarity) dan mengklasifikasikan maksud pertanyaan pengguna ke dalam 6 kelas intent beserta confidence score (%):
		• pencarian_katalog_opac - Penelusuran judul buku, pengarang, kode panggil/rak, dan stok eksemplar.
		• prosedur_peminjaman - Syarat keanggotaan, identitas KTM, kuota pinjam, dan transaksi mandiri via mesin MPS.
		• pengembalian_perpanjangan - Pengembalian via MPS (Lantai 2), Bookdrop 24 jam, dan perpanjangan online (H-2).
		• denda_sanksi - Ketentuan keterlambatan, tarif denda harian (SK Rektor), sanksi kehilangan buku, dan bebas pustaka.
		• jam_operasional - Jadwal layanan hari kerja, akhir pekan (Sabtu), dan hari libur nasional.
		• lokasi_fasilitas - Alamat kampus serta pembagian ruang layanan Lantai 1 hingga Lantai 4.

5. Agentic Action & Real-Time OPAC Retrieval 
	• Berdasarkan hasil deteksi intent dan ekstraksi entitas (kata kunci topik & jumlah koleksi), agen mengeksekusi penarikan data paralel secara real-time dari katalog resmi SLiMS OPAC Perpustakaan UIN SGD Bandung (http://opac.uinsgd.ac.id) atau mengambil konteks dokumen panduan resmi untuk mencegah halusinasi (grounded generation).

7. Transparent NLP UI & Evaluation Notebook 
	• Antarmuka web interaktif berbasis Streamlit yang menampilkan hasil NLP Intent, Confidence Score, dan Normalisasi Teks di setiap respons percakapan, dilengkapi notebook evaluasi metrik klasifikasi.


## 📚 Sumber Data & Referensi

• Panduan Informasi Layanan Perpustakaan UIN SGD Bandung (2023) — Pusat Perpustakaan UIN Sunan Gunung Djati Bandung, Jl. Raya A.H. Nasution No. 105, Cibiru, Bandung.

• Katalog OPAC Resmi Perpustakaan UIN SGD Bandung: http://opac.uinsgd.ac.id

• Pre-trained Model: indobenchmark/indobert-base-p1 (Hugging Face Transformers)
