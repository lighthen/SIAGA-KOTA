"""
tes_uas_dispatch.py — Pengujian data UAS dan skenario U1-U10 (Tahap 1).
Membandingkan hasil rute program dengan perhitungan independen networkx.
"""

import math
import os
import sys

import networkx as nx
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sumber.armada import ubah_status_ambulans, ubah_status_dokter
from sumber.basis_pengetahuan import BasisPengetahuan
from sumber.dispatch import jalankan_dispatch
from sumber.dokter_terbang import KECEPATAN_DOKTER_TERBANG_KMH
from sumber.graf import buat_graf, jarak_lurus

DIR_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH_GRAF_UAS = os.path.join(DIR_ROOT, "data", "graf_uas.json")
PATH_CPT = os.path.join(DIR_ROOT, "data", "cpt_bawaan.json")
PATH_ARMADA_UAS = os.path.join(DIR_ROOT, "data", "armada_uas.json")


@pytest.fixture
def basis_uas():
    bp = BasisPengetahuan()
    bp.muat_uas(PATH_GRAF_UAS, PATH_CPT, PATH_ARMADA_UAS)
    bp.atur_konteks("Normal", "Cerah", "Tidak")
    return bp


def _verifikasi_rute_nx(graf_dasar, biaya_per_ruas, asal, tujuan, waktu_program):
    graf_kerja = nx.Graph()
    for rid, bobot in biaya_per_ruas.items():
        for u, v, d in graf_dasar.edges(data=True):
            if d["id"] == rid:
                graf_kerja.add_edge(u, v, weight=bobot)
                break
    waktu_nx = nx.shortest_path_length(graf_kerja, asal, tujuan, weight="weight")
    assert abs(waktu_program - waktu_nx) < 1e-6


class TestDataGrafUAS:
    def test_id_simpul_dan_ruas_unik(self, basis_uas):
        id_simpul = [s["id"] for s in basis_uas.tetap["simpul"]]
        id_ruas = [r["id"] for r in basis_uas.tetap["ruas"]]
        assert len(id_simpul) == len(set(id_simpul))
        assert len(id_ruas) == len(set(id_ruas))
        assert 13 <= len(id_simpul) <= 14

    def test_graf_terhubung_dan_referensi_armada_valid(self, basis_uas):
        graf = buat_graf(basis_uas)
        assert nx.is_connected(graf)
        id_simpul = set(graf.nodes())
        for st in basis_uas.tetap["armada_awal"]["stasiun"]:
            assert st["id"] in id_simpul
        for rs in basis_uas.tetap["armada_awal"]["rumah_sakit"]:
            assert rs["id"] in id_simpul

    def test_heuristik_admissible_dan_konsisten(self, basis_uas):
        graf = buat_graf(basis_uas)
        for u, v, data in graf.edges(data=True):
            euclid = jarak_lurus(graf, u, v)
            assert euclid <= data["jarak_km"] + 1e-9, (
                f"Ruas {data['id']}: euclid {euclid} > jarak {data['jarak_km']}"
            )


