"""app.py: tampilan Streamlit untuk showcase pembukuan QRIS.

Jalankan:  streamlit run app.py
File ini hanya mengatur tampilan. Semua olah data ada di logika.py.

Penyesuaian untuk Streamlit Community Cloud (aplikasi publik):
- Profil format disimpan per sesi (st.session_state), tidak ditulis ke disk server.
  Pengguna mengunduh dan mengunggah profil.json sendiri.
- Ada peringatan agar tidak mengunggah data asli: file diproses di server, bukan
  di komputer pengguna.
"""
from pathlib import Path

import pandas as pd
import streamlit as st

import logika as lg

# ===== PENGATURAN (silakan ubah) =====
FOLDER_CONTOH = Path(__file__).parent / "contoh_data"
FILE_CONTOH = {                      # tulisan di layar : nama file
    "GoPay Merchant (format dikenal)": "contoh_gopay.csv",
    "Format lain (belum dikenal)": "contoh_format_lain.csv",
    "Ada judul di atas tabel": "contoh_dengan_judul.csv",
}
BARIS_PRATINJAU_MENTAH = 20
# =====================================

st.set_page_config(page_title="Showcase Pembukuan QRIS", layout="wide")


# ---------------------------------------------------------------- bantuan tampilan
def tebak_kolom(daftar, kata_kunci, tambah_kosong=False):
    """Indeks kolom yang namanya paling cocok dengan kata kunci (kata pertama diutamakan).
    Dengan tambah_kosong=True, indeks 0 dicadangkan untuk '(tidak ada)'."""
    geser = 1 if tambah_kosong else 0
    for kata in kata_kunci:                         # sama persis dulu, lalu mengandung kata
        for i, c in enumerate(daftar):
            if c.strip().casefold() == kata:
                return i + geser
    for kata in kata_kunci:
        for i, c in enumerate(daftar):
            if kata in c.casefold():
                return i + geser
    return 0


def tabel_mentah(baris, idx_header):
    """Baris-baris awal file apa adanya, dengan penanda di baris header."""
    n = min(BARIS_PRATINJAU_MENTAH, len(baris))
    lebar = max([len(b) for b in baris[:n]] + [1])
    tabel = pd.DataFrame([(b + [""] * lebar)[:lebar] for b in baris[:n]],
                         columns=[f"kolom {j}" for j in range(1, lebar + 1)],
                         index=pd.RangeIndex(1, n + 1, name="baris"), dtype=str)
    tabel.insert(0, "penanda", ["◄ header" if i == idx_header else "" for i in range(n)])
    return tabel


def tampilkan_pesan_tersimpan():
    """Pesan yang disiapkan sebelum st.rerun() ditampilkan sekali saja."""
    pesan = st.session_state.pop("pesan", None)
    if pesan:
        jenis, teks = pesan
        getattr(st, jenis)(teks)


# ---------------------------------------------------------------- keadaan sesi
st.session_state.setdefault("profil_pengguna", {})     # profil buatan pengguna (hidup selama sesi)
profil_pengguna = st.session_state["profil_pengguna"]
semua_profil = {**lg.PROFIL_BAWAAN, **profil_pengguna}

# ---------------------------------------------------------------- bilah samping: profil
with st.sidebar:
    st.header("Profil format")
    st.caption("Profil = catatan arti kolom untuk satu format laporan, supaya file serupa "
               "dikenali otomatis. Profil hanya ada selama sesi ini dan tidak disimpan di "
               "server. Unduh agar bisa dipakai lagi nanti.")
    for nama in lg.PROFIL_BAWAAN:
        st.write(f"• {nama} (bawaan)")
    for nama in profil_pengguna:
        st.write(f"• {nama}")
    if not profil_pengguna:
        st.write("_Belum ada profil buatanmu._")
    else:
        st.download_button("Unduh profil.json", lg.profil_ke_json(profil_pengguna),
                           file_name="profil.json", mime="application/json")
        hapus = st.selectbox("Hapus profil", ["(pilih)"] + list(profil_pengguna))
        if hapus != "(pilih)" and st.button("Hapus"):
            profil_pengguna.pop(hapus)
            st.session_state["pesan"] = ("success", f"Profil '{hapus}' dihapus.")
            st.rerun()

    st.divider()
    unggah_profil = st.file_uploader("Unggah profil.json", type=["json"], key="unggah_profil")
    if unggah_profil is not None and st.session_state.get("id_profil_diunggah") != unggah_profil.file_id:
        st.session_state["id_profil_diunggah"] = unggah_profil.file_id
        try:
            baru = lg.profil_dari_json(unggah_profil.getvalue(), nama_terlarang=lg.PROFIL_BAWAAN)
        except ValueError as e:
            st.session_state["pesan"] = ("error", f"Profil tidak bisa dipakai: {e}")
        else:
            profil_pengguna.update(baru)
            st.session_state["pesan"] = ("success", f"{len(baru)} profil dimuat: " + ", ".join(baru))
        st.rerun()
    tampilkan_pesan_tersimpan()

