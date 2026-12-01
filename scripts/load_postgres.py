"""
LOAD data harga bersih ke PostgreSQL (lokal ATAU Supabase).
    python scripts/load_postgres.py
Prasyarat:
    pip install "psycopg[binary]" pandas
"""
from pathlib import Path

import os

import pandas as pd
import psycopg

DB_NAME = "harga_pangan_sumut"
SCHEMA_FILE = Path("sql/schema.sql")

# Tabel referensi kota (CSV hasil Transform hanya membawa kode_kota)
NAMA_KOTA = {
    "MDN": "Kota Medan",
    "PSP": "Kota Padang Sidempuan",
    "PMS": "Kota Pematang Siantar",
}


def cari_csv():
    """Cari semua harga_bersih_*.csv di proyek (kecuali .venv)."""
    files = [p for p in Path(".").rglob("harga_bersih_*.csv") if ".venv" not in p.parts]
    if not files:
        raise SystemExit("Tidak ada file harga_bersih_*.csv. Jalankan Transform dulu.")
    return sorted(files)


def main():
    files = cari_csv()
    print("File yang dimuat:", *[str(f) for f in files], sep="\n  - ")
    df = pd.concat([pd.read_csv(f, parse_dates=["tanggal"]) for f in files], ignore_index=True)
    print(f"Total baris di CSV: {len(df)}")

    kota = pd.DataFrame({"kode_kota": sorted(df["kode_kota"].unique())})
    tak_dikenal = set(kota["kode_kota"]) - set(NAMA_KOTA)
    if tak_dikenal:
        raise SystemExit(f"Kode kota belum ada di NAMA_KOTA: {sorted(tak_dikenal)}")
    kota["nama_kota"] = kota["kode_kota"].map(NAMA_KOTA)
    komoditas = df[["kode_komoditas", "nama_komoditas"]].drop_duplicates()
    # baris fakta sebagai tuple Python murni (harga kosong -> NULL)
    fakta = [
        (r.tanggal.date(), r.kode_kota, r.kode_komoditas, None if pd.isna(r.harga) else int(r.harga))
        for r in df.itertuples()
    ]

    url = os.getenv("DATABASE_URL")
    print("Target:", "DATABASE_URL (cloud)" if url else f"database lokal '{DB_NAME}'")
    conn_ctx = psycopg.connect(url) if url else psycopg.connect(dbname=DB_NAME)
    with conn_ctx as conn:
        with conn.cursor() as cur:
            # 1. buat tabel (DDL)
            cur.execute(SCHEMA_FILE.read_text(encoding="utf-8"))

            # 2. tabel referensi dulu (supaya foreign key terpenuhi)
            cur.executemany(
                "INSERT INTO kota (kode_kota, nama_kota) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                kota.values.tolist(),
            )
            cur.executemany(
                "INSERT INTO komoditas (kode_komoditas, nama_komoditas) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                komoditas.values.tolist(),
            )

            # 3. tabel fakta
            cur.executemany(
                "INSERT INTO harga_harian (tanggal, kode_kota, kode_komoditas, harga) "
                "VALUES (%s, %s, %s, %s) ON CONFLICT ON CONSTRAINT uq_harga DO NOTHING",
                fakta,
            )

            # 4. validasi: bandingkan jumlah baris CSV vs database
            print("\n=== VALIDASI LOAD ===")
            for tabel in ("kota", "komoditas", "harga_harian"):
                cur.execute(f"SELECT COUNT(*) FROM {tabel}")
                print(f"{tabel}: {cur.fetchone()[0]} baris")
            print(f"Baris di CSV (harus sama dengan harga_harian): {len(fakta)}")
            cur.execute(
                "SELECT k.nama_kota, COUNT(*) FROM harga_harian h "
                "JOIN kota k USING (kode_kota) GROUP BY k.nama_kota ORDER BY 1"
            )
            for nama, n in cur.fetchall():
                print(f"  {nama}: {n} baris")
        conn.commit()
    print("Selesai.")


if __name__ == "__main__":
    main()