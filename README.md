# Kisah Manis: Sistem Inventori dan Pengadaan Terpadu

Sistem inventori dan pengadaan untuk jaringan kafe **Kisah Manis**, dibangun di atas Odoo Community 17.0. Satu sistem untuk memesan bahan ke pemasok, menerima barang, memantau stok di Gudang, Bar, dan Kitchen, serta menyelesaikan selisih stok opname.

| | |
| --- | --- |
| Kelompok | G09 |
| Kelas | K02 |
| Mata kuliah | IF3141 Sistem Informasi |
| Sistem | Sistem Inventori dan Pengadaan Terpadu Kisah Manis |
| Perusahaan | Kisah Manis |

## Tim

| NIM | Nama | Bagian |
| --- | --- | --- |
| 13524038 | An-Dafa Anza Avansyah | Akun, peran, dan data master |
| 13524125 | Muhammad Rafi Akbar | Permintaan, penerimaan, dan retur bahan |
| 13524083 | Mahmudia Kimdaro Amin | Ketersediaan, riwayat, dan laporan |
| 13524131 | Amanda Aurellia Salsabilla | Parameter pengadaan dan pesanan pembelian |
| 13524092 | Timothy Bernard Soeharto | Perpindahan, pemakaian, dan hitung fisik |
| 13524137 | Reysha Syafitri Mulya Ramadhan | Selisih, koreksi, dan arsip stock opname |

## Tentang Sistem

Kisah Manis memiliki lebih dari satu gerai (dalam sistem ini Gerai Sunda dan Gerai Dago), dan tiap gerai memiliki tiga lokasi persediaan: Gudang, Bar, dan Kitchen. Sebelumnya, pencatatan bahan, pemesanan ke pemasok, dan penghitungan fisik berjalan sendiri-sendiri. Akibatnya stok sulit ditelusuri dan selisih baru diketahui setelah terlambat.

Sistem ini menyatukan seluruh alur tersebut pada Odoo (modul Inventory dan Purchase) dengan modul tambahan buatan kelompok. Data dipisahkan per gerai. Setiap pengguna masuk dengan perannya dan hanya melihat serta mengubah data sesuai peran dan gerainya, sehingga tanggung jawab tiap pihak jelas dan jejak perubahan tercatat.

## Fitur Utama

- **Pengadaan:** aturan pemesanan ulang per bahan, usulan jumlah pesan, pesanan pembelian ke pemasok, dan status pengadaan dari RFQ sampai terkunci.
- **Penerimaan dan retur:** penerimaan barang dari pesanan, pencatatan ketidaksesuaian, dan retur ke pemasok.
- **Persediaan:** ketersediaan bahan per lokasi, riwayat perpindahan, dan laporan.
- **Operasional:** perpindahan antarlokasi dan pencatatan pemakaian bahan di Bar dan Kitchen.
- **Stock opname:** perhitungan selisih, investigasi, pemeriksaan ulang oleh petugas, usulan dan persetujuan koreksi, serta arsip hasil yang terkunci.
- **Hak akses:** sembilan akun demo dengan batas peran dan gerai.

## Cara Menjalankan

Prasyarat: Docker Desktop terpasang dan berjalan. Odoo hanya dijalankan lewat Docker. Jalankan dari folder repo.

**1. Siapkan berkas lingkungan.** Isi `POSTGRES_USER` dan `POSTGRES_PASSWORD` dengan nilai bebas, dan atur `ODOO_DB_NAME=km_m5_demo`.

```powershell
copy .env.example .env
```

**2. Nyalakan layanan.** Hasil yang diharapkan: layanan `db` dan `web` berstatus running.

```powershell
docker compose up -d
docker compose ps
```

**3. Pasang modul.** Hasil yang diharapkan: perintah selesai tanpa galat.

```powershell
docker compose run --rm web odoo -d km_m5_demo -i kisah_manis,kisah_manis_penerimaan,kisah_manis_pengadaan,kisah_manis_operations,kisah_manis_stock_opname,kisah_manis_reports --stop-after-init --without-demo=all
```

**4. Muat akun demo.** Saat diminta kata sandi, masukkan `KisahManis2026`. Hasil yang diharapkan: pesan "Data demo Kisah Manis termuat".

```powershell
.\scripts\setup_km_demo.ps1
```

**5. Buka sistem.** Kunjungi `http://localhost:8069` (atau port pada `ODOO_PORT`) dan masuk dengan akun pada tabel di bawah. Hasil yang diharapkan: menu Inventory, Purchase, dan Stock Opname tampil sesuai peran.

