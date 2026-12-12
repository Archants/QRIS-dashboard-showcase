"""Uji tampilan app.py tanpa browser (Streamlit AppTest). Jalankan:   python -m pytest"""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parent.parent / "app.py")


def buka(pilihan=None):
    at = AppTest.from_file(APP, default_timeout=60).run()
    if pilihan:
        next(s for s in at.main.selectbox if s.label == "Pilih contoh").set_value(pilihan).run()
    return at


def metrik(at, label):
    return next(m.value for m in at.metric if m.label == label)


def test_dibuka_langsung_menampilkan_dashboard_contoh_gopay():
    at = buka()
    assert not at.exception and not at.error
    assert any("Format dikenali" in m.value and "GoPay Merchant" in m.value for m in at.markdown)
    assert metrik(at, "Total omzet") == "Rp6.843.000"
    assert metrik(at, "Transaksi berhasil") == "299"


@pytest.mark.parametrize("pilihan,omzet,jumlah", [
    ("Contoh 2: laporan format lain", "Rp6.578.000", "292"),
    ("Contoh 3: laporan dengan judul di atas tabel", "Rp6.457.000", "286"),
])
def test_format_belum_dikenal_ditebak_dengan_benar(pilihan, omzet, jumlah):
    at = buka(pilihan)
    assert not at.exception and not at.error
    assert any("Bantu kami membaca file Anda" in m.value for m in at.markdown)
    assert metrik(at, "Total omzet") == omzet
    assert metrik(at, "Transaksi berhasil") == jumlah


def test_ingat_format_lalu_dikenali_otomatis():
    at = buka("Contoh 2: laporan format lain")
    next(b for b in at.button if b.label == "Ingat format ini").click().run()
    assert not at.exception
    assert [t.value for t in at.toast if "diingat" in t.value]          # pesan muncul sebagai toast
    assert any("Format dikenali" in m.value and "contoh" in m.value for m in at.markdown)
    assert metrik(at, "Total omzet") == "Rp6.578.000"


def test_unggah_file_tanpa_file_meminta_unggah():
    at = buka()
    at.radio[0].set_value("Unggah file").run()
    assert not at.exception
    assert any("Pilih file laporan" in i.value for i in at.info)


def test_baris_judul_manual_yang_salah_menampilkan_pesan_bukan_error_program():
    at = buka()
    at.checkbox(key=next(c.key for c in at.checkbox if c.label.startswith("Tentukan sendiri"))).check().run()
    nomor = next(n for n in at.number_input if n.label.startswith("Baris judul tabel"))
    nomor.set_value(nomor.max).run()                     # baris terakhir: tidak ada data di bawahnya
    assert not at.exception
    assert at.error and "baris judul tabel" in at.error[0].value
