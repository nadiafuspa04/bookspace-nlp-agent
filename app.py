import streamlit as st
from rag_engine import LibriyaEngine

APP_NAME = "Libriya"
TAGLINE = "Your Library, One Conversation Away."

st.set_page_config(
    page_title=f"{APP_NAME} — Asisten Layanan Perpustakaan",
    page_icon="📗",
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

# State manajemen percakapan & tema
if "sessions" not in st.session_state:
    st.session_state.sessions = [[]]
if "current_session" not in st.session_state:
    st.session_state.current_session = 0
if "dark_mode" not in st.session_state:
    st.session_state.dark_mode = False

messages = st.session_state.sessions[st.session_state.current_session]

# Palet Warna Editorial Libriya (Sesuai Referensi Desain)
if st.session_state.dark_mode:
    bg_main = "#141816"
    bg_sidebar = "#1B211E"
    bg_card = "#202724"
    border_color = "#2F3A35"
    text_primary = "#F3F4F1"
    text_secondary = "#9EA8A3"
    accent_green = "#2C7A61"
    accent_hover = "#22614D"
else:
    bg_main = "#FAF9F6"
    bg_sidebar = "#F2F1EC"
    bg_card = "#FFFFFF"
    border_color = "#E4E2DA"
    text_primary = "#1C2420"
    text_secondary = "#646C68"
    accent_green = "#1B4D3E"
    accent_hover = "#143B2F"

st.markdown(
    f"""
<style>
    @import url('https://googleapis.com');

    #MainMenu, .stDeployButton, footer {{visibility: hidden;}}
    header[data-testid="stHeader"] {{background: transparent;}}

    .stApp {{
        background-color: {bg_main};
        color: {text_primary};
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }}

    .block-container {{
        max-width: 780px;
        padding-top: 2.5rem;
        padding-bottom: 5.5rem;
    }}

    /* Sidebar */
    section[data-testid="stSidebar"] {{
        background-color: {bg_sidebar};
        border-right: 1px solid {border_color};
    }}
    section[data-testid="stSidebar"] .block-container {{
        padding-top: 1.5rem;
    }}

    /* Brand Logo Libriya */
    .brand-row {{
        display: flex;
        align-items: center;
        gap: 10px;
        margin-bottom: 1.25rem;
    }}
    .brand-icon {{
        background-color: {accent_green};
        color: #FFFFFF;
        width: 34px;
        height: 34px;
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 700;
        font-size: 1rem;
        letter-spacing: -0.05em;
    }}
    .brand-text {{
        font-family: 'Playfair Display', Georgia, serif;
        font-size: 1.45rem;
        font-weight: 700;
        color: {text_primary};
    }}

    /* Tombol Utama (+ Percakapan baru) */
    section[data-testid="stSidebar"] div[data-testid="stButton"]:first-of-type > button {{
        background-color: {accent_green};
        color: #FFFFFF;
        border: none;
        border-radius: 10px;
        padding: 0.62rem 1rem;
        font-weight: 500;
        text-align: left;
    }}
    section[data-testid="stSidebar"] div[data-testid="stButton"]:first-of-type > button:hover {{
        background-color: {accent_hover};
        color: #FFFFFF;
    }}

    /* Tombol Riwayat & Utilitas Sidebar */
    section[data-testid="stSidebar"] div[data-testid="stButton"]:not(:first-of-type) > button {{
        background-color: transparent;
        color: {text_primary};
        border: none;
        border-radius: 8px;
        padding: 0.45rem 0.6rem;
        font-size: 0.87rem;
        text-align: left;
    }}
    section[data-testid="stSidebar"] div[data-testid="stButton"]:not(:first-of-type) > button:hover {{
        background-color: {border_color};
    }}

    /* Kartu Topik Interaktif */
    .main .stButton > button {{
        background-color: {bg_card};
        color: {text_primary};
        border: 1px solid {border_color};
        border-radius: 12px;
        padding: 0.95rem 1.1rem;
        text-align: left;
        line-height: 1.48;
        white-space: pre-line;
        box-shadow: 0 1px 2px rgba(0,0,0,0.02);
        transition: border-color 0.15s ease, transform 0.15s ease;
    }}
    .main .stButton > button:hover {{
        border-color: {accent_green};
        transform: translateY(-1px);
    }}

    /* Tipografi Hero */
    .hero-eyebrow {{
        color: {accent_green};
        font-size: 0.9rem;
        font-weight: 600;
        margin-bottom: 0.5rem;
    }}
    .hero-title {{
        font-family: 'Playfair Display', Georgia, serif;
        font-size: 2.7rem;
        font-weight: 700;
        line-height: 1.15;
        color: {text_primary};
        margin-bottom: 0.9rem;
        letter-spacing: -0.02em;
    }}
    .hero-desc {{
        font-size: 0.96rem;
        line-height: 1.6;
        color: {text_secondary};
        margin-bottom: 2rem;
        max-width: 640px;
    }}
    .disclaimer-text {{
        font-size: 0.78rem;
        color: {text_secondary};
        line-height: 1.55;
        margin-top: 0.8rem;
    }}
    .input-hint {{
        text-align: center;
        font-size: 0.75rem;
        color: {text_secondary};
        margin-top: 0.35rem;
    }}
</style>
""",
    unsafe_allow_html=True,
)

# ================= SIDEBAR =================
with st.sidebar:
    st.markdown(
        f"""
    <div class="brand-row">
        <div class="brand-icon">ll/</div>
        <div class="brand-text">{APP_NAME}</div>
    </div>
    """,
        unsafe_allow_html=True,
    )

    if st.button("＋  Percakapan baru", use_container_width=True):
        if len(messages) > 0:
            st.session_state.sessions.append([])
            st.session_state.current_session = len(st.session_state.sessions) - 1
        st.rerun()

    st.markdown(
        f"<div style='font-size:0.78rem; color:{text_secondary}; margin: 1.2rem 0 0.4rem 0.5rem;'>Riwayat</div>",
        unsafe_allow_html=True,
    )
    for idx, sess in enumerate(st.session_state.sessions):
        if len(sess) > 0:
            preview = sess[0]["content"][:28] + ("..." if len(sess[0]["content"]) > 28 else "")
            if st.button(preview, key=f"hist_{idx}", use_container_width=True):
                st.session_state.current_session = idx
                st.rerun()

    st.markdown("---")
    mode_label = "☀️  Mode terang" if st.session_state.dark_mode else "🌙  Mode gelap"
    if st.button(mode_label, use_container_width=True):
        st.session_state.dark_mode = not st.session_state.dark_mode
        st.rerun()

    if st.button("🗑️  Hapus semua riwayat", use_container_width=True):
        st.session_state.sessions = [[]]
        st.session_state.current_session = 0
        st.rerun()

    st.markdown(
        f"""
    <div class="disclaimer-text">
        <b>{APP_NAME}</b> — <i>{TAGLINE}</i><br><br>
        {APP_NAME} menjawab seputar peminjaman, pengembalian, jam layanan, dan lokasi Perpustakaan UIN SGD Bandung berdasarkan knowledge base resmi. {APP_NAME} tidak memproses transaksi.
    </div>
    """,
        unsafe_allow_html=True,
    )

# ================= AREA UTAMA =================
selected_prompt = None

if len(messages) == 0:
    st.markdown(
        f"""
    <div class="hero-eyebrow">Halo, selamat datang di {APP_NAME}</div>
    <div class="hero-title">Mau tahu apa soal layanan<br>perpustakaan hari ini?</div>
    <div class="hero-desc">
        {APP_NAME} membantu kamu menemukan informasi peminjaman, pengembalian, jam layanan, dan lokasi perpustakaan UIN SGD Bandung dengan cepat. Pilih topik atau tulis pertanyaanmu sendiri.
    </div>
    """,
        unsafe_allow_html=True,
    )

    col1, col2 = st.columns(2)
    with col1:
        if st.button("❐  Cara peminjaman buku\nProsedur, syarat, dan batas waktu", use_container_width=True):
            selected_prompt = "Bagaimana prosedur, syarat, dan batas waktu peminjaman buku di Perpustakaan UIN SGD Bandung?"
        if st.button("🕒  Jam operasional\nHari buka, jam layanan, hari libur", use_container_width=True):
            selected_prompt = "Kapan jam operasional, hari buka, dan hari libur Perpustakaan UIN SGD Bandung?"
    with col2:
        if st.button("↩  Prosedur pengembalian\nKetentuan keterlambatan dan denda", use_container_width=True):
            selected_prompt = "Bagaimana prosedur pengembalian buku serta ketentuan keterlambatan dan dendanya?"
        if st.button("📍  Lokasi perpustakaan\nAlamat dan petunjuk menuju lokasi", use_container_width=True):
            selected_prompt = "Di mana alamat lengkap Perpustakaan UIN SGD Bandung dan lokasi ruang layanan sirkulasi?"

# Tampilkan riwayat percakapan
for msg in messages:
    avatar = "📗" if msg["role"] == "assistant" else "👤"
    with st.chat_message(msg["role"], avatar=avatar):
        st.markdown(msg["content"])

user_input = st.chat_input("Tanyakan sesuatu, misalnya cara meminjam buku")
st.markdown('<div class="input-hint">Enter untuk kirim, Shift + Enter untuk baris baru</div>', unsafe_allow_html=True)

prompt = selected_prompt or user_input

if prompt:
    is_first = len(messages) == 0
    messages.append({"role": "user", "content": prompt})

    # Hilangkan layar sambutan sekali saja saat klik kartu topik
    if is_first and selected_prompt:
        st.rerun()

    if not (is_first and not selected_prompt):
        with st.chat_message("user", avatar="👤"):
            st.markdown(prompt)

if len(messages) > 0 and messages[-1]["role"] == "user":
    with st.chat_message("assistant", avatar="📗"):
        try:
            full_reply = st.write_stream(engine.stream_response(messages))
        except Exception as err:
            full_reply = f"⚠️ Maaf, terjadi kendala saat memproses pertanyaan: {err}"
            st.markdown(full_reply)
        messages.append({"role": "assistant", "content": full_reply})
