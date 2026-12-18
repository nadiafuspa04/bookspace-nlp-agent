import os
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

SLANG_MAP: Dict[str, str] = {
    "brp": "berapa", "brapa": "berapa", "gmn": "bagaimana", "gmna": "bagaimana",
    "gimana": "bagaimana", "ga": "tidak", "gak": "tidak", "ngga": "tidak",
    "nggak": "tidak", "tdk": "tidak", "minjem": "meminjam", "pinjem": "meminjam",
    "dipinjem": "dipinjam", "balikin": "mengembalikan", "ngembaliin": "mengembalikan",
    "kembaliin": "mengembalikan", "perpus": "perpustakaan", "dmn": "di mana",
    "dimana": "di mana", "kpn": "kapan", "sampe": "sampai", "ampe": "sampai",
    "telat": "terlambat", "denda": "denda keterlambatan", "perpanjang": "perpanjangan",
    "perpjg": "perpanjangan", "syarat": "syarat ketentuan", "gue": "saya",
    "gw": "saya", "aku": "saya", "min": "admin", "kak": "petugas", "bang": "petugas",
    "bukak": "buka", "tutupnya": "tutup", "jam": "jam operasional",
    "lokasi": "lokasi alamat", "alamatnya": "alamat lokasi", "drop": "bookdrop",
    "mesin": "mesin mps bookdrop",
}

def normalize_text(text: str) -> str:
    cleaned = text.strip()
    tokens = re.findall(r"\w+|[^\w\s]", cleaned, re.UNICODE)
    norm = [SLANG_MAP[t.lower()] if t.lower() in SLANG_MAP else t for t in tokens]
    return re.sub(r"\s+([?.!,])", r"\1", " ".join(norm))

def hitung_denda_keterlambatan(jumlah_buku: int, hari_terlambat: int) -> dict:
    """Menghitung total denda keterlambatan buku (Rp 500 per eksemplar per hari)."""
    buku = max(0, int(jumlah_buku))
    hari = max(0, int(hari_terlambat))
    return {
        "jumlah_buku": buku,
        "hari_terlambat": hari,
        "tarif_per_eksemplar_per_hari": "Rp 500",
        "total_denda_rupiah": buku * hari * 500,
        "ketentuan": "Denda Rp 500,- per eksemplar per hari, maksimal seharga buku (SK Rektor No. 002/Un.05/II.3/KU.01.1/2019).",
    }

def hitung_jadwal_pengembalian(tanggal_pinjam: str, role_pemustaka: str = "mahasiswa") -> dict:
    """Menghitung tanggal jatuh tempo (7 hari) dan batas perpanjangan online OPAC (H-2)."""
    try:
        tgl_awal = datetime.strptime(tanggal_pinjam, "%Y-%m-%d")
    except ValueError:
        tgl_awal = datetime.now()
    tgl_kembali = tgl_awal + timedelta(days=7)
    tgl_perpanjang = tgl_kembali - timedelta(days=2)
    maks = 3 if role_pemustaka.lower().strip() in {"dosen", "tendik", "karyawan", "pascasarjana"} else 2
    return {
        "tanggal_pinjam": tgl_awal.strftime("%d-%m-%Y"),
        "tanggal_jatuh_tempo": tgl_kembali.strftime("%d-%m-%Y"),
        "batas_perpanjangan_online_opac": tgl_perpanjang.strftime("%d-%m-%Y"),
        "maksimal_eksemplar": maks,
        "durasi_peminjaman_hari": 7,
    }

def load_knowledge_chunks(data_dir: str = "data") -> List[Dict[str, object]]:
    base_path = Path(data_dir)
    chunks: List[Dict[str, object]] = []
    txt_file = base_path / "panduan_perpus.txt"
    if txt_file.exists():
        raw_text = txt_file.read_text(encoding="utf-8")
        for sec in raw_text.split("[SUMBER:"):
            sec = sec.strip()
            if not sec:
                continue
            end = sec.find("]")
            meta = sec[:end].strip() if end != -1 else "Panduan Informasi Layanan Perpustakaan UIN SGD Bandung 2023"
            body = sec[end + 1:].strip() if end != -1 else sec
            chunks.append({"source": meta, "content": body, "priority": 2})
    return chunks

