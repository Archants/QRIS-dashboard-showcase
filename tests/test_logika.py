"""Uji logika.py. Jalankan dari folder qris_showcase:   python -m pytest"""
import io
import time
from pathlib import Path

import pandas as pd
import pytest

import logika as lg

CONTOH = Path(__file__).parent.parent / "contoh_data"
SEMUA = {**lg.PROFIL_BAWAAN}


def baca_contoh(nama, profil=SEMUA, **opsi):
    return lg.baca_laporan((CONTOH / nama).read_bytes(), nama, profil, **opsi)


def profil_format_lain():
    return {"Format Lain": lg.buat_profil(
        "Tanggal Transaksi", "Nominal Transaksi", "Status Transaksi", "ID Transaksi",
        "%d/%m/%Y %H:%M:%S", ".", ",", ["Berhasil"], 0)}


def tabel_kecil(id_, status=None, nominal="1000"):
    """Tabel teks mini untuk menguji aturan ID."""
    return pd.DataFrame({
        "waktu": ["01/11/2026 08:00:00"] * len(id_),
        "nominal": [nominal] * len(id_),
        "status": status or ["OK"] * len(id_),
        "id": id_,
    }, index=pd.Index(range(2, 2 + len(id_)), name="baris_file"), dtype=str)


PROFIL_KECIL = lg.buat_profil("waktu", "nominal", "status", "id", "%d/%m/%Y %H:%M:%S",
                              "", ".", ["OK"], 0)


# ---------------------------------------------------------------- (i) ID kosong
def test_id_kosong_tidak_dianggap_duplikat_dan_tetap_dihitung():
    data = lg.terapkan_profil(tabel_kecil(["A1", "", "", "B2", ""]), PROFIL_KECIL)
    p = lg.periksa(data)
    assert p["id_kosong"] == 3          # jumlahnya dikembalikan untuk peringatan
    assert p["id_ganda"] == 0           # kosong bukan duplikat
    assert len(lg.baris_dihitung(data)) == 5      # semua baris tetap dihitung
    assert lg.ringkas_dashboard(data)["total_omzet"] == 5000


def test_id_sama_dihitung_sekali():
    data = lg.terapkan_profil(tabel_kecil(["A1", "A1", "A1", "B2"]), PROFIL_KECIL)
    assert lg.periksa(data)["id_ganda"] == 2
    assert lg.ringkas_dashboard(data)["jumlah_transaksi"] == 2


def test_id_ganda_mempertahankan_yang_sukses():
    # baris GAGAL muncul lebih dulu, tetapi yang dihitung harus baris OK
    data = lg.terapkan_profil(tabel_kecil(["A1", "A1"], status=["GAGAL", "OK"]), PROFIL_KECIL)
    assert lg.ringkas_dashboard(data)["jumlah_transaksi"] == 1
    assert bool(data.loc[2, "id_ganda"]) and not bool(data.loc[3, "id_ganda"])


def test_tanpa_kolom_id_tidak_ada_peringatan_id():
    profil = {**PROFIL_KECIL, "kolom": {**PROFIL_KECIL["kolom"], "id": ""}}
    data = lg.terapkan_profil(tabel_kecil(["A1", "A1"]), profil)
    p = lg.periksa(data)
    assert not p["punya_id"] and p["id_ganda"] == 0 and p["id_kosong"] == 0
    assert len(lg.baris_dihitung(data)) == 2


# ------------------------------------------------------------ (ii) deteksi header
def test_header_di_baris_pertama():
    baris = [["A", "Tanggal", "Status"], ["1", "01/11/2026", "OK"], ["2", "02/11/2026", "OK"]]
    assert lg.deteksi_header(baris) == 0


def test_header_di_bawah_judul_dan_keterangan():
    hasil = baca_contoh("contoh_dengan_judul.csv")
    assert hasil.idx_header == 5        # baris ke-6 di file
    assert list(hasil.tabel.columns) == ["Waktu", "Jumlah (Rp)", "Status Pembayaran", "Kode Referensi"]
    assert hasil.tabel.index[0] == 7    # nomor baris di file untuk baris data pertama


def test_baris_tidak_rata_tidak_membuat_gagal():
    # modul csv menerima baris dengan jumlah kolom berbeda-beda
    teks = "Judul laporan\nPeriode;1 Nov\n\nWaktu;Nominal;Status\n01/11/2026;1000;OK\n"
    baris, pemisah = lg.baca_baris(teks.encode(), "x.csv")
    assert pemisah == ";"
    assert lg.deteksi_header(baris) == 3


