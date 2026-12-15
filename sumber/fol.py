"""
fol.py — First Order Logic dengan forward chaining untuk menentukan status ruas.

Implementasi forward chaining sederhana tanpa library logika:
- Fakta disimpan sebagai set of tuples, misal: {("Kecelakaan", "B-RS")}
- Aturan R1-R7 diimplementasikan sebagai fungsi Python
- Iterasi sampai tidak ada fakta baru yang bisa disimpulkan (titik tetap)

Hanya mendukung klausa Horn dengan variabel yang diinstansiasi ke konstanta
(nama ruas dan simpul). Tidak ada variabel bebas.

Urutan eksekusi:
1. Jalankan R1-R4 berulang sampai titik tetap (inferensi positif).
2. Jalankan R5 sekali: ruas yang tidak Terblokir → DapatDilalui.
   (Asumsi Dunia Tertutup: apa yang tidak bisa dibuktikan Terblokir, dianggap DapatDilalui)
3. Jalankan R6: simpul yang semua ruasnya Terblokir → Terisolasi.
4. Jalankan R7: jika RS atau titik_awal Terisolasi → RSTidakTerjangkau.

Mengapa R5 dan R6 dijalankan setelah R1-R4 selesai:
R5 memakai negasi ("tidak Terblokir"), dan R6 memakai kuantor universal
("semua ruas terhubung"). Keduanya hanya bisa dievaluasi dengan benar
setelah semua fakta positif (R1-R4) sudah stabil di titik tetap.
Ini adalah penerapan strategi Asumsi Dunia Tertutup (Closed World Assumption).
"""

import re


# =========================================================================
# KONSTANTA PREDIKAT
# =========================================================================

# Predikat fakta lapangan (masukan dari pengguna)
KECELAKAAN = "Kecelakaan"
BANJIR = "Banjir"
PERBAIKAN = "Perbaikan"
TERTUTUP = "Tertutup"
LAJUR_LEBIH_DARI_SATU = "LajurTersisaLebihDariSatu"

# Predikat struktural (dari data graf, diisi oleh pipeline)
TERHUBUNG = "Terhubung"  # Terhubung(simpul, id_ruas)

# Predikat turunan ruas & simpul
TERBLOKIR = "Terblokir"
TERBATAS = "Terbatas"
DAPAT_DILALUI = "DapatDilalui"
TERISOLASI = "Terisolasi"
RS_TIDAK_TERJANGKAU = "RSTidakTerjangkau"

# Predikat armada & dokter terbang (UAS R9-R13)
AMBULANS = "Ambulans"
DI = "Di"
DIPAKAI = "Dipakai"
DIPERBAIKI = "Diperbaiki"
RUSAK = "Rusak"
AMBULANS_SIAP = "AmbulansSiap"
STASIUN_SIAP = "StasiunSiap"
RS_PREDIKAT = "RS"
DOKTER_BERTUGAS = "DokterBertugas"
DOKTER_SIAP = "DokterSiap"
PASIEN_TERJANGKAU = "PasienTerjangkau"
RS_TERJANGKAU = "RSTerjangkau"
TERDEKAT_UDARA = "TerdekatUdara"
GUNAKAN_DOKTER_TERBANG = "GunakanDokterTerbang"
KIRIM_DOKTER = "KirimDokter"


# =========================================================================
# ANOTASI PENGIKATAN VARIABEL PADA JEJAK
# =========================================================================

_POLA_LANGKAH = re.compile(r"^(R\d+)\s+(aktif|tidak aktif) untuk (\S+)")


