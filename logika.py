"""logika.py: semua pekerjaan olah data untuk showcase QRIS (tanpa tampilan).

app.py hanya memanggil fungsi di sini. Saat nanti pindah ke NiceGUI (Tahap B),
file ini dipakai ulang apa adanya dan hanya tampilan yang ditulis ulang.

Alur:
    baca teks -> cari baris header -> cocokkan kolom dengan profil
    -> (bila tidak dikenal: pengguna memetakan kolom) -> bersihkan
    -> pemeriksaan -> ringkasan dashboard
"""
from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable

import pandas as pd
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

# ======================================================================
# PENGATURAN (silakan ubah)
# ======================================================================
MAKS_BARIS_HEADER = 20            # header dicari di sekian baris teratas
_MAKS_CEK_SEL = 60                # hanya sekian karakter awal sel yang diperiksa pola angka/tanggal
KANDIDAT_PEMISAH = [",", ";", "\t", "|"]
KATA_STATUS_SUKSES = ["sukses", "berhasil", "success", "paid", "selesai", "settlement"]

# Kata yang lazim muncul di nama kolom laporan transaksi (dipakai memberi skor header).
KATA_HEADER = {
    "waktu", "tanggal", "tgl", "date", "time", "jam", "dibuat", "diperbarui",
    "status", "nominal", "harga", "jumlah", "amount", "total", "rp",
    "id", "no", "nomor", "transaksi", "ref", "referensi", "kode",
    "keterangan", "metode", "tipe", "toko", "merchant", "mdr", "pendapatan",
    "bersih", "promo", "catatan", "pembayaran",
}

PILIHAN_FORMAT_WAKTU = {          # tulisan di layar : kode format Python
    "05 Dec 2026 - 14:11:56  (gaya GoPay)": "%d %b %Y - %H:%M:%S",
    "05/12/2026 14:11:56  (hari/bulan/tahun)": "%d/%m/%Y %H:%M:%S",
    "05/12/2026 14:11  (tanpa detik)": "%d/%m/%Y %H:%M",
    "05-12-2026 14:11  (tanpa detik)": "%d-%m-%Y %H:%M",
    "05/12/2026  (tanpa jam)": "%d/%m/%Y",
    "2026-12-05 14:11:56": "%Y-%m-%d %H:%M:%S",
    "2026-12-05 14:11  (tanpa detik)": "%Y-%m-%d %H:%M",
    "2026-12-05  (tanpa jam)": "%Y-%m-%d",
    "12/05/2026 14:11:56  (bulan/hari/tahun)": "%m/%d/%Y %H:%M:%S",
    "05 Des 2026 14:11:56  (nama bulan singkat)": "%d %b %Y %H:%M:%S",
    "05 Desember 2026 14:11  (nama bulan lengkap)": "%d %B %Y %H:%M",
    "05 Desember 2026  (nama bulan lengkap, tanpa jam)": "%d %B %Y",
    "Ketik sendiri": "",
}

# Nama bulan bahasa Indonesia -> nomor bulan. Pandas hanya mengenal nama bulan
# bahasa Inggris (%b / %B), jadi nama Indonesia diganti dulu sebelum dibaca.
BULAN_INDONESIA = {
    "januari": 1, "februari": 2, "pebruari": 2, "maret": 3, "april": 4, "mei": 5,
    "juni": 6, "juli": 7, "agustus": 8, "september": 9, "oktober": 10,
    "november": 11, "nopember": 11, "desember": 12,
    "jan": 1, "feb": 2, "peb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7,
    "agu": 8, "agt": 8, "ags": 8, "agust": 8, "sep": 9, "sept": 9, "okt": 10,
    "nov": 11, "nop": 11, "des": 12,
}
_BULAN_INGGRIS = ["January", "February", "March", "April", "May", "June", "July",
                  "August", "September", "October", "November", "December"]
_RE_BULAN_INDONESIA = re.compile(
    r"\b(" + "|".join(sorted(BULAN_INDONESIA, key=len, reverse=True)) + r")\b", re.IGNORECASE)
