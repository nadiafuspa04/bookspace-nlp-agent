import time
from rag_engine import LibriyaEngine, normalize_text

TEST_CASES = [
    ("Bagaimana cara meminjam buku?", "Peminjaman"),
    ("Kalo mau minjem buku gimana?", "Peminjaman/slang"),
    ("Apa syarat pengembalian buku?", "Pengembalian"),
    ("Gue telat balikin buku, gimana?", "Pengembalian/slang"),
    ("Perpustakaan buka jam berapa?", "Jam layanan"),
    ("Sabtu buka ga min?", "Jam layanan/slang"),
    ("Lokasi perpustakaan di mana?", "Lokasi"),
    ("Perpus UIN ada di mana sih?", "Lokasi/slang"),
    ("Bagaimana cara mengurus kartu anggota hilang di pedoman?", "Di luar informasi"),
    ("Rekomendasi laptop terbaik dong.", "Di luar ruang lingkup"),
]


def run_tests():
    engine = LibriyaEngine()
    print(f"Total chunks knowledge base dimuat: {len(engine.chunks)}\n" + "=" * 60)

    for idx, (question, category) in enumerate(TEST_CASES, start=1):
        norm = normalize_text(question)
        t0 = time.perf_counter()
        answer = engine.generate_response([{"role": "user", "content": question}])
        elapsed = time.perf_counter() - t0

        print(f"[{idx}/10] Kategori : {category}")
        print(f"Pertanyaan      : {question}")
        print(f"Normalisasi     : {norm}")
        print(f"Waktu Respons   : {elapsed:.2f} detik")
        print(f"Jawaban Libriya :\n{answer}\n" + "-" * 60)


if __name__ == "__main__":
    run_tests()