# ---------------------------------------------------------------- judul + peringatan
st.title("Pembukuan QRIS dari laporan transaksi")
st.caption("Showcase: laporan transaksi QRIS (CSV atau Excel) diubah menjadi ringkasan omzet dan "
           "grafik. Semua data contoh di sini karangan.")
st.warning("**Jangan unggah data asli.** Aplikasi ini berjalan di server Streamlit Community Cloud, "
           "bukan di komputer Anda. File yang Anda unggah dikirim ke server itu dan diproses di sana. "
           "Laporan asli biasanya memuat nama usaha dan Merchant ID. Pakai data contoh atau data karangan.")

# ---------------------------------------------------------------- 1. ambil data
st.subheader("1. Ambil data")
kiri, kanan = st.columns(2)
with kiri:
    pilihan_contoh = st.selectbox("Data contoh", list(FILE_CONTOH))
    if st.button("Coba data contoh"):
        nama_file = FILE_CONTOH[pilihan_contoh]
        isi = (FOLDER_CONTOH / nama_file).read_bytes()
        st.session_state["sumber"] = {"nama": nama_file, "isi": isi, "contoh": True}
with kanan:
    berkas = st.file_uploader("Atau unggah file karangan (CSV atau Excel .xlsx, maks. 5 MB)",
                              type=["csv", "xlsx"], key="unggah_laporan")
    if berkas is not None and st.session_state.get("id_unggahan") != berkas.file_id:
        st.session_state["id_unggahan"] = berkas.file_id
        st.session_state["sumber"] = {"nama": berkas.name, "isi": berkas.getvalue(), "contoh": False}

sumber = st.session_state.get("sumber")
if sumber is None:
    st.info("Pilih satu data contoh lalu tekan **Coba data contoh**. Disarankan mulai dari "
            "'GoPay Merchant' (format dikenal), lalu 'Format lain' dan 'Ada judul' "
            "(format belum dikenal, kolom dipetakan sendiri).")
    st.stop()

nama_file, isi = sumber["nama"], sumber["isi"]
kunci = f"{nama_file}-{len(isi)}"        # kunci widget: ganti file = pilihan di layar kembali ke awal
st.write(f"File: **{nama_file}**" + ("  (data contoh)" if sumber["contoh"] else ""))

# ---------------------------------------------------------------- 2. baca teks + cari header
try:
    hasil = lg.baca_laporan(isi, nama_file, semua_profil)
    with st.expander("Opsi lanjutan: tentukan sendiri baris header"):
        manual = st.checkbox("Header bukan di baris yang terdeteksi", key=f"hm_{kunci}")
        nomor = st.number_input("Header ada di baris ke- (menurut nomor baris di file)",
                                min_value=1, max_value=max(len(hasil.baris), 1),
                                value=hasil.idx_header + 1, key=f"hn_{kunci}_{hasil.idx_header}")
    if manual:
        hasil = lg.baca_laporan(isi, nama_file, semua_profil, header_manual=int(nomor) - 1)
except ValueError as e:
    st.error(str(e))
    st.stop()
except Exception as e:                                # file rusak, sandi aneh, dsb.
    st.error(f"File tidak bisa dibaca: {e}")
    st.stop()

tabel = hasil.tabel
if tabel.empty:
    st.error("Tidak ada baris data di bawah header. Periksa baris header di opsi lanjutan.")
    st.stop()
if len(tabel.columns) > 60:
    st.error("Kolomnya terlalu banyak untuk laporan transaksi. Periksa baris header.")
    st.stop()

st.subheader("2. Teks asli di file")
cara = "dipilih manual" if manual else "terdeteksi otomatis"
pemisah = {None: "Excel", ",": "koma", ";": "titik koma", "\t": "tab", "|": "garis tegak"}[hasil.pemisah]
st.caption(f"Pemisah kolom: {pemisah}. Baris header {cara}: baris ke-{hasil.idx_header + 1}. "
           f"Data: {len(tabel)} baris, {len(tabel.columns)} kolom. "
           f"Berikut {min(BARIS_PRATINJAU_MENTAH, len(hasil.baris))} baris pertama apa adanya:")
st.dataframe(tabel_mentah(hasil.baris, hasil.idx_header))