PILIHAN_FORMAT_ANGKA = {          # tulisan di layar : (pemisah ribuan, pemisah desimal)
    "43.500,00  (titik ribuan, koma desimal)": (".", ","),
    "43,500.00  (koma ribuan, titik desimal)": (",", "."),
    "43500.00  (tanpa ribuan, titik desimal)": ("", "."),
    "43500,00  (tanpa ribuan, koma desimal)": ("", ","),
}

# Profil yang sudah kita ketahui dari laporan asli GoPay Merchant.
PROFIL_BAWAAN = {
    "GoPay Merchant": {
        "kolom": {"waktu": "Transaksi Dibuat", "nominal": "Harga",
                  "status": "Status", "id": "No. Transaksi"},
        "format_waktu": "%d %b %Y - %H:%M:%S",
        "ribuan": ",", "desimal": ".",
        "nilai_sukses": ["SUKSES"],
        "baris_header": 0,
    },
}

# Batas untuk profil.json yang diunggah (aplikasi ini publik).
_MAKS_UKURAN_PROFIL = 100_000      # byte
_MAKS_JUMLAH_PROFIL = 50
_MAKS_PANJANG_TEKS = 200


# ======================================================================
# 1. BACA FILE SEBAGAI TEKS
# ======================================================================
def decode_teks(isi: bytes) -> str:
    """Ubah byte file jadi teks. Coba UTF-8 dulu, lalu Windows-1252, terakhir Latin-1."""
    for sandi in ("utf-8-sig", "cp1252"):
        try:
            return isi.decode(sandi)
        except UnicodeDecodeError:
            continue
    return isi.decode("latin-1", errors="replace")


def tebak_pemisah(teks: str, maks_baris: int = 30) -> str:
    """Tebak pemisah kolom CSV dari beberapa baris pertama.

    Setiap kandidat diuji: berapa baris yang lebarnya sama (lebar terbanyak), dikali
    lebar itu. Pemisah yang benar menghasilkan banyak baris dengan banyak kolom.
    Contoh: di file bertitik-koma, koma desimal ("50.000,00") hanya menghasilkan
    2 kolom, kalah dari titik-koma yang menghasilkan 5 kolom.
    """
    cuplikan = teks.splitlines()[:maks_baris]
    terbaik, skor_terbaik = ",", 0
    for pemisah in KANDIDAT_PEMISAH:
        lebar = [len(r) for r in csv.reader(cuplikan, delimiter=pemisah) if len(r) >= 2]
        if not lebar:
            continue
        w, jumlah = Counter(lebar).most_common(1)[0]
        if jumlah * w > skor_terbaik:
            terbaik, skor_terbaik = pemisah, jumlah * w
    return terbaik


def _rapikan_baris(sel: Iterable) -> list[str]:
    """Strip tiap sel, lalu buang sel kosong di ujung kanan (baris tidak rata)."""
    baris = [("" if s is None else str(s)).strip() for s in sel]
    while baris and baris[-1] == "":
        baris.pop()
    return baris


def _teks_sel_excel(nilai) -> str:
    """Nilai sel Excel jadi teks. Tanggal sungguhan memakai bentuk ISO."""
    if isinstance(nilai, datetime):
        return nilai.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(nilai, date):
        return nilai.strftime("%Y-%m-%d")
    if isinstance(nilai, float) and nilai.is_integer():
        return str(int(nilai))
    return str(nilai)


def _baca_baris_excel(isi: bytes) -> list[list[str]]:
    """Baca sheet pertama file .xlsx sebagai daftar baris teks."""
    from openpyxl import load_workbook

    buku = load_workbook(io.BytesIO(isi), read_only=True, data_only=True)
    try:
        lembar = buku.worksheets[0]
        return [_rapikan_baris("" if v is None else _teks_sel_excel(v) for v in baris)
                for baris in lembar.iter_rows(values_only=True)]
    finally:
        buku.close()


def baca_baris(isi: bytes, nama_file: str, pemisah: str | None = None
               ) -> tuple[list[list[str]], str | None]:
    """Baca file sebagai daftar baris teks mentah. Hasil: (baris, pemisah yang dipakai).

    Memakai modul csv, bukan pandas, karena judul dan keterangan di atas tabel
    membuat lebar baris tidak rata dan pandas bisa gagal membacanya.
    Baris kosong dipertahankan ([]), jadi nomor baris sama dengan di file.
    Untuk Excel (.xlsx), pemisah tidak berlaku (None).
    """
    if nama_file.lower().endswith(".xlsx"):
        return _baca_baris_excel(isi), None
    teks = decode_teks(isi)
    pemisah = pemisah or tebak_pemisah(teks)
    pembaca = csv.reader(io.StringIO(teks, newline=""), delimiter=pemisah)
    return [_rapikan_baris(r) for r in pembaca], pemisah


