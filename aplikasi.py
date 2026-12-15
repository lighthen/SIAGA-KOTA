"""
aplikasi.py — Ruang kendali dispatch AmbuRoute (UAS Kecerdasan Buatan).
"""

import json
import os
import sys

import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.dirname(__file__))

from sumber.armada import (
    STATUS_AMBULANS,
    STATUS_DOKTER,
    daftar_ambulans,
    daftar_dokter,
    ubah_status_ambulans,
    ubah_status_dokter,
)
from sumber.basis_pengetahuan import BasisPengetahuan
from sumber.dispatch import jalankan_dispatch
from sumber.fol import jalankan_fol_dari_basis
from sumber.ui_peta import WARNA, buat_peta_plotly

DIR_ROOT = os.path.dirname(__file__)
PATH_GRAF_UAS = os.path.join(DIR_ROOT, "data", "graf_uas.json")
PATH_CPT = os.path.join(DIR_ROOT, "data", "cpt_bawaan.json")
PATH_ARMADA_UAS = os.path.join(DIR_ROOT, "data", "armada_uas.json")
PATH_KONFIGURASI = os.path.join(DIR_ROOT, "konfigurasi.json")

JENIS_PANGGILAN = [
    "Pasien pingsan",
    "Kecelakaan konstruksi",
    "Ibu hamil",
    "Demam tinggi",
    "Kecelakaan jalan",
]

WARNA_STATUS_CHIP = {
    "siap": WARNA["siap"],
    "dipakai": WARNA["terbatas"],
    "diperbaiki": WARNA["diperbaiki"],
    "rusak": WARNA["terblokir"],
    "bertugas": WARNA["terbatas"],
}

st.set_page_config(
    page_title="SIAGA-KOTA — Sistem Informasi Ambulans, Jalur & Tanggap Kota Indramayu",
    layout="wide",
    initial_sidebar_state="expanded",
)

