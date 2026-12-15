"""
dispatch.py — Alur utama Kirim Penanganan UAS (FOL → Bayesian Network → A* → Putusan).
"""

from sumber.armada import (
    ambulans_siap_di_stasiun,
    daftar_ambulans,
    daftar_dokter,
    fakta_armada,
    ubah_status_ambulans,
    ubah_status_dokter,
)
from sumber.astar import cari_astar, cari_dijkstra, heuristik
from sumber.bayes import (
    CUACA_TIDAK_DIKETAHUI,
    buat_model_bayes,
    diagnostik_cuaca,
    hitung_p_macet_semua_ruas,
)
from sumber.biaya import FAKTOR_MACET, FAKTOR_TERBATAS, hitung_semua_biaya, hitung_waktu_lancar
from sumber.dokter_terbang import pilih_dokter_terbang
from sumber.fol import evaluasi_putusan_fol, jalankan_fol_uas
from sumber.graf import buat_graf, jarak_lurus


def _bangun_tabel_ruas_fol(basis, hasil_fol: dict) -> list:
    """Menyusun tabel status ruas dari fakta dinamis dan hasil FOL."""
    fakta = basis.dinamis["fakta"]
    terblokir = hasil_fol["ruas_terblokir"]
    terbatas = hasil_fol["ruas_terbatas"]
    tabel = []
    for r in basis.tetap["ruas"]:
        rid = r["id"]
        kondisi = []
        aturan = []
        if ("Kecelakaan", rid) in fakta:
            tertutup = ("Tertutup", rid) in fakta
            lajur = ("LajurTersisaLebihDariSatu", rid) in fakta
            if tertutup:
                kondisi.append("Kecelakaan (tertutup)")
                aturan.append("R1")
            elif lajur:
                kondisi.append("Kecelakaan (>1 lajur)")
                aturan.append("R4")
            else:
                kondisi.append("Kecelakaan (<=1 lajur)")
                aturan.append("R3")
        if ("Banjir", rid) in fakta:
            kondisi.append("Banjir")
            aturan.append("R2")
        if ("Perbaikan", rid) in fakta:
            kondisi.append("Perbaikan")
            aturan.append("R8")

        if rid in terblokir:
            status = "terblokir"
        elif rid in terbatas:
            status = "terbatas"
        else:
            status = "dapat dilalui"
            aturan.append("R5")

        tabel.append({
            "id_ruas": rid,
            "tipe": r["tipe"],
            "jarak_km": r["jarak_km"],
            "kondisi": ", ".join(kondisi) if kondisi else "Normal",
            "aturan_aktif": ", ".join(aturan),
            "status": status,
        })
    return tabel


def _bangun_tabel_bayes(basis, p_macet_per_ruas: dict, biaya_per_ruas: dict, ruas_terbatas: set) -> list:
    """Menyusun tabel perhitungan Bayesian Network dan waktu harapan per ruas."""
    konteks = basis.dinamis.get("konteks", {})
    jam = konteks.get("jam") or "Normal"
    cuaca = konteks.get("cuaca") or "Cerah"
    pasar = konteks.get("hari_pasar") or "Tidak"

    tabel = []
    for r in basis.tetap["ruas"]:
        rid = r["id"]
        if rid not in p_macet_per_ruas:
            continue
        p = p_macet_per_ruas[rid]
        t_lancar = hitung_waktu_lancar(r["jarak_km"], r["kecepatan_kmh"])
        faktor_macet = 1.0 + FAKTOR_MACET * p
        pengali_terbatas = FAKTOR_TERBATAS if rid in ruas_terbatas else 1.0
        t_harapan = biaya_per_ruas[rid]
        baris_cpt = f"Jam={jam}, Cuaca={cuaca}, Pasar={pasar}, Tipe={r['tipe']}"
        tabel.append({
            "id_ruas": rid,
            "tipe": r["tipe"],
            "baris_cpt": baris_cpt,
            "p_macet": p,
            "t_lancar_menit": t_lancar,
            "faktor_macet": faktor_macet,
            "pengali_terbatas": pengali_terbatas,
            "waktu_harapan_menit": t_harapan,
        })
    return tabel


