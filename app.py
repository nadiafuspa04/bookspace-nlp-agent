from nlp_agent import BookspaceNLPAgent
import html
import inspect
import json
from datetime import datetime
from string import Template

import streamlit as st
import streamlit.components.v1 as components

from rag_engine import LibriyaEngine

APP_NAME = "BOOKSPACE"

st.set_page_config(
    page_title=f"{APP_NAME} — Asisten Layanan Perpustakaan",
    page_icon="📖",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def get_engine() -> LibriyaEngine:
    return LibriyaEngine()


try:
    engine = get_engine()
except Exception as init_err:
    st.error(f"Gagal memuat konfigurasi AI: {init_err}")
    st.stop()

# ───────────────────────── Konten ─────────────────────────
TOPICS = [
    ("Cara peminjaman buku", "Prosedur, syarat, dan batas waktu", "Bagaimana cara meminjam buku?"),
    ("Prosedur pengembalian", "Ketentuan keterlambatan dan denda", "Bagaimana prosedur pengembalian buku?"),
    ("Jam operasional", "Hari buka, jam layanan, hari libur", "Jam berapa perpustakaan buka?"),
    ("Lokasi perpustakaan", "Alamat dan petunjuk menuju lokasi", "Di mana lokasi perpustakaan?"),
]

FOLLOWUPS = {
    "pinjam": ["Apa saja syarat meminjam?", "Berapa lama batas peminjaman?", "Bagaimana cara mengembalikan?"],
    "kembali": ["Apa denda jika terlambat?", "Berapa lama batas peminjaman?", "Jam operasional perpustakaan"],
    "jam": ["Di mana lokasi perpustakaan?", "Bagaimana cara meminjam buku?"],
    "lokasi": ["Jam operasional perpustakaan", "Bagaimana cara meminjam buku?"],
    "umum": [t[2] for t in TOPICS],
}
KEYWORDS = {
    "kembali": ["kembali", "balik", "denda", "telat", "terlambat"],
    "pinjam": ["pinjam", "meminjam", "peminjaman", "syarat", "perpanjang"],
    "jam": ["jam", "buka", "tutup", "operasional", "libur", "jadwal"],
    "lokasi": ["lokasi", "alamat", "dimana", "di mana", "letak", "gedung", "arah", "rute"],
}
NOT_FOUND = (
    "Informasi itu belum ditemukan di knowledge base BOOKSPACE. "
    "BOOKSPACE hanya bisa membantu seputar peminjaman, pengembalian, jam layanan, dan lokasi perpustakaan."
)


def detect_topic(text: str) -> str:
    t = text.lower()
    for topic, words in KEYWORDS.items():
        if any(w in t for w in words):
            return topic
    return "umum"


# ───────────────────────── Adapter engine ─────────────────────────
def ask_engine(question: str, history: list):
    """Memanggil engine RAG. Sesuaikan nama method di bawah bila berbeda."""
    for name in ("ask", "answer", "query", "generate", "chat", "get_response", "run"):
        fn = getattr(engine, name, None)
        if not callable(fn):
            continue
        try:
            n_params = len(inspect.signature(fn).parameters)
        except (TypeError, ValueError):
            n_params = 1
        res = fn(question, history) if n_params >= 2 else fn(question)
        return normalize(res)
    raise AttributeError("LibriyaEngine tidak punya method untuk menjawab (ask/answer/query/…).")


def normalize(res):
    sources = []
    if isinstance(res, dict):
        text = res.get("answer") or res.get("response") or res.get("text") or ""
        sources = res.get("sources") or []
    elif isinstance(res, (tuple, list)) and len(res) == 2:
        text, sources = res
    else:
        text = str(res or "")
    clean = []
    for s in sources or []:
        if isinstance(s, dict):
            s = s.get("source") or s.get("title") or s.get("file") or ""
        if s:
            clean.append(str(s))
    return (str(text).strip() or NOT_FOUND), clean


# ───────────────────────── State ─────────────────────────
ss = st.session_state
ss.setdefault("sessions", [[]])
ss.setdefault("current", 0)
ss.setdefault("dark", False)


def now() -> str:
    return datetime.now().strftime("%H:%M")


def msgs() -> list:
    return ss.sessions[ss.current]


def queue(text: str):
    msgs().append({"role": "user", "content": text, "time": now()})


def new_chat():
    if msgs():
        ss.sessions.append([])
        ss.current = len(ss.sessions) - 1


def open_chat(i: int):
    ss.current = i


def toggle_theme():
    ss.dark = not ss.dark


def clear_all():
    ss.sessions = [[]]
    ss.current = 0


# input harus diproses sebelum sidebar dirender agar riwayat langsung terbarui
if prompt := st.chat_input("Tanyakan sesuatu, misalnya cara meminjam buku"):
    queue(prompt)

# ───────────────────────── Tema ─────────────────────────
LIGHT = dict(bg="#FFFFFF", panel="#EDEBE6", card="#FFFFFF", ink="#1F1B17", mut="#5C554D",
             line="#DAD6CE", brand="#2F2A25", onbrand="#FFFFFF", brass="#5C554D",
             ubub="#FFFFFF", uink="#1F1B17", hover="#F7F6F3")
DARK = dict(bg="#171614", panel="#1F1E1C", card="#1F1E1C", ink="#F1EEE9", mut="#B3ACA2",
            line="#34312D", brand="#E6DFD3", onbrand="#171614", brass="#B3ACA2",
            ubub="#1F1E1C", uink="#F1EEE9", hover="#2A2825")
P = DARK if ss.dark else LIGHT

CSS = Template("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600;700&family=Inter:wght@400;500;600&display=swap');
#MainMenu, .stDeployButton, footer {visibility:hidden;}
header[data-testid="stHeader"] {background:transparent !important;}
.stApp, [data-testid="stAppViewContainer"] {background:$bg !important; color:$ink !important; font-family:'Inter',system-ui,sans-serif;}
.block-container {max-width:760px; padding-top:2.2rem; padding-bottom:8rem;}

/* Sidebar */
section[data-testid="stSidebar"] {background:$panel !important; border-right:1px solid $line;}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {padding:1.2rem 0.4rem 1rem;}
section[data-testid="stSidebar"] button {width:100% !important; display:flex !important; justify-content:flex-start !important; box-shadow:none !important;}
section[data-testid="stSidebar"] button p {width:100%; text-align:left !important; margin:0 !important; color:$ink !important;}
.brand {display:flex; align-items:center; gap:10px; padding:0.1rem 0.4rem 1.1rem;}
.brand span {font-family:'Cormorant Garamond',Georgia,serif; font-size:1.7rem; font-weight:600; letter-spacing:0.01em; color:$ink;}
.st-key-newchat button {background:$card !important; border:1px solid $line !important; border-radius:10px !important; padding:0.55rem 0.85rem !important; font-weight:500 !important;}
.st-key-newchat button:hover {border-color:$brand !important;}
.sb-label {font-size:0.7rem; font-weight:600; text-transform:uppercase; letter-spacing:0.09em; color:$mut; padding:1.2rem 0.5rem 0.4rem;}
.sb-empty {font-size:0.83rem; color:$mut; padding:0.2rem 0.5rem 0.6rem;}
[class*="st-key-hist_"] button, [class*="st-key-histon_"] button {background:transparent !important; border:none !important; border-radius:8px !important; padding:0.42rem 0.55rem !important; min-height:0 !important; font-size:0.86rem !important;}
[class*="st-key-hist_"] button:hover, [class*="st-key-histon_"] button {background:$card !important;}
.sb-line {border:0; border-top:1px solid $line; margin:1rem 0.4rem 0.6rem;}
.st-key-theme button, .st-key-clear button {background:transparent !important; border:none !important; padding:0.4rem 0.55rem !important; min-height:0 !important; border-radius:8px !important;}
.st-key-theme button p, .st-key-clear button p {font-size:0.84rem !important; color:$mut !important;}
.st-key-theme button:hover, .st-key-clear button:hover {background:$card !important;}
.sb-about {font-size:0.76rem; color:$mut; line-height:1.55; padding:0.8rem 0.55rem 0;}

/* Hero */
.hero {margin:4vh 0 1.6rem;}
.eyebrow {font-size:0.76rem; font-weight:600; text-transform:uppercase; letter-spacing:0.1em; color:$brass; margin-bottom:0.8rem;}
.hero h1 {font-family:'Cormorant Garamond',Georgia,serif; font-size:3.4rem; font-weight:500; line-height:1.05; color:$ink; letter-spacing:0; margin:0 0 1rem; padding:0; max-width:11em;}
.hero p {font-size:0.98rem; line-height:1.65; color:$mut; max-width:34em; margin:0;}
[class*="st-key-topic_"] button {width:100% !important; display:flex !important; justify-content:flex-start !important; text-align:left !important; background:$card !important; border:1px solid $line !important; border-radius:10px !important; padding:0.95rem 1.1rem !important; min-height:78px !important; box-shadow:none !important; transition:border-color .15s;}
[class*="st-key-topic_"] button:hover {border-color:$brand !important; background:$card !important;}
[class*="st-key-topic_"] button p {text-align:left !important; white-space:pre-line !important; line-height:1.45 !important; font-size:0.84rem !important; color:$mut !important; margin:0 !important;}
[class*="st-key-topic_"] button p::first-line {font-weight:600; font-size:0.95rem; color:$ink;}

/* Percakapan */
.u-row {display:flex; justify-content:flex-end; margin:1.1rem 0 0.4rem;}
.u-bub {background:$ubub; color:$uink; padding:0.65rem 1rem; border-radius:16px 16px 4px 16px; max-width:82%; white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.55;}
[class*="st-key-bot_"] {background:$card; border:1px solid $line; border-radius:12px; padding:1rem 1.15rem 0.8rem; margin-top:0.6rem;}
[class*="st-key-bot_"] p, [class*="st-key-bot_"] li {color:$ink !important; line-height:1.68;}
[class*="st-key-bot_"] li::marker {color:$brass;}
[class*="st-key-bot_"] h1, [class*="st-key-bot_"] h2, [class*="st-key-bot_"] h3, [class*="st-key-bot_"] h4 {font-family:'Cormorant Garamond',Georgia,serif !important; font-size:1.2rem !important; font-weight:600 !important; color:$ink !important; padding:0.4rem 0 0.1rem !important;}
.tag {display:flex; align-items:center; gap:8px; font-size:0.72rem; font-weight:600; text-transform:uppercase; letter-spacing:0.09em; color:$brass; margin-bottom:0.45rem;}
.src {font-size:0.76rem; color:$mut; border-top:1px dashed $line; margin-top:0.7rem; padding-top:0.55rem;}
.meta {font-size:0.76rem; color:$mut; padding-top:0.35rem;}
.st-key-fus {flex-direction:row !important; flex-wrap:wrap; gap:0.5rem !important; margin-top:0.5rem;}
[class*="st-key-fu_"] button {background:$card !important; border:1px solid $line !important; border-radius:99px !important; padding:0.3rem 0.85rem !important; min-height:0 !important; box-shadow:none !important;}
[class*="st-key-fu_"] button p {font-size:0.83rem !important; color:$ink !important; margin:0 !important;}
[class*="st-key-fu_"] button:hover {border-color:$brand !important; background:$card !important;}
.dots {display:inline-flex; gap:5px; padding:0.85rem 1rem; background:$card; border:1px solid $line; border-radius:12px;}
.dots i {width:6px; height:6px; border-radius:50%; background:$brass; animation:b 1s infinite;}
.dots i:nth-child(2){animation-delay:.15s;} .dots i:nth-child(3){animation-delay:.3s;}
@keyframes b {0%,60%,100%{opacity:.3; transform:none;} 30%{opacity:1; transform:translateY(-3px);}}

/* Input */
[data-testid="stBottom"], [data-testid="stBottom"] > div {background:$bg !important;}
[data-testid="stChatInput"], [data-testid="stChatInput"] > div {background:$card !important; border-color:$line !important; border-radius:16px !important;}
[data-testid="stChatInput"] textarea {background:transparent !important; color:$ink !important; caret-color:$ink !important;}
[data-testid="stChatInput"] textarea::placeholder {color:$mut !important; opacity:1 !important;}
[data-testid="stChatInput"] button {color:$ink !important;}
.bottom-hint {position:fixed; bottom:0.4rem; left:0; right:0; text-align:center; font-size:0.72rem; color:$mut; pointer-events:none; z-index:9999;}

/* Versi ramah semua usia */
.stApp {font-size:17px;}
[data-testid="stToolbar"] {visibility:hidden;}
[data-testid="stSidebarHeader"] {height:2.2rem; padding-bottom:0;}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {padding-top:0;}
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {gap:0.3rem;}
section[data-testid="stSidebar"] button > div {width:100%; justify-content:flex-start !important; text-align:left;}
section[data-testid="stSidebar"] button [data-testid="stMarkdownContainer"] {width:100%;}
section[data-testid="stSidebar"] button p {font-size:1rem !important; text-align:left !important;}
.brand span {font-size:1.9rem;}
.sb-label {font-size:0.8rem;}
.sb-empty, .sb-about {font-size:0.9rem;}
.st-key-theme button p, .st-key-clear button p {font-size:0.95rem !important; color:$ink !important;}
.eyebrow, .tag {font-size:0.8rem; color:$mut;}
.hero p {font-size:1.1rem; color:$mut;}
[class*="st-key-topic_"] button p {font-size:0.98rem !important;}
[class*="st-key-topic_"] button p::first-line {font-size:1.1rem;}
.u-bub {background:$card; color:$ink; border:1px solid $line; font-size:1.08rem; line-height:1.65; padding:0.75rem 1.1rem;}
[class*="st-key-bot_"] p, [class*="st-key-bot_"] li {font-size:1.08rem !important; line-height:1.75;}
[class*="st-key-bot_"] h1, [class*="st-key-bot_"] h2, [class*="st-key-bot_"] h3, [class*="st-key-bot_"] h4 {font-size:1.35rem !important;}
.src, .meta {font-size:0.85rem;}
[class*="st-key-fu_"] button {padding:0.45rem 1rem !important;}
[class*="st-key-fu_"] button p {font-size:1rem !important;}
[data-testid="stChatInput"] textarea {font-size:1.08rem !important;}
.bottom-hint {font-size:0.8rem;}
button:focus-visible {outline:2px solid $ink !important; outline-offset:2px;}
</style>
""")
st.markdown(CSS.substitute(**P), unsafe_allow_html=True)

BOOK = (
    f'<svg width="26" height="26" viewBox="0 0 32 32" fill="none" stroke="{P["brand"]}" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round"><path d="M16 9.5C13.3 7.8 9.6 7.4 6 8v15c3.6-.6 7.3-.2 '
    '10 1.5 2.7-1.7 6.4-2.1 10-1.5V8c-3.6-.6-7.3-.2-10 1.5zM16 9.5v15"/></svg>'
)

# ───────────────────────── Sidebar ─────────────────────────
with st.sidebar:
    st.markdown(f'<div class="brand">{BOOK}<span>{APP_NAME}</span></div>', unsafe_allow_html=True)
    st.button("＋  Percakapan baru", key="newchat", on_click=new_chat, use_container_width=True)

    st.markdown('<div class="sb-label">Riwayat</div>', unsafe_allow_html=True)
    any_history = False
    for i, sess in enumerate(ss.sessions):
        if not sess:
            continue
        any_history = True
        first = sess[0]["content"]
        label = first[:30] + ("…" if len(first) > 30 else "")
        prefix = "histon" if i == ss.current else "hist"
        st.button(label, key=f"{prefix}_{i}", on_click=open_chat, args=(i,), use_container_width=True)
    if not any_history:
        st.markdown('<div class="sb-empty">Percakapanmu akan muncul di sini.</div>', unsafe_allow_html=True)

    st.markdown('<hr class="sb-line">', unsafe_allow_html=True)
    st.button("Mode terang" if ss.dark else "Mode gelap", key="theme", on_click=toggle_theme, use_container_width=True)
    st.button("Hapus semua riwayat", key="clear", on_click=clear_all, use_container_width=True)
    st.markdown(
        '<div class="sb-about">Informasi seputar peminjaman, pengembalian, jam layanan, dan lokasi perpustakaan.</div>',
        unsafe_allow_html=True,
    )

# ───────────────────────── Komponen ─────────────────────────
def copy_button(text: str):
    payload = json.dumps(text).replace("</", "<\\/")
    components.html(
        f"""<style>body{{margin:0}}button{{font:500 12px Inter,system-ui,sans-serif;color:{P['mut']};background:none;
        border:0;cursor:pointer;padding:4px 6px;border-radius:6px}}button:hover{{background:{P['panel']};color:{P['ink']}}}</style>
        <button id="b">Salin jawaban</button>
        <script>const t={payload};const b=document.getElementById('b');
        b.onclick=async()=>{{try{{await navigator.clipboard.writeText(t)}}catch(e){{const a=document.createElement('textarea');
        a.value=t;document.body.appendChild(a);a.select();document.execCommand('copy');a.remove()}}
        b.textContent='Tersalin';setTimeout(()=>b.textContent='Salin jawaban',1600)}}</script>""",
        height=32,
    )


def render_user(m):
    st.markdown(f'<div class="u-row"><div class="u-bub">{html.escape(m["content"])}</div></div>', unsafe_allow_html=True)


def render_bot(m, idx):
    with st.container(key=f"bot_{ss.current}_{idx}"):
        st.markdown(f'<div class="tag">{BOOK.replace("26", "16")}BOOKSPACE</div>', unsafe_allow_html=True)
        if m.get("error"):
            st.markdown("Pesan belum bisa diproses. Coba kirim ulang atau pilih salah satu topik.")
            if m.get("detail"):
                st.caption(m["detail"])
        else:
            st.markdown(m["content"])
            if m.get("sources"):
                st.markdown(f'<div class="src">Sumber: {html.escape(", ".join(m["sources"]))}</div>', unsafe_allow_html=True)
            if i > 0 and messages[i - 1].get("role") == "user":
                meta_nlp = nlp_agent.classify_intent(messages[i - 1]["content"])
                st.markdown(f'<div class="src">NLP Intent: <b>{html.escape(str(meta_nlp["intent"]))}</b> ({meta_nlp["confidence"]}%) · Normalisasi: <i>{html.escape(str(meta_nlp["normalized_text"]))}</i></div>', unsafe_allow_html=True)
    if not m.get("error"):
        c1, c2 = st.columns([1, 3])
        with c1:
            copy_button(m["content"])
        with c2:
            st.markdown(f'<div class="meta">{m["time"]}</div>', unsafe_allow_html=True)


# ───────────────────────── Halaman utama ─────────────────────────
@st.cache_resource
def get_nlp_agent():
    return BookspaceNLPAgent()

nlp_agent = get_nlp_agent()
messages = msgs()

if not messages:
    st.markdown(
        '<div class="hero"><div class="eyebrow">Halo, selamat datang di BOOKSPACE</div>'
        '<h1>Mau tahu apa soal layanan perpustakaan hari ini?</h1>'
        '<p>BOOKSPACE membantu kamu menemukan informasi peminjaman, pengembalian, jam layanan, dan lokasi '
        'dengan cepat. Pilih topik atau tulis pertanyaanmu sendiri.</p></div>',
        unsafe_allow_html=True,
    )
    cols = st.columns(2)
    for i, (title, sub, q) in enumerate(TOPICS):
        with cols[i % 2]:
            st.button(f"{title}\n{sub}", key=f"topic_{i}", on_click=queue, args=(q,), use_container_width=True)
else:
    for i, m in enumerate(messages):
        if m["role"] == "user":
            render_user(m)
        else:
            render_bot(m, i)

    last = messages[-1]
    if last["role"] == "user":
        holder = st.empty()
        holder.markdown('<div class="dots" aria-label="BOOKSPACE sedang mengetik"><i></i><i></i><i></i></div>', unsafe_allow_html=True)
        try:
            eng = load_engine() if "load_engine" in globals() else (get_engine() if "get_engine" in globals() else None)
            if eng is not None and hasattr(eng, "stream_response"):
                acc = ""
                for chunk in eng.stream_response(messages):
                    acc += chunk
                    holder.markdown(acc + " ▌")
                holder.markdown(acc)
                text, sources = normalize(acc)
            else:
                text, sources = ask_engine(last["content"], messages[:-1])
            messages.append({"role": "assistant", "content": text, "sources": sources, "time": now()})
        except Exception as err:
            messages.append({"role": "assistant", "error": True, "content": "", "detail": f"{type(err).__name__}: {err}", "time": now()})
            st.toast(f"Terjadi kesalahan: {err}", icon="⚠️")
        holder.empty()
        st.rerun()
    else:
        topic = detect_topic(messages[-2]["content"]) if len(messages) > 1 else "umum"
        if last.get("error") or last["content"] == NOT_FOUND:
            topic = "umum"
        with st.container(key="fus"):
            for j, f in enumerate(FOLLOWUPS[topic]):
                st.button(f, key=f"fu_{len(messages)}_{j}", on_click=queue, args=(f,))

st.markdown('<div class="bottom-hint">Enter untuk kirim, Shift + Enter untuk baris baru</div>', unsafe_allow_html=True)