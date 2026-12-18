import csv
import difflib
import os
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup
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
    "mesin": "mesin mps bookdrop", "buku": "buku koleksi", "cariin": "cari",
}

def normalize_text(text: str) -> str:
    cleaned = text.strip()
    tokens = re.findall(r"\w+|[^\w\s]", cleaned, re.UNICODE)
    norm = [SLANG_MAP[t.lower()] if t.lower() in SLANG_MAP else t for t in tokens]
    return re.sub(r"\s+([?.!,])", r"\1", " ".join(norm))

# ==================== TOOLS / FUNCTION CALLING ====================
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

def _cari_opac_online(kata_kunci: str, limit: int = 100) -> List[Dict[str, str]]:
    """Mengambil hasil pencarian real-time dari OPAC Perpustakaan UIN SGD Bandung (SLiMS) lintas halaman."""
    encoded = quote_plus(kata_kunci.strip())
    headers = {"User-Agent": "Mozilla/5.0 (Libriya-UINSGD-Assistant)"}
    hasil: List[Dict[str, str]] = []
    seen_titles = set()
    max_pages = max(1, (limit // 10) + 2)

    for page in range(1, max_pages + 1):
        if len(hasil) >= limit:
            break
        url = f"https://uinsgd.ac.id{encoded}&search=search&page={page}"
        resp = requests.get(url, headers=headers, timeout=4)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        items = soup.select("div.item, div.biblioRecord, .result-item, .card-body")
        if not items:
            break

        added_in_page = 0
        for item in items:
            if len(hasil) >= limit:
                break
            title_el = item.select_one("a.titleField, h4 a, h5 a, .title a")
            if not title_el:
                continue
            judul = title_el.get_text(" ", strip=True)
            if not judul or judul.lower() in seen_titles:
                continue
            seen_titles.add(judul.lower())

            href = title_el.get("href", "")
            link_detail = href if href.startswith("http") else f"https://opac.uinsgd.ac.id/{href.lstrip('/')}"

            author_el = item.select_one("div.author, .subItem, .author-name, .authors")
            penulis = author_el.get_text(" ", strip=True) if author_el else "Lihat detail OPAC"

            call_el = item.select_one(".callNumber, .call-number")
            kode_panggil = call_el.get_text(" ", strip=True) if call_el else "Lihat detail OPAC"

            avail_el = item.select_one(".availability, .avail-text, .badge")
            ketersediaan = avail_el.get_text(" ", strip=True) if avail_el else "Cek status di OPAC"

            hasil.append(
                {
                    "judul": judul,
                    "penulis_info": penulis,
                    "kode_panggil": kode_panggil,
                    "ketersediaan": ketersediaan,
                    "tautan_opac": link_detail,
                }
            )
            added_in_page += 1

        if added_in_page == 0:
            break

    return hasil

def _cari_katalog_lokal(kata_kunci: str, limit: int = 100) -> dict:
    """Fallback pencarian ke katalog CSV lokal jika OPAC online sedang tidak terjangkau."""
    csv_path = Path("data/katalog_buku.csv")
    if not csv_path.exists():
        return {"ditemukan": False, "daftar_buku": [], "saran_judul_mirip": []}

    hasil_cocok = []
    semua_judul = []
    query = kata_kunci.lower().strip()
    kata_umum = {"semua", "daftar", "katalog", "koleksi", "buku", "rekomendasi", "populer", "judul"}
    kata_kunci_bersih = [k for k in query.split() if len(k) > 2 and k not in kata_umum and not k.isdigit()]

    with csv_path.open(mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            semua_judul.append(row["judul"])
            teks = f"{row['judul']} {row['penulis']} {row['kategori']}".lower()
            if not kata_kunci_bersih or query in teks or any(k in teks for k in kata_kunci_bersih):
                hasil_cocok.append(row)

    if hasil_cocok:
        return {"ditemukan": True, "total_ditemukan": len(hasil_cocok), "daftar_buku": hasil_cocok[:limit], "saran_judul_mirip": []}

    saran = difflib.get_close_matches(kata_kunci, semua_judul, n=5, cutoff=0.3)
    return {"ditemukan": False, "daftar_buku": [], "saran_judul_mirip": saran}

def cari_katalog_buku(kata_kunci: str, jumlah: int = 50) -> dict:
    """Mencari koleksi buku Perpustakaan UIN SGD Bandung melalui OPAC resmi secara real-time tanpa batasan ketat.

    Args:
        kata_kunci: Judul buku, topik keilmuan, fakultas, atau nama pengarang yang dicari pemustaka. Gunakan kata kunci umum seperti 'ilmu' atau 'islam' jika pemustaka meminta daftar koleksi secara acak/umum.
        jumlah: Jumlah judul buku yang diminta pemustaka (isi sesuai angka yang diminta user, misalnya 20, 50, 100).
    """
    target_jumlah = max(10, jumlah)
    encoded = quote_plus(kata_kunci.strip())
    url_pencarian = f"https://uinsgd.ac.id{encoded}&search=search"

    try:
        hasil_opac = _cari_opac_online(kata_kunci, limit=target_jumlah)
        if hasil_opac:
            return {
                "sumber": "OPAC Resmi Perpustakaan UIN SGD Bandung (Live - opac.uinsgd.ac.id)",
                "ditemukan": True,
                "jumlah_ditampilkan": len(hasil_opac),
                "daftar_buku": hasil_opac,
                "tautan_pencarian_lengkap": url_pencarian,
            }
    except Exception:
        pass

    lokal = _cari_katalog_lokal(kata_kunci, limit=target_jumlah)
    if lokal["ditemukan"]:
        return {
            "sumber": "Katalog Koleksi Perpustakaan UIN SGD Bandung",
            "ditemukan": True,
            "jumlah_ditampilkan": len(lokal["daftar_buku"]),
            "daftar_buku": lokal["daftar_buku"],
            "tautan_pencarian_lengkap": url_pencarian,
        }

    return {
        "sumber": "OPAC Perpustakaan UIN SGD Bandung",
        "ditemukan": False,
        "pesan": f"Koleksi dengan kata kunci '{kata_kunci}' belum ditemukan.",
        "saran_judul_mirip": lokal.get("saran_judul_mirip", []),
        "tautan_pencarian_lengkap": url_pencarian,
    }
# ==================== KNOWLEDGE BASE & RETRIEVAL ====================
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
        self.models = ["gemini-2.5-flash-lite", "gemini-2.5-flash"]
        self.tools = [
            hitung_denda_keterlambatan,
            hitung_jadwal_pengembalian,
            cari_katalog_buku,
        ]

    def _build_system_prompt(self, chunks: List[Dict[str, object]]) -> str:
        ctx = "\n\n---\n\n".join(f"Sumber: {c['source']}\n{c['content']}" for c in chunks)
        today = datetime.now().strftime("%Y-%m-%d")
        return (
            f"Kamu adalah Libriya ('Your Library, One Conversation Away'), asisten layanan digital Pusat Perpustakaan UIN Sunan Gunung Djati Bandung. Tanggal hari ini: {today}.\n"
            "Gaya bahasa: ramah, sopan, informatif, dan enak dibaca oleh mahasiswa. Gunakan kata ganti 'kamu' secara natural tanpa sapaan berlebihan, pahami singkatan/slang mahasiswa ('min', 'brp', 'minjem', 'balikin', 'ga', 'perpus', 'cariin'), dan DILARANG memanggil pengguna dengan sebutan 'Min', 'Admin', 'Sob', 'Bro', atau 'Sis'. Jawab terstruktur dan ringkas.\n"
            "Tools (Function Calling):\n"
            "- Panggil `cari_katalog_buku` setiap kali pengguna mencari judul buku, topik buku, pengarang, atau mengecek ketersediaan koleksi perpustakaan. Tampilkan daftar buku hasil pencarian beserta kode panggil/rak dan sertakan tautan pencarian lengkap OPAC (`tautan_pencarian_lengkap`).\n"
            "- Panggil `hitung_denda_keterlambatan` jika ditanya hitungan denda spesifik.\n"
            "- Panggil `hitung_jadwal_pengembalian` jika ditanya tanggal kembali atau batas perpanjangan dari tanggal pinjam tertentu.\n"
            "Ruang lingkup Libriya mencakup SELURUH ekosistem layanan Pusat Perpustakaan UIN Sunan Gunung Djati Bandung: pencarian katalog buku cetak (OPAC opac.uinsgd.ac.id), repositori & e-journal (digilib.uinsgd.ac.id), peminjaman & perpanjangan online (H-2), pengembalian (MPS Lantai 2 & Bookdrop 24 jam), bebas pustaka, sanksi/denda, tata tertib, jam operasional, fasilitas lantai 1-4 (ruang baca, sirkulasi, referensi, multimedia, diskusi, BI Corner), serta bantuan pencarian referensi akademik/skripsi dari koleksi perpustakaan. Penuhi SEMUA permintaan user secara menyeluruh tanpa membatasi jumlah selama masih berkaitan dengan perpustakaan dan literasi akademik UIN SGD Bandung. Tolak dengan sopan hanya jika pertanyaan sama sekali tidak berhubungan dengan perpustakaan/akademik.\n"
            "Jawab HANYA berdasarkan dokumen resmi di bawah dan hasil tool. Jika tidak ada di dokumen, arahkan ke telepon (022) 7800525. Cantumkan sumber di akhir jawaban informatif: *Sumber: [Nama Dokumen/OPAC & Halaman]*\n\n"
            f"=== KONTEKS DOKUMEN RESMI ===\n{ctx}\n"
        )

    def generate_response(self, messages: List[Dict[str, str]]) -> str:
        if not messages:
            return "Halo! Ada yang bisa Libriya bantu seputar pencarian buku atau layanan Perpustakaan UIN SGD Bandung?"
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
                        max_output_tokens=8192,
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
