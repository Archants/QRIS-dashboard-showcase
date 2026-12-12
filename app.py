"""app.py: tampilan Streamlit untuk showcase pembukuan QRIS.

Jalankan:  streamlit run app.py
File ini hanya mengatur tampilan. Semua olah data ada di logika.py.

Tampilan dibuat untuk orang awam: pilih data, (bila perlu) jawab beberapa pertanyaan
tentang kolom, lalu lihat dashboard. Hal teknis disimpan di "Pengaturan lanjutan"
dan "Rincian pemeriksaan" yang tertutup.

Format (profil) buatan pengguna disimpan per sesi (st.session_state), tidak ditulis
ke disk server. Pengguna bisa mengunduh dan mengunggah profil.json di bilah samping.
"""
import re
from pathlib import Path

import pandas as pd
import streamlit as st
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

import logika as lg

# ===== PENGATURAN (silakan ubah) =====
FOLDER_CONTOH = Path(__file__).parent / "contoh_data"
FILE_CONTOH = {                      # tulisan di layar : nama file (yang pertama dimuat otomatis)
    "Contoh 1: laporan GoPay": "contoh_gopay.csv",
    "Contoh 2: laporan format lain": "contoh_format_lain.csv",
    "Contoh 3: laporan dengan judul di atas tabel": "contoh_dengan_judul.csv",
}
BARIS_PRATINJAU_MENTAH = 20
WARNA_GRAFIK = "#257de0"             # satu warna untuk semua batang
WARNA_SUMBU = "#6b6b6b"
# =====================================

st.set_page_config(page_title="Pembukuan QRIS", page_icon="📒", layout="wide",
                   initial_sidebar_state="collapsed")


