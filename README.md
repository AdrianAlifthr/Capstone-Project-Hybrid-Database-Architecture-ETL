# Hybrid Database Harga Pangan Sumatera Utara 2026

Implementasi **hybrid database** (*polyglot persistence*) yang memadukan **PostgreSQL (Supabase)** untuk data harga pangan dan **MongoDB Atlas** untuk data berita, dihubungkan oleh proses **ETL** berbasis Python. Hasilnya dipakai untuk mengidentifikasi **minggu lonjakan harga cabai merah** di tiga kota Sumatera Utara dan mencocokkannya dengan berita yang memuat penyebabnya.

Proyek ini dibuat untuk mata kuliah **Manajemen Sistem Basis Data** (Program Studi D-3 Teknik Informatika, Fakultas Vokasi, Universitas Sumatera Utara) dengan periode data **Januari sampai Oktober 2026**.

---

## Daftar Isi

1. [Ringkasan](#ringkasan)
2. [Latar Belakang](#latar-belakang)
3. [Fitur Utama](#fitur-utama)
4. [Arsitektur](#arsitektur)
5. [Struktur Folder](#struktur-folder)
6. [Sumber Data](#sumber-data)
7. [Desain Basis Data](#desain-basis-data)
8. [Prasyarat](#prasyarat)
9. [Instalasi dan Konfigurasi](#instalasi-dan-konfigurasi)
10. [Cara Menjalankan](#cara-menjalankan)
11. [Penjelasan Tahapan ETL](#penjelasan-tahapan-etl)
12. [Metode Analisis Hybrid](#metode-analisis-hybrid)
13. [Hasil Utama](#hasil-utama)
14. [Keluaran Program](#keluaran-program)
15. [Keterbatasan](#keterbatasan)
16. [Pemecahan Masalah](#pemecahan-masalah)
17. [Keamanan](#keamanan)
18. [Referensi](#referensi)
19. [Penulis dan Lisensi](#penulis-dan-lisensi)

---

## Ringkasan

| Aspek | Keterangan |
|---|---|
| Tema | Harga cabai dan bahan pokok di Sumatera Utara tahun 2026 |
| Wilayah | Kota Medan (`MDN`), Kota Pematang Siantar (`PMS`), Kota Padang Sidempuan (`PSP`) |
| Periode data harga | 1 Januari sampai 30 Oktober 2026 (217 hari kerja) |
| Komoditas | Beras kualitas super II, daging ayam ras segar, telur ayam ras segar, bawang merah ukuran sedang, cabai merah keriting, minyak goreng curah |
| Basis data relasional | PostgreSQL pada Supabase (data harga) |
| Basis data dokumen | MongoDB Atlas, klaster tingkat gratis (data berita) |
| Bahasa dan pustaka | Python 3.14, pandas, openpyxl, psycopg 3, PyMongo, Matplotlib |
| Kunci penghubung | `kode_kota` (`MDN`, `PMS`, `PSP`, `SUMUT`, `NASIONAL`) |

---

## Latar Belakang

Harga pangan strategis memengaruhi daya beli dan inflasi daerah. Bank Indonesia mempublikasikan harga harian melalui **PIHPS Nasional**, tetapi alasan di balik lonjakan harga hanya tersedia dalam bentuk **berita**. Kedua jenis data ini berbeda sifatnya:

- **Data harga** bersifat tabular, berskema tetap, dan berelasi berdasarkan kota, komoditas, dan tanggal. Data seperti ini cocok untuk basis data relasional yang menjaga integritas lewat kunci primer, kunci asing, dan batasan nilai.
- **Data berita** bersifat semi-terstruktur: atributnya bervariasi, memuat teks, dan memuat bidang berbentuk larik (kota, komoditas, penyebab). Data seperti ini cocok untuk basis data dokumen.

Menyimpan keduanya pada teknologi yang sesuai disebut *polyglot persistence*. Karena tidak ada `JOIN` lintas basis data, kedua sisi dihubungkan di lapisan aplikasi (Python) melalui kunci yang sama, yaitu `kode_kota`.

---

## Fitur Utama

- **Pipeline ETL yang dapat diulang** untuk dua jenis data (harga dan berita), lengkap dengan blok validasi pada setiap tahap.
- **Load yang idempoten**: batasan `UNIQUE` dan `ON CONFLICT DO NOTHING` pada PostgreSQL, serta *upsert* berdasarkan URL pada MongoDB, sehingga skrip aman dijalankan berulang.
- **Sinkronisasi koleksi berita**: dokumen di MongoDB yang sudah tidak ada pada berkas JSON ikut dihapus, jadi berkas JSON menjadi sumber kebenaran.
- **Skema ternormalisasi** pada PostgreSQL (tabel referensi dan tabel fakta) dengan *Row Level Security* aktif untuk penggunaan di Supabase.
- **Analisis hybrid** yang menggabungkan kueri SQL, pandas, dan kueri MongoDB, termasuk uji kepekaan ambang dan penghitungan keserempakan lonjakan antar kota.
- **Pembedaan lonjakan dan pemulihan** agar kenaikan dari harga yang sangat rendah tidak dibaca sebagai lonjakan murni.
- **Pengelolaan kredensial lewat variabel lingkungan** (`DATABASE_URL`, `MONGO_URL`), tidak ada kata sandi di dalam kode.

---

## Arsitektur

```mermaid
flowchart LR
    A["PIHPS Bank Indonesia<br/>(Excel per kota)"] --> T["transform_harga.py"]
    T --> C[("CSV bersih<br/>data_clean")]
    C --> LP["load_postgres.py"]
    LP --> PG[("PostgreSQL<br/>Supabase")]
    B["Berita 2026<br/>(berita_harga.json)"] --> LM["load_mongo.py"]
    LM --> MG[("MongoDB Atlas<br/>koleksi berita_harga")]
    PG --> AN["analisis_hybrid.py<br/>pandas + Matplotlib"]
    MG --> AN
    AN --> O["Tabel CSV dan grafik PNG<br/>folder output"]
```

Alur data dibagi dua jalur yang berjalan terpisah lalu bertemu pada tahap analisis:

1. **Jalur harga (relasional):** Excel PIHPS, `transform_harga.py`, CSV bersih, `load_postgres.py`, PostgreSQL.
2. **Jalur berita (dokumen):** seleksi artikel manual, `berita_harga.json`, `load_mongo.py` (validasi, transform, load), MongoDB.
3. **Analisis:** `analisis_hybrid.py` membaca kedua basis data dan mencocokkan data melalui `kode_kota` dan rentang tanggal.

---

## Struktur Folder

```
proyek_etl/
├── data_raw/
│   ├── harga/                  # berkas Excel PIHPS per kota (tidak diedit)
│   │   ├── harga_medan.xlsx
│   │   ├── harga_padangsidimpuan.xlsx
│   │   └── harga_pematangsiantar.xlsx
│   ├── berita/
│   │   ├── berita_harga.json       # berita yang dimuat ke MongoDB
│   │   ├── berita_template.json    # template isian berita
│   │   └── berita_cadangan.json    # berita yang tidak dipakai (arsip)
│   └── referensi/
├── data_clean/                 # CSV hasil transform
│   ├── harga_bersih_MDN.csv
│   ├── harga_bersih_PMS.csv
│   └── harga_bersih_PSP.csv
├── scripts/
│   ├── transform_harga.py      # Transform data harga
│   ├── load_postgres.py        # Load ke PostgreSQL / Supabase
│   ├── load_mongo.py           # Transform dan Load berita ke MongoDB
│   └── analisis_hybrid.py      # Analisis gabungan dan grafik
├── sql/
│   └── schema.sql              # DDL PostgreSQL
├── output/                     # tabel CSV dan grafik PNG hasil analisis
├── docs/                       # log extract dan screenshot
├── requirements.txt
└── README.md
```

---

## Sumber Data

### 1. Data harga: PIHPS Nasional (Bank Indonesia)

- Situs: <https://www.bi.go.id/hargapangan>
- Menu yang dipakai: **Tabel Harga**, **Pasar Tradisional**, **Berdasarkan Daerah**.
- Unduh **satu berkas per kota** dengan komoditas dan periode yang sama. Pada situs, hanya satu kota yang dicentang untuk setiap unduhan.
- Data tersedia untuk hari kerja saja, sehingga **tidak ada data akhir pekan**.
- Berkas berbentuk lebar (satu kolom untuk setiap tanggal), dengan tanggal dan harga tersimpan sebagai teks (misalnya `01/ 01/ 2026` dan `14,400`).

### 2. Data berita

Berita dipilih **secara manual** dari portal media (misalnya Antara, detikSumut, Analisadaily, Mistar.id, Katadata) dengan kriteria:

- terbit pada tahun 2026;
- menyebut harga atau penyebab perubahan harga pangan di Sumatera Utara;
- URL unik dan dapat ditelusuri;
- jumlah berita lokal **sama untuk setiap kota** (5 berita), ditambah berita nasional sebagai konteks.

Berita tidak diambil dengan *scraping* karena sebagian situs memblokir akses otomatis dan isi artikel dilindungi hak cipta. Repositori ini **hanya menyimpan metadata dan ringkasan yang ditulis dengan bahasa sendiri**, tidak menyalin teks artikel.

Setiap dokumen memiliki bidang `tingkat_verifikasi`:

| Nilai | Arti |
|---|---|
| `baca_penuh` | Artikel dibuka dan dibaca seluruhnya |
| `cuplikan` | Hanya cuplikan hasil pencarian yang terbaca, perlu dibaca penuh untuk memastikan isinya |

---

## Desain Basis Data

### PostgreSQL

```mermaid
erDiagram
    kota ||--o{ harga_harian : "memiliki"
    komoditas ||--o{ harga_harian : "memiliki"
    kota {
        varchar kode_kota PK
        varchar nama_kota
    }
    komoditas {
        varchar kode_komoditas PK
        varchar nama_komoditas
        varchar satuan
    }
    harga_harian {
        bigserial id PK
        date tanggal
        varchar kode_kota FK
        varchar kode_komoditas FK
        integer harga
    }
```

| Tabel | Kolom | Tipe | Keterangan |
|---|---|---|---|
| `kota` | `kode_kota` | `VARCHAR(5)` | Kunci primer (`MDN`, `PMS`, `PSP`) |
| `kota` | `nama_kota` | `VARCHAR(60)` | Unik, tidak boleh kosong |
| `komoditas` | `kode_komoditas` | `VARCHAR(10)` | Kunci primer |
| `komoditas` | `nama_komoditas` | `VARCHAR(80)` | Unik, tidak boleh kosong |
| `komoditas` | `satuan` | `VARCHAR(10)` | Bawaan `kg` |
| `harga_harian` | `id` | `BIGSERIAL` | Kunci primer |
| `harga_harian` | `tanggal` | `DATE` | Tanggal pengamatan |
| `harga_harian` | `kode_kota` | `VARCHAR(5)` | Kunci asing ke `kota` |
| `harga_harian` | `kode_komoditas` | `VARCHAR(10)` | Kunci asing ke `komoditas` |
| `harga_harian` | `harga` | `INTEGER` | Rupiah per satuan, harus lebih dari 0 |

Batasan penting: `UNIQUE (tanggal, kode_kota, kode_komoditas)` mencegah harga ganda. Kolom `minggu` dan `bulan` **tidak disimpan** karena dapat dihitung dengan `date_trunc()`, sehingga tidak ada data turunan yang tersimpan ganda.

Contoh kueri agregasi rata-rata harga mingguan:

```sql
SELECT kode_kota,
       date_trunc('week', tanggal)::date AS minggu,
       ROUND(AVG(harga)) AS rata
FROM harga_harian
WHERE kode_komoditas = 'CMK'
GROUP BY kode_kota, minggu
ORDER BY kode_kota, minggu;
```

### MongoDB

Database `harga_pangan_sumut`, koleksi `berita_harga`:

| Bidang | Tipe | Keterangan |
|---|---|---|
| `judul`, `sumber` | String | Judul artikel dan nama media |
| `url` | String | Alamat artikel, **indeks unik** |
| `tanggal` | Date | Tanggal terbit |
| `kota` | Array | Nama kota seperti pada artikel |
| `kode_kota` | Array | Hasil transform: `MDN`, `PMS`, `PSP`, `SUMUT`, atau `NASIONAL` |
| `komoditas`, `penyebab` | Array | Kata kunci huruf kecil |
| `ringkasan` | String | Ringkasan dengan bahasa sendiri |
| `tingkat_verifikasi` | String | `baca_penuh` atau `cuplikan` |
| `catatan` | String | Catatan tambahan, misalnya klaim satu narasumber |

Contoh dokumen (ringkasan dipersingkat):

```json
{
  "judul": "Aneh, Dekat Sentra Simalungun Tapi Harga Cabai di Siantar Justru Lebih Mahal dari Medan",
  "sumber": "Antara Satu",
  "url": "https://www.antarasatu.com/2026/02/aneh-dekat-sentra-simalungun-tapi-harga.html",
  "tanggal": "2026-02-24",
  "kota": ["Medan", "Pematang Siantar", "Padang Sidempuan"],
  "kode_kota": ["MDN", "PMS", "PSP"],
  "komoditas": ["cabai merah"],
  "penyebab": ["tata niaga dan distribusi bermasalah"],
  "ringkasan": "PIHPS pada 23 Februari 2026 mencatat ...",
  "tingkat_verifikasi": "baca_penuh"
}
```

Indeks yang dibuat otomatis oleh `load_mongo.py`: `uq_url` (unik), `idx_tanggal`, `idx_kota_tanggal`, `idx_komoditas`, dan indeks teks pada judul dan ringkasan.

---

## Prasyarat

- Python 3 (dikembangkan dengan Python 3.14; versi 3.11 ke atas seharusnya cukup)
- Akun **Supabase** dengan satu proyek PostgreSQL
- Klaster **MongoDB Atlas** (tingkat gratis cukup), pengguna basis data, dan daftar IP yang mengizinkan komputer Anda
- Editor kode (misalnya VS Code) dan, opsional, **pgAdmin/DBeaver** serta **MongoDB Compass** untuk memeriksa data

---

## Instalasi dan Konfigurasi

```bash
# 1. Salin repositori
git clone <URL-REPOSITORI-ANDA>
cd proyek_etl

# 2. Buat dan aktifkan lingkungan virtual
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Pasang pustaka
pip install pandas openpyxl "psycopg[binary]" pymongo matplotlib
```

Contoh isi `requirements.txt`:

```
pandas
openpyxl
psycopg[binary]
pymongo
matplotlib
```

### Variabel lingkungan

Alamat koneksi disimpan sebagai variabel lingkungan, **tidak pernah di dalam kode**. Kata sandi diketik tanpa ditampilkan di layar:

```bash
read -s DBPASS
export DATABASE_URL=postgresql://postgres.REF:${DBPASS}@HOST/postgres

read -s MPASS
export MONGO_URL=mongodb+srv://USERNAME:${MPASS}@CLUSTER_HOST/
```

Catatan penting:

- Ketik perintah langsung di terminal. Menyalin dari aplikasi catatan sering mengubah tanda kutip menjadi kutip melengkung yang tidak dikenali shell.
- Setiap perintah `export` ditulis dalam **satu baris**, tanpa spasi setelah tanda `=`.
- Variabel hanya berlaku di jendela terminal yang sama. Ulangi bila terminal dibuka baru.
- Untuk Supabase, gunakan **Session pooler** pada menu **Connect** (bukan Direct connection, karena koneksi langsung memakai IPv6 secara bawaan, dan bukan Transaction pooler).
- Kata sandi sebaiknya hanya berisi huruf dan angka agar tidak merusak alamat koneksi.
- Bila `DATABASE_URL` kosong, `load_postgres.py` memakai basis data lokal bernama `harga_pangan_sumut`.

---

## Cara Menjalankan

Seluruh perintah dijalankan dari folder utama proyek dengan lingkungan virtual aktif.

### Langkah 1: Extract data harga

Unduh berkas PIHPS (satu kota per berkas) dan simpan di `data_raw/harga/` tanpa mengedit isinya:

```
harga_medan.xlsx
harga_padangsidimpuan.xlsx
harga_pematangsiantar.xlsx
```

### Langkah 2: Transform data harga

```bash
python scripts/transform_harga.py \
  data_raw/harga/harga_medan.xlsx MDN "Kota Medan" data_clean/harga_bersih_MDN.csv

python scripts/transform_harga.py \
  data_raw/harga/harga_padangsidimpuan.xlsx PSP "Kota Padang Sidempuan" data_clean/harga_bersih_PSP.csv

python scripts/transform_harga.py \
  data_raw/harga/harga_pematangsiantar.xlsx PMS "Kota Pematang Siantar" data_clean/harga_bersih_PMS.csv
```

Setiap kota harus menghasilkan **1.302 baris** (6 komoditas × 217 tanggal), tanpa duplikat.

### Langkah 3: Load data harga ke PostgreSQL

```bash
python scripts/load_postgres.py
```

Pastikan baris pertama keluaran menampilkan `Target: DATABASE_URL (cloud)`. Hasil validasi yang diharapkan: tabel `kota` 3 baris, `komoditas` 6 baris, dan `harga_harian` 3.906 baris (3 × 1.302).

### Langkah 4: Susun berita

Salin `data_raw/berita/berita_template.json`, isi dengan artikel, lalu simpan sebagai `data_raw/berita/berita_harga.json`. Aturan pengisian:

- `tanggal` berformat `YYYY-MM-DD`;
- `url` wajib diisi dan tidak boleh sama antar artikel;
- `kota` berupa larik (misalnya `["Medan"]`); gunakan `"Nasional"` untuk berita nasional;
- `ringkasan` ditulis dengan bahasa sendiri;
- gunakan kata yang konsisten pada `penyebab` (misalnya `cuaca`, `pasokan berkurang`);
- baris contoh yang judulnya diawali `[CONTOH` otomatis dilewati.

### Langkah 5: Load berita ke MongoDB

```bash
python scripts/load_mongo.py
```

Keluaran yang diharapkan memuat jumlah dokumen valid, dokumen lama yang dihapus, ringkasan per `kode_kota`, serta pernyataan `Berita lokal per kota seimbang: YA`.

### Langkah 6: Analisis hybrid

```bash
python scripts/analisis_hybrid.py
```

Hasil tersimpan di folder `output/`. Blok `=== RINGKASAN HASIL ===` pada terminal merangkum lonjakan, jenisnya, keserempakan antar kota, dan uji kepekaan.

> Urutan wajib: Langkah 5 dijalankan sebelum Langkah 6 agar analisis memakai koleksi berita yang terbaru.

---

## Penjelasan Tahapan ETL

### Ringkasan seluruh tahapan

| No | Tahap | Kegiatan | Skrip | Keluaran |
|---|---|---|---|---|
| 1 | Extract harga | Unduh Excel PIHPS per kota | peramban | 3 berkas `.xlsx` |
| 2 | Extract berita | Seleksi artikel dan ringkasan manual | manual | `berita_harga.json` |
| 3 | Transform harga | 8 langkah pembersihan dan validasi | `transform_harga.py` | 3 CSV bersih |
| 4 | Transform berita | Validasi bidang, tanggal, `kode_kota`, huruf kecil | `load_mongo.py` | dokumen valid |
| 5 | Load harga | Buat tabel, muat referensi, lalu harga | `load_postgres.py`, `schema.sql` | 3 tabel di Supabase |
| 6 | Load berita | Upsert, sinkronisasi, indeks | `load_mongo.py` | koleksi `berita_harga` |
| 7 | Validasi | Bandingkan jumlah sumber dan tujuan | blok validasi tiap skrip | log validasi |
| 8 | Analisis | Gabungkan kedua basis data | `analisis_hybrid.py` | CSV dan grafik |

### Transform data harga (`transform_harga.py`)

```mermaid
flowchart TD
    S([Mulai]) --> A[Terima argumen: berkas Excel, kode_kota, nama_kota, CSV keluaran]
    A --> B[Baca berkas Excel sebagai teks]
    B --> C[Buang baris kelompok dan rapikan nama komoditas]
    C --> D[Ubah bentuk lebar menjadi panjang]
    D --> E[Bersihkan tanggal dan harga]
    E --> F[Tambah kode_kota, kode_komoditas, minggu, bulan]
    F --> G[Cetak blok validasi]
    G --> H[Simpan CSV bersih]
    H --> Z([Selesai])
```

| No | Langkah | Contoh |
|---|---|---|
| 1 | Membaca semua sel sebagai teks | seluruh sel bertipe string |
| 2 | Membuang baris kelompok (bernomor romawi) | baris `Beras` dibuang, `Beras Kualitas Super II` disimpan |
| 3 | Merapikan nama komoditas | `"Cabai Merah Keriting "` menjadi `"Cabai Merah Keriting"` |
| 4 | Mengubah lebar menjadi panjang | 6 baris × 217 kolom menjadi 1.302 baris |
| 5 | Membersihkan tanggal | `01/ 01/ 2026` menjadi `2026-01-01` |
| 6 | Membersihkan harga | `14,400` menjadi `14400`; tanda minus atau kosong menjadi `NULL` |
| 7 | Menambah kode dan kolom bantu | `MDN`, `CMK`, `minggu`, `bulan` |
| 8 | Validasi | jumlah baris = komoditas × tanggal, tanpa duplikat, semua kode terpetakan |

### Load data harga (`load_postgres.py`)

```mermaid
flowchart TD
    S([Mulai]) --> A[Cari semua harga_bersih_*.csv]
    A --> B[Gabungkan CSV dan siapkan tabel kota, komoditas, harga]
    B --> C{Kode kota dikenal?}
    C -- Tidak --> X([Berhenti dengan pesan galat])
    C -- Ya --> D[Pilih tujuan: Supabase atau basis data lokal]
    D --> E[Jalankan schema.sql]
    E --> F[Muat kota dan komoditas]
    F --> G[Muat harga_harian dengan ON CONFLICT DO NOTHING]
    G --> H[Hitung baris tiap tabel dan bandingkan dengan CSV]
    H --> I[Commit]
    I --> Z([Selesai])
```

Urutan pemuatan tetap: tabel referensi lebih dulu agar kunci asing terpenuhi, baru tabel harga. Nama kota diambil dari kamus `NAMA_KOTA` di dalam skrip, sehingga kode kota baru harus ditambahkan di sana.

### Transform dan Load berita (`load_mongo.py`)

```mermaid
flowchart TD
    S([Mulai]) --> A{MONGO_URL dan berkas JSON ada?}
    A -- Tidak --> X1([Berhenti])
    A -- Ya --> B[Baca berita_harga.json]
    B --> C[Validasi dan transform tiap dokumen]
    C --> D{Ada dokumen valid?}
    D -- Tidak --> X2([Berhenti])
    D -- Ya --> E[Buat indeks unik url dan upsert per url]
    E --> F[Hapus dokumen yang tidak ada di berkas]
    F --> G[Buat indeks tanggal, kode_kota, komoditas, teks]
    G --> H[Validasi: jumlah, per kode_kota, penyebab, keseimbangan]
    H --> Z([Selesai])
```

| Langkah | Jenis | Keterangan |
|---|---|---|
| Menulis ringkasan | Manual | 2 sampai 3 kalimat dengan bahasa sendiri |
| Menentukan penyebab | Manual | kata konsisten; klaim satu narasumber dicatat |
| Memvalidasi bidang wajib | Otomatis | `judul`, `sumber`, `url`, `tanggal`, `kota`, `komoditas`, `penyebab`, `ringkasan` |
| Mengubah tanggal | Otomatis | `YYYY-MM-DD` menjadi tipe tanggal; format salah dilaporkan |
| Memetakan `kode_kota` | Otomatis | Medan `MDN`, Siantar `PMS`, Sidempuan `PSP`, nasional `NASIONAL`, lainnya `SUMUT` |
| Menyeragamkan teks | Otomatis | `komoditas` dan `penyebab` menjadi huruf kecil dan berbentuk larik |

---

## Metode Analisis Hybrid

`analisis_hybrid.py` bekerja dalam enam langkah:

1. **PostgreSQL:** agregasi harga mingguan dan bulanan (`date_trunc`) serta koefisien variasi (`STDDEV_SAMP` dibagi `AVG`).
2. **pandas:** menghitung kenaikan mingguan (%) cabai merah keriting per kota dan memilih minggu dengan kenaikan di atas ambang (bawaan **15%**).
3. **Klasifikasi jenis:**
   - `pemulihan`: harga minggu sebelumnya lebih dari 10% di bawah rata-rata 7 minggu sebelumnya (naik dari titik rendah);
   - `lonjakan`: selain itu;
   - `tanpa_baseline`: data sebelumnya kurang dari 3 minggu.
4. **MongoDB:** mengambil berita yang bertag `cabai merah`.
5. **Pencocokan:** setiap minggu lonjakan dicocokkan dengan berita yang `kode_kota`-nya sama (atau `SUMUT`/`NASIONAL`) dan terbit **3 hari sebelum sampai 10 hari sesudah** awal minggu tersebut.
6. **Pengujian:** uji kepekaan ambang (10, 15, 20, 25%) dan penghitungan keserempakan lonjakan antar kota.

Parameter dapat diubah di bagian atas skrip: `AMBANG_LONJAKAN`, `HARI_SEBELUM`, `HARI_SESUDAH`, dan `toleransi_titik_rendah` pada fungsi `hitung_lonjakan`.

---

## Hasil Utama

Hasil berikut berasal dari data yang dimuat pada penelitian ini (harga sampai 30 Oktober 2026 dan 17 dokumen berita). Hasil Anda dapat berbeda bila data diubah.

**Deteksi lonjakan (ambang 15%):**

| Kota | Minggu lonjakan | Kenaikan | Dengan berita |
|---|---|---|---|
| Medan | 10 | 17,1% sampai 38,0% | 4 |
| Pematang Siantar | 10 | 15,4% sampai 53,7% | 1 |
| Padang Sidempuan | 5 | 17,1% sampai 40,3% | 0 |
| **Total** | **25** | | **5 (20%)** |

**Keserempakan:** dari 11 minggu lonjakan yang berbeda, 10 minggu terjadi di dua kota atau lebih, dan 4 minggu terjadi di ketiga kota sekaligus (pekan yang dimulai 2 Februari, 20 April, 25 Mei, dan 31 Agustus 2026).

**Uji kepekaan ambang:**

| Ambang (%) | Minggu lonjakan | Pemulihan | Dengan berita | Dengan berita (%) | Serempak 2 kota atau lebih | Serempak 3 kota |
|---|---|---|---|---|---|---|
| 10 | 43 | 15 | 10 | 23,3 | 14 | 7 |
| 15 | 25 | 11 | 5 | 20,0 | 10 | 4 |
| 20 | 18 | 10 | 4 | 22,2 | 7 | 2 |
| 25 | 16 | 9 | 4 | 25,0 | 6 | 1 |

**Temuan utama:**

- Persentase lonjakan yang memiliki berita stabil pada kisaran 20% sampai 25% untuk semua ambang, sehingga cakupan berita yang rendah bukan akibat pemilihan ambang.
- Lonjakan cenderung terjadi **serempak antar kota**, yang mengarah pada pendorong bersama, tetapi penyebabnya tidak diuji secara statistik.
- Sebagian besar kenaikan yang tampak besar berasal dari **pemulihan** (44,0% pada ambang 15%, naik menjadi 56,3% pada ambang 25%), sehingga hasil deteksi tidak dapat dibaca seluruhnya sebagai lonjakan murni.
- Penyebab yang disebut pada berita antara lain cuaca, pasokan yang menyusut, permintaan dari luar daerah, dan kebutuhan konsumsi. Hubungan antara lonjakan dan berita bersifat **deskriptif, bukan sebab-akibat**.

---

## Keluaran Program

Semua berkas berikut dibuat di folder `output/`:

| Berkas | Isi |
|---|---|
| `hubungan_lonjakan_berita.csv` | Tabel minggu lonjakan beserta jenis, berita lokal dan nasional, judul, dan penyebab |
| `variasi_harga.csv` | Koefisien variasi harga per komoditas dan kota |
| `tabel_kepekaan.csv` | Hasil uji kepekaan ambang |
| `1_tren_bulanan_cabai.png` | Tren rata-rata bulanan harga cabai merah per kota |
| `2_lonjakan_dan_berita.png` | Harga mingguan, minggu lonjakan, dan tanggal berita |
| `3_komoditas_fluktuatif.png` | Komoditas paling fluktuatif (koefisien variasi) |
| `4_penyebab_di_berita.png` | Penyebab yang paling sering muncul di berita |
| `5_keserempakan_lonjakan.png` | Garis waktu lonjakan per kota (warna jenis, lingkaran = ada berita) |

---

## Keterbatasan

- Data harga **berhenti pada 30 Oktober 2026**, sedangkan pemberitaan cabai berlanjut sampai November.
- **Sampel berita kecil** (17 dokumen), dipilih secara manual dan tidak acak, dengan cakupan waktu tidak merata. Padang Sidempuan tidak memiliki berita lokal untuk Mei sampai September 2026.
- Sebagian berita hanya terbaca **cuplikan** (`tingkat_verifikasi = cuplikan`) dan perlu dibaca penuh sebelum dipakai sebagai rujukan.
- Analisis lonjakan hanya mencakup **cabai merah keriting**.
- Jumlah lonjakan di Padang Sidempuan separuh dari dua kota lain. Perbedaan ini bisa berasal dari perilaku harga atau dari kelengkapan data, dan belum diuji.
- Ambang 15%, jendela berita, dan definisi pemulihan adalah **keputusan analis**, bukan nilai baku.
- Hubungan lonjakan dan berita bersifat deskriptif dan **tidak membuktikan sebab-akibat**.

---

## Pemecahan Masalah

| Gejala | Penyebab umum | Solusi |
|---|---|---|
| `FileNotFoundError` untuk berkas Excel atau `schema.sql` | Nama berkas mengandung spasi (misalnya `schema .sql`) atau folder salah | Ganti nama berkas tanpa spasi dan jalankan dari folder utama proyek |
| `KeyError: 'nama_kota'` saat Load | CSV dibuat dengan versi lama `transform_harga.py` | Gunakan `load_postgres.py` terbaru, yang mengambil nama kota dari kamus `NAMA_KOTA` |
| `export: not a valid identifier` | Spasi setelah `=` atau tanda kutip melengkung | Ketik ulang perintah langsung di terminal, tanpa spasi setelah `=` |
| `echo ${DATABASE_URL:0:20}` kosong | Variabel hilang karena terminal baru | Ulangi `read -s` dan `export` |
| `could not translate host name` atau jaringan tidak terjangkau pada Supabase | Memakai Direct connection pada jaringan tanpa IPv6 | Pakai **Session pooler** dari menu Connect |
| `password authentication failed` | Kata sandi salah atau masih ada tanda `[ ]` pada alamat koneksi | Periksa kata sandi dan hapus kurung dari contoh alamat |
| `SSL handshake failed` atau `TLSV1_ALERT_INTERNAL_ERROR` pada MongoDB | Alamat IP belum diizinkan di Atlas | Tambahkan IP pada **Network Access**, tunggu 1 sampai 2 menit, lalu coba lagi |
| Klaster Atlas atau proyek Supabase tidak merespons | Klaster atau proyek sedang dijeda karena lama tidak dipakai | Aktifkan kembali dari dasbor masing-masing |
| Tes cepat koneksi MongoDB | Memastikan koneksi berhasil | `python -c "import os,pymongo; print(pymongo.MongoClient(os.environ['MONGO_URL'], serverSelectionTimeoutMS=8000).admin.command('ping'))"` harus menampilkan `{'ok': 1.0}` |
| Analisis memakai data berita lama | `load_mongo.py` belum dijalankan setelah JSON diubah | Jalankan `load_mongo.py` lebih dulu, lalu `analisis_hybrid.py` |

---

## Keamanan

- **Jangan pernah** memasukkan kata sandi, alamat koneksi lengkap, atau kunci API ke dalam kode, berkas konfigurasi, atau riwayat commit.
- Bila kata sandi pernah tertulis di tempat yang tidak aman (misalnya chat atau tangkapan layar), anggap bocor dan **ganti** di Supabase (Project Settings, Database) atau Atlas (Database Access).
- Skema SQL mengaktifkan **Row Level Security** pada ketiga tabel agar tidak dapat diakses lewat Data API publik Supabase. Koneksi langsung sebagai role `postgres` yang dipakai skrip Load tidak terpengaruh.
- Untuk tugas ini, "Allow access from anywhere" (`0.0.0.0/0`) pada Atlas boleh dipakai sementara, tetapi sebaiknya dibatasi pada alamat IP yang dikenal.

Contoh `.gitignore`:

```
.venv/
__pycache__/
*.pyc
.env
.DS_Store
output/
data_clean/
```

---

## Referensi

- Codd, E. F. (1970). A relational model of data for large shared data banks. *Communications of the ACM, 13*(6), 377-387. https://doi.org/10.1145/362384.362685
- Vassiliadis, P. (2009). A survey of extract-transform-load technology. *International Journal of Data Warehousing and Mining, 5*(3), 1-27. https://doi.org/10.4018/jdwm.2009070101
- Cattell, R. (2011). Scalable SQL and NoSQL data stores. *ACM SIGMOD Record, 39*(4), 12-27. https://doi.org/10.1145/1978915.1978919
- Sadalage, P. J., & Fowler, M. (2012). *NoSQL distilled: A brief guide to the emerging world of polyglot persistence*. Addison-Wesley Professional.
- Fowler, M. (2011, 16 November). *Polyglot persistence*. https://martinfowler.com/bliki/PolyglotPersistence.html
- McKinney, W. (2010). Data structures for statistical computing in Python. *Proceedings of the 9th Python in Science Conference*, 56-61. https://doi.org/10.25080/Majora-92bf1922-00a
- Hunter, J. D. (2007). Matplotlib: A 2D graphics environment. *Computing in Science & Engineering, 9*(3), 90-95. https://doi.org/10.1109/MCSE.2007.55
- Bank Indonesia. (n.d.). *Pusat Informasi Harga Pangan Strategis Nasional*. https://www.bi.go.id/hargapangan

Daftar lengkap rujukan, termasuk artikel berita yang dikutip, tersedia pada laporan proyek.

---
Proyek ini dibuat untuk keperluan pembelajaran. Pertanyaan dan saran dapat disampaikan melalui *Issues* pada repositori ini.