# ---------------------------------------------------------------- 3. cocokkan atau petakan
st.subheader("3. Arti kolom")
petakan_manual = False
if hasil.nama_profil:
    petakan_manual = st.checkbox("Petakan ulang secara manual (abaikan profil yang cocok)",
                                 key=f"pu_{kunci}")

if hasil.nama_profil and not petakan_manual:
    profil = semua_profil[hasil.nama_profil]
    st.success(f"Profil dikenali: **{hasil.nama_profil}**. Tidak perlu memetakan lagi.")
else:
    st.warning("Format file ini belum dikenal. Tunjukkan arti tiap kolom, lalu simpan sebagai profil "
               "agar file serupa dikenali otomatis." if not hasil.nama_profil else
               "Pemetaan manual. Hilangkan centang di atas untuk kembali memakai profil yang cocok.")
    st.dataframe(tabel.head(5))
    daftar = list(tabel.columns)
    k = f"{kunci}_{hasil.idx_header}"        # kunci dasar widget pemetaan

    a, b, c, d = st.columns(4)
    kol_waktu = a.selectbox("Kolom WAKTU", daftar, key=f"kw_{k}",
                            index=tebak_kolom(daftar, ["dibuat", "waktu", "tanggal", "date", "time"]))
    kol_nominal = b.selectbox("Kolom NOMINAL", daftar, key=f"kn_{k}",
                              index=tebak_kolom(daftar, ["nominal", "harga", "jumlah", "amount", "total"]))
    kol_status = c.selectbox("Kolom STATUS", daftar, key=f"ks_{k}",
                             index=tebak_kolom(daftar, ["status"]))
    kol_id = d.selectbox("Kolom ID (boleh kosong)", ["(tidak ada)"] + daftar, key=f"ki_{k}",
                         index=tebak_kolom(daftar, ["no. transaksi", "id transaksi", "kode referensi",
                                                    "referensi", "id", "ref"], tambah_kosong=True))

    e, f, g = st.columns(3)
    nama_waktu = list(lg.PILIHAN_FORMAT_WAKTU)
    tebakan = lg.tebak_format_waktu(tabel[kol_waktu])
    pilih_waktu = e.selectbox("Format tanggal di file", nama_waktu, key=f"fw_{k}_{kol_waktu}",
                              index=nama_waktu.index(tebakan))
    format_waktu = lg.PILIHAN_FORMAT_WAKTU[pilih_waktu]
    if format_waktu == "":
        format_waktu = e.text_input("Kode format (contoh: %d-%m-%Y %H:%M)", key=f"fk_{k}").strip()

    nama_angka = list(lg.PILIHAN_FORMAT_ANGKA)
    tebakan = lg.tebak_format_angka(tabel[kol_nominal])
    idx_angka = next(i for i, v in enumerate(lg.PILIHAN_FORMAT_ANGKA.values()) if v == tebakan)
    pilih_angka = f.selectbox("Format angka di file", nama_angka, key=f"fa_{k}_{kol_nominal}",
                              index=idx_angka)
    ribuan, desimal = lg.PILIHAN_FORMAT_ANGKA[pilih_angka]

    nilai_status = sorted(tabel[kol_status].str.strip().dropna().unique())
    if len(nilai_status) > 50:
        g.error("Kolom ini punya terlalu banyak nilai berbeda untuk sebuah status. Pilih kolom lain.")
        st.stop()
    bawaan_sukses = [s for s in nilai_status if s.casefold() in lg.KATA_STATUS_SUKSES]
    nilai_sukses = g.multiselect("Status yang dianggap SUKSES", nilai_status,
                                 default=bawaan_sukses, key=f"sk_{k}_{kol_status}")

    profil = lg.buat_profil(kol_waktu, kol_nominal, kol_status,
                            "" if kol_id == "(tidak ada)" else kol_id,
                            format_waktu, ribuan, desimal, nilai_sukses, hasil.idx_header)

    h, i = st.columns([3, 1])
    nama_baru = h.text_input("Nama profil", value="Profil baru", key=f"np_{kunci}").strip()
    i.write("")
    i.write("")
    if i.button("Simpan profil"):
        if not nama_baru:
            st.error("Isi nama profil dulu.")
        elif nama_baru in lg.PROFIL_BAWAAN:
            st.error("Nama itu dipakai profil bawaan. Pakai nama lain.")
        elif not format_waktu:
            st.error("Isi kode format tanggal dulu.")
        else:
            profil_pengguna[nama_baru] = profil
            st.session_state["pesan"] = ("success",
                f"Profil '{nama_baru}' disimpan untuk sesi ini. Unduh lewat bilah samping bila ingin "
                "memakainya lagi. File serupa sekarang dikenali otomatis (hilangkan centang "
                "'Petakan ulang' bila ada).")
            st.rerun()
    tampilkan_pesan_tersimpan()