def test_header_manual_menimpa_deteksi():
    hasil = baca_contoh("contoh_dengan_judul.csv", header_manual=0)
    assert hasil.idx_header == 0
    with pytest.raises(ValueError):
        baca_contoh("contoh_dengan_judul.csv", header_manual=4)   # baris kosong


def test_deteksi_hanya_melihat_20_baris_teratas_dan_mengembalikan_satu_angka():
    baris = [["catatan panjang"]] * 25 + [["Tanggal", "Nominal", "Status"], ["01/11/2026", "1", "OK"]]
    idx = lg.deteksi_header(baris)
    assert isinstance(idx, int) and 0 <= idx < 20      # header di luar jangkauan: jatuh ke baris pertama berisi


def test_posisi_header_di_profil_dipakai_lebih_dulu():
    teks = "x;y\nWaktu;Nominal;Status\nWaktu;Nominal;Status\n01/11/2026;1000;OK\n"
    baris, _ = lg.baca_baris(teks.encode(), "x.csv")
    profil = {"P": lg.buat_profil("Waktu", "Nominal", "Status", "", "%d/%m/%Y", "", ".", ["OK"], 2)}
    assert lg.deteksi_header(baris, profil) == 2


def test_file_kosong():
    with pytest.raises(ValueError):
        lg.deteksi_header([[], []])


# ----------------------------------------------------------- alur tiga file contoh
def test_contoh_gopay_dikenali_profil_bawaan():
    hasil = baca_contoh("contoh_gopay.csv")
    assert hasil.nama_profil == "GoPay Merchant" and hasil.idx_header == 0
    data = lg.terapkan_profil(hasil.tabel, SEMUA["GoPay Merchant"])
    p = lg.periksa(data)
    assert p["waktu_gagal"] == 0 and p["nominal_gagal"] == 0
    assert p["id_ganda"] == 0 and p["id_kosong"] == 0
    r = lg.ringkas_dashboard(data)
    assert r["total_omzet"] == data.loc[data["sukses"], "nominal"].sum()
    assert r["jumlah_transaksi"] == int(data["sukses"].sum())


def test_contoh_format_lain_belum_dikenal_lalu_dikenal_setelah_profil_dibuat():
    assert baca_contoh("contoh_format_lain.csv").nama_profil is None
    hasil = baca_contoh("contoh_format_lain.csv", profil_format_lain())
    assert hasil.nama_profil == "Format Lain"
    data = lg.terapkan_profil(hasil.tabel, profil_format_lain()["Format Lain"])
    p = lg.periksa(data)
    assert p["waktu_gagal"] == 0 and p["nominal_gagal"] == 0
    assert p["id_kosong"] == 2          # dua ID kosong sengaja dimasukkan
    assert p["id_ganda"] == 3           # tiga baris ganda sengaja dimasukkan
    dihitung = lg.baris_dihitung(data)
    assert dihitung["id_kosong"].sum() == data.loc[data["sukses"], "id_kosong"].sum()  # kosong tetap dihitung


def test_contoh_dengan_judul_bisa_dipetakan():
    hasil = baca_contoh("contoh_dengan_judul.csv")
    assert hasil.nama_profil is None
    t = hasil.tabel
    waktu = lg.tebak_format_waktu(t["Waktu"])
    assert lg.PILIHAN_FORMAT_WAKTU[waktu] == "%d-%m-%Y %H:%M"
    ribuan, desimal = lg.tebak_format_angka(t["Jumlah (Rp)"])
    assert (ribuan, desimal) == (",", ".")
    profil = lg.buat_profil("Waktu", "Jumlah (Rp)", "Status Pembayaran", "Kode Referensi",
                            lg.PILIHAN_FORMAT_WAKTU[waktu], ribuan, desimal, ["Paid"], hasil.idx_header)
    data = lg.terapkan_profil(t, profil)
    p = lg.periksa(data)
    assert p["waktu_gagal"] == 0 and p["nominal_gagal"] == 0
    r = lg.ringkas_dashboard(data)
    assert r["total_omzet"] > 0 and r["transaksi_per_jam"] is not None
    assert len(r["transaksi_per_jam"]) == 24


