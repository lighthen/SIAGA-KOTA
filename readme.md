# Penjelasan Lengkap Sistem SIAGA-KOTA (UAS Kecerdasan Buatan)

**SIAGA-KOTA** (*Sistem Informasi Ambulans, Jalur & Tanggap Kota Indramayu*) adalah pengembangan dari versi UTS menjadi sistem dispatch ambulans, rumah sakit, dan dokter terbang dengan konsep *smart city* Indramayu.

---

## 1. Gambaran Singkat

**Masalah:** saat ada panggilan darurat di titik kota/desa, operator harus cepat menentukan stasiun ambulans mana yang armadanya siap dan terdekat, ruas jalan mana yang aman atau terblokir, rumah sakit tujuan tercepat, serta kapan harus mengirim **dokter terbang** jika jalur darat terputus atau seluruh ambulans tidak tersedia.

**Solusi:** SIAGA-KOTA menggabungkan **tepat 3 kategori AI** secara berantai dalam satu alur **Kirim Penanganan**:

```text
Input (jam, cuaca, hari pasar, kondisi ruas, status armada, lokasi & jenis panggilan)
   ↓
Kategori 2: First Order Logic (R1–R11)
   → status ruas (DapatDilalui / Terbatas / Terblokir)
   → status kesiapan armada (AmbulansSiap, StasiunSiap, DokterSiap)
   ↓
Kategori 3: Bayesian Network
   → P(macet) tiap ruas yang dapat dilalui (+ marginalisasi jika Cuaca "Tidak diketahui")
   → Biaya ruas: t_harapan = t_lancar × (1 + 2p) [ruas Terbatas × 2]
   ↓
Kategori 1: A* Search
   → Stasiun ke pasien (urut waktu tercepat; pilih StasiunSiap pertama)
   → Pasien ke semua RS (pilih RS tercepat)
   ↓
Putusan + FOL (R12–R13):
   → Kirim Ambulans (waktu jemput + waktu antar), ATAU
   → Kirim Dokter Terbang (120 km/jam via garis udara, menangani di tempat)
   → Perbarui status armada (dipakai / bertugas)
```

> "FOL menjawab **jalan & armada mana yang siap**, Bayesian Network menjawab **seberapa besar kemungkinan macet**, dan A* menjawab **rute mana yang paling cepat**."

---

## 2. Data dan Struktur Pengetahuan

### Graf Jalan UAS (`data/graf_uas.json`)
- **14 simpul** dan **20 ruas**:
  - 2 Stasiun Ambulans (`ST1`, `ST2`) — masing-masing memiliki 2 ambulans (`A1–A2`, `A3–A4`).
  - 3 Rumah Sakit (`RS1`, `RS2`, `RS3`) — masing-masing memiliki 1 dokter terbang (`D1–D3`).
  - 4 Persimpangan (`J1–J4`) dan 5 Permukiman/Desa (`P1–P5`).
- Kecepatan lancar seluruh ruas: `40 km/jam` *(ASUMSI)*.
- Graf UTS (`data/graf_contoh.json`, 5 simpul) dipertahankan di backend untuk regresi skenario S0–S5 (tes U11).

### Armada (`data/armada_uas.json`)
- Status ambulans: `siap`, `dipakai`, `diperbaiki`, `rusak` (hanya `siap` yang dapat ditugaskan).
- Status dokter terbang: `siap`, `bertugas`.
- Setelah penugasan, ambulans otomatis berubah menjadi `dipakai` dan dokter menjadi `bertugas`. Operator dapat menekan **Reset Armada** atau mengubah status lewat tab **Status Armada**.

### Basis Pengetahuan 3 Lapis (`sumber/basis_pengetahuan.py`)
| Lapis | Isi | Sifat |
|---|---|---|
| **Tetap** | Graf, CPT Bayesian (16 baris), armada awal, aturan FOL R1–R13 | Dimuat sekali dari JSON |
| **Dinamis** | Fakta gangguan ruas, konteks lalu lintas, status armada, panggilan aktif | Berubah dari input operator |
| **Turunan** | Status ruas, `P(macet)`, biaya, rute A*, jejak FOL, hasil dispatch | Dihapus otomatis saat input dinamis berubah |

---

## 3. Kategori 2 — First Order Logic (`sumber/fol.py`)

Menggunakan **forward chaining** dengan **Asumsi Dunia Tertutup** (bukan unifikasi atau resolusi penuh; aturan berkuantor diinstansiasi ke setiap objek konstan):

- **R1–R4 & R8 (Status Ruas)**:
  - `R1`: `Kecelakaan(r) ∧ Tertutup(r) → Terblokir(r)`
  - `R2`: `Banjir(r) → Terblokir(r)`
  - `R3`: `Kecelakaan(r) ∧ ¬Tertutup(r) ∧ ¬LajurTersisaLebihDariSatu(r) → Terblokir(r)`
  - `R4`: `Kecelakaan(r) ∧ ¬Tertutup(r) ∧ LajurTersisaLebihDariSatu(r) → Terbatas(r)`
  - `R8`: `Perbaikan(r) → Terblokir(r)`
- **R5–R6 (Dunia Tertutup & Isolasi)**:
  - `R5`: `¬Terblokir(r) → DapatDilalui(r)`
  - `R6`: semua ruas terhubung ke simpul `s` terblokir → `Terisolasi(s)`
- **R9–R11 (Kesiapan Armada & Dokter)**:
  - `R9`: `Ambulans(a) ∧ ¬Dipakai(a) ∧ ¬Diperbaiki(a) ∧ ¬Rusak(a) → AmbulansSiap(a)`
  - `R10`: `(∃a Di(a, s) ∧ AmbulansSiap(a)) → StasiunSiap(s)`
  - `R11`: `RS(h) ∧ ¬DokterBertugas(h) → DokterSiap(h)`