def _anotasi_pengikatan(jejak: list) -> list:
    """
    Menambahkan anotasi pengikatan variabel ke tiap langkah jejak agar mudah
    dibaca: aturan berkuantor mengikat variabel ke satu konstanta objek
    (mis. r = B-RS, s = ST1, a = A1, h = RS1).

    Catatan: ini murni anotasi tampilan. Mesin inferensi tetap bekerja dengan
    pencocokan pola ground (loop per objek), bukan unifikasi penuh.
    Tidak mengubah fakta, status ruas, maupun hasil inferensi.
    """
    hasil = []
    for langkah in jejak:
        m = _POLA_LANGKAH.match(langkah)
        if m:
            kode, _, objek = m.groups()
            if kode in ("R6", "R10"):
                variabel = "s"
            elif kode == "R9":
                variabel = "a"
            elif kode in ("R11", "R13"):
                variabel = "h"
            elif kode == "R12":
                variabel = "p"
            else:
                variabel = "r"
            langkah = f"{langkah}  [pengikatan: {variabel} = {objek}]"
        hasil.append(langkah)
    return hasil


# =========================================================================
# FUNGSI UTAMA
# =========================================================================

def jalankan_forward_chaining(
    fakta_awal: set,
    semua_ruas: list,
    semua_simpul: list,
    ruas_per_simpul: dict,
    titik_awal: str,
    tujuan: str,
) -> dict:
    """
    Menjalankan forward chaining dengan aturan R1-R7.

    Parameter:
        fakta_awal      : set of tuple, fakta lapangan dari BasisPengetahuan.dinamis["fakta"]
                          plus fakta Terhubung yang dibangun dari graf
        semua_ruas      : list ID ruas, misal ["A-B", "B-RS", "A-C", "C-D", "D-RS"]
        semua_simpul    : list ID simpul, misal ["A", "B", "C", "D", "RS"]
        ruas_per_simpul : dict {id_simpul: set(id_ruas)} — ruas yang menyentuh simpul
        titik_awal      : ID simpul awal perjalanan
        tujuan          : ID simpul tujuan (RS)

    Kembalian:
        dict {
            "ruas_terblokir"       : set ID ruas
            "ruas_terbatas"        : set ID ruas
            "ruas_dapat_dilalui"   : set ID ruas
            "simpul_terisolasi"    : set ID simpul
            "rs_tidak_terjangkau"  : bool
            "jejak_inferensi"      : list of str (langkah-langkah inferensi)
            "iterasi"              : int (jumlah iterasi sampai titik tetap)
        }
    """
    # Salin fakta agar tidak memodifikasi set asli
    fakta = set(fakta_awal)
    jejak = []

    # -------------------------------------------------------------------------
    # FASE 1: Jalankan R1-R4 sampai titik tetap
    # -------------------------------------------------------------------------
    iterasi = 0
    while True:
        fakta_baru = set()
        iterasi += 1

        for id_ruas in semua_ruas:
            # Baca kondisi untuk ruas ini
            ada_kecelakaan = (KECELAKAAN, id_ruas) in fakta
            ada_banjir = (BANJIR, id_ruas) in fakta
            ada_perbaikan = (PERBAIKAN, id_ruas) in fakta
            tertutup = (TERTUTUP, id_ruas) in fakta
            lajur_lebih = (LAJUR_LEBIH_DARI_SATU, id_ruas) in fakta
            sudah_terblokir = (TERBLOKIR, id_ruas) in fakta
            sudah_terbatas = (TERBATAS, id_ruas) in fakta

            # R1: ∀r  Kecelakaan(r) ∧ Tertutup(r) → Terblokir(r)
            if ada_kecelakaan and tertutup and not sudah_terblokir:
                fakta_baru.add((TERBLOKIR, id_ruas))
                jejak.append(
                    f"R1 aktif untuk {id_ruas} "
                    f"karena Kecelakaan({id_ruas}) ∧ Tertutup({id_ruas}) "
                    f"→ Terblokir({id_ruas})"
                )

            # R2: ∀r  Banjir(r) → Terblokir(r)
            if ada_banjir and not sudah_terblokir:
                fakta_baru.add((TERBLOKIR, id_ruas))
                jejak.append(
                    f"R2 aktif untuk {id_ruas} "
                    f"karena Banjir({id_ruas}) "
                    f"→ Terblokir({id_ruas})"
                )

            # R8: ∀r  Perbaikan(r) → Terblokir(r)
            if ada_perbaikan and not sudah_terblokir:
                fakta_baru.add((TERBLOKIR, id_ruas))
                jejak.append(
                    f"R8 aktif untuk {id_ruas} "
                    f"karena Perbaikan({id_ruas}) "
                    f"→ Terblokir({id_ruas})"
                )

            # R3: ∀r  Kecelakaan(r) ∧ ¬Tertutup(r) ∧ ¬LajurTersisaLebihDariSatu(r) → Terblokir(r)
            if ada_kecelakaan and not tertutup and not lajur_lebih and not sudah_terblokir:
                fakta_baru.add((TERBLOKIR, id_ruas))
                jejak.append(
                    f"R3 aktif untuk {id_ruas} "
                    f"karena Kecelakaan({id_ruas}) ∧ ¬Tertutup({id_ruas}) "
                    f"∧ ¬LajurTersisaLebihDariSatu({id_ruas}) "
                    f"→ Terblokir({id_ruas})"
                )

            # R4: ∀r  Kecelakaan(r) ∧ ¬Tertutup(r) ∧ LajurTersisaLebihDariSatu(r) → Terbatas(r)
            if ada_kecelakaan and not tertutup and lajur_lebih and not sudah_terbatas:
                fakta_baru.add((TERBATAS, id_ruas))
                jejak.append(
                    f"R4 aktif untuk {id_ruas} "
                    f"karena Kecelakaan({id_ruas}) ∧ ¬Tertutup({id_ruas}) "
                    f"∧ LajurTersisaLebihDariSatu({id_ruas}) "
                    f"→ Terbatas({id_ruas})"
                )

        # Cek apakah ada fakta baru yang belum ada di fakta
        fakta_baru_bersih = fakta_baru - fakta
        if not fakta_baru_bersih:
            break  # Titik tetap tercapai
        fakta.update(fakta_baru_bersih)

    jejak.append(f"[Titik tetap R1-R4 tercapai setelah {iterasi} iterasi]")

    # -------------------------------------------------------------------------
    # FASE 2: R5 — Asumsi Dunia Tertutup
    # ∀r  ¬Terblokir(r) → DapatDilalui(r)
    # -------------------------------------------------------------------------
    for id_ruas in semua_ruas:
        terblokir = (TERBLOKIR, id_ruas) in fakta
        if not terblokir:
            fakta.add((DAPAT_DILALUI, id_ruas))
            jejak.append(
                f"R5 aktif untuk {id_ruas} "
                f"karena ¬Terblokir({id_ruas}) [Asumsi Dunia Tertutup] "
                f"→ DapatDilalui({id_ruas})"
            )
        else:
            jejak.append(
                f"R5 tidak aktif untuk {id_ruas} "
                f"karena Terblokir({id_ruas}) sudah terbukti"
            )

    # -------------------------------------------------------------------------
    # FASE 3: R6 — Deteksi simpul terisolasi
    # ∀s  (∀r  Terhubung(s,r) → Terblokir(r)) → Terisolasi(s)
    # -------------------------------------------------------------------------
    for id_simpul in semua_simpul:
        ruas_terhubung = ruas_per_simpul.get(id_simpul, set())
        if not ruas_terhubung:
            continue  # Simpul tanpa ruas dilewati
        semua_terblokir = all(
            (TERBLOKIR, id_ruas) in fakta
            for id_ruas in ruas_terhubung
        )
        if semua_terblokir:
            fakta.add((TERISOLASI, id_simpul))
            ruas_str = ", ".join(sorted(ruas_terhubung))
            jejak.append(
                f"R6 aktif untuk {id_simpul} "
                f"karena semua ruas terhubung [{ruas_str}] Terblokir "
                f"→ Terisolasi({id_simpul})"
            )

    # -------------------------------------------------------------------------
    # FASE 4: R7 — RS tidak terjangkau
    # Terisolasi(RS) ∨ Terisolasi(titik_awal) → RSTidakTerjangkau
    # -------------------------------------------------------------------------
    rs_terisolasi = (TERISOLASI, tujuan) in fakta
    awal_terisolasi = (TERISOLASI, titik_awal) in fakta
    rs_tidak_terjangkau = rs_terisolasi or awal_terisolasi

    if rs_tidak_terjangkau:
        fakta.add((RS_TIDAK_TERJANGKAU,))
        alasan = []
        if rs_terisolasi:
            alasan.append(f"Terisolasi({tujuan})")
        if awal_terisolasi:
            alasan.append(f"Terisolasi({titik_awal})")
        jejak.append(
            f"R7 aktif karena {' ∨ '.join(alasan)} "
            f"→ RSTidakTerjangkau"
        )
    else:
        jejak.append("R7 tidak aktif — RS dapat dijangkau")

    # -------------------------------------------------------------------------
    # FASE 5: cek graf terputus tanpa simpul terisolasi
    # -------------------------------------------------------------------------
    # R6 hanya menemukan simpul yang seluruh ruasnya tertutup. Dua kelompok
    # simpul juga dapat terputus walaupun setiap simpul masih punya satu ruas
    # terbuka, sehingga keterhubungan dari titik awal dicek dengan BFS.
    if not rs_tidak_terjangkau:
        ruas_terbuka = {
            t[1] for t in fakta
            if len(t) == 2 and t[0] == DAPAT_DILALUI
        }
        adjacency = {simpul: set() for simpul in semua_simpul}
        for id_ruas in ruas_terbuka:
            ujung = [
                simpul for simpul, ruas in ruas_per_simpul.items()
                if id_ruas in ruas
            ]
            if len(ujung) == 2:
                a, b = ujung
                adjacency[a].add(b)
                adjacency[b].add(a)

        terjangkau = set()
        antrean = [titik_awal]
        while antrean:
            simpul = antrean.pop()
            if simpul in terjangkau:
                continue
            terjangkau.add(simpul)
            antrean.extend(adjacency[simpul] - terjangkau)

        if tujuan not in terjangkau:
            rs_tidak_terjangkau = True
            fakta.add((RS_TIDAK_TERJANGKAU,))
            jejak.append(
                f"R7-BFS: {tujuan} tidak terjangkau dari {titik_awal} "
                "melalui ruas yang masih terbuka (graf terputus tanpa "
                "simpul terisolasi) → RSTidakTerjangkau"
            )

    # -------------------------------------------------------------------------
    # Kumpulkan hasil
    # -------------------------------------------------------------------------
    # Filter hanya tuple 2-elemen (predikat, objek) agar fakta Terhubung
    # yang bertipe 3-elemen tidak menyebabkan ValueError saat unpack.
    ruas_terblokir = {t[1] for t in fakta if len(t) == 2 and t[0] == TERBLOKIR}
    ruas_terbatas = {t[1] for t in fakta if len(t) == 2 and t[0] == TERBATAS}
    ruas_dapat_dilalui = {t[1] for t in fakta if len(t) == 2 and t[0] == DAPAT_DILALUI}
    simpul_terisolasi = {t[1] for t in fakta if len(t) == 2 and t[0] == TERISOLASI}

    return {
        "ruas_terblokir": ruas_terblokir,
        "ruas_terbatas": ruas_terbatas,
        "ruas_dapat_dilalui": ruas_dapat_dilalui,
        "simpul_terisolasi": simpul_terisolasi,
        "rs_tidak_terjangkau": rs_tidak_terjangkau,
        "jejak_inferensi": _anotasi_pengikatan(jejak),
        "iterasi": iterasi,
    }