# ======================================================================
# 2. CARI BARIS HEADER (otomatis, dengan skor)
# ======================================================================
_RE_MATA_UANG = re.compile(r"(rp|idr)\.?", re.IGNORECASE)   # awalan mata uang yang dibuang
_RE_ANGKA = re.compile(r"^(rp\.?|idr)?\s*[-+]?[\d.,\s]*\d[\d.,\s]*$", re.IGNORECASE)
_RE_TANGGAL = re.compile(r"\d{1,4}[/\-.]\d{1,2}[/\-.]\d{1,4}|\d{1,2}:\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}")


def _kata(sel: str) -> set[str]:
    return set(re.findall(r"[a-z]+", sel.lower()))


def skor_baris_header(baris: list[list[str]], i: int) -> float:
    """Seberapa mirip baris ke-i (mulai 0) dengan baris judul kolom. Makin tinggi makin mirip.

    Petunjuk yang dipakai:
    + banyak sel terisi (judul tabel biasanya satu sel, tabel punya banyak kolom)
    + sel berisi kata lazim nama kolom (tanggal, status, nominal, id, ...)
    + baris-baris di bawahnya punya jumlah sel terisi yang kurang lebih sama
    - sel berupa angka atau tanggal (itu isi data, bukan nama kolom)
    - nama kolom kembar, atau sel yang terlalu panjang (kalimat keterangan)
    """
    sel = [s for s in baris[i] if s]
    n = len(sel)
    if n < 2:
        return 0.0
    skor = float(n)
    skor += 3 * sum(1 for s in sel if _kata(s) & KATA_HEADER)
    # Sel dipotong dulu: pada sel sangat panjang, _RE_ANGKA bisa berjalan bermenit-menit (ReDoS).
    awal = [s[:_MAKS_CEK_SEL] for s in sel]
    skor -= 3 * sum(1 for s in awal if _RE_ANGKA.match(s) or _RE_TANGGAL.search(s))
    skor -= 2 * sum(1 for s in sel if len(s) > 40)
    if len({s.lower() for s in sel}) < n:
        skor -= 3
    bawah = [sum(1 for s in b if s) for b in baris[i + 1:i + 11]]
    bawah = [x for x in bawah if x >= 2]
    if bawah:
        modal = Counter(bawah).most_common(1)[0][0]
        if abs(modal - n) <= 1:       # toleransi 1: kolom terakhir (mis. Catatan) sering kosong
            skor += 3
    return skor


def _punya_semua_kolom(sel_header: list[str], profil: dict) -> bool:
    dipakai = [c for c in profil["kolom"].values() if c]
    return bool(dipakai) and all(cari_kolom(sel_header, c) is not None for c in dipakai)


def deteksi_header(baris: list[list[str]], profil: dict[str, dict] | None = None,
                   maks_baris: int = MAKS_BARIS_HEADER) -> int:
    """Cari indeks (mulai 0) baris header. Selalu mengembalikan satu angka.

    1) Jika sebuah profil menyimpan posisi header dan baris itu memuat semua
       kolom profil, pakai posisi itu.
    2) Jika tidak, beri skor ke ~20 baris teratas; baris yang memuat semua kolom
       sebuah profil dikenal diberi bonus besar.
    3) Jika semua skor nol, pakai baris pertama yang tidak kosong.
    """
    if not any(baris):
        raise ValueError("File kosong: tidak ada baris yang berisi.")
    profil = profil or {}
    for p in profil.values():
        pos = p.get("baris_header")
        if isinstance(pos, int) and 0 <= pos < len(baris) and _punya_semua_kolom(baris[pos], p):
            return pos
    terbaik, skor_terbaik = None, 0.0
    for i in range(min(maks_baris, len(baris))):
        skor = skor_baris_header(baris, i)
        if any(_punya_semua_kolom(baris[i], p) for p in profil.values()):
            skor += 100
        if skor > skor_terbaik:          # ">" : bila seri, yang paling atas menang
            terbaik, skor_terbaik = i, skor
    if terbaik is not None:
        return terbaik
    return next(i for i, b in enumerate(baris) if any(b))


