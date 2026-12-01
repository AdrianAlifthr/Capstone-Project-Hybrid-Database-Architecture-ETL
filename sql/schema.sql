
CREATE TABLE IF NOT EXISTS kota (
    kode_kota  VARCHAR(5)  PRIMARY KEY,
    nama_kota  VARCHAR(60) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS komoditas (
    kode_komoditas VARCHAR(10) PRIMARY KEY,
    nama_komoditas VARCHAR(80) NOT NULL UNIQUE,
    satuan         VARCHAR(10) NOT NULL DEFAULT 'kg'
);

CREATE TABLE IF NOT EXISTS harga_harian (
    id             BIGSERIAL   PRIMARY KEY,
    tanggal        DATE        NOT NULL,
    kode_kota      VARCHAR(5)  NOT NULL REFERENCES kota(kode_kota),
    kode_komoditas VARCHAR(10) NOT NULL REFERENCES komoditas(kode_komoditas),
    harga          INTEGER     CHECK (harga > 0),   -- rupiah per satuan
    CONSTRAINT uq_harga UNIQUE (tanggal, kode_kota, kode_komoditas)
);

CREATE INDEX IF NOT EXISTS idx_harga_tanggal   ON harga_harian (tanggal);
CREATE INDEX IF NOT EXISTS idx_harga_kota_kom  ON harga_harian (kode_kota, kode_komoditas);