# ------------------------------------------------------------------- angka dan tanggal
@pytest.mark.parametrize("teks,ribuan,desimal,harapan", [
    ("43.500,00", ".", ",", 43500.0),
    ("43,500.00", ",", ".", 43500.0),
    ("Rp 12.000", ".", ",", 12000.0),
    ("Rp12,000", ",", ".", 12000.0),
    ("43500.50", "", ".", 43500.5),
    ("43500,5", "", ",", 43500.5),
    ("IDR 43.500", ".", ",", 43500.0),
    ("idr43,500.00", ",", ".", 43500.0),
])
def test_ubah_angka(teks, ribuan, desimal, harapan):
    assert lg.ubah_angka(pd.Series([teks]), ribuan, desimal).iloc[0] == harapan


def test_angka_tidak_terbaca_jadi_nan():
    assert pd.isna(lg.ubah_angka(pd.Series(["abc"]), ".", ",").iloc[0])


@pytest.mark.parametrize("contoh,harapan", [
    (["43.500,00", "1.250.000,50"], (".", ",")),
    (["43,500.00", "1,250,000.5"], (",", ".")),
    (["12.000", "25.000"], (".", ",")),           # tepat 3 angka sesudah titik: ribuan
    (["43500.50", "12000.5"], ("", ".")),
    (["12000", "25000"], ("", ".")),               # tanpa petunjuk: bilangan bulat
    (["IDR 12.000", "IDR 1.250.000"], (".", ",")),
])
def test_tebak_format_angka(contoh, harapan):
    assert lg.tebak_format_angka(contoh) == harapan


def test_tebak_format_waktu_gopay_dan_bulan_hari():
    assert lg.PILIHAN_FORMAT_WAKTU[lg.tebak_format_waktu(["05 Dec 2026 - 14:11:56"])] == "%d %b %Y - %H:%M:%S"
    assert lg.PILIHAN_FORMAT_WAKTU[lg.tebak_format_waktu(["12/25/2026 14:11:56"])] == "%m/%d/%Y %H:%M:%S"


@pytest.mark.parametrize("teks,kode,harapan", [
    ("05 Des 2026 - 14:11:56", "%d %b %Y - %H:%M:%S", "2026-12-05 14:11:56"),
    ("17 Agu 2026 - 08:00:00", "%d %b %Y - %H:%M:%S", "2026-08-17 08:00:00"),
    ("01 MEI 2026 14:11:56", "%d %b %Y %H:%M:%S", "2026-05-01 14:11:56"),
    ("05 Okt 2026 09:30:00", "%d %b %Y %H:%M:%S", "2026-10-05 09:30:00"),
    ("05 Desember 2026 14:11", "%d %B %Y %H:%M", "2026-12-05 14:11:00"),
    ("17 Agustus 2026", "%d %B %Y", "2026-08-17 00:00:00"),
    ("05 Dec 2026 - 14:11:56", "%d %b %Y - %H:%M:%S", "2026-12-05 14:11:56"),  # Inggris tetap bisa
])
def test_nama_bulan_indonesia_terbaca(teks, kode, harapan):
    assert lg.baca_waktu(pd.Series([teks], dtype=str), kode).iloc[0] == pd.Timestamp(harapan)


def test_tebak_format_waktu_bulan_indonesia():
    assert lg.PILIHAN_FORMAT_WAKTU[lg.tebak_format_waktu(["05 Des 2026 - 14:11:56"])] == "%d %b %Y - %H:%M:%S"
    assert lg.PILIHAN_FORMAT_WAKTU[lg.tebak_format_waktu(["17 Agustus 2026"])] == "%d %B %Y"


def test_format_tanggal_kosong_ditolak():
    with pytest.raises(ValueError):
        lg.terapkan_profil(tabel_kecil(["A"]), {**PROFIL_KECIL, "format_waktu": ""})


def test_kolom_tidak_ada_pesan_jelas():
    profil = {**PROFIL_KECIL, "kolom": {**PROFIL_KECIL["kolom"], "nominal": "Tidak Ada"}}
    with pytest.raises(ValueError, match="Tidak Ada"):
        lg.terapkan_profil(tabel_kecil(["A"]), profil)


def test_status_dibandingkan_tanpa_beda_huruf():
    data = lg.terapkan_profil(tabel_kecil(["A", "B"], status=["ok", " OK "]), PROFIL_KECIL)
    assert data["sukses"].all()


