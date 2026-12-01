"""
ANALISIS HYBRID: harga (PostgreSQL/Supabase) + berita (MongoDB Atlas).
    python scripts/analisis_hybrid.py
Prasyarat:
    pip install "psycopg[binary]" pymongo pandas matplotlib
    export DATABASE_URL=...   (Supabase, Session pooler)
    export MONGO_URL=...      (MongoDB Atlas)
"""
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # simpan ke file tanpa membuka jendela
import matplotlib.pyplot as plt
import pandas as pd

OUT = Path("output")
KOMODITAS_FOKUS = "CMK"      # kode Cabai Merah Keriting
NAMA_FOKUS = "cabai merah"   # kata kunci di berita MongoDB
AMBANG_LONJAKAN = 15.0       # persen kenaikan rata-rata mingguan
HARI_SEBELUM, HARI_SESUDAH = 3, 10   # jendela pencarian berita dari awal minggu lonjakan
DB_MONGO, KOLEKSI = "harga_pangan_sumut", "berita_harga"

SQL_MINGGUAN = """
SELECT h.kode_kota, k.nama_kota, h.kode_komoditas, c.nama_komoditas,
       date_trunc('week', h.tanggal)::date AS minggu,
       ROUND(AVG(h.harga)) AS rata
FROM harga_harian h
JOIN kota k      USING (kode_kota)
JOIN komoditas c USING (kode_komoditas)
GROUP BY h.kode_kota, k.nama_kota, h.kode_komoditas, c.nama_komoditas, minggu
ORDER BY h.kode_kota, h.kode_komoditas, minggu
"""

SQL_BULANAN = """
SELECT h.kode_kota, k.nama_kota, h.kode_komoditas, c.nama_komoditas,
       date_trunc('month', h.tanggal)::date AS bulan,
       ROUND(AVG(h.harga)) AS rata
FROM harga_harian h
JOIN kota k      USING (kode_kota)
JOIN komoditas c USING (kode_komoditas)
GROUP BY h.kode_kota, k.nama_kota, h.kode_komoditas, c.nama_komoditas, bulan
ORDER BY h.kode_kota, h.kode_komoditas, bulan
"""

SQL_VARIASI = """
SELECT c.nama_komoditas, h.kode_kota,
       ROUND(AVG(h.harga)) AS rata, ROUND(STDDEV_SAMP(h.harga)) AS simpangan,
       ROUND(STDDEV_SAMP(h.harga) / NULLIF(AVG(h.harga), 0) * 100, 1) AS cv_persen
FROM harga_harian h
JOIN komoditas c USING (kode_komoditas)
GROUP BY c.nama_komoditas, h.kode_kota
ORDER BY cv_persen DESC
"""


# ---------------------------------------------------------------- fungsi murni (mudah diuji)
def hitung_lonjakan(df_mingguan, kode_komoditas, ambang, toleransi_titik_rendah=0.10):
    """
    Minggu dengan kenaikan rata-rata mingguan > ambang (%), per kota.
    Kolom 'jenis':
      - 'pemulihan'      : harga minggu sebelumnya sudah >10% di bawah rata-rata 7 minggu
                           sebelumnya (naik dari titik rendah, bukan lonjakan murni)
      - 'lonjakan'       : selain itu
      - 'tanpa_baseline' : data sebelumnya belum cukup (kurang dari 3 minggu)
    """
    d = df_mingguan[df_mingguan["kode_komoditas"] == kode_komoditas].copy()
    d["rata"] = d["rata"].astype(float)
    d["minggu"] = pd.to_datetime(d["minggu"])
    d = d.sort_values(["kode_kota", "minggu"])
    g = d.groupby("kode_kota")["rata"]
    d["rata_sebelumnya"] = g.shift(1)
    d["pct_naik"] = (d["rata"] / d["rata_sebelumnya"] - 1) * 100
    d["baseline"] = g.transform(lambda x: x.rolling(7, min_periods=3).mean().shift(2))

    def tentukan(r):
        if pd.isna(r.baseline):
            return "tanpa_baseline"
        return "pemulihan" if r.rata_sebelumnya < (1 - toleransi_titik_rendah) * r.baseline else "lonjakan"

    d["jenis"] = [tentukan(r) for r in d.itertuples()]
    return d[d["pct_naik"] > ambang].reset_index(drop=True)


