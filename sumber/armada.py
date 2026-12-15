"""
armada.py — Pengelolaan stasiun, ambulans, dan dokter terbang (UAS).
"""

STATUS_AMBULANS = ("siap", "dipakai", "diperbaiki", "rusak")
STATUS_DOKTER = ("siap", "bertugas")


def validasi_armada(data: dict) -> dict:
    """Memvalidasi struktur dan status pada data armada UAS."""
    for st in data.get("stasiun", []):
        for amb in st.get("ambulans", []):
            if amb["status"] not in STATUS_AMBULANS:
                raise ValueError(f"Status ambulans tidak dikenal: {amb['status']}")
    for rs in data.get("rumah_sakit", []):
        dok = rs.get("dokter", {})
        if dok.get("status") not in STATUS_DOKTER:
            raise ValueError(f"Status dokter tidak dikenal: {dok.get('status')}")
    return data


def daftar_ambulans(armada: dict) -> list:
    """Mengembalikan daftar datar seluruh ambulans beserta stasiunnya."""
    hasil = []
    for st in armada.get("stasiun", []):
        for amb in st.get("ambulans", []):
            hasil.append({
                "id": amb["id"],
                "stasiun": st["id"],
                "nama_stasiun": st.get("nama", st["id"]),
                "status": amb["status"],
            })
    return hasil


def daftar_dokter(armada: dict) -> list:
    """Mengembalikan daftar datar seluruh dokter terbang per rumah sakit."""
    hasil = []
    for rs in armada.get("rumah_sakit", []):
        dok = rs["dokter"]
        hasil.append({
            "id": dok["id"],
            "nama": dok.get("nama", dok["id"]),
            "rs": rs["id"],
            "nama_rs": rs.get("nama", rs["id"]),
            "status": dok["status"],
        })
    return hasil


def ubah_status_ambulans(armada: dict, id_ambulans: str, status_baru: str) -> None:
    """Mengubah status satu ambulans pada struktur armada dinamis."""
    if status_baru not in STATUS_AMBULANS:
        raise ValueError(f"Status ambulans tidak valid: {status_baru}")
    for st in armada.get("stasiun", []):
        for amb in st.get("ambulans", []):
            if amb["id"] == id_ambulans:
                amb["status"] = status_baru
                return
    raise ValueError(f"Ambulans tidak ditemukan: {id_ambulans}")


def ubah_status_dokter(armada: dict, id_rs: str, status_baru: str) -> None:
    """Mengubah status dokter terbang pada rumah sakit tertentu."""
    if status_baru not in STATUS_DOKTER:
        raise ValueError(f"Status dokter tidak valid: {status_baru}")
    for rs in armada.get("rumah_sakit", []):
        if rs["id"] == id_rs:
            rs["dokter"]["status"] = status_baru
            return
    raise ValueError(f"Rumah sakit tidak ditemukan: {id_rs}")


def ambulans_siap_di_stasiun(armada: dict, id_stasiun: str) -> list:
    """Mengembalikan daftar ID ambulans berstatus siap di suatu stasiun (urut alfabet)."""
    for st in armada.get("stasiun", []):
        if st["id"] == id_stasiun:
            return sorted(
                amb["id"] for amb in st.get("ambulans", [])
                if amb["status"] == "siap"
            )
    return []


def fakta_armada(armada: dict) -> set:
    """
    Membangun himpunan fakta FOL dari status armada saat ini:
    - Ambulans(a), Di(a, s), dan Dipakai(a) / Diperbaiki(a) / Rusak(a)
    - RS(h) dan DokterBertugas(h)
    """
    fakta = set()
    for st in armada.get("stasiun", []):
        st_id = st["id"]
        for amb in st.get("ambulans", []):
            a_id = amb["id"]
            fakta.add(("Ambulans", a_id))
            fakta.add(("Di", a_id, st_id))
            if amb["status"] == "dipakai":
                fakta.add(("Dipakai", a_id))
            elif amb["status"] == "diperbaiki":
                fakta.add(("Diperbaiki", a_id))
            elif amb["status"] == "rusak":
                fakta.add(("Rusak", a_id))
    for rs in armada.get("rumah_sakit", []):
        rs_id = rs["id"]
        fakta.add(("RS", rs_id))
        if rs["dokter"]["status"] == "bertugas":
            fakta.add(("DokterBertugas", rs_id))
    return fakta
