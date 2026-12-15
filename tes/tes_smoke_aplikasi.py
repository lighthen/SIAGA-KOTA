"""
tes_smoke_aplikasi.py — Smoke test Streamlit AppTest untuk aplikasi.py.
Menguji: halaman awal, mode gelap/terang, serta tombol Kirim Penanganan pada skenario U1-U10.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from streamlit.testing.v1 import AppTest

from sumber.armada import ubah_status_ambulans, ubah_status_dokter

DIR_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(DIR_ROOT, "aplikasi.py")


def _mulai_app() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    return at


def _kirim_penanganan(at: AppTest, pasien: str = "P1") -> dict:
    at.sidebar.selectbox(key="sb_pasien").select(pasien)
    at.sidebar.button(key="btn_kirim_penanganan").click()
    at.run()
    assert not at.exception, at.exception
    return at.session_state["hasil_dispatch"]


def test_halaman_awal_muat_tanpa_exception():
    at = _mulai_app()
    assert not at.exception, at.exception
    assert at.sidebar.button(key="btn_kirim_penanganan")
    assert at.sidebar.selectbox(key="sb_pasien")
    assert at.button(key="btn_tema")


def test_tombol_mode_gelap_dan_terang():
    at = _mulai_app()
    assert at.session_state["mode_gelap"] is False
    at.button(key="btn_tema").click()
    at.run()
    assert not at.exception, at.exception
    assert at.session_state["mode_gelap"] is True
    at.button(key="btn_tema").click()
    at.run()
    assert not at.exception, at.exception
    assert at.session_state["mode_gelap"] is False


def test_u1_kirim_penanganan_stasiun_terdekat():
    at = _mulai_app()
    hasil = _kirim_penanganan(at, "P1")
    assert hasil["jenis_penanganan"] == "ambulans"
    assert hasil["stasiun_terpilih"]["stasiun"] == "ST1"
    assert hasil["ambulans_terpilih"] == "A1"


def test_u2_kirim_penanganan_stasiun_kedua():
    at = _mulai_app()
    armada = at.session_state["basis_uas"].dinamis["armada"]
    ubah_status_ambulans(armada, "A1", "dipakai")
    ubah_status_ambulans(armada, "A2", "rusak")
    hasil = _kirim_penanganan(at, "P1")
    assert hasil["jenis_penanganan"] == "ambulans"
    assert hasil["stasiun_terpilih"]["stasiun"] == "ST2"
    assert hasil["ambulans_terpilih"] == "A3"


def test_u3_kirim_penanganan_berurutan():
    at = _mulai_app()
    h1 = _kirim_penanganan(at, "P1")
    h2 = _kirim_penanganan(at, "P1")
    h3 = _kirim_penanganan(at, "P1")
    assert h1["ambulans_terpilih"] == "A1"
    assert h2["ambulans_terpilih"] == "A2"
    assert h3["stasiun_terpilih"]["stasiun"] == "ST2"
    assert h3["ambulans_terpilih"] == "A3"


def test_u4_kirim_penanganan_dokter_terbang():
    at = _mulai_app()
    armada = at.session_state["basis_uas"].dinamis["armada"]
    for amb_id in ("A1", "A2", "A3", "A4"):
        ubah_status_ambulans(armada, amb_id, "dipakai")
    hasil = _kirim_penanganan(at, "P1")
    assert hasil["jenis_penanganan"] == "dokter_terbang"
    assert hasil["dokter_terbang"]["terpilih"]["rs"] == "RS1"


def test_u5_kirim_penanganan_rs_berikutnya():
    at = _mulai_app()
    armada = at.session_state["basis_uas"].dinamis["armada"]
    for amb_id in ("A1", "A2", "A3", "A4"):
        ubah_status_ambulans(armada, amb_id, "rusak")
    ubah_status_dokter(armada, "RS1", "bertugas")
    hasil = _kirim_penanganan(at, "P1")
    assert hasil["jenis_penanganan"] == "dokter_terbang"
    assert hasil["dokter_terbang"]["terpilih"]["rs"] == "RS3"


def test_u6_kirim_penanganan_pasien_terisolasi():
    at = _mulai_app()
    at.session_state["kondisi_ruas"] = [{"ruas": "J1-P1", "jenis": "banjir", "tertutup": False, "lajur_lebih": False}]
    hasil = _kirim_penanganan(at, "P1")
    assert hasil["jenis_penanganan"] == "dokter_terbang"
    assert "P1" in hasil["fol"]["simpul_terisolasi"]


def test_u7_kirim_penanganan_perbaikan_mengalihkan_rute():
    at = _mulai_app()
    at.session_state["kondisi_ruas"] = [{"ruas": "J2-J3", "jenis": "perbaikan", "tertutup": False, "lajur_lebih": False}]
    hasil = _kirim_penanganan(at, "P3")
    assert hasil["jenis_penanganan"] == "ambulans"
    assert "J2-J3" in hasil["fol"]["ruas_terblokir"]


def test_u8_kirim_penanganan_rs_tidak_terjangkau():
    at = _mulai_app()
    at.session_state["kondisi_ruas"] = [
        {"ruas": "J1-J2", "jenis": "banjir", "tertutup": False, "lajur_lebih": False},
        {"ruas": "J1-P2", "jenis": "perbaikan", "tertutup": False, "lajur_lebih": False},
    ]
    hasil = _kirim_penanganan(at, "P1")
    assert hasil["jenis_penanganan"] == "dokter_terbang"
    assert hasil["rs_terpilih"] is None


def test_u9_kirim_penanganan_tidak_ada_sumber_daya():
    at = _mulai_app()
    armada = at.session_state["basis_uas"].dinamis["armada"]
    for amb_id in ("A1", "A2", "A3", "A4"):
        ubah_status_ambulans(armada, amb_id, "rusak")
    for rs_id in ("RS1", "RS2", "RS3"):
        ubah_status_dokter(armada, rs_id, "bertugas")
    hasil = _kirim_penanganan(at, "P2")
    assert hasil["jenis_penanganan"] == "tidak_ada_sumber_daya"


def test_u10_kirim_penanganan_kecelakaan_jalan():
    at = _mulai_app()
    h1 = _kirim_penanganan(at, "P2")
    at2 = _mulai_app()
    at2.session_state["pil_jenis_panggilan"] = "Kecelakaan jalan"
    h2 = _kirim_penanganan(at2, "P2")
    assert h2["panggilan"]["jenis"] == "Kecelakaan jalan"
    assert abs(h1["total_waktu_menit"] - h2["total_waktu_menit"]) < 1e-9
