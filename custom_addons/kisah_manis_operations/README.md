# Perpindahan dan penghitungan fisik

Potongan E, FR-08 dan FR-09, Odoo 17. Pasang setelah `kisah_manis`.

```powershell
docker compose run --rm -T web odoo -d NAMA_DATABASE -i kisah_manis_operations --stop-after-init --without-demo=all --no-http
```

Menu berada di Kisah Manis → Perpindahan dan Penghitungan. Stock Keeper mencatat perpindahan. Petugas divisi tujuan mengonfirmasi penerimaan. Petugas operasional mencatat pemakaian. Setiap transaksi memuat satu bahan dan dapat merujuk nomor permintaan yang sama. Saldo berpindah hanya setelah konfirmasi. Pengiriman ulang tindakan memakai mutasi yang sudah tercatat.

Saldo dan riwayat memakai `stock.quant` dan `stock.move` Odoo. Satuan transaksi dikonversi ke satuan produk. Pemakaian memindahkan bahan ke lokasi produksi virtual produk. Jumlah harus positif, sesuai pembulatan satuan, dan tersedia setelah reservasi. Alur ini memakai produk tanpa pelacakan lot/nomor seri. Nomor permintaan operasional disimpan dalam `request_reference` dan `stock.move.origin`; relasi langsung ke model permintaan Potongan B menunggu model tersebut tersedia.

Head Divisi menjadwalkan penghitungan. Hasil dalam satuan pemakaian bahan diisi oleh petugas yang ditugaskan. Nilai nol sah setelah tombol Simpan Hasil ditekan. Rekap selesai setelah seluruh baris tersimpan, lalu terkunci. Penghitungan tidak menerapkan koreksi stok. Potongan F dapat membaca `km.physical.count` berstatus `done` dan `line_ids` untuk lokasi, bahan, satuan, serta jumlah fisiknya.

`data/native_inventory.xml` memuat lokasi pada pemasangan tanpa data demo. Gudang gerai dipetakan dahulu melalui `km.branch._seed_native_links`. Lokasi dan gudang yang sudah dipetakan digunakan kembali. ID lengkap yang dapat dipakai modul lain adalah sebagai berikut.

| ID XML dengan awalan `kisah_manis_operations.` | Record Odoo |
| --- | --- |
| `stock_warehouse_sunda`, `stock_location_sunda` | Gudang bawaan dan WH/Stock, dipetakan sebagai Gudang Sunda |
| `stock_location_bar_sunda`, `stock_location_kitchen_sunda` | Bar dan Kitchen terpisah di bawah WH/Stock |
| `stock_warehouse_dago`, `stock_location_dago` | Gudang Dago dan lokasi stok utamanya |
| `stock_location_bar_dago`, `stock_location_kitchen_dago` | Bar dan Kitchen terpisah di bawah gudang Dago |

Pemasangan mempertahankan pengaturan Purchase **Lock Confirmed Orders**. Kesepakatan tim mengharuskan pengaturan ini mati (`po_lock = edit`).

```powershell
docker compose run --rm -T web odoo -d NAMA_DATABASE_UJI -i kisah_manis,kisah_manis_pengadaan,kisah_manis_operations --test-enable --test-tags /kisah_manis,/kisah_manis_pengadaan,/kisah_manis_operations --stop-after-init --without-demo=all --no-http
```

Gunakan `-u` untuk mengulang pada database uji yang sudah terpasang. Data sintetis E berada di `demo/operations.xml`. Data tersebut berisi akun tanpa kata sandi bawaan, acuan produk kopi demo, OP-001 sebagai referensi, draf perpindahan/pemakaian, dan rencana penghitungan. Tetapkan kata sandi secara lokal dan isi saldo awal melalui `km.opening` sebelum demonstrasi.