# ---------------------------------------------------------------- 4. bersihkan
try:
    data = lg.terapkan_profil(tabel, profil)
except (ValueError, KeyError, TypeError) as e:
    st.error(f"Data belum bisa dibersihkan: {e}")
    st.stop()
if not profil["nilai_sukses"]:
    st.warning("Belum ada status yang dianggap SUKSES, jadi belum ada yang dihitung.")

kol = profil["kolom"]
nama_asli = {k: lg.cari_kolom(tabel.columns, kol.get(k)) for k in ("waktu", "nominal")}
st.subheader("4. Pratinjau: teks asli → hasil bacaan")
st.caption("Periksa: apakah tanggal dan angka di kolom 'terbaca' sama artinya dengan teks aslinya? "
           "(misalnya 03/04 itu 3 April atau 4 Maret?)")
n5 = data.head(5)
st.dataframe(pd.DataFrame({
    "baris di file": n5.index,
    "waktu (asli)": tabel.loc[n5.index, nama_asli["waktu"]].values,
    "waktu (terbaca)": n5["waktu"].astype(str).values,
    "nominal (asli)": tabel.loc[n5.index, nama_asli["nominal"]].values,
    "nominal (terbaca)": n5["nominal"].values,
    "status": n5["status"].values,
    "dihitung?": n5["sukses"].map({True: "ya", False: "tidak"}).values,
}), hide_index=True)

# ---------------------------------------------------------------- 5. pemeriksaan
st.subheader("5. Pemeriksaan")
cek = lg.periksa(data)
m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Baris", cek["baris"])
m2.metric("Tanggal gagal dibaca", cek["waktu_gagal"])
m3.metric("Angka gagal dibaca", cek["nominal_gagal"])
m4.metric("ID ganda", cek["id_ganda"])
m5.metric("ID kosong", cek["id_kosong"])

if cek["waktu_gagal"] or cek["nominal_gagal"]:
    st.error("Ada tanggal atau angka yang gagal dibaca, dan barisnya tidak dihitung. Biasanya format "
             "tanggal atau angka salah pilih, atau ada baris keterangan di bawah tabel. "
             "Contoh baris yang gagal:")
    st.dataframe(lg.baris_gagal_baca(data, tabel))
if cek["id_ganda"]:
    st.warning(f"{cek['id_ganda']} baris punya ID transaksi yang sudah muncul di baris lain. "
               "Baris ganda ini tidak dihitung; setiap ID dihitung sekali.")
if cek["id_kosong"]:
    st.warning(f"{cek['id_kosong']} baris tidak punya ID. Barisnya tetap dihitung, tetapi program "
               "tidak bisa memastikan apakah ada yang tercatat dua kali.")
if not cek["punya_id"]:
    st.info("Profil ini tidak memakai kolom ID, jadi baris ganda tidak bisa diperiksa.")

ringkas = lg.ringkas_status(data)
st.dataframe(ringkas, hide_index=True)
asing = [s for s, ya in zip(ringkas["status"], ringkas["dihitung sebagai omzet?"]) if ya == "TIDAK"]
if asing:
    st.info("Status ini tidak dihitung: " + ", ".join(f"'{s}'" for s in asing) +
            ". Kalau salah satunya sebenarnya berarti sukses, petakan ulang.")

# ---------------------------------------------------------------- 6. dashboard
st.divider()
st.subheader("6. Dashboard")
hasil_dashboard = lg.ringkas_dashboard(data)
if hasil_dashboard is None:
    st.warning("Belum ada transaksi sukses yang terbaca, jadi dashboard belum bisa dibuat.")
    st.stop()

k1, k2, k3 = st.columns(3)
k1.metric("Total omzet", lg.format_rupiah(hasil_dashboard["total_omzet"]))
k2.metric("Transaksi sukses", hasil_dashboard["jumlah_transaksi"])
k3.metric("Rata-rata per transaksi", lg.format_rupiah(hasil_dashboard["rata_rata"]))

st.write("**Omzet per hari**")
st.line_chart(hasil_dashboard["omzet_per_hari"].rename("Omzet (Rp)"))

st.write("**Jumlah transaksi per jam**")
if hasil_dashboard["transaksi_per_jam"] is None:
    st.caption("Format tanggal ini tidak memuat jam, jadi grafik jam tidak tersedia.")
else:
    st.bar_chart(hasil_dashboard["transaksi_per_jam"].rename("Jumlah transaksi"))

st.caption("Omzet hanya menghitung transaksi berstatus sukses, tanpa baris ganda. Biaya MDR dan "
           "pendapatan bersih belum dihitung di versi ini.")
