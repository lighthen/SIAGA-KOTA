"""
dokter_terbang.py — Pemilihan rumah sakit dan ETA dokter terbang (UAS).
"""

import math

# ASUMSI: kecepatan dokter terbang 120 km/jam, menangani pasien di tempat.
KECEPATAN_DOKTER_TERBANG_KMH: float = 120.0


def hitung_jarak_udara_km(simpul_a: dict, simpul_b: dict) -> float:
    """Menghitung jarak garis lurus (Euclid) antar dua simpul dalam km."""
    xa, ya = simpul_a["koordinat"]["x"], simpul_a["koordinat"]["y"]
    xb, yb = simpul_b["koordinat"]["x"], simpul_b["koordinat"]["y"]
    return math.hypot(xb - xa, yb - ya)


def hitung_eta_menit(jarak_km: float) -> float:
    """Menghitung waktu tempuh udara dokter terbang dalam menit."""
    return (jarak_km / KECEPATAN_DOKTER_TERBANG_KMH) * 60.0


def pilih_dokter_terbang(basis, armada: dict, id_pasien: str) -> dict:
    """
    Memilih dokter terbang dari RS terdekat (jarak Euclid) yang dokternya siap.
    Jika jarak sama, diurutkan berdasarkan id RS secara alfabet.
    """
    peta_simpul = {s["id"]: s for s in basis.tetap["simpul"]}
    if id_pasien not in peta_simpul:
        raise ValueError(f"Simpul pasien tidak ditemukan: {id_pasien}")
    simpul_pasien = peta_simpul[id_pasien]

    kandidat = []
    for rs in armada.get("rumah_sakit", []):
        rs_id = rs["id"]
        simpul_rs = peta_simpul[rs_id]
        jarak_km = hitung_jarak_udara_km(simpul_rs, simpul_pasien)
        eta_menit = hitung_eta_menit(jarak_km)
        dok = rs["dokter"]
        kandidat.append({
            "rs": rs_id,
            "nama_rs": rs.get("nama", rs_id),
            "dokter_id": dok["id"],
            "dokter_nama": dok.get("nama", dok["id"]),
            "status_dokter": dok["status"],
            "jarak_km": jarak_km,
            "eta_menit": eta_menit,
        })

    kandidat.sort(key=lambda item: (item["jarak_km"], item["rs"]))

    terpilih = None
    for item in kandidat:
        if item["status_dokter"] == "siap":
            terpilih = dict(item)
            break

    if terpilih is None:
        return {
            "terpilih": None,
            "kandidat": kandidat,
            "pesan": "Tidak ada ambulans maupun dokter terbang yang siap melayani panggilan ini.",
        }

    return {
        "terpilih": terpilih,
        "kandidat": kandidat,
        "pesan": (
            f"Dokter terbang {terpilih['dokter_id']} dari {terpilih['nama_rs']} "
            f"dikirim (jarak udara {terpilih['jarak_km']:.2f} km, ETA {terpilih['eta_menit']:.2f} menit)."
        ),
    }