# ======================================================================
# 3. TABEL MENTAH + PROFIL
# ======================================================================
def _nama_kolom_unik(sel_header: list[str]) -> list[str]:
    """Sel header kosong diberi nama kolom_N, nama kembar diberi akhiran (2), (3), ..."""
    hasil, terpakai = [], Counter()
    for j, nama in enumerate(sel_header, start=1):
        nama = nama or f"kolom_{j}"
        terpakai[nama] += 1
        hasil.append(nama if terpakai[nama] == 1 else f"{nama} ({terpakai[nama]})")
    return hasil


def bangun_tabel(baris: list[list[str]], idx_header: int) -> pd.DataFrame:
    """Jadikan baris di bawah header sebagai tabel teks. Indeks tabel = nomor baris di file (mulai 1)."""
    header = _nama_kolom_unik(baris[idx_header])
    lebar = len(header)
    isi, nomor = [], []
    for k, b in enumerate(baris[idx_header + 1:], start=idx_header + 2):
        if not any(b):
            continue                       # baris kosong dilewati
        isi.append((b + [""] * lebar)[:lebar])
        nomor.append(k)
    return pd.DataFrame(isi, columns=header, index=pd.Index(nomor, name="baris_file"), dtype=str)


def cari_kolom(kolom: Iterable[str], nama: str | None) -> str | None:
    """Cari nama kolom (persis dulu, lalu tanpa beda huruf besar/kecil). None bila tidak ada."""
    if not nama:
        return None
    kolom = list(kolom)
    if nama in kolom:
        return nama
    sama = [k for k in kolom if k.strip().casefold() == nama.strip().casefold()]
    return sama[0] if sama else None


def cari_profil(kolom: Iterable[str], semua_profil: dict[str, dict]) -> str | None:
    """Nama profil yang semua kolomnya ada di tabel. Bila beberapa cocok, yang paling spesifik."""
    kolom = list(kolom)
    terbaik, skor = None, 0
    for nama, p in semua_profil.items():
        if _punya_semua_kolom(kolom, p):
            n = sum(1 for c in p["kolom"].values() if c)
            if n > skor:
                terbaik, skor = nama, n
    return terbaik


@dataclass
class HasilBaca:
    baris: list[list[str]]       # baris mentah (teks)
    pemisah: str | None          # pemisah CSV yang dipakai (None untuk Excel)
    idx_header: int              # posisi header, mulai 0
    tabel: pd.DataFrame          # tabel teks di bawah header
    nama_profil: str | None      # profil yang cocok, atau None bila format belum dikenal


def baca_laporan(isi: bytes, nama_file: str, semua_profil: dict[str, dict],
                 header_manual: int | None = None, pemisah: str | None = None) -> HasilBaca:
    """Baca teks -> cari header -> bentuk tabel -> cocokkan dengan profil.

    header_manual: posisi header (mulai 0) bila pengguna menentukannya sendiri.
    """
    baris, pemisah = baca_baris(isi, nama_file, pemisah)
    if header_manual is None:
        idx = deteksi_header(baris, semua_profil)
    else:
        if not 0 <= header_manual < len(baris) or not any(baris[header_manual]):
            raise ValueError("Baris header yang dipilih kosong atau di luar isi file.")
        idx = header_manual
    tabel = bangun_tabel(baris, idx)
    return HasilBaca(baris, pemisah, idx, tabel, cari_profil(tabel.columns, semua_profil))


# ======================================================================
# 4. TEBAKAN FORMAT (hanya pilihan awal; pengguna tetap bisa mengubah)
# ======================================================================
def bulan_ke_inggris(seri: pd.Series, format_waktu: str) -> pd.Series:
    """Ganti nama bulan Indonesia ('Des', 'Agustus') dengan nama Inggris bila format
    memakai nama bulan (%b atau %B). Format lain tidak diubah."""
    if "%b" not in format_waktu and "%B" not in format_waktu:
        return seri
    penuh = "%B" in format_waktu

    def ganti(m: re.Match) -> str:
        nama = _BULAN_INGGRIS[BULAN_INDONESIA[m.group(1).lower()] - 1]
        return nama if penuh else nama[:3]

    return seri.str.replace(_RE_BULAN_INDONESIA, ganti, regex=True)


