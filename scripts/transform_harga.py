"""
TRANSFORM harga PIHPS (format lebar) -> tabel panjang bersih (siap di-load ke PostgreSQL).

Pemakaian:
    python transform_harga.py <file.xlsx> <kode_kota> <nama_kota> [output.csv]
Contoh:
    python transform_harga.py data_raw/harga/harga_medan.xlsx MDN "Kota Medan"
"""
import re
import sys

import pandas as pd

KODE_KOMODITAS = {
    "Beras Kualitas Super II": "BRS-S2",
    "Daging Ayam Ras Segar": "AYM",
    "Telur Ayam Ras Segar": "TLR",
    "Bawang Merah Ukuran Sedang": "BWM",
    "Cabai Merah Keriting": "CMK",
    "Cabai Rawit Merah": "CRM",
    "Minyak Goreng Curah": "MYK-C",
}


def transform(path, kode_kota, nama_kota):
    # 1. baca sebagai teks
    raw = pd.read_excel(path, dtype=str)
    n_raw = raw.shape
    raw.columns = [str(c).strip() for c in raw.columns]

    # 2. buang baris kelompok, simpan baris komoditas
    detail = raw[raw["No"].astype(str).str.fullmatch(r"\d+")].copy()

    # 3. rapikan nama komoditas
    detail["nama_komoditas"] = detail["Komoditas (Rp)"].str.strip()
    kolom_tanggal = [c for c in detail.columns if re.match(r"\d{2}/\s*\d{2}/\s*\d{4}", c)]

    # 4. lebar -> panjang
    long = detail.melt(
        id_vars=["nama_komoditas"],
        value_vars=kolom_tanggal,
        var_name="tanggal_raw",
        value_name="harga_raw",
    )

    # 5. tanggal
    long["tanggal"] = pd.to_datetime(
        long["tanggal_raw"].str.replace(r"\s+", "", regex=True), format="%d/%m/%Y"
    )

    # 6. harga
    harga = long["harga_raw"].astype(str).str.replace(",", "", regex=False).str.strip()
    long["harga"] = pd.to_numeric(harga, errors="coerce").astype("Int64")

    # 7. kolom tambahan
    long["kode_kota"] = kode_kota
    long["nama_kota"] = nama_kota
    long["kode_komoditas"] = long["nama_komoditas"].map(KODE_KOMODITAS)
    long["bulan"] = long["tanggal"].dt.to_period("M").astype(str)
    long["minggu"] = long["tanggal"].dt.to_period("W").dt.start_time.dt.date.astype(str)

    out = long[
        ["tanggal", "kode_kota", "kode_komoditas", "nama_komoditas", "harga", "minggu", "bulan"]
    ].sort_values(["kode_komoditas", "tanggal"]).reset_index(drop=True)

    # 8. validasi
    print("=== VALIDASI ===")
    print(f"Ukuran file mentah (baris x kolom): {n_raw}")
    print(f"Komoditas terbaca: {out['nama_komoditas'].nunique()} -> {sorted(out['nama_komoditas'].unique())}")
    print(f"Jumlah tanggal: {out['tanggal'].nunique()} ({out['tanggal'].min().date()} s/d {out['tanggal'].max().date()})")
    print(f"Jumlah baris hasil: {len(out)} (harus = komoditas x tanggal = "
          f"{out['nama_komoditas'].nunique() * out['tanggal'].nunique()})")
    print(f"Harga kosong (NULL): {int(out['harga'].isna().sum())}")
    print(f"Duplikat (tanggal, komoditas): {int(out.duplicated(['tanggal', 'kode_komoditas']).sum())}")
    print(f"Kode komoditas belum terpetakan: {int(out['kode_komoditas'].isna().sum())}")
    print(f"Akhir pekan ada di data: {int((out['tanggal'].dt.dayofweek >= 5).sum())} baris")
    print(f"Harga <= 0: {int((out['harga'] <= 0).sum())}")
    return out


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    hasil = transform(sys.argv[1], sys.argv[2], sys.argv[3])
    target = sys.argv[4] if len(sys.argv) > 4 else f"harga_bersih_{sys.argv[2]}.csv"
    hasil.to_csv(target, index=False)
    print(f"\nTersimpan: {target}")
    print(hasil.head(5).to_string(index=False))