def cocokkan_berita(lonjakan, berita):
    """Hubungkan tiap lonjakan dengan berita pada kota yang sama (atau SUMUT/NASIONAL) dalam jendela tanggal."""
    baris = []
    for r in lonjakan.itertuples():
        awal = r.minggu - pd.Timedelta(days=HARI_SEBELUM)
        akhir = r.minggu + pd.Timedelta(days=HARI_SESUDAH)
        lokal, umum = [], []
        for b in berita:
            tgl = pd.Timestamp(b["tanggal"])
            if not (awal <= tgl <= akhir):
                continue
            kode = set(b.get("kode_kota", []))
            if r.kode_kota in kode:
                lokal.append(b)
            elif kode & {"SUMUT", "NASIONAL"}:
                umum.append(b)
        semua = lokal + umum
        baris.append({
            "kode_kota": r.kode_kota,
            "minggu": r.minggu.date(),
            "rata_harga": round(r.rata),
            "pct_naik": round(r.pct_naik, 1),
            "jenis": r.jenis,
            "berita_lokal": len(lokal),
            "berita_sumut_nasional": len(umum),
            "judul": " | ".join(b["judul"][:70] for b in semua),
            "penyebab": ", ".join(sorted({p for b in semua for p in b.get("penyebab", [])})),
        })
    return pd.DataFrame(baris)


def keserempakan(lonjakan, jumlah_kota):
    """Berapa minggu lonjakan yang terjadi di >=2 kota dan di semua kota sekaligus."""
    per_minggu = lonjakan.groupby("minggu")["kode_kota"].nunique()
    return {
        "minggu_berbeda": int(len(per_minggu)),
        "serempak_2_kota_atau_lebih": int((per_minggu >= 2).sum()),
        "serempak_semua_kota": int((per_minggu == jumlah_kota).sum()),
    }


def tabel_kepekaan(df_mingguan, kode_komoditas, berita, daftar_ambang=(10, 15, 20, 25)):
    """Uji kepekaan: apakah kesimpulan berubah bila ambang lonjakan diganti?"""
    jumlah_kota = df_mingguan["kode_kota"].nunique()
    baris = []
    for a in daftar_ambang:
        lon = hitung_lonjakan(df_mingguan, kode_komoditas, a)
        if lon.empty:
            baris.append({"ambang_persen": a, "minggu_lonjakan": 0})
            continue
        hub = cocokkan_berita(lon, berita)
        ada = (hub["berita_lokal"] + hub["berita_sumut_nasional"]) > 0
        ks = keserempakan(lon, jumlah_kota)
        baris.append({
            "ambang_persen": a,
            "minggu_lonjakan": len(lon),
            "yang_pemulihan": int((lon["jenis"] == "pemulihan").sum()),
            "dengan_berita": int(ada.sum()),
            "persen_dengan_berita": round(ada.mean() * 100, 1),
            "minggu_berbeda": ks["minggu_berbeda"],
            "serempak_2_kota_atau_lebih": ks["serempak_2_kota_atau_lebih"],
            "serempak_semua_kota": ks["serempak_semua_kota"],
        })
    return pd.DataFrame(baris)