def baca_waktu(seri: pd.Series, format_waktu: str) -> pd.Series:
    """Teks tanggal jadi datetime. Yang gagal dibaca menjadi NaT."""
    return pd.to_datetime(bulan_ke_inggris(seri, format_waktu), format=format_waktu, errors="coerce")


def tebak_format_waktu(contoh: Iterable[str]) -> str:
    """Nama pilihan di PILIHAN_FORMAT_WAKTU yang paling banyak berhasil membaca contoh."""
    contoh = [str(c).strip() for c in contoh if str(c).strip()][:50]
    terbaik, skor = next(iter(PILIHAN_FORMAT_WAKTU)), 0
    for nama, kode in PILIHAN_FORMAT_WAKTU.items():
        if not kode or not contoh:
            continue
        berhasil = int(baca_waktu(pd.Series(contoh, dtype=str), kode).notna().sum())
        if berhasil > skor:                # seri: yang lebih atas (hari/bulan) menang
            terbaik, skor = nama, berhasil
    return terbaik


def tebak_format_angka(contoh: Iterable[str]) -> tuple[str, str]:
    """Tebak (pemisah ribuan, pemisah desimal) dengan 'suara' tiap contoh.

    Bila titik dan koma sama-sama ada, yang paling kanan adalah desimal. Bila hanya
    satu jenis: diulang atau diikuti tepat 3 angka = ribuan, selain itu desimal.
    Tanpa petunjuk sama sekali, anggap bilangan bulat ("", ".").
    """
    suara: Counter = Counter()
    for s in contoh:
        s = re.sub(r"\s+", "", _RE_MATA_UANG.sub("", str(s)))
        if not re.search(r"\d", s):
            continue
        titik, koma = s.rfind("."), s.rfind(",")
        if titik >= 0 and koma >= 0:
            suara[(".", ",") if koma > titik else (",", ".")] += 1
        elif titik >= 0 or koma >= 0:
            sep = "." if titik >= 0 else ","
            lain = "," if sep == "." else "."
            sesudah = len(s) - s.rfind(sep) - 1
            if s.count(sep) > 1 or sesudah == 3:
                suara[(sep, lain)] += 1
            else:
                suara[("", sep)] += 1
    return suara.most_common(1)[0][0] if suara else ("", ".")


# ======================================================================
# 5. BERSIHKAN: terapkan profil -> tabel standar
# ======================================================================
def ubah_angka(seri: pd.Series, ribuan: str, desimal: str) -> pd.Series:
    """Teks nominal (mis. 'Rp 43.500,00' atau 'IDR 43,500') jadi angka. Yang gagal dibaca menjadi NaN."""
    s = seri.str.replace(_RE_MATA_UANG, "", regex=True).str.replace(r"\s+", "", regex=True)
    if ribuan:
        s = s.str.replace(ribuan, "", regex=False)
    if desimal and desimal != ".":
        s = s.str.replace(desimal, ".", regex=False)
    return pd.to_numeric(s, errors="coerce")


