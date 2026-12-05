# Kisah Manis: Pengadaan (FR-05 dan FR-06)

Modul potongan D. Bergantung pada `kisah_manis` (potongan A), `kisah_manis_penerimaan` (potongan B), dan `purchase_stock`.

## Isi

- Data uji: **Gula Uji** (stok 3 di `WH/Stock`, pemasok CV Pemasok Gula Uji, waktu tunggu 3 hari) dan **Bahan Tanpa Pemasok Uji** (aturan min 5, maks 10). Modul tidak memuat pesanan pembelian.
- Peran Purchasing (`kisah_manis.group_purchasing`) mendapat Administrator Purchase, Pengguna Inventory, hak mengelola aturan pemesanan, dan menu Replenishment.
- Finance (`kisah_manis.group_finance`, tanpa grup tambahan) hanya membaca pesanan pembelian, penerimaan, dan barisnya pada gudang gerai akunnya, lewat menu **Purchase** dan tombol **Receipt**. Semua perubahan ditolak dan data jurnal tidak ditampilkan.
- Validasi: batas minimum dan maksimum tidak boleh negatif, dan minimum tidak boleh melebihi maksimum.
- Saat pengguna mengonfirmasi pesanan, setiap jumlah harus lebih dari nol dan setiap bahan harus terdaftar dipasok oleh pemasok yang dipilih.
- Tombol **Lock** baru dapat dipakai setelah seluruh jumlah diterima.
- Purchasing dapat menautkan permintaan pengadaan yang sudah diajukan pada tab **Other Information** pesanan.

## Batasan

- Jadwal pemesanan tidak diatur otomatis; jumlah untuk akhir pekan dan hari libur disesuaikan manual pada kolom To Order.
- Perkiraan persediaan tidak memperhitungkan permintaan pengadaan yang belum menjadi pesanan pembelian.
- Kelipatan kemasan memakai kolom bawaan **Multiple Quantity** pada Replenishment, yang perlu ditampilkan lewat pengaturan kolom.
- Pemeriksaan saat konfirmasi dan Lock tidak berlaku untuk data yang dimuat skrip sebagai superuser.

## Pasang dan uji

```powershell
docker compose run --rm web odoo -d km_m5_demo -i kisah_manis_pengadaan --stop-after-init --without-demo=all --no-http
```

```powershell
docker compose run --rm web odoo -d km_m5_uji_pengadaan -i kisah_manis_pengadaan --test-enable --test-tags /kisah_manis_pengadaan --stop-after-init --without-demo=all --no-http
```

Pada pengulangan di database uji yang sama, ganti `-i` dengan `-u`.