# ---------------------------------------------------------------- bantuan tampilan
def polos(teks) -> str:
    """Teks dari pengguna (nama file, nama format) ditampilkan apa adanya, bukan sebagai markdown."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|<>~$:])", r"\\\1", str(teks))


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
    """Baris-baris awal file apa adanya, dengan penanda di baris judul tabel."""
    n = min(BARIS_PRATINJAU_MENTAH, len(baris))
    lebar = max([len(b) for b in baris[:n]] + [1])
    tabel = pd.DataFrame([(b + [""] * lebar)[:lebar] for b in baris[:n]],
                         columns=[f"kolom {j}" for j in range(1, lebar + 1)],
                         index=pd.RangeIndex(1, n + 1, name="baris"), dtype=str)
    tabel.insert(0, "penanda", ["◄ judul tabel" if i == idx_header else "" for i in range(n)])
    return tabel


# Cache dibagi semua pengunjung: dibuat kecil dan berumur 10 menit supaya file tidak lama tersimpan.
@st.cache_data(max_entries=5, ttl=600, show_spinner=False)
def baca(isi, nama_file, semua_profil, header_manual=None):
    """Pembungkus lg.baca_laporan dengan cache: file yang sama tidak diurai ulang tiap klik."""
    return lg.baca_laporan(isi, nama_file, semua_profil, header_manual=header_manual)


def rupiah_singkat(angka, _pos=None):
    """Label sumbu: 1500000 -> 'Rp1,5 jt', 250000 -> 'Rp250 rb'."""
    if abs(angka) >= 1_000_000:
        return f"Rp{angka / 1_000_000:.1f} jt".replace(".", ",").replace(",0 ", " ")
    if abs(angka) >= 1_000:
        return f"Rp{angka / 1_000:.0f} rb"
    return f"Rp{angka:.0f}"


def grafik_batang(x, y, label_x, format_y=None, label_tanggal=False):
    """Grafik batang statis (matplotlib), satu warna, sumbu dibuat samar."""
    fig = Figure(figsize=(10, 4), dpi=110)
    ax = fig.subplots()
    posisi = range(len(x))
    ax.bar(posisi, y, color=WARNA_GRAFIK, width=0.75, zorder=2)
    if label_tanggal:
        teks_x = [t.strftime("%d/%m") for t in x]    # tanpa nama bulan Inggris
        langkah = max(1, -(-len(teks_x) // 11))      # paling banyak 11 label (pembagian dibulatkan ke atas)
        ax.set_xticks(list(posisi)[::langkah], teks_x[::langkah])
    else:
        ax.set_xticks(list(posisi), [str(v) for v in x])
    ax.set_xlabel(label_x, color=WARNA_SUMBU, fontsize=12)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=format_y is None))
    if format_y:
        ax.yaxis.set_major_formatter(FuncFormatter(format_y))
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.8, zorder=0)
    for sisi in ("top", "right", "left"):
        ax.spines[sisi].set_visible(False)
    ax.spines["bottom"].set_color("#bdbdbd")
    ax.tick_params(colors=WARNA_SUMBU, length=0, labelsize=11)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------- keadaan sesi
st.session_state.setdefault("profil_pengguna", {})     # format buatan pengguna (hidup selama sesi)
profil_pengguna = st.session_state["profil_pengguna"]
semua_profil = {**lg.PROFIL_BAWAAN, **profil_pengguna}

# Pesan yang disiapkan sebelum st.rerun(): yang berhasil muncul sebagai toast,
# yang gagal sebagai kotak merah di bilah samping.
pesan = st.session_state.pop("pesan", None)
if pesan and pesan[0] == "success":
    st.toast(pesan[1], icon="✅")

# ---------------------------------------------------------------- bilah samping: format tersimpan
with st.sidebar:
    st.header("Format tersimpan")
    for nama in lg.PROFIL_BAWAAN:
        st.text(f"• {nama} (bawaan)")
    for nama in profil_pengguna:
        st.text(f"• {nama}")
    if profil_pengguna:
        st.download_button("Unduh format (profil.json)", lg.profil_ke_json(profil_pengguna),
                           file_name="profil.json", mime="application/json")
        hapus = st.selectbox("Hapus format", ["(pilih)"] + list(profil_pengguna))
        if hapus != "(pilih)" and st.button("Hapus"):
            profil_pengguna.pop(hapus)
            st.session_state["pesan"] = ("success", f"Format '{polos(hapus)}' dihapus.")
            st.rerun()
    st.caption("Format yang Anda ingat hanya ada selama halaman ini terbuka. "
               "Unduh supaya bisa dipakai lagi lain kali.")

    unggah_profil = st.file_uploader("Pakai format dari file (profil.json)", type=["json"],
                                     key="unggah_profil")
    if unggah_profil is not None and st.session_state.get("id_profil_diunggah") != unggah_profil.file_id:
        st.session_state["id_profil_diunggah"] = unggah_profil.file_id
        try:
            baru = lg.profil_dari_json(unggah_profil.getvalue(), nama_terlarang=lg.PROFIL_BAWAAN)
        except ValueError as e:
            st.session_state["pesan"] = ("error", f"File format tidak bisa dipakai: {e}")
        else:
            profil_pengguna.update(baru)
            st.session_state["pesan"] = ("success", f"{len(baru)} format dimuat: "
                                         + ", ".join(polos(n) for n in baru))
        st.rerun()
    if pesan and pesan[0] == "error":
        st.error(pesan[1])

# ---------------------------------------------------------------- judul + pilih data
st.title("Pembukuan QRIS")
st.write("Unggah laporan transaksi QRIS Anda, lalu lihat omzetnya.")

jenis_sumber = st.radio("Sumber data", ["Pakai contoh", "Unggah file"], horizontal=True,
                        label_visibility="collapsed")
if jenis_sumber == "Pakai contoh":
    pilihan_contoh = st.selectbox("Pilih contoh", list(FILE_CONTOH), label_visibility="collapsed")
    nama_file = FILE_CONTOH[pilihan_contoh]
    isi = (FOLDER_CONTOH / nama_file).read_bytes()
else:
    berkas = st.file_uploader("Laporan transaksi (CSV atau Excel)", type=["csv", "xlsx"],
                              key="unggah_laporan", label_visibility="collapsed")
    if berkas is None:
        st.info("Pilih file laporan transaksi (CSV atau Excel).")
        st.stop()
    nama_file, isi = berkas.name, berkas.getvalue()

kunci = f"{nama_file}-{len(isi)}"        # kunci widget: ganti file = pilihan di layar kembali ke awal
k_judul_manual, k_judul_nomor = f"hm_{kunci}", f"hn_{kunci}"

# ---------------------------------------------------------------- baca file + cari baris judul tabel
try:
    hasil_otomatis = baca(isi, nama_file, semua_profil)
except Exception as e:                                # file kosong, rusak, sandi aneh, dsb.
    st.error(f"File ini tidak bisa dibaca. {e}" if isinstance(e, ValueError)
             else "File ini tidak bisa dibaca. Pastikan file berupa CSV atau Excel (.xlsx).")
    st.stop()


def isi_baris_judul():
    """Pilihan baris judul tabel (jarang perlu; tebakan otomatis biasanya benar).
    Nilainya dibaca lewat st.session_state sebelum file dibaca ulang."""
    st.checkbox("Tentukan sendiri baris judul tabel", key=k_judul_manual,
                help="Baris judul tabel = baris berisi nama-nama kolom, misalnya 'Tanggal', 'Status'.")
    st.number_input("Baris judul tabel ada di baris ke-", min_value=1,
                    max_value=max(len(hasil_otomatis.baris), 1), value=hasil_otomatis.idx_header + 1,
                    key=k_judul_nomor, disabled=not st.session_state.get(k_judul_manual))


hasil, masalah_baca = hasil_otomatis, None
if st.session_state.get(k_judul_manual) and st.session_state.get(k_judul_nomor):
    try:
        hasil = baca(isi, nama_file, semua_profil, header_manual=int(st.session_state[k_judul_nomor]) - 1)
    except ValueError as e:
        masalah_baca = str(e)
tabel = hasil.tabel
if masalah_baca is None and tabel.empty:
    masalah_baca = "Tidak ada data di bawah baris judul tabel."
if masalah_baca is None and len(tabel.columns) > 60:
    masalah_baca = "Kolomnya terlalu banyak untuk laporan transaksi."
if masalah_baca:
    st.error(f"{masalah_baca} Coba ubah baris judul tabel di bawah ini.")
    with st.expander("Pengaturan lanjutan", expanded=True):
        isi_baris_judul()
    st.stop()

# ---------------------------------------------------------------- format dikenali atau pertanyaan kolom
petakan_manual = False
if hasil.nama_profil:
    st.markdown(f":green[✓ Format dikenali: **{polos(hasil.nama_profil)}**]")
    with st.expander("Pengaturan lanjutan"):
        petakan_manual = st.checkbox("Pilih kolom sendiri (abaikan format yang dikenali)",
                                     key=f"pu_{kunci}")
        isi_baris_judul()

if hasil.nama_profil and not petakan_manual:
    profil = semua_profil[hasil.nama_profil]
else:
    daftar = list(tabel.columns)
    k = f"{kunci}_{hasil.idx_header}"        # kunci dasar widget pemetaan
    with st.container(border=True):
        st.markdown("**Bantu kami membaca file Anda**")
        st.caption("Format file ini belum dikenal. Tebakan sudah diisi; ubah bila ada yang keliru.")
        st.dataframe(tabel.head(3), hide_index=True)

        a, b, c = st.columns(3)
        kol_waktu = a.selectbox("Kolom tanggal transaksi", daftar, key=f"kw_{k}",
                                index=tebak_kolom(daftar, ["dibuat", "waktu", "tanggal", "date", "time"]))
        kol_nominal = b.selectbox("Kolom jumlah uang", daftar, key=f"kn_{k}",
                                  index=tebak_kolom(daftar, ["nominal", "harga", "jumlah", "amount", "total"]))
        kol_status = c.selectbox("Kolom status", daftar, key=f"ks_{k}",
                                 index=tebak_kolom(daftar, ["status"]))

        nilai_status = sorted(tabel[kol_status].str.strip().dropna().unique())
        if len(nilai_status) > 50:
            st.error("Kolom status yang dipilih isinya terlalu beragam. Pilih kolom lain.")
            st.stop()
        bawaan_sukses = [s for s in nilai_status if s.casefold() in lg.KATA_STATUS_SUKSES]
        nilai_sukses = st.multiselect("Status yang berarti transaksi berhasil", nilai_status,
                                      default=bawaan_sukses, key=f"sk_{k}_{kol_status}")

        with st.expander("Pengaturan lanjutan"):
            kol_id = st.selectbox("Kolom nomor transaksi (untuk mendeteksi transaksi tercatat dua kali)",
                                  ["(tidak ada)"] + daftar, key=f"ki_{k}",
                                  index=tebak_kolom(daftar, ["no. transaksi", "id transaksi", "kode referensi",
                                                             "referensi", "id", "ref"], tambah_kosong=True))
            e, f = st.columns(2)
            nama_waktu = list(lg.PILIHAN_FORMAT_WAKTU)
            tebakan = lg.tebak_format_waktu(tabel[kol_waktu])
            pilih_waktu = e.selectbox("Bentuk tanggal di file", nama_waktu, key=f"fw_{k}_{kol_waktu}",
                                      index=nama_waktu.index(tebakan))
            format_waktu = lg.PILIHAN_FORMAT_WAKTU[pilih_waktu]
            if format_waktu == "":
                format_waktu = e.text_input("Kode format (contoh: %d-%m-%Y %H:%M)", key=f"fk_{k}").strip()
            nama_angka = list(lg.PILIHAN_FORMAT_ANGKA)
            tebakan = lg.tebak_format_angka(tabel[kol_nominal])
            idx_angka = next(i for i, v in enumerate(lg.PILIHAN_FORMAT_ANGKA.values()) if v == tebakan)
            pilih_angka = f.selectbox("Bentuk angka di file", nama_angka, key=f"fa_{k}_{kol_nominal}",
                                      index=idx_angka)
            ribuan, desimal = lg.PILIHAN_FORMAT_ANGKA[pilih_angka]
            nama_baru = st.text_input("Nama format", value=f"Format {Path(nama_file).stem}"[:60],
                                      key=f"np_{kunci}").strip()
            if not hasil.nama_profil:
                isi_baris_judul()

        profil = lg.buat_profil(kol_waktu, kol_nominal, kol_status,
                                "" if kol_id == "(tidak ada)" else kol_id,
                                format_waktu, ribuan, desimal, nilai_sukses, hasil.idx_header)

        if st.button("Ingat format ini", help="File dengan bentuk yang sama akan langsung dikenali."):
            if not nama_baru:
                st.error("Isi nama format di Pengaturan lanjutan.")
            elif nama_baru in lg.PROFIL_BAWAAN:
                st.error("Nama itu sudah dipakai. Ganti nama format di Pengaturan lanjutan.")
            elif not format_waktu:
                st.error("Isi kode format tanggal di Pengaturan lanjutan.")
            else:
                profil_pengguna[nama_baru] = profil
                st.session_state["pesan"] = ("success", f"Format '{polos(nama_baru)}' diingat. "
                                             "File serupa sekarang langsung dikenali.")
                st.rerun()

# ---------------------------------------------------------------- bersihkan + periksa
try:
    data = lg.terapkan_profil(tabel, profil)
except (ValueError, KeyError, TypeError) as e:
    st.error(f"Data belum bisa dibaca: {e}")
    st.stop()
cek = lg.periksa(data)
hasil_dashboard = lg.ringkas_dashboard(data)

# ---------------------------------------------------------------- dashboard
st.divider()
if hasil_dashboard is None:
    st.info("Belum ada transaksi berhasil yang terbaca. Periksa pilihan kolom dan status di atas.")
else:
    k1, k2, k3 = st.columns(3)
    k1.metric("Total omzet", lg.format_rupiah(hasil_dashboard["total_omzet"]), border=True)
    k2.metric("Transaksi berhasil", hasil_dashboard["jumlah_transaksi"], border=True)
    k3.metric("Rata-rata per transaksi", lg.format_rupiah(hasil_dashboard["rata_rata"]), border=True)

    if cek["waktu_gagal"] or cek["nominal_gagal"]:
        st.warning("Sebagian tanggal atau jumlah uang tidak terbaca, jadi tidak dihitung. "
                   "Coba ubah bentuk tanggal atau angka di Pengaturan lanjutan.")
    tidak_dihitung = cek["baris"] - hasil_dashboard["jumlah_transaksi"]
    if tidak_dihitung:
        st.caption(f"{tidak_dihitung} dari {cek['baris']} transaksi tidak dihitung "
                   "(gagal, belum selesai, atau tercatat dua kali).")

    st.subheader("Omzet per hari")
    harian = hasil_dashboard["omzet_per_hari"]
    st.pyplot(grafik_batang(harian.index, harian.values, "Tanggal",
                            format_y=rupiah_singkat, label_tanggal=True))

    st.subheader("Jumlah transaksi per jam")
    per_jam = hasil_dashboard["transaksi_per_jam"]
    if per_jam is None:
        st.caption("File ini tidak mencatat jam transaksi.")
    else:
        st.pyplot(grafik_batang(per_jam.index, per_jam.values, "Jam"))

    st.download_button(
        "Unduh laporan Excel", lg.buat_excel_hasil(data), type="primary",
        file_name=f"pembukuan_{Path(nama_file).stem}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        help="Berisi ringkasan, omzet per hari, dan daftar semua transaksi.")

# ---------------------------------------------------------------- rincian (tertutup)
with st.expander("Rincian pemeriksaan"):
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Baris data", cek["baris"])
    m2.metric("Tanggal tak terbaca", cek["waktu_gagal"])
    m3.metric("Angka tak terbaca", cek["nominal_gagal"])
    m4.metric("Tercatat dua kali", cek["id_ganda"])
    m5.metric("Tanpa nomor transaksi", cek["id_kosong"])
    if cek["id_ganda"]:
        st.caption("Transaksi dengan nomor yang sama hanya dihitung sekali.")
    if cek["id_kosong"]:
        st.caption("Transaksi tanpa nomor tetap dihitung, tetapi tidak bisa dicek apakah tercatat dua kali.")

    st.markdown("**Status transaksi**")
    st.dataframe(lg.ringkas_status(data), hide_index=True)

    if cek["waktu_gagal"] or cek["nominal_gagal"]:
        st.markdown("**Contoh baris yang tidak terbaca**")
        st.dataframe(lg.baris_gagal_baca(data, tabel))

    kol = profil["kolom"]
    nama_asli = {k: lg.cari_kolom(tabel.columns, kol.get(k)) for k in ("waktu", "nominal")}
    n5 = data.head(5)
    st.markdown("**Cara file dibaca (5 baris pertama)**")
    st.dataframe(pd.DataFrame({
        "baris di file": n5.index,
        "tanggal (di file)": tabel.loc[n5.index, nama_asli["waktu"]].values,
        "tanggal (terbaca)": n5["waktu"].astype(str).values,
        "jumlah (di file)": tabel.loc[n5.index, nama_asli["nominal"]].values,
        "jumlah (terbaca)": n5["nominal"].values,
        "status": n5["status"].values,
        "dihitung?": n5["sukses"].map({True: "ya", False: "tidak"}).values,
    }), hide_index=True)

    st.markdown("**Isi awal file**")
    st.dataframe(tabel_mentah(hasil.baris, hasil.idx_header))