def terapkan_profil(tabel: pd.DataFrame, profil: dict) -> pd.DataFrame:
    """Ubah tabel teks jadi tabel standar dengan kolom:
    waktu, nominal, status, sukses, id, id_kosong, id_ganda.

    Aturan ID (perbaikan penting):
    - ID kosong TIDAK dianggap duplikat; barisnya tetap dihitung. Jumlahnya
      dicatat di kolom id_kosong supaya bisa diperingatkan.
    - ID yang sama muncul lebih dari sekali = ganda; hanya satu yang dihitung.
      Bila salah satunya berstatus sukses, yang sukses dipertahankan.
    """
    kol = profil["kolom"]
    if not profil.get("format_waktu"):
        raise ValueError("Format tanggal belum diisi.")

    def ambil(kunci: str, wajib: bool = True) -> pd.Series | None:
        nama = cari_kolom(tabel.columns, kol.get(kunci))
        if nama is None:
            if wajib:
                raise ValueError(f"Kolom '{kol.get(kunci)}' tidak ada di file ini.")
            return None
        return tabel[nama].str.strip()

    data = pd.DataFrame(index=tabel.index)
    data["waktu"] = baca_waktu(ambil("waktu"), profil["format_waktu"])
    data["nominal"] = ubah_angka(ambil("nominal"), profil.get("ribuan", ""), profil.get("desimal", "."))
    data["status"] = ambil("status").fillna("")
    sukses = {v.strip().casefold() for v in profil.get("nilai_sukses", [])}
    data["sukses"] = data["status"].str.casefold().isin(sukses)

    id_seri = ambil("id", wajib=bool(kol.get("id")))
    punya_id = id_seri is not None
    data["id"] = id_seri.fillna("") if punya_id else ""
    data["id_kosong"] = (data["id"] == "") if punya_id else False
    data["id_ganda"] = False
    if punya_id:
        ada = data[~data["id_kosong"]].sort_values("sukses", ascending=False, kind="stable")
        data.loc[ada.index[ada["id"].duplicated()], "id_ganda"] = True
    data.attrs["punya_id"] = punya_id
    return data


# ======================================================================
# 6. PEMERIKSAAN + RINGKASAN DASHBOARD
# ======================================================================
def periksa(data: pd.DataFrame) -> dict:
    """Angka-angka pemeriksaan untuk ditampilkan sebelum dashboard."""
    return {
        "baris": len(data),
        "waktu_gagal": int(data["waktu"].isna().sum()),
        "nominal_gagal": int(data["nominal"].isna().sum()),
        "id_ganda": int(data["id_ganda"].sum()),
        "id_kosong": int(data["id_kosong"].sum()),
        "punya_id": bool(data.attrs.get("punya_id", True)),
    }


def baris_gagal_baca(data: pd.DataFrame, tabel: pd.DataFrame, maks: int = 5) -> pd.DataFrame:
    """Contoh baris asli yang tanggal atau angkanya gagal dibaca."""
    gagal = data["waktu"].isna() | data["nominal"].isna()
    return tabel.loc[gagal[gagal].index[:maks]]


def ringkas_status(data: pd.DataFrame) -> pd.DataFrame:
    """Tiap nilai status, jumlah barisnya, dan apakah dihitung sebagai omzet."""
    ringkas = data.groupby("status").agg(jumlah_baris=("sukses", "size"), sukses=("sukses", "any"))
    ringkas = ringkas.sort_values("jumlah_baris", ascending=False).reset_index()
    ringkas["dihitung sebagai omzet?"] = ringkas.pop("sukses").map({True: "ya", False: "TIDAK"})
    return ringkas.rename(columns={"jumlah_baris": "jumlah baris"})


def baris_dihitung(data: pd.DataFrame) -> pd.DataFrame:
    """Baris yang masuk omzet: sukses, tanggal dan angka terbaca, bukan ID ganda.
    Baris ber-ID kosong tetap masuk."""
    return data[data["sukses"] & data["waktu"].notna() & data["nominal"].notna() & ~data["id_ganda"]]


def ringkas_dashboard(data: pd.DataFrame) -> dict | None:
    """Ringkasan: total omzet, jumlah transaksi, rata-rata, omzet per hari, transaksi per jam.

    Hasil None bila tidak ada transaksi yang bisa dihitung. per_jam bernilai None
    bila format tanggal tidak memuat jam.
    """
    ok = baris_dihitung(data)
    if ok.empty:
        return None
    total = float(ok["nominal"].sum())
    harian = ok.groupby(ok["waktu"].dt.normalize())["nominal"].sum()
    harian = harian.reindex(pd.date_range(harian.index.min(), harian.index.max(), freq="D"), fill_value=0)
    harian.index.name = "tanggal"
    ada_jam = bool(((ok["waktu"].dt.hour != 0) | (ok["waktu"].dt.minute != 0)
                    | (ok["waktu"].dt.second != 0)).any())
    per_jam = None
    if ada_jam:
        per_jam = ok.groupby(ok["waktu"].dt.hour)["nominal"].count().reindex(range(24), fill_value=0)
        per_jam.index.name = "jam"
    return {
        "total_omzet": total,
        "jumlah_transaksi": len(ok),
        "rata_rata": total / len(ok),
        "omzet_per_hari": harian,
        "transaksi_per_jam": per_jam,
    }


