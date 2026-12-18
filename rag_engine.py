import os
import re
import time
from pathlib import Path
from typing import List, Dict, Tuple, Generator
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

SLANG_MAP = {
    "brp": "berapa",
    "brapa": "berapa",
    "gmn": "bagaimana",
    "gmna": "bagaimana",
    "gimana": "bagaimana",
    "ga": "tidak",
    "gak": "tidak",
    "ngga": "tidak",
    "nggak": "tidak",
    "tdk": "tidak",
    "minjem": "meminjam",
    "pinjem": "meminjam",
    "dipinjem": "dipinjam",
    "balikin": "mengembalikan",
    "ngembaliin": "mengembalikan",
    "kembaliin": "mengembalikan",
    "perpus": "perpustakaan",
    "dmn": "di mana",
    "dimana": "di mana",
    "kpn": "kapan",
    "sampe": "sampai",
    "ampe": "sampai",
    "sabtu": "sabtu",
    "minggu": "minggu",
    "telat": "terlambat",
    "denda": "denda keterlambatan",
    "perpanjang": "perpanjangan",
    "perpjg": "perpanjangan",
    "syarat": "syarat ketentuan",
    "gue": "saya",
    "gw": "saya",
    "aku": "saya",
    "min": "admin",
    "kak": "petugas",
    "bang": "petugas",
    "bukak": "buka",
    "tutupnya": "tutup",
    "jam": "jam operasional",
    "lokasi": "lokasi alamat",
    "alamatnya": "alamat lokasi",
    "drop": "bookdrop",
    "mesin": "mesin mps bookdrop",
}


def normalize_text(text: str) -> str:
    cleaned = text.strip()
    tokens = re.findall(r"\w+|[^\w\s]", cleaned, re.UNICODE)
    normalized_tokens = [
        SLANG_MAP[tok.lower()] if tok.lower() in SLANG_MAP else tok
        for tok in tokens
    ]
    result = " ".join(normalized_tokens)
    return re.sub(r"\s+([?.!,])", r"\1", result)


def load_knowledge_chunks(data_dir: str = "data") -> List[Dict[str, str]]:
    base_path = Path(data_dir)
    chunks: List[Dict[str, str]] = []

    txt_file = base_path / "panduan_perpus.txt"
    if txt_file.exists():
        raw_text = txt_file.read_text(encoding="utf-8")
        for sec in raw_text.split("[SUMBER:"):
            sec = sec.strip()
            if not sec:
                continue
            header_end = sec.find("]")
            if header_end != -1:
                source_meta = sec[:header_end].strip()
                content = sec[header_end + 1 :].strip()
            else:
                source_meta = "Panduan Informasi Layanan Perpustakaan UIN SGD Bandung 2023"
                content = sec
            chunks.append({"source": source_meta, "content": content, "priority": 2})

    try:
        from pypdf import PdfReader

        for pdf_path in base_path.glob("*.pdf"):
            reader = PdfReader(str(pdf_path))
            for idx, page in enumerate(reader.pages, start=1):
                page_text = (page.extract_text() or "").strip()
                if len(page_text) > 120:
                    chunks.append(
                        {
                            "source": f"{pdf_path.name} | Halaman {idx}",
                            "content": page_text,
                            "priority": 1,
                        }
                    )
    except ImportError:
        pass

    return chunks


def retrieve_relevant_chunks(
    query: str, chunks: List[Dict[str, str]], top_k: int = 4
) -> Tuple[List[Dict[str, str]], str]:
    normalized_query = normalize_text(query)
    query_words = set(re.findall(r"\w+", normalized_query.lower()))

    topic_boost = {
        "peminjaman": ["meminjam", "pinjam", "syarat", "batas", "eksemplar", "ktm", "mps", "lama", "hari"],
        "pengembalian": ["mengembalikan", "kembali", "bookdrop", "terlambat", "denda", "hilang", "perpanjangan", "mps"],
        "jam": ["jam", "buka", "tutup", "operasional", "sabtu", "minggu", "senin", "jumat", "libur"],
        "lokasi": ["lokasi", "alamat", "lantai", "gedung", "nasution", "cibiru", "teras", "sirkulasi"],
    }

    scored: List[Tuple[int, Dict[str, str]]] = []
    for chunk in chunks:
        doc_text = f"{chunk['source']} {chunk['content']}".lower()
        doc_words = set(re.findall(r"\w+", doc_text))
        overlap = len(query_words.intersection(doc_words))

        boost = chunk.get("priority", 1)
        for _, keywords in topic_boost.items():
            if any(w in query_words for w in keywords) and any(w in doc_words for w in keywords):
                boost += 3

        total_score = overlap + boost
        if overlap > 0:
            scored.append((total_score, chunk))

    scored.sort(key=lambda x: x[0], reverse=True)
    selected = [item[1] for item in scored[:top_k]]

    if not selected and chunks:
        selected = chunks[:2]

    return selected, normalized_query