def _cek_konsistensi_heuristik(graf, biaya_per_ruas: dict, tujuan: str) -> list:
    """Menghitung tabel h(n) dan mengecek h(u) <= biaya(u,v) + h(v) untuk ruas terbuka."""
    baris = []
    for u, v, data in graf.edges(data=True):
        rid = data["id"]
        if rid not in biaya_per_ruas:
            continue
        hu = heuristik(graf, u, tujuan)
        hv = heuristik(graf, v, tujuan)
        biaya_uv = biaya_per_ruas[rid]
        konsisten_uv = hu <= biaya_uv + hv + 1e-9
        konsisten_vu = hv <= biaya_uv + hu + 1e-9
        baris.append({
            "ruas": rid,
            "u": u,
            "v": v,
            "h_u_menit": hu,
            "h_v_menit": hv,
            "biaya_menit": biaya_uv,
            "konsisten": konsisten_uv and konsisten_vu,
        })
    return baris


def jalankan_dispatch(basis, id_pasien: str, jenis_panggilan: str, id_panggilan: str = "PGL-1") -> dict:
    """
    Menjalankan alur lengkap Kirim Penanganan sesuai spesifikasi UAS 5.5:
    1. FOL (R1-R11)
    2. Bayesian Network + Biaya
    3. A* dari semua stasiun ke pasien (urut waktu terkecil)
    4. A* dari pasien ke semua rumah sakit (urut waktu terkecil)
    5. Putusan ambulans vs dokter terbang (R12-R13)
    6. Pembaruan status armada dinamis
    7. Pesan jelas bila tidak ada sumber daya
    """
    armada = basis.dinamis.get("armada")
    if armada is None:
        raise ValueError("Data armada UAS belum dimuat pada BasisPengetahuan.")

    simpul_valid = {
        s["id"] for s in basis.tetap["simpul"]
        if s.get("jenis") in ("permukiman", "persimpangan")
    }
    if id_pasien not in simpul_valid:
        raise ValueError(
            f"Lokasi pasien '{id_pasien}' tidak valid. Pilih simpul permukiman atau persimpangan."
        )

    basis.atur_panggilan(id_panggilan, id_pasien, jenis_panggilan)

    # 1. FOL R1-R11
    fakta_arm = fakta_armada(armada)
    hasil_fol = jalankan_fol_uas(basis, fakta_arm)
    tabel_ruas_fol = _bangun_tabel_ruas_fol(basis, hasil_fol)
    tabel_armada_awal = daftar_ambulans(armada)
    tabel_dokter_awal = daftar_dokter(armada)

    # 2. Bayesian Network & Biaya
    graf = buat_graf(basis)
    model_bayes = buat_model_bayes(basis)
    p_macet_semua = hitung_p_macet_semua_ruas(basis, model_bayes)
    p_macet_per_ruas = {
        rid: p for rid, p in p_macet_semua.items()
        if rid in hasil_fol["ruas_dapat_dilalui"]
    }
    konteks = basis.dinamis.get("konteks", {})
    marginalisasi_cuaca = None
    if konteks.get("cuaca") == CUACA_TIDAK_DIKETAHUI:
        jam_ctx = konteks.get("jam") or "Normal"
        pasar_ctx = konteks.get("hari_pasar") or "Tidak"
        marginalisasi_cuaca = {
            tipe: diagnostik_cuaca(model_bayes, jam_ctx, pasar_ctx, tipe)
            for tipe in ("utama", "lokal")
        }

    biaya_per_ruas = hitung_semua_biaya(basis, p_macet_per_ruas, hasil_fol["ruas_terbatas"])
    tabel_bayes = _bangun_tabel_bayes(basis, p_macet_per_ruas, biaya_per_ruas, hasil_fol["ruas_terbatas"])

    # 3. A* dari setiap stasiun ke pasien (termasuk stasiun tidak siap untuk transparansi jejak)
    kandidat_stasiun = []
    for st in armada.get("stasiun", []):
        st_id = st["id"]
        siap_stasiun = st_id in hasil_fol["stasiun_siap"]
        amb_siap = ambulans_siap_di_stasiun(armada, st_id)
        hasil_astar = cari_astar(graf, biaya_per_ruas, st_id, id_pasien)
        hasil_dijkstra = cari_dijkstra(graf, biaya_per_ruas, st_id, id_pasien)
        ada_rute = bool(hasil_astar["rute"])

        alasan_dilewati = ""
        if not siap_stasiun:
            status_list = ", ".join(f"{a['id']}={a['status']}" for a in st["ambulans"])
            alasan_dilewati = f"Stasiun tidak siap ({status_list})"
        elif not ada_rute:
            alasan_dilewati = "Tidak ada rute jalan terbuka ke pasien"

        kandidat_stasiun.append({
            "stasiun": st_id,
            "nama_stasiun": st.get("nama", st_id),
            "siap": siap_stasiun,
            "ambulans_siap": amb_siap,
            "ada_rute": ada_rute,
            "waktu_menit": hasil_astar["total_waktu_menit"],
            "jarak_km": hasil_astar["total_jarak_km"],
            "rute": hasil_astar["rute"],
            "hasil_astar": hasil_astar,
            "hasil_dijkstra": hasil_dijkstra,
            "alasan_dilewati": alasan_dilewati,
            "terpilih": False,
        })

    kandidat_stasiun.sort(key=lambda item: (item["waktu_menit"], item["stasiun"]))
    stasiun_terpilih = next(
        (item for item in kandidat_stasiun if item["siap"] and item["ada_rute"]),
        None,
    )

    # 4. A* dari pasien ke setiap rumah sakit
    kandidat_rs = []
    for rs in armada.get("rumah_sakit", []):
        rs_id = rs["id"]
        hasil_astar = cari_astar(graf, biaya_per_ruas, id_pasien, rs_id)
        hasil_dijkstra = cari_dijkstra(graf, biaya_per_ruas, id_pasien, rs_id)
        ada_rute = bool(hasil_astar["rute"])
        kandidat_rs.append({
            "rs": rs_id,
            "nama_rs": rs.get("nama", rs_id),
            "ada_rute": ada_rute,
            "waktu_menit": hasil_astar["total_waktu_menit"],
            "jarak_km": hasil_astar["total_jarak_km"],
            "rute": hasil_astar["rute"],
            "hasil_astar": hasil_astar,
            "hasil_dijkstra": hasil_dijkstra,
            "alasan_dilewati": "" if ada_rute else "Tidak ada rute jalan terbuka dari pasien",
            "terpilih": False,
        })

    kandidat_rs.sort(key=lambda item: (item["waktu_menit"], item["rs"]))
    rs_terpilih = next((item for item in kandidat_rs if item["ada_rute"]), None)

    # 5 & 6. Putusan + R12/R13 + Pembaruan Armada
    pasien_terjangkau = stasiun_terpilih is not None
    rs_terjangkau = rs_terpilih is not None

    hasil_dokter_terbang = None
    jenis_penanganan = "tidak_ada_sumber_daya"
    ambulans_terpilih = None
    waktu_jemput = None
    waktu_antar = None
    total_waktu = None
    pesan = ""

    if pasien_terjangkau and rs_terjangkau:
        jenis_penanganan = "ambulans"
        stasiun_terpilih["terpilih"] = True
        rs_terpilih["terpilih"] = True
        ambulans_terpilih = stasiun_terpilih["ambulans_siap"][0]
        waktu_jemput = stasiun_terpilih["waktu_menit"]
        waktu_antar = rs_terpilih["waktu_menit"]
        total_waktu = waktu_jemput + waktu_antar

        ubah_status_ambulans(armada, ambulans_terpilih, "dipakai")
        jejak_putusan = evaluasi_putusan_fol(hasil_fol, id_pasien, True, True, None)
        pesan = (
            f"Ambulans {ambulans_terpilih} dari {stasiun_terpilih['nama_stasiun']} dikirim "
            f"menjemput pasien di {id_pasien} ({waktu_jemput:.2f} menit) lalu ke "
            f"{rs_terpilih['nama_rs']} ({waktu_antar:.2f} menit, total {total_waktu:.2f} menit)."
        )
    else:
        hasil_dokter_terbang = pilih_dokter_terbang(basis, armada, id_pasien)
        dok_terpilih = hasil_dokter_terbang["terpilih"]
        jejak_putusan = evaluasi_putusan_fol(
            hasil_fol,
            id_pasien,
            pasien_terjangkau,
            rs_terjangkau,
            dok_terpilih["rs"] if dok_terpilih else None,
        )
        if dok_terpilih is not None:
            jenis_penanganan = "dokter_terbang"
            waktu_jemput = dok_terpilih["eta_menit"]
            waktu_antar = 0.0
            total_waktu = dok_terpilih["eta_menit"]
            ubah_status_dokter(armada, dok_terpilih["rs"], "bertugas")
            pesan = hasil_dokter_terbang["pesan"]
        else:
            jenis_penanganan = "tidak_ada_sumber_daya"
            pesan = hasil_dokter_terbang["pesan"]

    jejak_lengkap = hasil_fol["jejak_inferensi"] + jejak_putusan
    konsistensi_jemput = _cek_konsistensi_heuristik(graf, biaya_per_ruas, id_pasien)
    konsistensi_antar = (
        _cek_konsistensi_heuristik(graf, biaya_per_ruas, rs_terpilih["rs"])
        if rs_terpilih is not None else []
    )

    hasil = {
        "panggilan": {"id": id_panggilan, "lokasi": id_pasien, "jenis": jenis_panggilan},
        "jenis_penanganan": jenis_penanganan,
        "pesan": pesan,
        "stasiun_terpilih": stasiun_terpilih,
        "ambulans_terpilih": ambulans_terpilih,
        "rs_terpilih": rs_terpilih,
        "dokter_terbang": hasil_dokter_terbang,
        "waktu_jemput_menit": waktu_jemput,
        "waktu_antar_menit": waktu_antar,
        "total_waktu_menit": total_waktu,
        "fol": {
            **hasil_fol,
            "jejak_inferensi": jejak_lengkap,
            "tabel_ruas": tabel_ruas_fol,
            "tabel_armada": tabel_armada_awal,
            "tabel_dokter": tabel_dokter_awal,
        },
        "bayes": {
            "p_macet_per_ruas": p_macet_per_ruas,
            "biaya_per_ruas": biaya_per_ruas,
            "tabel": tabel_bayes,
            "marginalisasi_cuaca": marginalisasi_cuaca,
        },
        "astar": {
            "kandidat_stasiun": kandidat_stasiun,
            "kandidat_rs": kandidat_rs,
            "konsistensi_jemput": konsistensi_jemput,
            "konsistensi_antar": konsistensi_antar,
        },
    }

    basis.turunan["ruas_terblokir"] = hasil_fol["ruas_terblokir"]
    basis.turunan["ruas_terbatas"] = hasil_fol["ruas_terbatas"]
    basis.turunan["jejak_inferensi"] = jejak_lengkap
    basis.turunan["p_macet_per_ruas"] = p_macet_per_ruas
    basis.turunan["biaya_per_ruas"] = biaya_per_ruas
    basis.turunan["dispatch"] = hasil
    basis.turunan["sudah_dihitung"] = True

    return hasil
