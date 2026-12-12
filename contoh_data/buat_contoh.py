"""Membuat tiga file contoh KARANGAN untuk showcase (bukan transaksi asli).

Jalankan dari folder qris_showcase:   python contoh_data/buat_contoh.py

  1. contoh_gopay.csv         kolom dan gaya penulisan meniru laporan GoPay Merchant
                              (hanya bentuknya; seluruh isinya karangan)
  2. contoh_format_lain.csv   format lain: titik-koma, tanggal 01/11/2026 08:04:52,
                              angka 50.000,00; memuat 2 ID kosong dan 3 ID ganda
  3. contoh_dengan_judul.csv  ada judul dan keterangan di atas tabel, tanggal
                              03-11-2026 09:15, angka 12,000.00, status Paid/Failed

Isinya selalu sama karena memakai SEED tetap.
"""
import csv
import random
import string
from datetime import datetime, timedelta
from pathlib import Path

# ===== PENGATURAN (silakan ubah) =====
TANGGAL_MULAI = datetime(2026, 11, 1)
JUMLAH_HARI = 21
TRANSAKSI_PER_HARI = (8, 25)
JAM_BUKA, JAM_TUTUP = 8, 21
PILIHAN_NOMINAL = [8000, 12000, 15000, 18000, 25000, 32000, 50000]
SEED = 7
FOLDER = Path(__file__).parent
# =====================================

random.seed(SEED)


def acak_kode(n):
    return "".join(random.choices(string.ascii_letters + string.digits, k=n))


def buat_waktu():
    semua = []
    for hari in range(JUMLAH_HARI):
        tanggal = TANGGAL_MULAI + timedelta(days=hari)
        for _ in range(random.randint(*TRANSAKSI_PER_HARI)):
            # jam sibuk (siang dan sore) diberi bobot lebih supaya grafik per jam menarik
            jam = random.choices(range(JAM_BUKA, JAM_TUTUP),
                                 weights=[2, 3, 4, 6, 8, 7, 4, 3, 5, 7, 6, 3, 1])[0]
            semua.append(tanggal.replace(hour=jam, minute=random.randint(0, 59),
                                         second=random.randint(0, 59)))
    return sorted(semua)


waktu_semua = buat_waktu()

# ---------- 1. Gaya GoPay Merchant: semua sel diberi tanda kutip ----------
kolom = ["Tipe Pembayaran", "Transaksi Dibuat", "Status Diperbarui", "Status", "No. Transaksi",
         "No. Ref", "Harga", "MDR", "Pengeluaran Promo", "Pendapatan Bersih", "Toko",
         "Merchant ID", "Catatan"]
with open(FOLDER / "contoh_gopay.csv", "w", newline="", encoding="utf-8") as f:
    penulis = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    penulis.writerow(kolom)
    for w in waktu_semua:
        nominal = random.choice(PILIHAN_NOMINAL)
        gagal = random.random() < 0.04
        teks = w.strftime("%d %b %Y - %H:%M:%S")          # contoh: 05 Dec 2026 - 14:11:56
        kode = acak_kode(6)
        penulis.writerow(["QRIS", teks, teks, "GAGAL" if gagal else "SUKSES",
                          f"{random.randint(10, 99)}{w:%Y%m%d%H%M%S}{acak_kode(6)}{kode}ID",
                          f"{kode}ID", nominal, "0.00", 0,
                          f"{0 if gagal else nominal}.00", "TOKO CONTOH", "G000000000", ""])

# ---------- 2. Format lain: titik-koma, angka 43.500,00, tanggal DD/MM/YYYY ----------
baris = []
for i, w in enumerate(waktu_semua, start=1):
    nominal = random.choice(PILIHAN_NOMINAL)
    status = random.choices(["Berhasil", "Gagal", "Menunggu"], weights=[93, 4, 3])[0]
    baris.append([f"TRX-{i:05d}", w.strftime("%d/%m/%Y %H:%M:%S"),
                  f"{nominal:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
                  status, "QRIS"])
# Dua ID kosong (tetap dihitung) dan tiga baris ganda (hanya satu yang dihitung)
for i in random.sample(range(len(baris)), 2):
    baris[i][0] = ""
for i in random.sample(range(len(baris)), 3):
    baris.insert(i + 1, list(baris[i]))
with open(FOLDER / "contoh_format_lain.csv", "w", newline="", encoding="utf-8") as f:
    penulis = csv.writer(f, delimiter=";", lineterminator="\r\n")
    penulis.writerow(["ID Transaksi", "Tanggal Transaksi", "Nominal Transaksi",
                      "Status Transaksi", "Metode Pembayaran"])
    penulis.writerows(baris)

# ---------- 3. Ada judul dan keterangan di atas tabel ----------
akhir = waktu_semua[-1]
with open(FOLDER / "contoh_dengan_judul.csv", "w", newline="", encoding="utf-8") as f:
    penulis = csv.writer(f, lineterminator="\r\n")
    penulis.writerow(["Laporan Transaksi QRIS - Warung Contoh"])
    penulis.writerow([f"Periode: {TANGGAL_MULAI:%d-%m-%Y} s.d. {akhir:%d-%m-%Y}"])
    penulis.writerow(["Toko", "WARUNG CONTOH"])
    penulis.writerow([f"Dicetak pada: {akhir + timedelta(days=1):%d-%m-%Y} 07:30"])
    penulis.writerow([])
    penulis.writerow(["Waktu", "Jumlah (Rp)", "Status Pembayaran", "Kode Referensi"])
    for w in waktu_semua:
        nominal = random.choice(PILIHAN_NOMINAL)
        status = random.choices(["Paid", "Failed", "Pending"], weights=[94, 3, 3])[0]
        penulis.writerow([w.strftime("%d-%m-%Y %H:%M"), f"{nominal:,.2f}", status,
                          "REF-" + acak_kode(8).upper()])

print("Selesai: contoh_gopay.csv, contoh_format_lain.csv, contoh_dengan_judul.csv")
print("Jumlah transaksi dasar per file:", len(waktu_semua))
