# UC-04 dan UC-12 — Potongan C

## Seed demo UC-04/12

Setelah modul laporan dan akun demo terpasang, jalankan dari root proyek:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/seed_reports_demo.ps1
docker compose up -d
```

Skrip memakai database `km_m5_demo` (dapat diganti lewat `-Database`). Data sintetis
Susu UHT Sunda: stok awal 10 L, PO dan penerimaan 5 L, perpindahan 4 L ke Bar,
pemakaian Bar 1 L, serta rekap resmi dengan selisih -0,5 L yang belum dikoreksi.
Tambahan saldo akhirnya Gudang 11 L dan Bar 3 L; saldo lama tetap dipertahankan.
Jumlah laporan memakai mL. Pilih tanggal seed pada filter periode (dicetak skrip),
gerai Sunda, dan bahan Susu UHT. Gunakan `km_manager` untuk semua jenis laporan,
atau `km_operations` untuk ketersediaan dan riwayat.

Seed dilakukan dalam satu transaksi dan memeriksa kelima jenis informasi sebelum
commit. Marker database mencegah duplikasi saat dijalankan ulang; pengulangan
tidak mengubah tanggal transaksi atau mengembalikan data yang diedit manual.
Rekap selisih adalah fixture langsung pada model resmi, bukan demonstrasi alur
persetujuan stock opname. Data Dago tidak ditambahkan oleh skrip ini.

Add-on terpisah, Odoo 17. Tidak mengubah sumber modul A/B/D/E, grup native,
saldo, purchase order, atau transaksi. Dependensi: `kisah_manis_operations`
dan `kisah_manis_pengadaan`, serta `kisah_manis_stock_opname` beserta dependensinya.

Rencana implementasi: (1) pakai pemetaan dan peran A; (2) baca saldo serta
mutasi native untuk UC-04; (3) rekap pemakaian dan pengadaan untuk UC-12;
(4) sediakan titik integrasi selisih milik F; (5) uji akses dan tanpa mutasi.

Menu: **Kisah Manis → Persediaan dan Laporan**. Pilih gerai, lokasi/bahan
opsional, serta periode, lalu **Tampilkan / Perbarui**. Beberapa gerai dapat
dipilih untuk laporan lintas gerai sesuai cakupan akun.

- Ketersediaan: saldo terkini di lokasi tepat (bukan termasuk lokasi anak),
  reservasi, dan tersedia; ditampilkan dalam satuan pemakaian bahan.
  Bahan/lokasi tanpa pemetaan ditandai, bukan dianggap stok nol.
- Riwayat: hanya `stock.move` selesai; tanggal awal/akhir inklusif menurut
  zona waktu akun. Jumlah masuk positif dan keluar negatif. Perpindahan
  muncul pada kedua lokasi jika keduanya dipilih. Retur pemasok, pemakaian,
  dan penyesuaian dibedakan berdasarkan lokasi lawan transaksi.
- Pemakaian: rekap mutasi selesai menuju lokasi produksi virtual, per bahan
  dan lokasi. Tidak menjumlahkan kembali catatan operasi dengan mutasinya.
- Pengadaan: baris PO berdasarkan tanggal pesanan dan gudang gerai;
  kuantitas diterima neto terkini dari `qty_received`. Ini bukan laporan
  penerimaan historis pada tanggal akhir. Lokasi operasional bukan lokasi
  pengadaan. Status mencakup draf dan batal agar aktivitas dapat ditelusuri.
- Selisih: membaca `kisah.selisih.stok` dari rekap selesai atau arsip, disaring
  berdasarkan tanggal rekap (inklusif), gerai, lokasi native, bahan, dan perusahaan.
  Menampilkan snapshot tercatat, fisik, selisih awal/akhir, pemeriksaan ulang
  yang selesai, koreksi disahkan UC-11, dan status arsip. Snapshot tidak
  diganti saldo terkini setelah koreksi. Baris sesuai (selisih nol) tetap tampil.
  Koreksi UC-11 tercermin pada saldo dan riwayat native UC-04 tanpa mutasi tambahan.
  Integrasi ini membaca hasil resmi F; tidak menyalin atau membuat rekap UC-09
  menjadi rekap F secara otomatis.

Operasional dapat membaca ketersediaan/riwayat. Stock Keeper, Purchasing,
dan Manajemen dapat melihat laporan persediaan/pemakaian/selisih;
pengadaan hanya Purchasing dan Manajemen. Finance tidak mendapat hak baru.
Pembatasan gerai diperiksa di server termasuk saat hasil dibaca ulang.
Hasil sementara hanya milik pembuat dan dihitung ulang, bukan arsip permanen.
Laporan tidak memberikan akses langsung ke dokumen native yang dibaca
melalui `sudo`; kueri selalu dibatasi gerai, pemetaan, dan perusahaan aktif.

Instalasi pada database yang dipilih:

```powershell
docker compose run --rm -T web odoo -d km_m5_demo -i kisah_manis_reports --stop-after-init --without-demo=all --no-http
```

Uji pada database terpisah:

```powershell
docker compose run --rm -T web odoo -d km_m5_reports_test -i kisah_manis_reports --test-enable --test-tags /kisah_manis,/kisah_manis_penerimaan,/kisah_manis_pengadaan,/kisah_manis_operations,/kisah_manis_reports --stop-after-init --without-demo=all --no-http
```

Pada database uji yang sudah terpasang gunakan `-u`, bukan `-i`.

Upgrade dari versi laporan sebelum integrasi F:

```powershell
docker compose run --rm -T web odoo -d km_m5_demo -i kisah_manis_stock_opname -u kisah_manis_reports --stop-after-init --without-demo=all --no-http
```

Validasi integrasi F: 12 pengujian laporan dan stock opname lulus (0 gagal,
0 galat) pada `km_m5_reports_test`. Pengujian membuktikan koreksi yang
disetujui memperbarui saldo dan riwayat UC-04, sementara laporan UC-12 tetap
membaca snapshot resmi. Filter tanggal dan gerai juga diverifikasi.
Database demo belum di-upgrade oleh perubahan ini.

Validasi 2 Desember 2026 pada Odoo 17 melalui Docker:

- Enam metode pengujian laporan lulus, tanpa kegagalan atau galat.
- Suite gabungan menjalankan 68 pengujian: dua gagal pada modul A,
  `test_account_edit_preserves_transitive_role_groups` dan
  `test_account_edit_replaces_role_and_scope`.
- Kedua kegagalan yang sama direproduksi pada upgrade database pembanding
  `km_m5_reports_baseline`, dengan A/B/D/E terpasang dan tanpa modul laporan.
  Ini masalah pengujian/integrasi peran yang sudah ada; sumber modul A
  tidak diubah oleh implementasi ini.
- Instalasi, pemuatan XML/ACL, kuantitas dan konversi satuan, akses lintas
  gerai, pencabutan cakupan, privasi hasil, penolakan peran, dan tidak adanya
  mutasi akibat laporan diuji. Pemeriksaan visual melalui browser belum dilakukan.