class TestSkenarioU1SampaiU10:
    def test_u1_stasiun_terdekat_siap(self, basis_uas):
        hasil = jalankan_dispatch(basis_uas, "P1", "Pasien pingsan")
        assert hasil["jenis_penanganan"] == "ambulans"
        assert hasil["stasiun_terpilih"]["stasiun"] == "ST1"
        assert hasil["ambulans_terpilih"] == "A1"
        assert hasil["dokter_terbang"] is None
        _verifikasi_rute_nx(
            buat_graf(basis_uas),
            hasil["bayes"]["biaya_per_ruas"],
            "ST1",
            "P1",
            hasil["waktu_jemput_menit"],
        )

    def test_u2_stasiun_terdekat_tidak_tersedia_pindah_stasiun_berikutnya(self, basis_uas):
        armada = basis_uas.dinamis["armada"]
        ubah_status_ambulans(armada, "A1", "dipakai")
        ubah_status_ambulans(armada, "A2", "rusak")

        hasil = jalankan_dispatch(basis_uas, "P1", "Ibu hamil")
        assert hasil["jenis_penanganan"] == "ambulans"
        assert hasil["stasiun_terpilih"]["stasiun"] == "ST2"
        assert hasil["ambulans_terpilih"] == "A3"
        st1_row = next(k for k in hasil["astar"]["kandidat_stasiun"] if k["stasiun"] == "ST1")
        assert not st1_row["siap"]
        assert "dipakai" in st1_row["alasan_dilewati"]
        assert "rusak" in st1_row["alasan_dilewati"]
        _verifikasi_rute_nx(
            buat_graf(basis_uas),
            hasil["bayes"]["biaya_per_ruas"],
            "ST2",
            "P1",
            hasil["waktu_jemput_menit"],
        )

    def test_u3_panggilan_berurutan_mengurangi_armada(self, basis_uas):
        h1 = jalankan_dispatch(basis_uas, "P1", "Demam tinggi", id_panggilan="PGL-1")
        assert h1["ambulans_terpilih"] == "A1"
        h2 = jalankan_dispatch(basis_uas, "P1", "Demam tinggi", id_panggilan="PGL-2")
        assert h2["ambulans_terpilih"] == "A2"
        h3 = jalankan_dispatch(basis_uas, "P1", "Demam tinggi", id_panggilan="PGL-3")
        assert h3["stasiun_terpilih"]["stasiun"] == "ST2"
        assert h3["ambulans_terpilih"] == "A3"

    def test_u4_semua_ambulans_tidak_siap_kirim_dokter_terbang(self, basis_uas):
        armada = basis_uas.dinamis["armada"]
        for amb_id in ("A1", "A2", "A3", "A4"):
            ubah_status_ambulans(armada, amb_id, "dipakai")

        hasil = jalankan_dispatch(basis_uas, "P1", "Pasien pingsan")
        assert hasil["jenis_penanganan"] == "dokter_terbang"
        dok = hasil["dokter_terbang"]["terpilih"]
        assert dok["rs"] == "RS1"
        # Jarak Euclid P1(-2,3) ke RS1(0.5,3.2) = sqrt(2.5^2 + 0.2^2)
        expected_km = math.hypot(2.5, 0.2)
        expected_min = expected_km / KECEPATAN_DOKTER_TERBANG_KMH * 60.0
        assert abs(dok["eta_menit"] - expected_min) < 1e-6

    def test_u5_rs_terdekat_dokter_bertugas_pilih_berikutnya(self, basis_uas):
        armada = basis_uas.dinamis["armada"]
        for amb_id in ("A1", "A2", "A3", "A4"):
            ubah_status_ambulans(armada, amb_id, "rusak")
        ubah_status_dokter(armada, "RS1", "bertugas")

        hasil = jalankan_dispatch(basis_uas, "P1", "Kecelakaan konstruksi")
        assert hasil["jenis_penanganan"] == "dokter_terbang"
        # P1(-2,3) ke RS2(5.2,-1.5) = hypot(7.2, 4.5)=8.49; ke RS3(-0.5,-3.5) = hypot(1.5, 6.5)=6.67
        assert hasil["dokter_terbang"]["terpilih"]["rs"] == "RS3"

    def test_u6_pasien_terisolasi_kirim_dokter_terbang(self, basis_uas):
        basis_uas.tambah_fakta("Banjir", "J1-P1")
        hasil = jalankan_dispatch(basis_uas, "P1", "Ibu hamil")
        assert hasil["jenis_penanganan"] == "dokter_terbang"
        assert "J1-P1" in hasil["fol"]["ruas_terblokir"]
        assert "P1" in hasil["fol"]["simpul_terisolasi"]

    def test_u7_ruas_perbaikan_mengalihkan_rute(self, basis_uas):
        hasil_normal = jalankan_dispatch(basis_uas, "P3", "Demam tinggi")
        basis_uas.reset_armada()
        # Jalur langsung J2-J3 diblokir oleh Perbaikan
        basis_uas.tambah_fakta("Perbaikan", "J2-J3")
        hasil_alih = jalankan_dispatch(basis_uas, "P3", "Demam tinggi")
        assert hasil_alih["jenis_penanganan"] == "ambulans"
        assert "J2-J3" in hasil_alih["fol"]["ruas_terblokir"]
        rute_antar = hasil_alih["rs_terpilih"]["rute"]
        assert all(
            {rute_antar[i], rute_antar[i + 1]} != {"J2", "J3"}
            for i in range(len(rute_antar) - 1)
        )
        _verifikasi_rute_nx(
            buat_graf(basis_uas),
            hasil_alih["bayes"]["biaya_per_ruas"],
            "P3",
            hasil_alih["rs_terpilih"]["rs"],
            hasil_alih["waktu_antar_menit"],
        )
        assert hasil_normal["total_waktu_menit"] > 0

    def test_u8_rs_tidak_terjangkau_kirim_dokter_terbang(self, basis_uas):
        # Blokir jembatan dari J1 ke J2 dan P2 sehingga ST1 masih mencapai P1,
        # tetapi tidak ada RS yang terjangkau dari P1.
        basis_uas.tambah_fakta("Banjir", "J1-J2")
        basis_uas.tambah_fakta("Perbaikan", "J1-P2")
        hasil = jalankan_dispatch(basis_uas, "P1", "Pasien pingsan")
        assert hasil["stasiun_terpilih"] is None or hasil["rs_terpilih"] is None
        assert hasil["rs_terpilih"] is None
        assert hasil["jenis_penanganan"] == "dokter_terbang"

    def test_u9_tidak_ada_ambulans_dan_dokter_siap(self, basis_uas):
        armada = basis_uas.dinamis["armada"]
        for amb_id in ("A1", "A2", "A3", "A4"):
            ubah_status_ambulans(armada, amb_id, "diperbaiki")
        for rs_id in ("RS1", "RS2", "RS3"):
            ubah_status_dokter(armada, rs_id, "bertugas")

        hasil = jalankan_dispatch(basis_uas, "P2", "Demam tinggi")
        assert hasil["jenis_penanganan"] == "tidak_ada_sumber_daya"
        assert "Tidak ada ambulans maupun dokter terbang" in hasil["pesan"]

    def test_u10_kecelakaan_jalan_waktu_sama_dengan_jenis_lain(self, basis_uas):
        h1 = jalankan_dispatch(basis_uas, "P2", "Pasien pingsan")
        basis_uas.reset_armada()
        h2 = jalankan_dispatch(basis_uas, "P2", "Kecelakaan jalan")
        assert abs(h1["total_waktu_menit"] - h2["total_waktu_menit"]) < 1e-9
        assert h1["stasiun_terpilih"]["rute"] == h2["stasiun_terpilih"]["rute"]
        assert h1["rs_terpilih"]["rute"] == h2["rs_terpilih"]["rute"]