# ------------------------------------------------------------------------ dashboard
def test_dashboard_omzet_per_hari_mengisi_hari_kosong_dan_jam():
    t = pd.DataFrame({"waktu": ["01/11/2026 08:00:00", "03/11/2026 17:30:00", "03/11/2026 17:45:00"],
                      "nominal": ["1000", "2000", "3000"], "status": ["OK"] * 3, "id": ["a", "b", "c"]},
                     index=pd.Index([2, 3, 4], name="baris_file"), dtype=str)
    r = lg.ringkas_dashboard(lg.terapkan_profil(t, PROFIL_KECIL))
    assert r["total_omzet"] == 6000 and r["jumlah_transaksi"] == 3 and r["rata_rata"] == 2000
    assert list(r["omzet_per_hari"].values) == [1000, 0, 5000]     # 2 Nov tidak ada transaksi: 0
    assert r["transaksi_per_jam"][8] == 1 and r["transaksi_per_jam"][17] == 2


def test_dashboard_tanpa_jam_dan_tanpa_transaksi():
    profil = {**PROFIL_KECIL, "format_waktu": "%d/%m/%Y"}
    t = tabel_kecil(["a"]).assign(waktu="01/11/2026")
    assert lg.ringkas_dashboard(lg.terapkan_profil(t, profil))["transaksi_per_jam"] is None
    kosong = lg.terapkan_profil(tabel_kecil(["a"], status=["GAGAL"]), PROFIL_KECIL)
    assert lg.ringkas_dashboard(kosong) is None


def test_ringkas_status_dan_baris_gagal_baca():
    t = tabel_kecil(["a", "b", "c"], status=["OK", "OK", "GAGAL"])
    t.loc[3, "waktu"] = "bukan tanggal"
    data = lg.terapkan_profil(t, PROFIL_KECIL)
    s = lg.ringkas_status(data).set_index("status")
    assert s.loc["OK", "jumlah baris"] == 2 and s.loc["OK", "dihitung sebagai omzet?"] == "ya"
    assert s.loc["GAGAL", "dihitung sebagai omzet?"] == "TIDAK"
    assert list(lg.baris_gagal_baca(data, t).index) == [3]
    assert len(lg.baris_dihitung(data)) == 1       # baris dengan tanggal gagal baca tidak dihitung


def test_format_rupiah():
    assert lg.format_rupiah(1234567.4) == "Rp1.234.567"


# ------------------------------------------------------------------ unduhan Excel
def test_alasan_tidak_dihitung():
    t = tabel_kecil(["A", "A", "B", "C"], status=["OK", "OK", "GAGAL", "OK"])
    t.loc[5, "waktu"] = "bukan tanggal"
    alasan = lg.alasan_tidak_dihitung(lg.terapkan_profil(t, PROFIL_KECIL))
    assert list(alasan) == ["", "ID ganda", "status tidak dihitung", "tanggal gagal dibaca"]


def test_excel_hasil_memuat_semua_baris_dan_total_yang_sama():
    hasil = baca_contoh("contoh_gopay.csv")
    data = lg.terapkan_profil(hasil.tabel, lg.PROFIL_BAWAAN["GoPay Merchant"])
    lembar = pd.read_excel(io.BytesIO(lg.buat_excel_hasil(data)), sheet_name=None)
    assert list(lembar) == ["Ringkasan", "Omzet per hari", "Transaksi", "Status"]
    assert len(lembar["Transaksi"]) == len(data)                     # tidak ada baris yang hilang
    dihitung = lembar["Transaksi"][lembar["Transaksi"]["dihitung?"] == "ya"]
    total = lg.ringkas_dashboard(data)["total_omzet"]
    assert dihitung["nominal"].sum() == total
    assert lembar["Omzet per hari"]["omzet"].sum() == total
    assert lembar["Ringkasan"].iloc[0, 1] == total


def test_excel_hasil_tanpa_transaksi_sukses():
    data = lg.terapkan_profil(tabel_kecil(["A"], status=["GAGAL"]), PROFIL_KECIL)
    lembar = pd.read_excel(io.BytesIO(lg.buat_excel_hasil(data)), sheet_name=None)
    assert len(lembar["Transaksi"]) == 1 and lembar["Omzet per hari"].empty