def _terapkan_css_tema(mode_gelap: bool):
    """Menyuntikkan CSS minimal untuk angka tabular, chip armada, dan mode gelap/terang."""
    if mode_gelap:
        css_tema = """
        .stApp, [data-testid="stAppViewContainer"] {
            background-color: #111827 !important;
            color: #F3F4F6 !important;
        }
        [data-testid="stHeader"] {
            background: transparent !important;
        }
        [data-testid="stSidebar"], [data-testid="stSidebar"] > div {
            background-color: #1E293B !important;
            color: #F3F4F6 !important;
        }
        .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp p, .stApp label,
        .stApp span, .stApp div, [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] label, [data-testid="stSidebar"] span {
            color: #F3F4F6;
        }
        [data-testid="stExpander"], [data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #1E293B !important;
            border-color: #374151 !important;
        }
        [data-testid="stExpander"] summary, [data-testid="stExpander"] summary * {
            background-color: #1E293B !important;
            color: #F3F4F6 !important;
        }
        button[kind="secondary"], [data-testid="baseButton-secondary"] {
            background-color: #334155 !important;
            color: #F3F4F6 !important;
            border: 1px solid #475569 !important;
        }
        button[kind="secondary"]:hover, [data-testid="baseButton-secondary"]:hover {
            background-color: #475569 !important;
            color: #FFFFFF !important;
        }
        button[kind="primary"], [data-testid="baseButton-primary"] {
            background-color: #B3261E !important;
            color: #FFFFFF !important;
            border: 1px solid #B3261E !important;
        }
        [data-baseweb="select"] > div, [data-baseweb="input"] > div {
            background-color: #0F172A !important;
            color: #F3F4F6 !important;
            border-color: #475569 !important;
        }
        [data-baseweb="select"] span, [data-baseweb="select"] svg {
            color: #F3F4F6 !important;
            fill: #F3F4F6 !important;
        }
        [data-testid="stPills"] button {
            background-color: #334155 !important;
            color: #F3F4F6 !important;
            border-color: #475569 !important;
        }
        [data-testid="stPills"] button[aria-selected="true"] {
            background-color: #B3261E !important;
            color: #FFFFFF !important;
            border-color: #B3261E !important;
        }
        .armada-chip {
            border: 1px solid #374151;
            background: #1E293B;
            color: #F3F4F6;
        }
        """
    else:
        css_tema = """
        [data-testid="stHeader"] {
            background: transparent !important;
        }
        .armada-chip {
            border: 1px solid #C9C3B6;
            background: #ECE8DF;
            color: #1F2933;
        }
        """

    st.markdown(
        f"""
        <style>
        .block-container {{ padding-top: 3.2rem; padding-bottom: 1.5rem; }}
        table, .stDataFrame, .tabular {{ font-variant-numeric: tabular-nums; }}
        .chip-row {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
        .armada-chip {{
            display: inline-block;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 0.78rem;
            font-variant-numeric: tabular-nums;
        }}
        .armada-dot {{
            display: inline-block;
            width: 8px;
            height: 8px;
            border-radius: 50%;
            margin-right: 5px;
        }}
        {css_tema}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _muat_konfigurasi() -> dict:
    if os.path.exists(PATH_KONFIGURASI):
        with open(PATH_KONFIGURASI, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"kelompok": "Kelompok 4", "anggota": ["Hendra, Widia, Nurizkya, Andea"]}


def _inisialisasi_state():
    if "basis_uas" not in st.session_state:
        bp = BasisPengetahuan()
        bp.muat_uas(PATH_GRAF_UAS, PATH_CPT, PATH_ARMADA_UAS)
        bp.atur_konteks("Normal", "Cerah", "Tidak")
        st.session_state.basis_uas = bp
    if "kondisi_ruas" not in st.session_state:
        # list of dict: {"ruas": str, "jenis": str, "tertutup": bool, "lajur_lebih": bool}
        st.session_state.kondisi_ruas = []
    if "pasien_terpilih" not in st.session_state:
        st.session_state.pasien_terpilih = "P1"
    if "hasil_dispatch" not in st.session_state:
        st.session_state.hasil_dispatch = None
    if "nomor_panggilan" not in st.session_state:
        st.session_state.nomor_panggilan = 1
    if "pesan_klik_peta" not in st.session_state:
        st.session_state.pesan_klik_peta = None
    if "mode_gelap" not in st.session_state:
        st.session_state.mode_gelap = False


def _sinkronkan_fakta_ruas(basis: BasisPengetahuan, kondisi_list: list):
    basis.dinamis["fakta"] = set()
    for item in kondisi_list:
        rid = item["ruas"]
        jenis = item["jenis"]
        if jenis == "banjir":
            basis.tambah_fakta("Banjir", rid)
        elif jenis == "perbaikan":
            basis.tambah_fakta("Perbaikan", rid)
        elif jenis == "kecelakaan":
            basis.tambah_fakta("Kecelakaan", rid)
            if item.get("tertutup"):
                basis.tambah_fakta("Tertutup", rid)
            elif item.get("lajur_lebih"):
                basis.tambah_fakta("LajurTersisaLebihDariSatu", rid)


def _format_chip_armada(armada: dict) -> str:
    chips = []
    for amb in daftar_ambulans(armada):
        warna = WARNA_STATUS_CHIP.get(amb["status"], WARNA["sekunder"])
        chips.append(
            f'<span class="armada-chip">'
            f'<span class="armada-dot" style="background:{warna};"></span>'
            f'<b>{amb["id"]}</b> ({amb["stasiun"]}): {amb["status"]}</span>'
        )
    for dok in daftar_dokter(armada):
        warna = WARNA_STATUS_CHIP.get(dok["status"], WARNA["sekunder"])
        chips.append(
            f'<span class="armada-chip">'
            f'<span class="armada-dot" style="background:{warna};"></span>'
            f'<b>{dok["id"]}</b> ({dok["rs"]}): {dok["status"]}</span>'
        )
    return '<div class="chip-row">' + "".join(chips) + "</div>"


def _tampilkan_editor_armada(armada: dict):
    """Menampilkan editor status ambulans dan dokter terbang yang dapat diubah operator."""
    st.caption("Ubah status ambulans dan dokter langsung pada tabel di bawah; bilah atas akan diperbarui.")
    col_ea, col_ed = st.columns(2)
    with col_ea:
        df_amb_edit = pd.DataFrame(daftar_ambulans(armada))
        edited_amb = st.data_editor(
            df_amb_edit,
            column_config={
                "id": st.column_config.TextColumn("Ambulans", disabled=True),
                "stasiun": st.column_config.TextColumn("Stasiun", disabled=True),
                "nama_stasiun": None,
                "status": st.column_config.SelectboxColumn("Status", options=list(STATUS_AMBULANS), required=True),
            },
            hide_index=True,
            use_container_width=True,
            key="editor_ambulans",
        )
        if st.button("Simpan Status Ambulans", key="btn_simpan_amb"):
            for _, row in edited_amb.iterrows():
                ubah_status_ambulans(armada, row["id"], row["status"])
            st.rerun()
    with col_ed:
        df_dok_edit = pd.DataFrame(daftar_dokter(armada))
        edited_dok = st.data_editor(
            df_dok_edit,
            column_config={
                "id": st.column_config.TextColumn("Dokter", disabled=True),
                "nama": None,
                "rs": st.column_config.TextColumn("RS", disabled=True),
                "nama_rs": None,
                "status": st.column_config.SelectboxColumn("Status", options=list(STATUS_DOKTER), required=True),
            },
            hide_index=True,
            use_container_width=True,
            key="editor_dokter",
        )
        if st.button("Simpan Status Dokter", key="btn_simpan_dok"):
            for _, row in edited_dok.iterrows():
                ubah_status_dokter(armada, row["rs"], row["status"])
            st.rerun()


def _format_kolom_angka(df: pd.DataFrame, format_map: dict) -> dict:
    """Mengonfigurasi format angka pada st.dataframe tanpa ketergantungan jinja2."""
    return {
        kol: st.column_config.NumberColumn(kol, format=fmt)
        for kol, fmt in format_map.items()
        if kol in df.columns
    }


_inisialisasi_state()
_terapkan_css_tema(st.session_state.mode_gelap)
basis: BasisPengetahuan = st.session_state.basis_uas
armada = basis.dinamis["armada"]
konfig = _muat_konfigurasi()

# Daftar simpul & ruas
simpul_list = basis.tetap["simpul"]
ruas_list = basis.tetap["ruas"]
simpul_panggilan = [
    s["id"] for s in simpul_list if s.get("jenis") in ("permukiman", "persimpangan")
]
label_simpul = {s["id"]: f"{s['id']} — {s['nama']}" for s in simpul_list}
id_ruas_list = [r["id"] for r in ruas_list]

# -------------------------------------------------------------------------
# BILAH ATAS: Judul kecil + Identitas kelompok + Chip status armada + Tombol tema
# -------------------------------------------------------------------------
col_judul, col_chips, col_tema = st.columns([1.0, 2.2, 0.55])
with col_judul:
    st.markdown("#### SIAGA-KOTA")
    st.caption(f"Sistem Informasi Ambulans, Jalur & Tanggap Kota Indramayu | {konfig.get('kelompok', '')}")
with col_chips:
    st.markdown(_format_chip_armada(armada), unsafe_allow_html=True)
with col_tema:
    label_tema = "Mode Terang" if st.session_state.mode_gelap else "Mode Gelap"
    if st.button(label_tema, key="btn_tema", use_container_width=True):
        st.session_state.mode_gelap = not st.session_state.mode_gelap
        st.rerun()

# -------------------------------------------------------------------------
# PANEL KIRI (SIDEBAR): Lalu lintas, Kondisi ruas, Panggilan, Aksi
# -------------------------------------------------------------------------
with st.sidebar:
    with st.expander("Kondisi Lalu Lintas", expanded=True):
        jam = st.selectbox("Jam", ["Normal", "Sibuk"], key="ctx_jam")
        cuaca = st.selectbox("Cuaca", ["Cerah", "Hujan", "Tidak diketahui"], key="ctx_cuaca")
        hari_pasar = st.selectbox("Hari pasar", ["Tidak", "Ya"], key="ctx_pasar")
        basis.atur_konteks(jam, cuaca, hari_pasar)

    with st.expander("Kondisi Ruas", expanded=True):
        ruas_pilih = st.selectbox("Ruas", id_ruas_list, key="input_ruas")
        jenis_kondisi = st.selectbox(
            "Jenis gangguan",
            ["kecelakaan", "banjir", "perbaikan"],
            key="input_jenis_kondisi",
        )
        tertutup = False
        lajur_lebih = False
        if jenis_kondisi == "kecelakaan":
            tertutup = st.checkbox("Jalan tertutup total", value=False, key="input_tertutup")
            if not tertutup:
                lajur_lebih = st.checkbox(
                    "Lajur tersisa lebih dari satu", value=True, key="input_lajur"
                )

        col_t1, col_t2 = st.columns(2)
        with col_t1:
            if st.button("Tambah Ruas", use_container_width=True, key="btn_tambah_ruas"):
                st.session_state.kondisi_ruas = [
                    k for k in st.session_state.kondisi_ruas
                    if not (k["ruas"] == ruas_pilih and k["jenis"] == jenis_kondisi)
                ]
                st.session_state.kondisi_ruas.append({
                    "ruas": ruas_pilih,
                    "jenis": jenis_kondisi,
                    "tertutup": tertutup,
                    "lajur_lebih": lajur_lebih,
                })
                _sinkronkan_fakta_ruas(basis, st.session_state.kondisi_ruas)
        with col_t2:
            if st.button("Hapus Kondisi Ruas", use_container_width=True, key="btn_hapus_ruas"):
                st.session_state.kondisi_ruas = []
                _sinkronkan_fakta_ruas(basis, [])

        if st.session_state.kondisi_ruas:
            st.caption("Gangguan aktif (klik untuk hapus):")
            for idx, item in enumerate(list(st.session_state.kondisi_ruas)):
                detail = item["jenis"]
                if item["jenis"] == "kecelakaan":
                    detail += " (tertutup)" if item["tertutup"] else (
                        " (>1 lajur)" if item["lajur_lebih"] else " (1 lajur)"
                    )
                if st.button(
                    f"Hapus {item['ruas']}: {detail}",
                    key=f"hapus_chip_{idx}_{item['ruas']}",
                    use_container_width=True,
                ):
                    st.session_state.kondisi_ruas.pop(idx)
                    _sinkronkan_fakta_ruas(basis, st.session_state.kondisi_ruas)
                    st.rerun()

    with st.container(border=True):
        st.markdown("**Panggilan Pasien**")
        pasien_pilih = st.selectbox(
            "Simpul lokasi pasien",
            simpul_panggilan,
            index=simpul_panggilan.index(st.session_state.pasien_terpilih)
            if st.session_state.pasien_terpilih in simpul_panggilan else 0,
            format_func=lambda sid: label_simpul.get(sid, sid),
            key="sb_pasien",
        )
        st.session_state.pasien_terpilih = pasien_pilih

        if hasattr(st, "pills"):
            jenis_panggilan = st.pills(
                "Jenis panggilan",
                JENIS_PANGGILAN,
                default=JENIS_PANGGILAN[0],
                key="pil_jenis_panggilan",
            )
            if not jenis_panggilan:
                jenis_panggilan = JENIS_PANGGILAN[0]
        else:
            jenis_panggilan = st.radio(
                "Jenis panggilan", JENIS_PANGGILAN, key="pil_jenis_panggilan"
            )
        st.caption(
            "Catatan: jenis panggilan termasuk 'Kecelakaan jalan' hanya label medis; "
            "gangguan lalu lintas dilaporkan di panel Kondisi Ruas."
        )

    tombol_kirim = st.button(
        "Kirim Penanganan",
        type="primary",
        use_container_width=True,
        key="btn_kirim_penanganan",
    )
    if st.button("Reset Armada", use_container_width=True, key="btn_reset_armada"):
        basis.reset_armada()
        st.session_state.hasil_dispatch = None
        st.toast("Status armada dikembalikan ke kondisi awal.")
        st.rerun()

# Sinkronkan fakta ruas untuk pratinjau peta
_sinkronkan_fakta_ruas(basis, st.session_state.kondisi_ruas)
fol_pratinjau = jalankan_fol_dari_basis(basis)

if tombol_kirim:
    with st.status("Memproses dispatch...", expanded=False) as status_box:
        st.write("FOL menentukan status ruas dan armada...")
        id_pgl = f"PGL-{st.session_state.nomor_panggilan}"
        st.session_state.nomor_panggilan += 1
        st.write("Bayesian Network menghitung P(macet)...")
        st.write("A* mencari rute stasiun-pasien dan pasien-RS...")
        hasil = jalankan_dispatch(
            basis,
            st.session_state.pasien_terpilih,
            jenis_panggilan,
            id_panggilan=id_pgl,
        )
        st.session_state.hasil_dispatch = hasil
        status_box.update(label="Dispatch selesai diproses", state="complete", expanded=False)
    st.toast(hasil["pesan"])
    st.rerun()

# -------------------------------------------------------------------------
# AREA TENGAH: Peta Interaktif Plotly
# -------------------------------------------------------------------------
hasil = st.session_state.hasil_dispatch
if st.session_state.pesan_klik_peta:
    st.warning(st.session_state.pesan_klik_peta)
    st.session_state.pesan_klik_peta = None

if not hasil:
    st.caption(
        "Pilih simpul permukiman atau persimpangan pada peta atau panel kiri, "
        "lalu tekan Kirim Penanganan."
    )

fig = buat_peta_plotly(
    simpul_list=simpul_list,
    ruas_list=ruas_list,
    ruas_terblokir=fol_pratinjau["ruas_terblokir"],
    ruas_terbatas=fol_pratinjau["ruas_terbatas"],
    pasien_terpilih=st.session_state.pasien_terpilih,
    hasil_dispatch=hasil,
    mode_gelap=st.session_state.mode_gelap,
)
event_peta = st.plotly_chart(
    fig,
    use_container_width=True,
    on_select="rerun",
    selection_mode="points",
    key="peta_uas",
)

if event_peta and getattr(event_peta, "selection", None):
    points = event_peta.selection.get("points", [])
    if points:
        klik_id = points[0].get("customdata")
        if klik_id:
            if klik_id in simpul_panggilan:
                if st.session_state.pasien_terpilih != klik_id:
                    st.session_state.pasien_terpilih = klik_id
                    st.rerun()
            else:
                st.session_state.pesan_klik_peta = (
                    f"Simpul {klik_id} adalah stasiun/rumah sakit. Pilih simpul permukiman atau persimpangan."
                )

# -------------------------------------------------------------------------
# HASIL PUTUSAN DAN TABEL HITUNGAN TIGA KATEGORI (5.8)
# -------------------------------------------------------------------------
if hasil:
    with st.container(border=True):
        jenis_p = hasil["jenis_penanganan"]
        pgl = hasil["panggilan"]
        st.markdown(f"**Ringkasan Putusan — {pgl['id']} ({pgl['lokasi']} | {pgl['jenis']})**")
        if jenis_p == "ambulans":
            st_terpilih = hasil["stasiun_terpilih"]
            rs_terpilih = hasil["rs_terpilih"]
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Penanganan", f"Ambulans {hasil['ambulans_terpilih']}")
            c2.metric("Asal -> Tujuan", f"{st_terpilih['stasiun']} -> {rs_terpilih['rs']}")
            c3.metric("Waktu Jemput / Antar", f"{hasil['waktu_jemput_menit']:.2f} / {hasil['waktu_antar_menit']:.2f} mnt")
            c4.metric("Total Waktu", f"{hasil['total_waktu_menit']:.2f} menit")
            st.write(
                f"Rute jemput: **{' -> '.join(st_terpilih['rute'])}** | "
                f"Rute antar: **{' -> '.join(rs_terpilih['rute'])}**"
            )
        elif jenis_p == "dokter_terbang":
            dok = hasil["dokter_terbang"]["terpilih"]
            c1, c2, c3 = st.columns(3)
            c1.metric("Penanganan", f"Dokter Terbang {dok['dokter_id']}")
            c2.metric("RS Asal", dok["nama_rs"])
            c3.metric("ETA Udara", f"{dok['eta_menit']:.2f} menit")
            st.warning(hasil["pesan"])
        else:
            st.error(hasil["pesan"])

    tab_fol, tab_bayes, tab_astar, tab_armada = st.tabs([
        "Kategori 2: First Order Logic",
        "Kategori 3: Bayesian Network",
        "Kategori 1: A*",
        "Status Armada",
    ])

    with tab_fol:
        fol_data = hasil["fol"]
        st.markdown("**Status Ruas Jalan (R1–R5, R8)**")
        df_ruas = pd.DataFrame(fol_data["tabel_ruas"]).rename(columns={
            "id_ruas": "Ruas",
            "tipe": "Tipe",
            "jarak_km": "Jarak (km)",
            "kondisi": "Kondisi Dilaporkan",
            "aturan_aktif": "Aturan Aktif",
            "status": "Status Akhir",
        })
        st.dataframe(
            df_ruas,
            column_config=_format_kolom_angka(df_ruas, {"Jarak (km)": "%.2f"}),
            use_container_width=True,
            hide_index=True,
        )

        col_a, col_d = st.columns(2)
        with col_a:
            st.markdown("**Status Ambulans (R9–R10)**")
            df_amb = pd.DataFrame([
                {
                    "Ambulans": a["id"],
                    "Stasiun": a["stasiun"],
                    "Status": a["status"],
                    "AmbulansSiap": "Ya" if a["id"] in fol_data["ambulans_siap"] else "Tidak",
                }
                for a in fol_data["tabel_armada"]
            ])
            st.dataframe(df_amb, use_container_width=True, hide_index=True)
            st.caption(
                f"StasiunSiap: {', '.join(sorted(fol_data['stasiun_siap'])) or 'tidak ada'}"
            )
        with col_d:
            st.markdown("**Status Dokter Terbang (R11)**")
            df_dok = pd.DataFrame([
                {
                    "RS": d["rs"],
                    "Dokter": d["id"],
                    "Status": d["status"],
                    "DokterSiap": "Ya" if d["rs"] in fol_data["dokter_siap"] else "Tidak",
                }
                for d in fol_data["tabel_dokter"]
            ])
            st.dataframe(df_dok, use_container_width=True, hide_index=True)
            st.caption(
                f"DokterSiap: {', '.join(sorted(fol_data['dokter_siap'])) or 'tidak ada'}"
            )

        with st.expander("Jejak Inferensi FOL Berurutan (R1–R13)", expanded=False):
            for langkah in fol_data["jejak_inferensi"]:
                st.text(langkah)

    with tab_bayes:
        st.latex(r"t_{\text{harapan}} = t_{\text{lancar}} \times (1 + 2 \cdot P(\text{macet})) \times \text{pengali\_terbatas}")
        df_bayes = pd.DataFrame(hasil["bayes"]["tabel"]).rename(columns={
            "id_ruas": "Ruas",
            "tipe": "Tipe",
            "baris_cpt": "Baris CPT",
            "p_macet": "P(macet)",
            "t_lancar_menit": "Waktu Lancar (menit)",
            "faktor_macet": "Faktor (1+2p)",
            "pengali_terbatas": "Pengali Terbatas",
            "waktu_harapan_menit": "Waktu Harapan (menit)",
        })
        st.dataframe(
            df_bayes,
            column_config=_format_kolom_angka(df_bayes, {
                "P(macet)": "%.2f",
                "Waktu Lancar (menit)": "%.2f",
                "Faktor (1+2p)": "%.2f",
                "Pengali Terbatas": "%.2f",
                "Waktu Harapan (menit)": "%.2f",
            }),
            use_container_width=True,
            hide_index=True,
        )

        marg = hasil["bayes"].get("marginalisasi_cuaca")
        if marg:
            st.markdown("**Marginalisasi Cuaca Tidak Diketahui & Posterior Diagnostik**")
            st.latex(
                r"P(\text{Macet} \mid \text{jam, pasar, tipe}) = \sum_{c \in \{\text{Hujan, Cerah}\}} P(\text{Macet} \mid \text{jam}, c, \text{pasar, tipe}) \cdot P(c)"
            )
            for tipe, info in marg.items():
                st.write(f"Tipe ruas `{tipe}` — P(macet) marginal = **{info['p_macet']:.4f}** | Posterior Hujan = **{info['posterior']['Hujan']:.4f}**")
                df_m = pd.DataFrame(info["baris"]).rename(columns={
                    "cuaca": "Cuaca",
                    "prior": "Prior P(c)",
                    "p_macet_ya": "P(Macet|c)",
                    "kontribusi": "Kontribusi",
                })
                st.dataframe(
                    df_m,
                    column_config=_format_kolom_angka(df_m, {
                        "Prior P(c)": "%.2f",
                        "P(Macet|c)": "%.2f",
                        "Kontribusi": "%.4f",
                    }),
                    use_container_width=True,
                    hide_index=True,
                )

    with tab_astar:
        st.latex(r"f(n) = g(n) + h(n), \quad h(n) = \frac{\text{jarak\_lurus}(n, \text{tujuan})}{40} \times 60")

        st.markdown("**(a) Evaluasi Stasiun ke Pasien**")
        df_st = pd.DataFrame([
            {
                "Stasiun": k["stasiun"],
                "Siap": "Ya" if k["siap"] else "Tidak",
                "Waktu (menit)": k["waktu_menit"] if k["ada_rute"] else float("nan"),
                "Jarak (km)": k["jarak_km"] if k["ada_rute"] else float("nan"),
                "Rute": " -> ".join(k["rute"]) if k["rute"] else "-",
                "Alasan Dilewati": k["alasan_dilewati"] or "-",
                "Terpilih": "Ya" if k["terpilih"] else "Tidak",
            }
            for k in hasil["astar"]["kandidat_stasiun"]
        ])
        st.dataframe(
            df_st,
            column_config=_format_kolom_angka(df_st, {"Waktu (menit)": "%.2f", "Jarak (km)": "%.2f"}),
            use_container_width=True,
            hide_index=True,
        )

        st.markdown("**(b) Evaluasi Pasien ke Rumah Sakit**")
        df_rs = pd.DataFrame([
            {
                "RS": k["rs"],
                "Waktu (menit)": k["waktu_menit"] if k["ada_rute"] else float("nan"),
                "Jarak (km)": k["jarak_km"] if k["ada_rute"] else float("nan"),
                "Rute": " -> ".join(k["rute"]) if k["rute"] else "-",
                "Alasan Dilewati": k["alasan_dilewati"] or "-",
                "Terpilih": "Ya" if k["terpilih"] else "Tidak",
            }
            for k in hasil["astar"]["kandidat_rs"]
        ])
        st.dataframe(
            df_rs,
            column_config=_format_kolom_angka(df_rs, {"Waktu (menit)": "%.2f", "Jarak (km)": "%.2f"}),
            use_container_width=True,
            hide_index=True,
        )

        if hasil["dokter_terbang"]:
            st.markdown("**Evaluasi Dokter Terbang (Jarak Garis Lurus, 120 km/jam)**")
            terpilih_rs = hasil["dokter_terbang"]["terpilih"]["rs"] if hasil["dokter_terbang"]["terpilih"] else None
            df_dt = pd.DataFrame([
                {
                    "RS": k["rs"],
                    "Dokter": k["dokter_id"],
                    "Status": k["status_dokter"],
                    "Jarak Lurus (km)": k["jarak_km"],
                    "ETA (menit)": k["eta_menit"],
                    "Terpilih": "Ya" if k["rs"] == terpilih_rs else "Tidak",
                }
                for k in hasil["dokter_terbang"]["kandidat"]
            ])
            st.dataframe(
                df_dt,
                column_config=_format_kolom_angka(df_dt, {"Jarak Lurus (km)": "%.2f", "ETA (menit)": "%.2f"}),
                use_container_width=True,
                hide_index=True,
            )

        with st.expander("Trace Iterasi A* (Rute Jemput & Antar)", expanded=False):
            def _siapkan_df_trace(jejak_list: list) -> pd.DataFrame:
                df = pd.DataFrame(jejak_list)
                for kol in df.columns:
                    if df[kol].dtype == "object":
                        df[kol] = df[kol].apply(lambda v: str(v))
                return df

            if hasil["stasiun_terpilih"]:
                st.write("**Rute Jemput:**")
                df_tj = _siapkan_df_trace(hasil["stasiun_terpilih"]["hasil_astar"]["jejak"])
                if not df_tj.empty:
                    st.dataframe(df_tj, use_container_width=True, hide_index=True)
            if hasil["rs_terpilih"]:
                st.write("**Rute Antar:**")
                df_ta = _siapkan_df_trace(hasil["rs_terpilih"]["hasil_astar"]["jejak"])
                if not df_ta.empty:
                    st.dataframe(df_ta, use_container_width=True, hide_index=True)

        with st.expander("Tabel Cek Konsistensi Heuristik h(n)", expanded=False):
            df_kon = pd.DataFrame(hasil["astar"]["konsistensi_jemput"]).rename(columns={
                "ruas": "Ruas",
                "h_u_menit": "h(u) (menit)",
                "h_v_menit": "h(v) (menit)",
                "biaya_menit": "Biaya (menit)",
                "konsisten": "Konsisten",
            })
            if not df_kon.empty:
                st.dataframe(
                    df_kon,
                    column_config=_format_kolom_angka(df_kon, {
                        "h(u) (menit)": "%.2f",
                        "h(v) (menit)": "%.2f",
                        "Biaya (menit)": "%.2f",
                    }),
                    use_container_width=True,
                    hide_index=True,
                )

    with tab_armada:
        _tampilkan_editor_armada(armada)
