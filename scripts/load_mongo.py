"""
LOAD berita harga ke MongoDB Atlas.
Jalankan dari folder proyek_etl:
    python scripts/load_mongo.py
Prasyarat:
    pip install pymongo
    export MONGO_URL=...   (connection string Atlas; pakai cara read -s seperti di Supabase)
"""
import json
import os
from datetime import datetime
from pathlib import Path

SUMBER = Path("data_raw/berita/berita_harga.json")
DB_NAME = "harga_pangan_sumut"
KOLEKSI = "berita_harga"
WAJIB = ["judul", "sumber", "url", "tanggal", "kota", "komoditas", "penyebab", "ringkasan"]

# kata kunci nama kota -> kode_kota (sama dengan kode di PostgreSQL)
KODE_KOTA = [("medan", "MDN"), ("siantar", "PMS"), ("sidempuan", "PSP")]


def ke_kode_kota(nama):
    n = nama.lower()
    if "nasional" in n:
        return "NASIONAL"  # berita tingkat nasional (bukan khusus satu kota)
    for kunci, kode in KODE_KOTA:
        if kunci in n:
            return kode
    return "SUMUT"  # berita tingkat provinsi / kota lain


def siapkan_dokumen(data):
    """Validasi + transform. Mengembalikan (dokumen_valid, daftar_masalah)."""
    valid, masalah = [], []
    for i, d in enumerate(data, start=1):
        if str(d.get("judul", "")).startswith("[CONTOH"):
            continue  # lewati baris contoh dari template
        kosong = [k for k in WAJIB if not d.get(k)]
        if kosong:
            masalah.append(f"#{i} '{str(d.get('judul', ''))[:40]}': field kosong {kosong}")
            continue
        try:
            tgl = datetime.strptime(d["tanggal"], "%Y-%m-%d")
        except ValueError:
            masalah.append(f"#{i} '{d['judul'][:40]}': tanggal harus YYYY-MM-DD, ditemukan '{d['tanggal']}'")
            continue
        doc = dict(d)
        doc["tanggal"] = tgl
        for k in ("kota", "komoditas", "penyebab"):
            if isinstance(doc[k], str):
                doc[k] = [doc[k]]
        doc["kode_kota"] = sorted({ke_kode_kota(k) for k in doc["kota"]})
        doc["komoditas"] = [x.strip().lower() for x in doc["komoditas"]]
        doc["penyebab"] = [x.strip().lower() for x in doc["penyebab"]]
        valid.append(doc)
    return valid, masalah


def main():
    from pymongo import ASCENDING, TEXT, UpdateOne, MongoClient

    url = os.getenv("MONGO_URL")
    if not url:
        raise SystemExit("MONGO_URL belum diatur. Lihat petunjuk di bagian atas file.")
    if not SUMBER.exists():
        raise SystemExit(f"File tidak ditemukan: {SUMBER}")

    data = json.loads(SUMBER.read_text(encoding="utf-8"))
    valid, masalah = siapkan_dokumen(data)
    print(f"Dokumen di file: {len(data)} | valid: {len(valid)} | bermasalah: {len(masalah)}")
    for m in masalah:
        print("  !", m)
    if not valid:
        raise SystemExit("Tidak ada dokumen valid untuk dimuat.")

    client = MongoClient(url)
    kol = client[DB_NAME][KOLEKSI]

    # index unik pada url dibuat dulu supaya upsert tidak menghasilkan duplikat
    kol.create_index([("url", ASCENDING)], unique=True, name="uq_url")
    hasil = kol.bulk_write(
        [UpdateOne({"url": d["url"]}, {"$set": d}, upsert=True) for d in valid]
    )
    print(f"Dimasukkan baru: {hasil.upserted_count} | diperbarui: {hasil.modified_count}")

    # sinkronisasi: file JSON adalah sumber kebenaran, dokumen lama yang sudah tidak ada di file dihapus
    hapus = kol.delete_many({"url": {"$nin": [d["url"] for d in valid]}})
    print(f"Dokumen lama dihapus (tidak ada di file): {hapus.deleted_count}")

    kol.create_index([("tanggal", ASCENDING)], name="idx_tanggal")
    kol.create_index([("kode_kota", ASCENDING), ("tanggal", ASCENDING)], name="idx_kota_tanggal")
    kol.create_index([("komoditas", ASCENDING)], name="idx_komoditas")
    kol.create_index([("judul", TEXT), ("ringkasan", TEXT)], name="txt_judul_ringkasan",
                     default_language="none")

    print("\n=== VALIDASI LOAD MONGODB ===")
    print(f"Dokumen valid di file     : {len(valid)}")
    print(f"Dokumen di koleksi        : {kol.count_documents({})}")
    print("Per kode_kota:")
    per_kota = {}
    for r in kol.aggregate([{"$unwind": "$kode_kota"}, {"$group": {"_id": "$kode_kota", "n": {"$sum": 1}}}, {"$sort": {"_id": 1}}]):
        per_kota[r["_id"]] = r["n"]
        print(f"  {r['_id']}: {r['n']}")
    lokal = [per_kota.get(k, 0) for k in ("MDN", "PMS", "PSP")]
    print("Berita lokal per kota seimbang:", "YA" if len(set(lokal)) == 1 else f"TIDAK {lokal}")
    print("Penyebab terbanyak:")
    for r in kol.aggregate([{"$unwind": "$penyebab"}, {"$group": {"_id": "$penyebab", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}, {"$limit": 8}]):
        print(f"  {r['_id']}: {r['n']}")
    print("Index:", [i["name"] for i in kol.list_indexes()])


if __name__ == "__main__":
    main()