# =========================================================================
# FUNGSI BANTU — MEMBANGUN FAKTA STRUKTURAL DARI GRAF
# =========================================================================

def bangun_fakta_struktural(basis) -> tuple:
    """
    Membangun fakta Terhubung(simpul, id_ruas) dan dict ruas_per_simpul
    dari pengetahuan tetap BasisPengetahuan.

    Fakta Terhubung menyatakan bahwa simpul s adalah salah satu ujung ruas r.
    Graf tidak berarah: setiap ruas menyentuh dua simpul.

    Parameter:
        basis : BasisPengetahuan yang sudah dimuat dari file

    Kembalian:
        (fakta_struktural: set, ruas_per_simpul: dict)
        - fakta_struktural: set of tuple ("Terhubung", id_simpul, id_ruas)
        - ruas_per_simpul : dict {id_simpul: set(id_ruas)}
    """
    fakta_struktural = set()
    ruas_per_simpul = {}

    for simpul in basis.tetap["simpul"]:
        ruas_per_simpul[simpul["id"]] = set()

    for ruas in basis.tetap["ruas"]:
        id_ruas = ruas["id"]
        dari = ruas["dari"]
        ke = ruas["ke"]
        fakta_struktural.add((TERHUBUNG, dari, id_ruas))
        fakta_struktural.add((TERHUBUNG, ke, id_ruas))
        ruas_per_simpul[dari].add(id_ruas)
        ruas_per_simpul[ke].add(id_ruas)

    return fakta_struktural, ruas_per_simpul