def format_rupiah(angka: float) -> str:
    """12345.6 -> 'Rp12.346'"""
    return "Rp" + f"{angka:,.0f}".replace(",", ".")


def alasan_tidak_dihitung(data: pd.DataFrame) -> pd.Series:
    """Untuk tiap baris: '' bila masuk omzet, selain itu alasan (dipisah koma)."""
    syarat = [
        (data["waktu"].isna(), "tanggal gagal dibaca"),
        (data["nominal"].isna(), "angka gagal dibaca"),
        (~data["sukses"], "status tidak dihitung"),
        (data["id_ganda"], "ID ganda"),
    ]
    alasan = pd.Series("", index=data.index, dtype=object)
    for kena, teks in syarat:
        alasan[kena] = alasan[kena].map(lambda a, t=teks: f"{a}, {t}" if a else t)
    return alasan


def buat_excel_hasil(data: pd.DataFrame) -> bytes:
    """File Excel hasil pembukuan: Ringkasan, Omzet per hari, Transaksi, Status.

    Sheet Transaksi memuat semua baris, termasuk yang tidak dihitung beserta
    alasannya, supaya tidak ada baris yang hilang diam-diam.
    """
    ringkas = ringkas_dashboard(data)
    transaksi = pd.DataFrame({
        "baris di file": data.index,
        "waktu": data["waktu"].values,
        "nominal": data["nominal"].values,
        "status": data["status"].values,
        "id": data["id"].values,
    })
    alasan = alasan_tidak_dihitung(data).values
    transaksi["dihitung?"] = ["ya" if a == "" else "tidak" for a in alasan]
    transaksi["alasan tidak dihitung"] = alasan
    status = ringkas_status(data)
    # Karakter kontrol tersembunyi ditolak Excel (IllegalCharacterError), jadi dibuang dari teks asal file.
    for tabel, kolom in ((transaksi, "status"), (transaksi, "id"), (status, "status")):
        tabel[kolom] = tabel[kolom].str.replace(ILLEGAL_CHARACTERS_RE, "", regex=True)

    if ringkas is None:
        ringkasan = pd.DataFrame({"keterangan": ["Belum ada transaksi sukses yang terbaca."]})
        harian = pd.DataFrame(columns=["tanggal", "omzet"])
    else:
        ringkasan = pd.DataFrame({
            "keterangan": ["Total omzet (Rp)", "Jumlah transaksi sukses", "Rata-rata per transaksi (Rp)",
                           "Tanggal pertama", "Tanggal terakhir"],
            "nilai": [ringkas["total_omzet"], ringkas["jumlah_transaksi"], round(ringkas["rata_rata"], 2),
                      ringkas["omzet_per_hari"].index.min().date(),
                      ringkas["omzet_per_hari"].index.max().date()],
        })
        harian = ringkas["omzet_per_hari"].rename("omzet").reset_index()
        harian["tanggal"] = harian["tanggal"].dt.date

    hasil = io.BytesIO()
    with pd.ExcelWriter(hasil, engine="openpyxl") as penulis:
        ringkasan.to_excel(penulis, sheet_name="Ringkasan", index=False)
        harian.to_excel(penulis, sheet_name="Omzet per hari", index=False)
        transaksi.to_excel(penulis, sheet_name="Transaksi", index=False)
        status.to_excel(penulis, sheet_name="Status", index=False)
        for lembar in penulis.book.worksheets:          # lebar kolom secukupnya
            for kolom in lembar.columns:
                for c in kolom:
                    if c.data_type == "f":       # teks berawalan "=" dari file jangan jadi rumus
                        c.data_type = "s"
                panjang = max(len(str(c.value)) if c.value is not None else 0 for c in kolom)
                lembar.column_dimensions[kolom[0].column_letter].width = min(max(panjang + 2, 10), 45)
    return hasil.getvalue()