def retrieve_relevant_chunks(query: str, chunks: List[Dict[str, object]], top_k: int = 4) -> Tuple[List[Dict[str, object]], str]:
    norm_q = normalize_text(query)
    q_words = set(re.findall(r"\w+", norm_q.lower()))
    topics = {
        "peminjaman": ["meminjam", "pinjam", "syarat", "batas", "eksemplar", "ktm", "mps", "lama", "hari"],
        "pengembalian": ["mengembalikan", "kembali", "bookdrop", "terlambat", "denda", "hilang", "perpanjangan", "mps"],
        "jam": ["jam", "buka", "tutup", "operasional", "sabtu", "minggu", "senin", "jumat", "libur"],
        "lokasi": ["lokasi", "alamat", "lantai", "gedung", "nasution", "cibiru", "teras", "sirkulasi"],
    }
    scored = []
    for c in chunks:
        d_words = set(re.findall(r"\w+", f"{c['source']} {c['content']}".lower()))
        ov = len(q_words.intersection(d_words))
        boost = int(c.get("priority", 1))
        for kws in topics.values():
            if any(w in q_words for w in kws) and any(w in d_words for w in kws):
                boost += 3
        if ov > 0:
            scored.append((ov + boost, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    sel = [x[1] for x in scored[:top_k]]
    return (sel if sel else chunks[:2]), norm_q

class LibriyaEngine:
    def __init__(self) -> None:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY belum diatur di .env")
        self.client = genai.Client(api_key=api_key)
        self.chunks = load_knowledge_chunks("data")
        self.models = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]
        self.tools = [hitung_denda_keterlambatan, hitung_jadwal_pengembalian]

    def _build_system_prompt(self, chunks: List[Dict[str, object]]) -> str:
        ctx = "\n\n---\n\n".join(f"Sumber: {c['source']}\n{c['content']}" for c in chunks)
        today = datetime.now().strftime("%Y-%m-%d")
        return (
            f"Kamu adalah Libriya ('Your Library, One Conversation Away'), asisten layanan digital Pusat Perpustakaan UIN Sunan Gunung Djati Bandung. Tanggal hari ini: {today}.\n"
            "Gaya bahasa: ramah, komunikatif, sopan, natural seperti teman kampus, pahami singkatan/slang ('min', 'brp', 'minjem', 'balikin', 'ga', 'perpus'), jawab terstruktur dan ringkas.\n"
            "Tools: panggil `hitung_denda_keterlambatan` jika ditanya hitungan denda spesifik; panggil `hitung_jadwal_pengembalian` jika ditanya tanggal kembali/perpanjangan dari tanggal pinjam.\n"
            "Ruang lingkup HANYA 4 layanan utama Perpustakaan UIN SGD Bandung: Peminjaman buku, Pengembalian buku, Jam operasional, dan Lokasi perpustakaan. Tolak sopan topik di luar 4 layanan tersebut.\n"
            "Jawab HANYA berdasarkan dokumen resmi di bawah dan hasil tool. Jika tidak ada di dokumen, arahkan ke telepon (022) 7800525. Cantumkan sumber di akhir jawaban informatif: *Sumber: [Nama Dokumen & Halaman]*\n\n"
            f"=== KONTEKS DOKUMEN RESMI ===\n{ctx}\n"
        )

    def generate_response(self, messages: List[Dict[str, str]]) -> str:
        if not messages:
            return "Halo! Ada yang bisa Libriya bantu seputar layanan Perpustakaan UIN SGD Bandung?"
        latest = messages[-1]["content"]
        chunks, norm_q = retrieve_relevant_chunks(latest, self.chunks, top_k=4)
        sys_prompt = self._build_system_prompt(chunks)
        contents = []
        for idx, m in enumerate(messages[-8:]):
            role = "model" if m["role"] == "assistant" else "user"
            txt = m["content"]
            if idx == len(messages[-8:]) - 1 and role == "user" and norm_q.lower() != txt.lower():
                txt = f"{txt}\n(Maksud pertanyaan: {norm_q})"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=txt)]))

        last_err = None
        for model_name in self.models:
            for _ in range(2):
                try:
                    res = self.client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=sys_prompt,
                            tools=self.tools,
                            temperature=0.2,
                        ),
                    )
                    if res.text:
                        return res.text
                except Exception as exc:
                    last_err = exc
                    time.sleep(1.0)
        return f"Maaf, layanan AI sedang sibuk sementara. Silakan coba kirim ulang ya! ({last_err})"

    def stream_response(self, messages: List[Dict[str, str]]) -> Generator[str, None, None]:
        full = self.generate_response(messages)
        words = full.split(" ")
        for i, w in enumerate(words):
            yield w + (" " if i < len(words) - 1 else "")
            time.sleep(0.015)

    def ask(self, prompt: str, history: Optional[List[Dict[str, str]]] = None) -> str:
        msgs = list(history) if history else []
        if not msgs or msgs[-1].get("content") != prompt:
            msgs.append({"role": "user", "content": prompt})
        return self.generate_response(msgs)

    answer = ask
    query = ask
    chat = ask
 