# ---------------------------------------------------------------- grafik
def grafik_tren_bulanan(df_bulanan, kode_komoditas, path):
    d = df_bulanan[df_bulanan["kode_komoditas"] == kode_komoditas].copy()
    d["bulan"] = pd.to_datetime(d["bulan"])
    d["rata"] = d["rata"].astype(float)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for nama, g in d.groupby("nama_kota"):
        ax.plot(g["bulan"], g["rata"], marker="o", label=nama)
    ax.set_title("Rata-rata bulanan harga cabai merah keriting per kota, 2026")
    ax.set_ylabel("Harga (Rp/kg)")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def grafik_lonjakan_berita(df_mingguan, kode_komoditas, lonjakan, berita, path):
    d = df_mingguan[df_mingguan["kode_komoditas"] == kode_komoditas].copy()
    d["minggu"] = pd.to_datetime(d["minggu"])
    d["rata"] = d["rata"].astype(float)
    fig, ax = plt.subplots(figsize=(10, 5))
    for nama, g in d.groupby("nama_kota"):
        ax.plot(g["minggu"], g["rata"], label=nama)
    ax.scatter(lonjakan["minggu"], lonjakan["rata"], color="red", zorder=5, label="Minggu lonjakan (>15%)")
    for b in berita:
        ax.axvline(pd.Timestamp(b["tanggal"]), color="grey", alpha=0.25, linewidth=1)
    ax.set_title("Harga cabai merah mingguan, minggu lonjakan, dan tanggal berita (garis abu-abu)")
    ax.set_ylabel("Harga (Rp/kg)")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def grafik_keserempakan(lonjakan, hub, path):
    """Garis waktu minggu lonjakan per kota. Warna = jenis, lingkaran hitam = ada berita pendukung."""
    kota = sorted(lonjakan["kode_kota"].unique())
    warna = {"lonjakan": "#c0392b", "pemulihan": "#e6a817", "tanpa_baseline": "#7f8c8d"}
    ada = {(r.kode_kota, pd.Timestamp(r.minggu)): (r.berita_lokal + r.berita_sumut_nasional) > 0 for r in hub.itertuples()}
    fig, ax = plt.subplots(figsize=(10, 3.8))
    for jenis, g in lonjakan.groupby("jenis"):
        y = [kota.index(k) for k in g["kode_kota"]]
        ax.scatter(g["minggu"], y, s=90, color=warna.get(jenis, "grey"), label=jenis, zorder=3)
    for r in lonjakan.itertuples():
        if ada.get((r.kode_kota, r.minggu)):
            ax.scatter([r.minggu], [kota.index(r.kode_kota)], s=260, facecolors="none", edgecolors="black", linewidths=1.5, zorder=4)
    ax.scatter([], [], s=140, facecolors="none", edgecolors="black", label="ada berita pendukung")
    ax.set_yticks(range(len(kota)))
    ax.set_yticklabels(kota)
    ax.set_title("Minggu lonjakan harga cabai merah per kota (serempak = titik sejajar vertikal)")
    ax.grid(alpha=0.3)
    ax.legend(loc="upper left", fontsize=8)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def grafik_variasi(df_variasi, path):
    d = df_variasi.copy()
    d["cv_persen"] = d["cv_persen"].astype(float)
    rata = d.groupby("nama_komoditas")["cv_persen"].mean().sort_values()
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(rata.index, rata.values, color="#c0392b")
    for i, v in enumerate(rata.values):
        ax.text(v, i, f" {v:.1f}%", va="center")
    ax.set_title("Komoditas paling fluktuatif (koefisien variasi rata-rata antar kota)")
    ax.set_xlabel("Koefisien variasi (%)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def grafik_penyebab(berita, path):
    hitung = {}
    for b in berita:
        for p in b.get("penyebab", []):
            hitung[p] = hitung.get(p, 0) + 1
    s = pd.Series(hitung).sort_values().tail(10)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.barh(s.index, s.values, color="#2c7fb8")
    ax.set_title("Penyebab kenaikan harga yang paling sering muncul di berita (MongoDB)")
    ax.set_xlabel("Jumlah berita")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------- akses database
def query_df(conn, sql):
    with conn.cursor() as cur:
        cur.execute(sql)
        kolom = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=kolom)