# ======================================================================
# 7. PROFIL: buat, simpan ke JSON, muat dari JSON
# ======================================================================
def buat_profil(kolom_waktu: str, kolom_nominal: str, kolom_status: str, kolom_id: str,
                format_waktu: str, ribuan: str, desimal: str,
                nilai_sukses: list[str], baris_header: int) -> dict:
    """Profil dari hasil pemetaan pengguna. kolom_id boleh '' (tidak ada ID)."""
    return {
        "kolom": {"waktu": kolom_waktu, "nominal": kolom_nominal,
                  "status": kolom_status, "id": kolom_id},
        "format_waktu": format_waktu, "ribuan": ribuan, "desimal": desimal,
        "nilai_sukses": list(nilai_sukses), "baris_header": baris_header,
    }


def profil_ke_json(profil_pengguna: dict[str, dict]) -> str:
    return json.dumps(profil_pengguna, indent=2, ensure_ascii=False)


def _teks_pendek(nilai, nama: str) -> str:
    if not isinstance(nilai, str):
        raise ValueError(f"{nama} harus berupa teks.")
    if len(nilai) > _MAKS_PANJANG_TEKS:
        raise ValueError(f"{nama} terlalu panjang.")
    return nilai


def profil_dari_json(teks: str | bytes, nama_terlarang: Iterable[str] = ()) -> dict[str, dict]:
    """Baca dan periksa profil.json yang diunggah. Mengangkat ValueError berisi pesan
    bahasa Indonesia bila bentuknya salah. Hanya kolom yang dikenal yang disalin,
    dan nama profil yang sama dengan profil bawaan ditolak."""
    if len(teks) > _MAKS_UKURAN_PROFIL:
        raise ValueError("File profil terlalu besar.")
    try:
        mentah = json.loads(teks)
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError):   # RecursionError: terlalu bersarang
        raise ValueError("Isi file bukan JSON yang valid.") from None
    if not isinstance(mentah, dict) or not mentah:
        raise ValueError("Isi profil harus berupa daftar profil (objek JSON) yang tidak kosong.")
    if len(mentah) > _MAKS_JUMLAH_PROFIL:
        raise ValueError(f"Terlalu banyak profil (maksimal {_MAKS_JUMLAH_PROFIL}).")
    terlarang = set(nama_terlarang) & set(mentah)
    if terlarang:
        raise ValueError("Nama profil ini dipakai profil bawaan: " + ", ".join(sorted(terlarang)))

    hasil = {}
    for nama, p in mentah.items():
        _teks_pendek(nama, "Nama profil")
        if not isinstance(p, dict) or not isinstance(p.get("kolom"), dict):
            raise ValueError(f"Profil '{nama}' tidak lengkap (tidak ada bagian 'kolom').")
        kol = {k: _teks_pendek(p["kolom"].get(k, ""), f"Kolom {k} di '{nama}'")
               for k in ("waktu", "nominal", "status", "id")}
        if not (kol["waktu"] and kol["nominal"] and kol["status"]):
            raise ValueError(f"Profil '{nama}': kolom waktu, nominal, dan status wajib diisi.")
        sukses = p.get("nilai_sukses", [])
        if not isinstance(sukses, list) or len(sukses) > 50:
            raise ValueError(f"Profil '{nama}': 'nilai_sukses' harus berupa daftar teks.")
        pos = p.get("baris_header", 0)
        if not isinstance(pos, int) or isinstance(pos, bool) or not 0 <= pos <= 10_000:
            raise ValueError(f"Profil '{nama}': 'baris_header' harus bilangan bulat >= 0.")
        hasil[nama] = {
            "kolom": kol,
            "format_waktu": _teks_pendek(p.get("format_waktu", ""), f"Format waktu di '{nama}'"),
            "ribuan": _teks_pendek(p.get("ribuan", ""), f"Pemisah ribuan di '{nama}'"),
            "desimal": _teks_pendek(p.get("desimal", "."), f"Pemisah desimal di '{nama}'"),
            "nilai_sukses": [_teks_pendek(v, f"Status sukses di '{nama}'") for v in sukses],
            "baris_header": pos,
        }
        if not hasil[nama]["format_waktu"]:
            raise ValueError(f"Profil '{nama}': format tanggal belum diisi.")
    return hasil