def jalankan_fol_dari_basis(basis) -> dict:
    """
    Fungsi tingkat tinggi yang menjalankan FOL langsung dari BasisPengetahuan.

    Membaca fakta lapangan dari basis.dinamis["fakta"] dan menjalankan
    forward chaining. Hasil dikembalikan sebagai dict.

    Parameter:
        basis : BasisPengetahuan dengan fakta dan konteks yang sudah diatur

    Kembalian:
        dict hasil dari jalankan_forward_chaining()
    """
    fakta_struktural, ruas_per_simpul = bangun_fakta_struktural(basis)
    fakta_gabungan = basis.dinamis["fakta"] | fakta_struktural

    semua_ruas = [r["id"] for r in basis.tetap["ruas"]]
    semua_simpul = [s["id"] for s in basis.tetap["simpul"]]
    titik_awal = basis.dinamis.get("titik_awal") or semua_simpul[0]
    tujuan = basis.dinamis.get("tujuan") or semua_simpul[-1]

    return jalankan_forward_chaining(
        fakta_awal=fakta_gabungan,
        semua_ruas=semua_ruas,
        semua_simpul=semua_simpul,
        ruas_per_simpul=ruas_per_simpul,
        titik_awal=titik_awal,
        tujuan=tujuan,
    )


# =========================================================================
# PERLUASAN FOL UAS (R1-R13)
# =========================================================================

