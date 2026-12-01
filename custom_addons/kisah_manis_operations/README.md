# Perpindahan dan penghitungan fisik

Potongan E, FR-08 dan FR-09, Odoo 17. Memerlukan `kisah_manis_penerimaan` (Potongan B).

```powershell
docker compose run --rm -T web odoo -d NAMA_DATABASE -i kisah_manis_operations --stop-after-init --without-demo=all --no-http
```

Menu berada di Kisah Manis → Perpindahan dan Penghitungan. Stock Keeper memilih permintaan operasional berstatus Diajukan, lalu mencatat perpindahan. Petugas divisi tujuan mengonfirmasi penerimaan. Petugas operasional mencatat pemakaian. Setiap transaksi memuat satu bahan; beberapa transaksi dapat memenuhi permintaan yang sama. Saldo berpindah hanya setelah konfirmasi. Pengiriman ulang tindakan memakai mutasi yang sudah tercatat.

Saldo dan riwayat memakai `stock.quant` dan `stock.move` Odoo. Satuan transaksi dikonversi ke satuan produk. Pemakaian memindahkan bahan ke lokasi produksi virtual produk. Jumlah harus positif, sesuai pembulatan satuan, dan tersedia setelah reservasi. Alur ini memakai produk tanpa pelacakan lot/nomor seri.

Perpindahan ditautkan melalui `request_id` ke `km.material.request`. Konfirmasi menghasilkan `stock.picking` internal dan menautkannya ke `picking_ids` permintaan. Gerai, tujuan, bahan, dan sisa kebutuhan diperiksa. Pemenuhan tetap Diproses sampai seluruh jumlah setiap bahan terpenuhi. Bahan yang sudah dipetakan dapat dipenuhi lebih dahulu; permintaan belum selesai jika masih ada bahan tanpa pemetaan. Jumlah terpenuhi dihitung dari transaksi E yang telah dikonfirmasi. Data inti permintaan terkunci selama memiliki transaksi E, dan tautan perpindahan terkonfirmasi tidak dapat dilepas. Nomor permintaan juga disalin ke `request_reference` dan asal mutasi serta harus sesuai dengan permintaan yang dipilih. Transaksi terkonfirmasi dari versi lama tetap tersimpan tanpa menebak tautan permintaannya; draf lama harus ditautkan sebelum dikonfirmasi.

Head Divisi menjadwalkan penghitungan. Hasil dalam satuan pemakaian bahan diisi oleh petugas yang ditugaskan. Nilai nol sah setelah tombol Simpan Hasil ditekan. Rekap selesai setelah seluruh baris tersimpan, lalu terkunci. Penghitungan tidak menerapkan koreksi stok. Potongan F dapat membaca `km.physical.count` berstatus `done` dan `line_ids` untuk lokasi, bahan, satuan, serta jumlah fisiknya.

`data/native_inventory.xml` memuat lokasi pada pemasangan tanpa data demo. Gudang gerai dipetakan dahulu melalui `km.branch._seed_native_links`. Lokasi dan gudang yang sudah dipetakan digunakan kembali. Bar, Kitchen, dan lokasi stok gudang berada sejajar di bawah lokasi induk gudang Odoo. Saat upgrade, Bar/Kitchen yang sebelumnya merupakan anak langsung lokasi stok gudang dipindahkan ke lokasi induk tersebut; ID, saldo, dan riwayat mutasinya tetap tersimpan. Pemisahan ini mencegah kueri stok Gudang ikut menjumlahkan stok Bar/Kitchen. ID lengkap yang dapat dipakai modul lain adalah sebagai berikut.

| ID XML dengan awalan `kisah_manis_operations.` | Record Odoo |
| --- | --- |
| `stock_warehouse_sunda`, `stock_location_sunda` | Gudang bawaan dan WH/Stock, dipetakan sebagai Gudang Sunda |
| `stock_location_bar_sunda`, `stock_location_kitchen_sunda` | Bar dan Kitchen terpisah, sejajar dengan WH/Stock |
| `stock_warehouse_dago`, `stock_location_dago` | Gudang Dago dan lokasi stok utamanya |
| `stock_location_bar_dago`, `stock_location_kitchen_dago` | Bar dan Kitchen terpisah, sejajar dengan lokasi stok gudang Dago |

Pemasangan mempertahankan pengaturan Purchase **Lock Confirmed Orders**. Kesepakatan tim mengharuskan pengaturan ini mati (`po_lock = edit`).

```powershell
docker compose run --rm -T web odoo -d NAMA_DATABASE_UJI -i kisah_manis,kisah_manis_pengadaan,kisah_manis_penerimaan,kisah_manis_operations --test-enable --test-tags /kisah_manis,/kisah_manis_pengadaan,/kisah_manis_penerimaan,/kisah_manis_operations --stop-after-init --without-demo=all --no-http
```

Gunakan `-u` untuk mengulang pada database uji yang sudah terpasang. Untuk memperbarui E lama, pasang B dengan `-i kisah_manis_penerimaan` dan perbarui E dengan `-u kisah_manis_operations` dalam perintah yang sama. Data sintetis E berada di `demo/operations.xml`. Data tersebut berisi akun tanpa kata sandi bawaan, acuan produk kopi demo, permintaan OP-001 yang telah diajukan, draf perpindahan/pemakaian, dan rencana penghitungan. Tetapkan kata sandi secara lokal dan isi saldo awal melalui `km.opening` sebelum demonstrasi.