class LibriyaEngine:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY belum diatur di file .env")
        self.client = genai.Client(api_key=api_key)
        self.chunks = load_knowledge_chunks("data")
        # Model utama + model cadangan otomatis jika terjadi 503 high demand
        self.models = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]

    def _build_system_prompt(self, retrieved_chunks: List[Dict[str, str]]) -> str:
        context_blocks = [
            f"Sumber: {c['source']}\n{c['content']}" for c in retrieved_chunks
        ]
        context_str = "\n\n---\n\n".join(context_blocks)

        return f"""
Kamu adalah Libriya ("Your Library, One Conversation Away"), asisten layanan digital Pusat Perpustakaan UIN Sunan Gunung Djati Bandung.

PERSONA & GAYA BAHASA:
- Ramah, komunikatif, sopan, dan terasa seperti teman kampus yang membantu (tidak kaku seperti robot, tetapi tetap profesional).
- Gunakan bahasa Indonesia yang natural, ringkas, dan mudah dipahami (pakai poin-poin rapi jika menjelaskan langkah atau ketentuan).
- Pahami maksud pengguna meskipun memakai bahasa sehari-hari, singkatan, atau slang (seperti "min", "brp", "minjem", "balikin", "ga", "perpus").
- Libriya hanya memberikan informasi layanan dan TIDAK memproses transaksi peminjaman/pengembalian secara langsung.

BATASAN RUANG LINGKUP (WAJIB DIPATUHI):
1. Ruang lingkup Libriya HANYA mencakup 4 layanan utama Perpustakaan UIN SGD Bandung:
   - Peminjaman buku (syarat, batas eksemplar, durasi, perpanjangan, mesin MPS).
   - Pengembalian buku (prosedur MPS, Bookdrop 24 jam, keterlambatan, denda, kehilangan).
   - Jam operasional perpustakaan (hari buka, jam layanan, hari libur).
   - Lokasi perpustakaan (alamat kampus, gedung, lantai layanan sirkulasi, letak Bookdrop).
2. Jika pengguna menyapa (contoh: "halo", "assalamualaikum", "hai min", "terima kasih"), balas dengan hangat dan tawarkan bantuan seputar 4 layanan di atas.
3. Jika pengguna menanyakan topik di luar 4 ruang lingkup tersebut (misalnya: rekomendasi buku, cek ketersediaan judul buku, bebas pustaka, layanan akademik/skripsi, atau hal umum seperti rekomendasi laptop), TOLAK dengan sopan, jelaskan bahwa Libriya khusus membantu 4 layanan utama perpustakaan tersebut, dan arahkan kembali ke topik yang tersedia.
4. Jawab HANYA berdasarkan KONTEKS DOKUMEN RESMI di bawah ini. Dilarang keras mengarang angka, jadwal, atau ketentuan yang tidak ada di dokumen.
5. Jika detail spesifik yang ditanyakan tidak tercantum dalam dokumen, sampaikan dengan jujur bahwa informasi tersebut tidak tercantum dalam pedoman dan sarankan menghubungi petugas resmi Perpustakaan UIN SGD Bandung di telepon (022) 7800525.
6. Di bagian akhir jawaban informatif (bukan sapaan/penolakan), cantumkan referensi sumber singkat dalam format:
   *Sumber: [Nama Dokumen & Halaman yang digunakan]*

=== KONTEKS DOKUMEN RESMI PERPUSTAKAAN UIN SGD BANDUNG ===
{context_str}
"""

    def stream_response(self, messages: List[Dict[str, str]]) -> Generator[str, None, None]:
        latest_user_msg = messages[-1]["content"]
        retrieved_chunks, normalized_query = retrieve_relevant_chunks(latest_user_msg, self.chunks, top_k=4)
        system_prompt = self._build_system_prompt(retrieved_chunks)

        gemini_contents = []
        recent_messages = messages[-8:]
        for idx, msg in enumerate(recent_messages):
            role = "model" if msg["role"] == "assistant" else "user"
            text = msg["content"]
            if idx == len(recent_messages) - 1 and role == "user" and normalized_query.lower() != text.lower():
                text = f"{text}\n(Maksud pertanyaan: {normalized_query})"
            gemini_contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=text)],
                )
            )

        last_error = None
        for model_name in self.models:
            for attempt in range(2):
                try:
                    response = self.client.models.generate_content_stream(
                        model=model_name,
                        contents=gemini_contents,
                        config=types.GenerateContentConfig(
                            system_instruction=system_prompt,
                            temperature=0.2,
                        ),
                    )
                    for chunk in response:
                        if chunk.text:
                            yield chunk.text
                    return
                except Exception as e:
                    last_error = e
                    time.sleep(1.0)

        yield f"⚠️ Maaf, server AI sedang sibuk sementara waktu. Silakan kirim ulang pertanyaanmu ya! ({last_error})"

    def generate_response(self, messages: List[Dict[str, str]]) -> str:
        return "".join(self.stream_response(messages))