def jalankan_fol_uas(basis, fakta_armada_set: set) -> dict:
    """
    Menjalankan FOL tahap awal UAS (R1-R6, R8, R9-R11) dari BasisPengetahuan
    dan fakta armada. R12-R13 dievaluasi setelah A* berjalan lewat
    evaluasi_putusan_fol().
    """
    fakta_struktural, ruas_per_simpul = bangun_fakta_struktural(basis)
    fakta = basis.dinamis["fakta"] | fakta_struktural | fakta_armada_set

    semua_ruas = [r["id"] for r in basis.tetap["ruas"]]
    semua_simpul = [s["id"] for s in basis.tetap["simpul"]]
    jejak = []

    # FASE 1: R1-R4 dan R8 sampai titik tetap
    iterasi = 0
    while True:
        fakta_baru = set()
        iterasi += 1
        for id_ruas in semua_ruas:
            ada_kecelakaan = (KECELAKAAN, id_ruas) in fakta
            ada_banjir = (BANJIR, id_ruas) in fakta
            ada_perbaikan = (PERBAIKAN, id_ruas) in fakta
            tertutup = (TERTUTUP, id_ruas) in fakta
            lajur_lebih = (LAJUR_LEBIH_DARI_SATU, id_ruas) in fakta
            sudah_terblokir = (TERBLOKIR, id_ruas) in fakta
            sudah_terbatas = (TERBATAS, id_ruas) in fakta

            if ada_kecelakaan and tertutup and not sudah_terblokir:
                fakta_baru.add((TERBLOKIR, id_ruas))
                jejak.append(
                    f"R1 aktif untuk {id_ruas} karena Kecelakaan({id_ruas}) ∧ Tertutup({id_ruas}) → Terblokir({id_ruas})"
                )
            if ada_banjir and not sudah_terblokir:
                fakta_baru.add((TERBLOKIR, id_ruas))
                jejak.append(f"R2 aktif untuk {id_ruas} karena Banjir({id_ruas}) → Terblokir({id_ruas})")
            if ada_perbaikan and not sudah_terblokir:
                fakta_baru.add((TERBLOKIR, id_ruas))
                jejak.append(f"R8 aktif untuk {id_ruas} karena Perbaikan({id_ruas}) → Terblokir({id_ruas})")
            if ada_kecelakaan and not tertutup and not lajur_lebih and not sudah_terblokir:
                fakta_baru.add((TERBLOKIR, id_ruas))
                jejak.append(
                    f"R3 aktif untuk {id_ruas} karena Kecelakaan({id_ruas}) ∧ ¬Tertutup({id_ruas}) ∧ ¬LajurTersisaLebihDariSatu({id_ruas}) → Terblokir({id_ruas})"
                )
            if ada_kecelakaan and not tertutup and lajur_lebih and not sudah_terbatas:
                fakta_baru.add((TERBATAS, id_ruas))
                jejak.append(
                    f"R4 aktif untuk {id_ruas} karena Kecelakaan({id_ruas}) ∧ ¬Tertutup({id_ruas}) ∧ LajurTersisaLebihDariSatu({id_ruas}) → Terbatas({id_ruas})"
                )

        fakta_baru_bersih = fakta_baru - fakta
        if not fakta_baru_bersih:
            break
        fakta.update(fakta_baru_bersih)

    jejak.append(f"[Titik tetap R1-R4, R8 tercapai setelah {iterasi} iterasi]")

    # FASE 2: R5 (Asumsi Dunia Tertutup)
    for id_ruas in semua_ruas:
        if (TERBLOKIR, id_ruas) not in fakta:
            fakta.add((DAPAT_DILALUI, id_ruas))
            jejak.append(f"R5 aktif untuk {id_ruas} karena ¬Terblokir({id_ruas}) [Asumsi Dunia Tertutup] → DapatDilalui({id_ruas})")
        else:
            jejak.append(f"R5 tidak aktif untuk {id_ruas} karena Terblokir({id_ruas}) sudah terbukti")

    # FASE 3: R6 (Deteksi simpul terisolasi)
    for id_simpul in semua_simpul:
        ruas_terhubung = ruas_per_simpul.get(id_simpul, set())
        if ruas_terhubung and all((TERBLOKIR, r) in fakta for r in ruas_terhubung):
            fakta.add((TERISOLASI, id_simpul))
            jejak.append(f"R6 aktif untuk {id_simpul} karena semua ruas [{', '.join(sorted(ruas_terhubung))}] Terblokir → Terisolasi({id_simpul})")

    # FASE 4: R9 (AmbulansSiap)
    semua_ambulans = sorted(t[1] for t in fakta if len(t) == 2 and t[0] == AMBULANS)
    for a_id in semua_ambulans:
        alasan_tidak = [
            pred for pred in (DIPAKAI, DIPERBAIKI, RUSAK)
            if (pred, a_id) in fakta
        ]
        if not alasan_tidak:
            fakta.add((AMBULANS_SIAP, a_id))
            jejak.append(f"R9 aktif untuk {a_id} karena Ambulans({a_id}) ∧ ¬Dipakai ∧ ¬Diperbaiki ∧ ¬Rusak → AmbulansSiap({a_id})")
        else:
            jejak.append(f"R9 tidak aktif untuk {a_id} karena {', '.join(alasan_tidak)}({a_id})")

    # FASE 5: R10 (StasiunSiap)
    semua_stasiun = sorted({t[2] for t in fakta if len(t) == 3 and t[0] == DI})
    for s_id in semua_stasiun:
        amb_di_s = sorted(t[1] for t in fakta if len(t) == 3 and t[0] == DI and t[2] == s_id)
        amb_siap_s = [a for a in amb_di_s if (AMBULANS_SIAP, a) in fakta]
        if amb_siap_s:
            fakta.add((STASIUN_SIAP, s_id))
            jejak.append(f"R10 aktif untuk {s_id} karena ∃a ({', '.join(amb_siap_s)}) Di(a, {s_id}) ∧ AmbulansSiap(a) → StasiunSiap({s_id})")
        else:
            jejak.append(f"R10 tidak aktif untuk {s_id} karena tidak ada ambulans siap di {s_id}")

    # FASE 6: R11 (DokterSiap)
    semua_rs = sorted(t[1] for t in fakta if len(t) == 2 and t[0] == RS_PREDIKAT)
    for h_id in semua_rs:
        if (DOKTER_BERTUGAS, h_id) not in fakta:
            fakta.add((DOKTER_SIAP, h_id))
            jejak.append(f"R11 aktif untuk {h_id} karena RS({h_id}) ∧ ¬DokterBertugas({h_id}) → DokterSiap({h_id})")
        else:
            jejak.append(f"R11 tidak aktif untuk {h_id} karena DokterBertugas({h_id})")

    return {
        "ruas_terblokir": {t[1] for t in fakta if len(t) == 2 and t[0] == TERBLOKIR},
        "ruas_terbatas": {t[1] for t in fakta if len(t) == 2 and t[0] == TERBATAS},
        "ruas_dapat_dilalui": {t[1] for t in fakta if len(t) == 2 and t[0] == DAPAT_DILALUI},
        "simpul_terisolasi": {t[1] for t in fakta if len(t) == 2 and t[0] == TERISOLASI},
        "ambulans_siap": {t[1] for t in fakta if len(t) == 2 and t[0] == AMBULANS_SIAP},
        "stasiun_siap": {t[1] for t in fakta if len(t) == 2 and t[0] == STASIUN_SIAP},
        "dokter_siap": {t[1] for t in fakta if len(t) == 2 and t[0] == DOKTER_SIAP},
        "jejak_inferensi": _anotasi_pengikatan(jejak),
        "iterasi": iterasi,
    }


