"""
ekspor_laporan.py — Menghasilkan dokumen/basis_pengetahuan.md,
dokumen/hasil_uji.md, dan mencetak daftar tangkapan layar yang perlu diambil.
"""

import os
import subprocess
import sys

DIR_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, DIR_ROOT)

from sumber.basis_pengetahuan import BasisPengetahuan
from sumber.dispatch import jalankan_dispatch

DAFTAR_TANGKAPAN_LAYAR = [
    "1. Halaman awal (keadaan kosong sebelum panggilan dikirim, peta & chip armada terlihat)",
    "2. Ambulans dari stasiun terdekat (skenario U1: ST1 mengirim A1 ke P1 lalu ke RS)",
    "3. Stasiun terdekat tidak siap lalu stasiun kedua (skenario U2: A1 dipakai, A2 rusak -> ST2 kirim A3)",
    "4. Dokter terbang karena semua ambulans tidak siap (skenario U4: RS1 kirim D1)",
    "5. Dokter terbang karena pasien terisolasi (skenario U6: banjir pada J1-P1)",
    "6. Tabel tiga kategori (FOL, Bayesian Network, A*) setelah Kirim Penanganan",
    "7. Tab Status Armada (st.data_editor untuk mengubah status ambulans & dokter)",
]


def ekspor_basis_pengetahuan():
    bp = BasisPengetahuan()
    bp.muat_uas(
        os.path.join(DIR_ROOT, "data", "graf_uas.json"),
        os.path.join(DIR_ROOT, "data", "cpt_bawaan.json"),
        os.path.join(DIR_ROOT, "data", "armada_uas.json"),
    )
    bp.atur_konteks("Normal", "Cerah", "Tidak")
    bp.atur_titik("ST1", "RS1")
    jalankan_dispatch(bp, "P1", "Pasien pingsan", id_panggilan="PGL-DOC")
    target = os.path.join(DIR_ROOT, "dokumen", "basis_pengetahuan.md")
    bp.ekspor_markdown(target)
    return target


def ekspor_hasil_uji():
    hasil_pytest = subprocess.run(
        [sys.executable, "-m", "pytest", "-v"],
        cwd=DIR_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    baris = [
        "# Hasil Uji AmbuRoute UAS",
        "",
        "> File ini dihasilkan otomatis oleh `sumber/ekspor_laporan.py` dari eksekusi `pytest -v` aktual.",
        "",
        "## Ringkasan Eksekusi",
        "",
        f"- Kode keluar: `{hasil_pytest.returncode}`",
        "",
        "```text",
        hasil_pytest.stdout.strip(),
        "```",
    ]
    target = os.path.join(DIR_ROOT, "dokumen", "hasil_uji.md")
    with open(target, "w", encoding="utf-8") as f:
        f.write("\n".join(baris) + "\n")
    return target, hasil_pytest.returncode


if __name__ == "__main__":
    path_bp = ekspor_basis_pengetahuan()
    path_uji, rc = ekspor_hasil_uji()
    print(f"Diekspor: {path_bp}")
    print(f"Diekspor: {path_uji} (pytest exit code: {rc})")
    print("\nDaftar tangkapan layar untuk laporan:")
    for item in DAFTAR_TANGKAPAN_LAYAR:
        print(f"  {item}")
