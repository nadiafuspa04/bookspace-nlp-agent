from concurrent.futures import ThreadPoolExecutor, as_completed
import urllib3
urllib3.disable_warnings()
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

def _opac_base() -> str:
    return "http://" + "opac." + "uinsgd.ac.id"

def _build_opac_url(encoded_kw: str, page: int = 1) -> str:
    return f"{_opac_base()}/index.php?keywords={encoded_kw}&search=Cari&page={page}"

def _parse_item_opac(item) -> Optional[Dict[str, str]]:
    """Mengekstrak metadata asli satu buku dari elemen HTML SLiMS OPAC UIN SGD Bandung."""
    base_url = _opac_base()
    title_el = item.select_one("a.titleField, h2 a, h4 a, h5 a, .title a, h2")
    if not title_el:
        return None
    judul = title_el.get_text(" ", strip=True)
    if not judul or len(judul) < 2 or judul.lower() in {"login ke akun pengguna", "kamu dapat menggunakan nim untuk mengakses"}:
        return None

    href = title_el.get("href", "")
    if not href:
        a_tag = item.select_one("a[href*='p=show_detail']")
        href = a_tag.get("href", "") if a_tag else ""
    link_detail = href if href.startswith("http") else (f"{base_url}/{href.lstrip('/')}" if href else base_url)

    full_text = item.get_text("\n", strip=True)
    lines = [ln.strip() for ln in full_text.split("\n") if ln.strip()]

    lokasi_rak = "Cek detail di OPAC"
    penulis = "Tidak tercantum"
    ketersediaan = "Cek ketersediaan di OPAC"

    for ln in lines:
        if "Lantai " in ln or "Rak " in ln or "Label " in ln:
            lokasi_rak = ln
        if ln.startswith("Oleh "):
            penulis = ln
        if "Tersedia " in ln and "eksemplar" in ln:
            idx = ln.find("Tersedia ")
            ketersediaan = ln[idx:]

    return {
        "judul": judul,
        "penulis_dan_penerbit": penulis,
        "lokasi_rak_dan_label": lokasi_rak,
        "ketersediaan_eksemplar": ketersediaan,
        
    }

def _parse_jina_markdown(md_text: str) -> List[Dict[str, str]]:
    """Parser cadangan jika mengambil halaman OPAC melalui reader proxy."""
    base_url = _opac_base()
    blocks = md_text.split("\n## ")
    hasil = []
    for blk in blocks[1:]:
        lines = [ln.strip() for ln in blk.strip().split("\n") if ln.strip()]
        if not lines:
            continue
        judul = re.sub(r"^\[([^\]]+)\]\([^\)]+\)$", r"\1", lines[0]).strip()
        if not judul or judul.lower() in {"login ke akun pengguna", "kamu dapat menggunakan nim untuk mengakses"}:
            continue
        lokasi_rak = "Cek detail di OPAC"
        penulis = "Tidak tercantum"
        ketersediaan = "Cek ketersediaan di OPAC"
        for ln in lines[1:]:
            if "Lantai " in ln or "Rak " in ln or "Label " in ln:
                lokasi_rak = ln
            if ln.startswith("Oleh "):
                penulis = ln
            if "Tersedia " in ln and "eksemplar" in ln:
                ketersediaan = ln[ln.find("Tersedia "):]
        hasil.append({
            "judul": judul,
            "penulis_dan_penerbit": penulis,
            "lokasi_rak_dan_label": lokasi_rak,
            "ketersediaan_eksemplar": ketersediaan,
            
        })
    return hasil

def _fetch_opac_page(encoded_kw: str, page: int, headers: dict) -> List[Dict[str, str]]:
    """Mengambil satu halaman hasil OPAC secara paralel dengan jalur langsung & reader proxy."""
    target_url = _build_opac_url(encoded_kw, page)
    try:
        resp = requests.get(target_url, headers=headers, timeout=0.8, verify=False)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        items = soup.select("div.item, div.biblioRecord, .result-item, .card-body")
        if not items:
            items = [h2.parent for h2 in soup.select("h2") if h2.parent]
        page_items = [p for it in items if (p := _parse_item_opac(it))]
        if page_items:
            return page_items
    except Exception:
        pass

    # Jalur cadangan via Jina Reader jika server cloud tidak bisa menjangkau IP kampus langsung
    reader_url = "https://r." + "jina.ai/" + target_url
    resp = requests.get(reader_url, headers=headers, timeout=4.0)
    resp.raise_for_status()
    return _parse_jina_markdown(resp.text)