- **R12–R13 (Putusan Eskalasi Dokter Terbang)**:
  - `R12`: `(¬∃s StasiunSiap(s)) ∨ ¬PasienTerjangkau(p) ∨ ¬RSTerjangkau(p) → GunakanDokterTerbang`
  - `R13`: `∃h RS(h) ∧ DokterSiap(h) ∧ TerdekatUdara(h, p) → KirimDokter(h)`

---

## 4. Kategori 3 — Bayesian Network (`sumber/bayes.py` & `sumber/biaya.py`)

- DAG: `Jam, Cuaca, HariPasar, TipeRuas → Macet` (16 entri CPT dari UTS, **tidak diubah**).
- Jika Cuaca = `"Tidak diketahui"`, dipakai **Hukum Probabilitas Total** dengan prior `Hujan = 0.3, Cerah = 0.7` *(ASUMSI)* serta **posterior diagnostik** (Teorema Bayes).
- Rumus biaya ruas:
  - `t_lancar = (jarak_km / 40) × 60` (menit)
  - `t_harapan = t_lancar × (1 + 2 × P(macet))` (menit)
  - Jika ruas berstatus `Terbatas` (R4), `t_harapan` dikali `2`.

---

## 5. Kategori 1 — A* Search (`sumber/astar.py`) & Dokter Terbang (`sumber/dokter_terbang.py`)

- Fungsi evaluasi: `f(n) = g(n) + h(n)` dengan heuristik jarak garis lurus (Euclid):
  - `h(n) = jarak_lurus(n, tujuan) / 40 × 60` (menit), dijamin **admissible** dan **konsisten**.
- A* dijalankan dari **semua stasiun** ke pasien (termasuk stasiun yang tidak siap agar jejak bisa menjelaskan alasan dilewati) dan dari pasien ke **semua RS**.
- **Dokter Terbang**:
  - Dikirim hanya jika tidak ada stasiun siap, pasien tidak terjangkau lewat jalan, atau tidak ada RS yang terjangkau dari pasien.
  - Memilih RS terdekat secara garis lurus (Euclid) yang dokternya berstatus `siap`, dengan kecepatan `120 km/jam` *(ASUMSI)*, dan menangani pasien di tempat.

---

## 6. Skenario Uji & Demo Streamlit (`tes/tes_uas_dispatch.py`)

| Kode | Skenario | Hasil yang Diharapkan | 
|---|---|---|
| **U1** | Stasiun terdekat punya ambulans siap | Ambulans dari stasiun terdekat (`ST1`), dokter tidak dipakai |
| **U2** | Stasiun terdekat tidak siap (`dipakai` + `rusak`) | Berpindah ke stasiun berikutnya (`ST2`), alasan dilewati tampil di tabel |
| **U3** | Panggilan berurutan | Panggilan 1 memakai `A1`, panggilan 2 memakai `A2`, panggilan 3 pindah ke `ST2` |
| **U4** | Semua ambulans tidak siap | Dokter terbang dari RS terdekat (`RS1`) dikirim |
| **U5** | RS terdekat dokternya bertugas | Dokter terbang dari RS terdekat berikutnya dikirim |
| **U6** | Pasien di simpul terisolasi (banjir/perbaikan) | Pasien tidak terjangkau, dokter terbang dikirim |
| **U7** | Ruas perbaikan/banjir di jalur terpendek | Rute berpindah ke jalur alternatif |
| **U8** | Semua RS tidak terjangkau dari pasien | Dokter terbang dikirim |
| **U9** | Semua ambulans & dokter tidak siap | Pesan jelas tanpa error |
| **U10** | Jenis panggilan `"Kecelakaan jalan"` | Waktu tempuh sama dengan jenis lain (hanya label medis) |
| **U11** | Regresi mesin UTS (S0–S5) | Semua tes UTS lama tetap lulus |

---

## 7. Cara Clone dan Menjalankan Project

Ikuti langkah-langkah berikut untuk mengunduh (*clone*) dan menjalankan **SIAGA-KOTA** di komputer Anda:

### Prasyarat
- **Python 3.10+**
- **Git**

### Langkah Instalasi & Menjalankan

1. **Clone repository**
   ```bash
   git clone https://github.com/lighthen/SIAGA-KOTA.git
   cd SIAGA-KOTA
   ```

2. **Buat dan aktifkan virtual environment** *(disarankan)*
   - **Windows (CMD / PowerShell):**
     ```bash
     python -m venv .venv
     .venv\Scripts\activate
     ```
   - **Linux / macOS:**
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. **Install dependensi**
   ```bash
   pip install -r requirements.txt
   ```

4. **Jalankan aplikasi Streamlit**
   ```bash
   streamlit run aplikasi.py
   ```
   Setelah dijalankan, aplikasi dapat diakses melalui browser di `http://localhost:8501`.

5. **Jalankan pengujian otomatis (opsional)**
   ```bash
   python -m pytest -q
   ```

---

## 8. Batasan yang Disampaikan Secara Jujur

- Nilai CPT, kecepatan lancar `40 km/jam`, faktor kemacetan/terbatas `2`, dan kecepatan dokter terbang `120 km/jam` adalah **ASUMSI** simulasi.
- Panggilan diproses satu per satu; kembalinya ambulans ke stasiun dan cuaca buruk penerbangan tidak dimodelkan.
- FOL memakai pencocokan pola ground (instansiasi per objek) dan Asumsi Dunia Tertutup, bukan unifikasi atau resolusi penuh.