def evaluasi_putusan_fol(
    hasil_fol: dict,
    id_pasien: str,
    pasien_terjangkau: bool,
    rs_terjangkau: bool,
    rs_dokter_terpilih: str | None = None,
) -> list:
    """
    Mengevaluasi aturan R12 dan R13 setelah hasil A* diketahui, dan mengembalikan
    langkah jejak tambahan yang sudah beranotasi pengikatan.
    """
    jejak_tambahan = []
    stasiun_siap = hasil_fol["stasiun_siap"]

    alasan_r12 = []
    if not stasiun_siap:
        alasan_r12.append("¬∃s StasiunSiap(s)")
    if not pasien_terjangkau:
        alasan_r12.append(f"¬PasienTerjangkau({id_pasien})")
    if not rs_terjangkau:
        alasan_r12.append(f"¬RSTerjangkau({id_pasien})")

    if alasan_r12:
        jejak_tambahan.append(
            f"R12 aktif untuk {id_pasien} karena {' ∨ '.join(alasan_r12)} → GunakanDokterTerbang"
        )
        if rs_dokter_terpilih:
            jejak_tambahan.append(
                f"R13 aktif untuk {rs_dokter_terpilih} karena RS({rs_dokter_terpilih}) ∧ "
                f"DokterSiap({rs_dokter_terpilih}) ∧ TerdekatUdara({rs_dokter_terpilih}, {id_pasien}) "
                f"→ KirimDokter({rs_dokter_terpilih})"
            )
        else:
            jejak_tambahan.append(
                "R13 tidak aktif karena tidak ada RS dengan DokterSiap"
            )
    else:
        jejak_tambahan.append(
            f"R12 tidak aktif untuk {id_pasien} karena StasiunSiap ada, "
            f"PasienTerjangkau({id_pasien}), dan RSTerjangkau({id_pasien}) → KirimAmbulans"
        )

    return _anotasi_pengikatan(jejak_tambahan)
