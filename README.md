# Pembukuan QRIS dari Laporan Transaksi

Aplikasi web (Streamlit) yang mengubah laporan transaksi QRIS berbentuk CSV atau Excel menjadi ringkasan omzet untuk pedagang kecil.

**Coba langsung:** https://qris-dashboard-showcase.streamlit.app/

Ini versi showcase. Semua data contoh di repo ini karangan.

## Masalah yang diselesaikan
QRIS menyeragamkan kode QR, tetapi laporan transaksi dari tiap penyedia (GoPay, bank, dompet digital lain) berbeda bentuknya. Ada yang memakai koma, ada yang titik koma. Tanggalnya bisa `05 Dec 2026 - 14:11:56` atau `05/12/2026 14:11`, angkanya `43.500,00` atau `43,500.00`, dan kadang ada judul di atas tabel. Aplikasi ini membaca semua bentuk itu dan menghasilkan pembukuan yang sama.

## Cara kerja
1. **Baca file sebagai teks.** Baris di atas tabel yang tidak rata tidak membuat pembacaan gagal.
2. **Cari baris header otomatis.** Setiap baris teratas diberi skor, lalu yang paling mirip judul kolom dipilih. Posisi header juga bisa ditentukan sendiri.
3. **Kenali format** lewat *profil*. Profil GoPay Merchant sudah ada. Format yang belum dikenal dipetakan sekali (kolom waktu, nominal, status, ID, format tanggal dan angka), lalu disimpan sebagai profil supaya file serupa dikenali otomatis.
4. **Bersihkan dan periksa.** Aplikasi mencatat tanggal atau angka yang gagal dibaca, ID transaksi ganda (dihitung sekali), ID kosong (tetap dihitung, dengan peringatan), dan status yang tidak dihitung. Tidak ada baris yang dibuang diam-diam.
5. **Dashboard.** Menampilkan total omzet, jumlah transaksi, rata-rata, omzet per hari, dan transaksi per jam. Hasilnya bisa diunduh sebagai Excel; sheet Transaksi memuat setiap baris beserta alasan bila tidak dihitung.

Nama bulan bahasa Indonesia (`Des`, `Agustus`) dan awalan `Rp`/`IDR` ikut terbaca.

## Menjalankan di komputer sendiri
Butuh Python 3.13.

```bash
pip install -r requirements-dev.txt
streamlit run app.py        # buka aplikasi
python -m pytest            # jalankan uji
```

Data contoh dibuat ulang dengan `python contoh_data/buat_contoh.py`. Hasilnya selalu sama karena seed-nya tetap.

## Struktur
| Berkas | Isi |
|---|---|
| `logika.py` | Semua pengolahan data, tanpa tampilan |
| `app.py` | Tampilan Streamlit |
| `contoh_data/` | Tiga laporan karangan: gaya GoPay, format titik koma, dan format dengan judul di atas tabel |
| `tests/` | Uji untuk `logika.py` dan uji tampilan (Streamlit AppTest) |

## Batasan versi ini
- Biaya MDR dan pendapatan bersih belum dihitung.
- Excel hanya `.xlsx` (sheet pertama). Ukuran unggahan maksimal 5 MB.
- Format yang diingat hanya tersimpan selama halaman terbuka. Unduh `profil.json` dari bilah samping untuk dipakai lagi.
- Aplikasi di Streamlit Community Cloud tidur bila 12 jam tanpa pengunjung. Pengunjung berikutnya perlu menunggu sebentar sampai aplikasi bangun.