## Akun Demo

Semua akun memakai kata sandi `KisahManis2026`. Kata sandi ini khusus demo lokal dan harus diganti bila sistem dipakai sungguhan.

| Peran | Login | Cakupan |
| --- | --- | --- |
| Operasional Bar dan Kitchen | `km_operations` | Bar Sunda |
| Operasional Bar dan Kitchen | `km_dago` | Bar Dago |
| Head Divisi | `km_head` | Head Bar Sunda |
| Head Divisi | `km_kitchen` | Head Kitchen Sunda |
| Stock Keeper | `km_keeper` | Sunda |
| Purchasing | `km_purchasing` | Sunda |
| Manajemen (Store Manager) | `km_manager` | Sunda dan Dago |
| Finance | `km_finance` | Sunda |
| Pengelola Sistem | `km_system` | Sunda dan Dago |

## Alur Pengadaan dalam Gambar

Masuk sebagai `km_purchasing`, lalu `km_finance` untuk langkah terakhir.

| Langkah | Tampilan |
| --- | --- |
| Aturan pemesanan ulang bahan, kolom To Order terisi | ![Aturan pemesanan ulang](docs/img/P-D.02.png) |
| Batas minimum yang melebihi maksimum ditolak | ![Parameter ditolak](docs/img/P-D.03.png) |
| Order Once membentuk RFQ berstatus Draft | ![RFQ terbentuk](docs/img/P-D.04.png) |
| Confirm Order menjadi Purchase Order | ![Pesanan terkonfirmasi](docs/img/P-D.09.png) |
| Penerimaan divalidasi, kolom Received terisi | ![Penerimaan barang](docs/img/P-D.13.png) |
| Finance dapat melihat pesanan tanpa mengubahnya | ![Tampilan Finance](docs/img/P-D.16.png) |

## Alur Stock Opname

Masuk sebagai `km_head`, buka Inventory > Stock Opname > Selisih Persediaan, lalu jalankan berurutan: Hitung Selisih, investigasi, Minta Pemeriksaan Ulang, hasil cek ulang oleh petugas, Buat Usulan Koreksi, Tinjau Usulan, dan Setujui dan Arsipkan. Hasil yang diharapkan: saldo bahan berubah sesuai koreksi, dan rekap berstatus Selesai dengan nomor arsip dan kunci.

## Batasan

1. Jadwal pemesanan tidak tersedia sebagai parameter. Odoo menyediakan batas minimum dan maksimum, kelipatan kemasan, dan waktu tunggu pemasok. Pemesanan dijalankan manual lewat Replenishment.
2. Forecast pada Replenishment memperhitungkan RFQ berstatus Draft, tetapi tidak memperhitungkan permintaan bahan dari fitur permintaan.
3. Pesanan pembelian tidak terkunci otomatis saat penerimaan lengkap. Penguncian dilakukan dengan tombol Lock. Odoo menamai status ini Locked, sedangkan dokumen rancangan menyebut Selesai.
4. Nama status mengikuti Odoo (RFQ, Purchase Order, Locked).
5. Jumlah pesanan di atas batas maksimum tidak dibatasi, dan beberapa usulan untuk pemasok yang sama digabung dalam satu RFQ Draft.
6. Validasi pesanan (jumlah positif, pemasok sesuai bahan) berlaku untuk pengguna biasa dan dapat dilewati proses sistem berhak penuh.
7. Mata uang database demo masih USD.
8. Gudang Dago belum dipetakan ke lokasi Odoo, sehingga alur lengkap didemokan di Gerai Sunda.
9. Persetujuan koreksi stock opname hanya untuk Head Divisi. Penyesuaian saldonya dijalankan sistem atas nama persetujuan itu, karena Odoo mewajibkan peran Stock Manager untuk penyesuaian stok.
10. Akun demo tidak memiliki alamat email, sehingga tidak ada email keluar.

## Kesimpulan dan Saran

Sistem menyatukan pengadaan, penerimaan, persediaan, dan stock opname Kisah Manis pada satu platform dengan hak akses sesuai peran dan gerai. Alur utama dari aturan pemesanan ulang sampai arsip stock opname dapat dijalankan dari database bersih.

Pengembangan berikutnya yang paling berguna adalah penjadwalan pemesanan, penguncian pesanan otomatis saat penerimaan lengkap, pemetaan Gudang Dago, dan pengujian lintas modul yang lebih menyeluruh.