# ------------------------------------------------------------------------- Excel
def test_baca_excel_dengan_judul_dan_tanggal_sungguhan():
    from datetime import datetime
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["Laporan Bulanan"])
    ws.append([])
    ws.append(["Waktu", "Jumlah", "Status", "ID"])
    ws.append([datetime(2026, 11, 3, 9, 15), 12000.0, "Paid", "X1"])
    ws.append([datetime(2026, 11, 4, 10, 0), 8000, "Failed", "X2"])
    buf = io.BytesIO()
    wb.save(buf)
    hasil = lg.baca_laporan(buf.getvalue(), "laporan.xlsx", SEMUA)
    assert hasil.idx_header == 2 and hasil.pemisah is None
    assert hasil.tabel.iloc[0].tolist() == ["2026-11-03 09:15:00", "12000", "Paid", "X1"]
    profil = lg.buat_profil("Waktu", "Jumlah", "Status", "ID", "%Y-%m-%d %H:%M:%S", "", ".", ["Paid"], 2)
    data = lg.terapkan_profil(hasil.tabel, profil)
    assert lg.ringkas_dashboard(data)["total_omzet"] == 12000


# ----------------------------------------------------------------- profil.json
def test_profil_bolak_balik_json():
    asal = profil_format_lain()
    muat = lg.profil_dari_json(lg.profil_ke_json(asal), nama_terlarang=lg.PROFIL_BAWAAN)
    assert muat == asal


@pytest.mark.parametrize("isi", [
    "bukan json", "[]", "{}", '{"A": 1}', '{"A": {"kolom": {}}}',
    '{"A": {"kolom": {"waktu": "a", "nominal": "b", "status": "c"}}}',          # format tanggal kosong
    '{"A": {"kolom": {"waktu": "a", "nominal": "b", "status": "c"}, "format_waktu": "%Y", "baris_header": -1}}',
    '{"GoPay Merchant": {"kolom": {"waktu": "a", "nominal": "b", "status": "c"}, "format_waktu": "%Y"}}',
])
def test_profil_json_rusak_ditolak(isi):
    with pytest.raises(ValueError):
        lg.profil_dari_json(isi, nama_terlarang=lg.PROFIL_BAWAAN)


def test_profil_json_tidak_menyalin_bagian_asing():
    isi = ('{"A": {"kolom": {"waktu": "a", "nominal": "b", "status": "c", "x": "y"}, '
           '"format_waktu": "%Y", "rahasia": "jangan"}}')
    hasil = lg.profil_dari_json(isi)["A"]
    assert "rahasia" not in hasil and "x" not in hasil["kolom"]


def test_profil_json_terlalu_bersarang_ditolak():
    with pytest.raises(ValueError):
        lg.profil_dari_json("[" * 50_000 + "]" * 50_000)


# ------------------------------------------------------------------- keamanan
def test_sel_sangat_panjang_tidak_membuat_pencarian_header_macet():
    baris = [["1" * 100_000 + "x", "a"]]
    mulai = time.perf_counter()
    lg.skor_baris_header(baris, 0)
    assert time.perf_counter() - mulai < 2       # tanpa pemotongan sel: lebih dari 1 menit


def test_teks_berawalan_sama_dengan_tidak_jadi_rumus_di_excel():
    from openpyxl import load_workbook

    data = lg.terapkan_profil(tabel_kecil(["=1+1"], status=["=2+2"]), PROFIL_KECIL)
    buku = load_workbook(io.BytesIO(lg.buat_excel_hasil(data)))
    sel = [c for lembar in buku.worksheets for baris in lembar.iter_rows() for c in baris]
    assert not [c for c in sel if c.data_type == "f"]
    assert {"=1+1", "=2+2"} <= {c.value for c in sel}      # isinya tetap utuh


def test_karakter_tersembunyi_tidak_menggagalkan_excel():
    from openpyxl import load_workbook

    data = lg.terapkan_profil(tabel_kecil(["A\x011"], status=["O\x02K"]), PROFIL_KECIL)
    buku = load_workbook(io.BytesIO(lg.buat_excel_hasil(data)))
    assert [c.value for c in buku["Transaksi"][2]][3:5] == ["OK", "A1"]
    assert buku["Status"]["A2"].value == "OK"


def test_profil_json_terlalu_besar_ditolak():
    with pytest.raises(ValueError):
        lg.profil_dari_json(" " * 200_000)