def main():
    import psycopg
    from pymongo import MongoClient

    url_pg, url_mongo = os.getenv("DATABASE_URL"), os.getenv("MONGO_URL")
    if not url_pg or not url_mongo:
        raise SystemExit("DATABASE_URL dan MONGO_URL harus diatur dulu (lihat petunjuk di atas file).")
    OUT.mkdir(exist_ok=True)

    print("1) PostgreSQL: agregasi harga ...")
    with psycopg.connect(url_pg) as conn:
        df_w = query_df(conn, SQL_MINGGUAN)
        df_m = query_df(conn, SQL_BULANAN)
        df_v = query_df(conn, SQL_VARIASI)
    print(f"   mingguan: {len(df_w)} baris | bulanan: {len(df_m)} baris | variasi: {len(df_v)} baris")

    print("2) Pandas: deteksi lonjakan ...")
    lonjakan = hitung_lonjakan(df_w, KOMODITAS_FOKUS, AMBANG_LONJAKAN)
    print(f"   minggu lonjakan (> {AMBANG_LONJAKAN:.0f}%): {len(lonjakan)}")

    print("3) MongoDB: ambil berita ...")
    kol = MongoClient(url_mongo)[DB_MONGO][KOLEKSI]
    berita = list(kol.find({"komoditas": NAMA_FOKUS}, {"_id": 0}))
    print(f"   berita tentang '{NAMA_FOKUS}': {len(berita)}")

    print("4) Gabungkan lonjakan dengan berita ...")
    hub = cocokkan_berita(lonjakan, berita)
    hub.to_csv(OUT / "hubungan_lonjakan_berita.csv", index=False, encoding="utf-8")
    df_v.to_csv(OUT / "variasi_harga.csv", index=False, encoding="utf-8")

    kepekaan = tabel_kepekaan(df_w, KOMODITAS_FOKUS, berita)
    kepekaan.to_csv(OUT / "tabel_kepekaan.csv", index=False, encoding="utf-8")

    print("5) Membuat grafik ...")
    grafik_tren_bulanan(df_m, KOMODITAS_FOKUS, OUT / "1_tren_bulanan_cabai.png")
    grafik_lonjakan_berita(df_w, KOMODITAS_FOKUS, lonjakan, berita, OUT / "2_lonjakan_dan_berita.png")
    grafik_variasi(df_v, OUT / "3_komoditas_fluktuatif.png")
    grafik_penyebab(list(kol.find({}, {"_id": 0})), OUT / "4_penyebab_di_berita.png")
    grafik_keserempakan(lonjakan, hub, OUT / "5_keserempakan_lonjakan.png")

    print("\n=== RINGKASAN HASIL ===")
    if len(hub):
        print(hub[["kode_kota", "minggu", "pct_naik", "jenis", "berita_lokal", "berita_sumut_nasional"]].to_string(index=False))
        tanpa = int(((hub["berita_lokal"] + hub["berita_sumut_nasional"]) == 0).sum())
        print(f"\nLonjakan dengan berita pendukung: {len(hub) - tanpa} dari {len(hub)}")
        print("Jenis lonjakan:", hub["jenis"].value_counts().to_dict())
        ks = keserempakan(lonjakan, df_w["kode_kota"].nunique())
        print(f"Keserempakan antar kota: {ks}")
        print("\nUji kepekaan ambang lonjakan:")
        print(kepekaan.to_string(index=False))
    print("\nKomoditas paling fluktuatif (CV rata-rata):")
    print(df_v.assign(cv_persen=df_v["cv_persen"].astype(float)).groupby("nama_komoditas")["cv_persen"].mean().round(1).sort_values(ascending=False).to_string())
    print(f"\nFile tersimpan di folder: {OUT.resolve()}")


if __name__ == "__main__":
    main()