def _cari_opac_online(kata_kunci: str, limit: int = 50) -> List[Dict[str, str]]:
    """Mengambil daftar koleksi buku real-time dari OPAC UIN SGD Bandung secara PARALEL."""
    kw = "" if kata_kunci.strip().lower() in {"semua", "all", "daftar buku", "koleksi", "katalog"} else kata_kunci.strip()
    encoded = quote_plus(kw)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    max_pages = min(3, max(1, (limit // 20) + 1))
    results_by_page: Dict[int, List[Dict[str, str]]] = {}

    with ThreadPoolExecutor(max_workers=max_pages) as executor:
        future_to_page = {
            executor.submit(_fetch_opac_page, encoded, page, headers): page
            for page in range(1, max_pages + 1)
        }
        for future in as_completed(future_to_page):
            pg = future_to_page[future]
            try:
                results_by_page[pg] = future.result()
            except Exception:
                results_by_page[pg] = []

    hasil: List[Dict[str, str]] = []
    seen_titles = set()
    for pg in range(1, max_pages + 1):
        for item in results_by_page.get(pg, []):
            if len(hasil) >= limit:
                return hasil
            key = item["judul"].lower()
            if key not in seen_titles:
                seen_titles.add(key)
                hasil.append(item)
    return hasil

def cari_katalog_buku(kata_kunci: str, jumlah: int = 30) -> dict:
    """Mencari koleksi buku Perpustakaan UIN SGD Bandung secara REAL-TIME dari OPAC resmi.

    Args:
        kata_kunci: Judul buku, topik keilmuan, fakultas, atau nama pengarang. Isi 'semua' jika pemustaka meminta daftar koleksi umum/terbaru di OPAC.
        jumlah: Jumlah judul buku yang diminta pemustaka (isi sesuai angka yang diminta user, misalnya 10, 20, 50, 100).
    """
    target_jumlah = max(5, jumlah)
    kw = "" if kata_kunci.strip().lower() in {"semua", "all", "daftar buku", "koleksi", "katalog"} else kata_kunci.strip()
    encoded = quote_plus(kw)
    url_pencarian = _build_opac_url(encoded, 1)

    try:
        hasil_opac = _cari_opac_online(kata_kunci, limit=target_jumlah)
        if not hasil_opac and len(kw.split()) > 1:
            for sub_kw in reversed(kw.split()):
                if len(sub_kw) >= 4:
                    hasil_opac = _cari_opac_online(sub_kw, limit=target_jumlah)
                    if hasil_opac:
                        break
        if hasil_opac:
            return {
                "sumber": f"OPAC Resmi Perpustakaan UIN SGD Bandung (Real-Time: {_opac_base()})",
                "ditemukan": True,
                "jumlah_ditampilkan": len(hasil_opac),
                "daftar_buku": hasil_opac,
                "tautan_pencarian_lengkap": url_pencarian,
            }
        return {
            "sumber": "OPAC Resmi Perpustakaan UIN SGD Bandung (Real-Time)",
            "ditemukan": False,
            "pesan": f"Tidak ditemukan koleksi dengan kata kunci '{kata_kunci}' di OPAC UIN SGD Bandung.",
            "tautan_pencarian_lengkap": url_pencarian,
        }
    except Exception as exc:
        return {
            "sumber": "OPAC Resmi Perpustakaan UIN SGD Bandung",
            "ditemukan": False,
            "pesan": f"Koneksi ke server OPAC sedang tidak dapat dijangkau sementara ({exc}). Silakan cek langsung melalui tautan OPAC resmi.",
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
        self.models = ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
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
            "- Panggil `cari_katalog_buku` setiap kali pengguna mencari judul buku, topik buku, pengarang, atau mengecek ketersediaan koleksi perpustakaan. Tampilkan daftar buku hasil pencarian secara bersih (Judul, Penulis, dan Lokasi Rak/Label) TANPA menyertakan tautan atau tulisan 'Cek Detail' di setiap judul buku. Cukup sertakan satu tautan pencarian lengkap OPAC (`tautan_pencarian_lengkap`) di bagian paling akhir jawaban.\n"
            "- Panggil `hitung_denda_keterlambatan` jika ditanya hitungan denda spesifik.\n"
            "- Panggil `hitung_jadwal_pengembalian` jika ditanya tanggal kembali atau batas perpanjangan dari tanggal pinjam tertentu.\n"
            "Ruang lingkup Libriya mencakup SELURUH ekosistem layanan Pusat Perpustakaan UIN Sunan Gunung Djati Bandung: pencarian katalog buku cetak (OPAC opac.uinsgd.ac.id), repositori & e-journal (digilib.uinsgd.ac.id), peminjaman & perpanjangan online (H-2), pengembalian (MPS Lantai 2 & Bookdrop 24 jam), bebas pustaka, sanksi/denda, tata tertib, jam operasional, fasilitas lantai 1-4 (ruang baca, sirkulasi, referensi, multimedia, diskusi, BI Corner), serta bantuan pencarian referensi akademik/skripsi dari koleksi perpustakaan. Penuhi SEMUA permintaan user secara menyeluruh tanpa membatasi jumlah selama masih berkaitan dengan perpustakaan dan literasi akademik UIN SGD Bandung. Tolak dengan sopan hanya jika pertanyaan sama sekali tidak berhubungan dengan perpustakaan/akademik.\n"
            "Jawab HANYA berdasarkan dokumen resmi di bawah dan hasil real-time tool OPAC. DILARANG KERAS mengarang atau menebak judul buku, penulis, kode rak, maupun stok yang tidak muncul dari hasil tool OPAC. Jika tidak ada di dokumen, arahkan ke telepon (022) 7800525. Cantumkan sumber di akhir jawaban informatif: *Sumber: [Nama Dokumen/OPAC & Halaman]*\n\n"
            f"=== KONTEKS DOKUMEN RESMI ===\n{ctx}\n"
        )

    def generate_response(self, messages: List[Dict[str, str]]) -> str:
        if not messages:
            return "Halo! Ada yang bisa Libriya bantu seputar pencarian buku atau layanan Perpustakaan UIN SGD Bandung?"
        latest = messages[-1]["content"]
        chunks, norm_q = retrieve_relevant_chunks(latest, self.chunks, top_k=2)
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

    def _deteksi_intent_buku(self, teks: str) -> Optional[Tuple[str, int]]:
        q = teks.lower().strip()
        kata_buku = ("buku", "katalog", "opac", "judul", "koleksi", "referensi", "skripsi", "pustaka", "rak", "cariin", "carikan")
        if not any(k in q for k in kata_buku):
            return None
        if any(w in q for w in ("cara pinjam", "cara meminjam", "cara kembali", "mengembalikan", "denda", "perpanjang", "jam buka", "jam operasional", "lokasi", "lantai berapa", "syarat")):
            return None
        nums = re.findall(r"\b(\d+)\b", q)
        jumlah = int(nums[0]) if nums else 20
        bersih = re.sub(r"\b(\d+|kasih|tolong|tampilkan|carikan|cariin|cari|berikan|minta|daftar|judul|buku|katalog|opac|koleksi|tentang|mengenai|di|perpus|perpustakaan|uin|sgd|bandung|yang|ada|dong|ya|sih|real|time|realtime)\b", " ", q)
        kata_kunci = " ".join(bersih.split()).strip() or "semua"
        return kata_kunci, max(5, jumlah)

    def stream_response(self, messages: List[Dict[str, str]]) -> Generator[str, None, None]:
        if not messages:
            yield "Halo! Ada yang bisa Libriya bantu seputar pencarian buku atau layanan Perpustakaan UIN SGD Bandung?"
            return
        latest = messages[-1]["content"]

        # JALUR INSTAN KATALOG OPAC: Langsung tarik & tampilkan tanpa delay LLM!
        intent_buku = self._deteksi_intent_buku(latest)
        if intent_buku:
            kata_kunci, jumlah = intent_buku
            res_opac = cari_katalog_buku(kata_kunci, jumlah=jumlah)
            if res_opac.get("ditemukan") and res_opac.get("daftar_buku"):
                daftar = res_opac["daftar_buku"]
                yield f"Berikut adalah **{len(daftar)} koleksi asli** dari OPAC Perpustakaan UIN Sunan Gunung Djati Bandung untuk kata kunci **\"{kata_kunci}\"**:\n\n"
                for idx, b in enumerate(daftar, 1):
                    yield (
                        f"{idx}. **{b['judul']}**\n"
                        f"   - {b['penulis_dan_penerbit']}\n"
                        f"   - Lokasi: `{b['lokasi_rak_dan_label']}` | Status: {b['ketersediaan_eksemplar']}\n"
                    )
                yield f"\n*Sumber: [OPAC Resmi Perpustakaan UIN SGD Bandung]({res_opac['tautan_pencarian_lengkap']})*"
                return

        # JALUR INSTAN LAYANAN PERPUSTAKAAN: Direct streaming tanpa tools
        chunks, norm_q = retrieve_relevant_chunks(latest, self.chunks, top_k=2)
        sys_prompt = self._build_system_prompt(chunks)
        contents = []
        for idx, m in enumerate(messages[-6:]):
            role = "model" if m["role"] == "assistant" else "user"
            txt = m["content"]
            if idx == len(messages[-6:]) - 1 and role == "user" and norm_q.lower() != txt.lower():
                txt = f"{txt}\n(Maksud pertanyaan: {norm_q})"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=txt)]))

        last_err = None
        for model_name in self.models:
            try:
                stream = self.client.models.generate_content_stream(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=sys_prompt,
                        temperature=0.2,
                        max_output_tokens=4096,
                    ),
                )
                got_text = False
                for chunk in stream:
                    if chunk.text:
                        got_text = True
                        yield chunk.text
                if got_text:
                    return
            except Exception as exc:
                last_err = exc
        yield f"Maaf, layanan AI sedang sibuk sementara. Silakan coba kirim ulang ya! ({last_err})"
    def ask(self, prompt: str, history: Optional[List[Dict[str, str]]] = None) -> str:
        msgs = list(history) if history else []
        if not msgs or msgs[-1].get("content") != prompt:
            msgs.append({"role": "user", "content": prompt})
        return self.generate_response(msgs)

    answer = ask
    query = ask
    chat = ask
