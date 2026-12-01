# IF3141 Sistem Informasi — Template Odoo

Template tugas besar IF3141: Odoo 17 + PostgreSQL 16 lewat Docker. Yang Anda buat adalah **modul (addon)** Odoo. Contoh modul yang benar ada di `custom_addons/starter_cats`.

## Kisah Manis | Fondasi MS5 Potongan A

Add-on `kisah_manis` menyediakan data acuan fiktif untuk Potongan A dan rujukan bagi FR-05/06, FR-08/09, serta FR-10/11. Jalankan dari root repo kelompok setelah checkout branch yang memuat add-on ini.

### Pasang dan jalankan

1. Jalankan Docker Desktop atau Docker Engine. Salin `.env.example` ke `.env` jika belum ada. Isi `POSTGRES_USER` dan `POSTGRES_PASSWORD` untuk PostgreSQL lokal. Jika volume sudah ada, gunakan kredensial volume tersebut.
2. Jalankan perintah PowerShell berikut untuk memasang data bersama dan akun latihan pada database terpisah. Masukkan kata sandi demo minimal 12 karakter saat diminta. Pengulangan menjaga akun, cakupan, dan kata sandi yang sudah tersimpan.

   ```powershell
   .\scripts\setup_km_demo.ps1 -Database km_m5_native_demo
   ```

   Untuk memasang data bersama tanpa akun latihan pada database kosong, gunakan `-i`. Untuk database yang sudah memasang Kisah Manis, gunakan `-u`.

   ```powershell
   docker compose up -d db
   docker compose run --rm -T web odoo -d km_m5_native_clean -i kisah_manis --stop-after-init --without-demo=all --no-http
   docker compose run --rm -T web odoo -d km_m5_native_demo -u kisah_manis --stop-after-init --without-demo=all --no-http
   ```

3. Jalankan Odoo demo dan buka [Login](http://127.0.0.1:8070/web/login?db=km_m5_native_demo), lalu pilih **Kisah Manis**.

   ```powershell
   docker compose run -d --name kisah-manis-m5-native -p 127.0.0.1:8070:8069 web odoo -d km_m5_native_demo '--db-filter=^km_m5_native_demo$' --no-database-list --without-demo=all
   ```

   Jika port 8070 terpakai, ganti port di kiri pemetaan dan pada URL. Gunakan `docker start kisah-manis-m5-native` pada sesi berikutnya dan `docker stop kisah-manis-m5-native` saat selesai.

| Login demo | Peran dan cakupan |
| --- | --- |
| `km_operations` | Operasional Bar Sunda |
| `km_dago` | Operasional Bar Dago |
| `km_head`, `km_kitchen` | Head Bar Sunda dan Head Kitchen Sunda |
| `km_keeper` | Stock Keeper Sunda |
| `km_purchasing` | Purchasing Sunda |
| `km_manager` | Store Manager Sunda dan Dago |
| `km_system` | Pengelola Sistem Sunda dan Dago |
| `km_finance` | Finance Sunda. Baca pesanan dan penerimaan terkait melalui menu **Finance**. |

Pengelola Sistem menetapkan peran dan cakupan. Finance melihat pesanan berdasarkan gudang pada **Deliver To** serta penerimaan yang terkait pada gerainya. Head Divisi tetap peran teknis dalam Operasional dengan otorisasi terpisah untuk validasi bahan. Pembuatan dan pemrosesan transaksi native memakai peran Purchase dan Inventory Odoo yang ditetapkan tim.

### Rujukan XML lintas potongan

Gunakan awalan `kisah_manis.` untuk ID lokal pada tabel. `data/shared_master.xml`, `data/native_inventory.xml` dan `data/native_links.xml` dimuat saat pemasangan dengan `--without-demo=all`. Dependensi `purchase_stock` menyediakan Purchase dan Inventory. Tambahkan `kisah_manis` ke `depends` pada manifest add-on yang memakai rujukan ini.

| Gerai (`km.branch`) | Gudang, Bar, Kitchen (`km.location`) | `stock.warehouse` | Gudang, Bar, Kitchen (`stock.location`) |
| --- | --- | --- | --- |
| `branch_sunda` | `warehouse_sunda`, `bar_sunda`, `kitchen_sunda` | `stock.warehouse0` | `stock.stock_location_stock`, `stock_location_bar_sunda`, `stock_location_kitchen_sunda` |
| `branch_dago` | `warehouse_dago`, `bar_dago`, `kitchen_dago` | `stock_warehouse_dago` | `stock_location_dago`, `stock_location_bar_dago`, `stock_location_kitchen_dago` |

| Acuan bahan (`km.ingredient`) | Gerai / divisi | Satuan terima → pakai | Pemasok dan pasangan |
| --- | --- | --- | --- |
| Biji Kopi Arabika · `ingredient_coffee` | Sunda / Bar | kg → g | `supplier_kopi` / `supply_kopi` (3 hari) |
| Gula Aren Bubuk · `ingredient_sugar` | Sunda / Bar | kg → g | Draf untuk peninjauan |
| Susu UHT · `ingredient_milk_sunda` | Sunda / Bar | L → mL | `supplier_kopi` / `supply_milk_sunda` (2 hari), `supplier_dairy_farm` / `supply_dairy_milk` |
| Sirup Vanila · `ingredient_vanilla_sunda` | Sunda / Bar | L → mL | `supplier_kopi` / `supply_vanilla_sunda` (3 hari) |
| Tepung Terigu · `ingredient_flour_sunda` | Sunda / Kitchen | kg → g | `supplier_baking_sunda` / `supply_flour_sunda` (2 hari) |
| Mentega Tawar · `ingredient_butter_sunda` | Sunda / Kitchen | kg → g | `supplier_baking_sunda` / `supply_butter_sunda` (3 hari) |
| Biji Kopi Arabika Dago · `ingredient_dago` | Dago / Bar | kg → g | Draf pembanding cakupan |
| Teh Hitam · `ingredient_tea_dago` | Dago / Bar | kg → g | `supplier_beverage_dago` / `supply_tea_dago` (4 hari) |
| Bubuk Kakao · `ingredient_cocoa_dago` | Dago / Kitchen | kg → g | `supplier_kitchen_dago` / `supply_cocoa_dago` (3 hari) |
| Beras Putih · `ingredient_rice_dago` | Dago / Kitchen | kg → g | `supplier_kitchen_dago` / `supply_rice_dago` (2 hari) |

`supplier_*` merujuk ke `km.supplier` dan `supply_*` ke `km.supply.line`. Lima kontak native memakai ID `partner_kopi`, `partner_baking_sunda`, `partner_beverage_dago`, `partner_kitchen_dago`, dan `partner_dairy_farm`. Relasi Purchase tersedia melalui `supplierinfo_id` dan ID `seller_kopi`, `seller_milk_sunda`, `seller_vanilla_sunda`, `seller_flour_sunda`, `seller_butter_sunda`, `seller_tea_dago`, `seller_cocoa_dago`, `seller_rice_dago`, dan `seller_dairy_milk`. Harga pemasok fiktif. Delapan bahan sudah tervalidasi sebagai bagian dari data awal.

ID produk native meliputi `product_coffee`, `product_sugar`, `product_milk_sunda`, `product_vanilla_sunda`, `product_flour_sunda`, `product_butter_sunda`, `product_tea_dago`, `product_cocoa_dago`, dan `product_rice_dago`. Kopi kedua gerai memakai satu produk dengan saldo per lokasi. Sunda memakai gudang standar Odoo. Gudang Dago memakai lokasi internal yang dibentuk oleh gudang `KMDG`.

Untuk FR-05/06 dan FR-08/09 gunakan `stock_warehouse_id`, `stock_location_id`, `product_id`, `partner_id`, dan `supplierinfo_id` untuk transaksi native. FR-10/11 dapat merujuk acuan `km.*` dan produk/lokasi yang sama. Pemuatan relasi mempertahankan pemetaan yang sudah terisi. Jika database memiliki pemetaan manual, tinjau kesesuaian produk, satuan, pemasok, dan gudang sebelum upgrade.

### Fixture MS4 dan saldo Inventory

- Pemuat demo menambahkan resep Kopi Hitam Arabika 18 g per porsi (`menu_kopi`, `recipe_kopi`) dan dua draf stok awal (`opening_warehouse`, `opening_bar`). Saldo bertambah saat **Catat Stok Awal di Inventory** berhasil untuk bahan tervalidasi dan lokasi terpetakan yang memenuhi syarat. Mutasi Inventory terlacak lewat `stock_move_id`. Saldo berasal dari `stock.quant` dan riwayat dari `stock.move`.
- Fixture susu menggunakan `ingredient_milk_sunda`, `product_milk_sunda`, dan `partner_dairy_farm`. Satu kemasan 1 L dihitung sebagai 1 satuan pada Purchase dan Inventory dan 1.000 `uom_millilitre` untuk pemakaian. Skenario Gudang Sunda mencatat stok pembuka 20, mengonfirmasi P00001 sebanyak 10, memvalidasi penerimaan hingga saldo 30, lalu mengembalikan 2 hingga saldo 28.
- Uji pengadaan memakai Gula Uji dengan rute Buy, lead time 3 hari, trigger Manual, stok 3, minimum 5, dan maksimum 20. Odoo mengusulkan 17. Pembelian 10 menghasilkan RFQ, prakiraan 13 dan sisa usulan 0. Pesanan susu berjalan di fixture terpisah. Odoo native menyimpan minimum 30 dan maksimum 20 serta menghitung usulan dari angka yang lebih besar. Aturan validasi parameter FR-05 perlu diuji pada add-on pemiliknya.
- Add-on FR-05, FR-07, dan layanan `CatatanStokBersama` belum tersedia di branch yang ditinjau. Setelah tersedia, gunakan ID di atas untuk menguji usulan FR-05 dan pemeriksaan selisih FR-07. Layanan bersama perlu membaca saldo dan riwayat Inventory dari `stock.quant` dan `stock.move`.

### Jalankan uji Potongan A

```powershell
docker compose run --rm -T web odoo -d km_m5_native_test -i kisah_manis --test-enable --test-tags /kisah_manis --stop-after-init --without-demo=all --no-http
```

Gunakan database uji terpisah. Untuk menguji upgrade, pasang revisi lama pada database uji lalu jalankan perintah dengan `-u kisah_manis` dari revisi baru. Suite memeriksa rujukan native, akses Finance, saldo Inventory, skenario pengadaan, serta regresi A-05 → A-02 ketika izin Ubah Operasional dicabut.

## Prasyarat

- Docker (Docker Desktop di Windows/Mac) dan Git
- Python 3.11 — opsional, hanya untuk lint/IDE (bukan untuk menjalankan Odoo)

## Quick Start

```bash
cp .env.example .env        # Windows: copy .env.example .env
# ubah POSTGRES_PASSWORD di .env
docker compose up -d
```

Buka http://localhost:8069. Pada start pertama Odoo membuat database `odoo_app` (nama dari `ODOO_DB_NAME`); tunggu beberapa saat sampai halaman login muncul. Login awal: `admin` / `admin`. **Ganti password admin** setelah login.

## Commands

| Keperluan | Perintah |
|---|---|
| Mulai | `docker compose up -d` |
| Lihat log | `docker compose logs -f web` |
| Berhenti (data tetap) | `docker compose down` |
| Berhenti dan **MENGHAPUS data** | `docker compose down -v` |
| Setelah mengubah Python | `docker compose restart web` |
| Install modul | `docker compose run --rm web odoo -d odoo_app -i starter_cats --stop-after-init` |
| Upgrade modul | `docker compose run --rm web odoo -d odoo_app -u starter_cats --stop-after-init` |
| Test modul | `docker compose run --rm web odoo -d odoo_test -i starter_cats --test-enable --test-tags /starter_cats --stop-after-init --without-demo=all` |
| Backup database | `./scripts/export_db.sh` (Windows: `scripts\export_db.cmd`) |
| Restore database | `./scripts/import_db.sh` (Windows: `scripts\import_db.cmd`) |

Catatan:

- Gunakan `docker compose run --rm web odoo ...`, bukan `exec`: hanya `run` melewati entrypoint yang memasang koneksi database dari `.env`.
- Perubahan file XML dan Python dimuat ulang otomatis (`--dev=reload,xml`); perubahan model (field baru) tetap perlu **Upgrade modul**.
- Menjalankan test untuk kedua kalinya pada `odoo_test` yang sama: ganti `-i` dengan `-u`.
- Backup menyimpan dump database dan filestore ke `dump/` (tidak di-commit). Restore **menimpa** database `ODOO_DB_NAME`; jika restore gagal, skrip berhenti dengan kode error dan `web` dibiarkan mati. Dump harus dipulihkan ke nama database yang sama dengan saat di-export, karena filestore Odoo disimpan per nama database.

## Data: XML untuk tim, dump untuk pribadi

- Data awal atau referensi yang dipakai bersama tim (jenis, kategori, konfigurasi) ditulis sebagai **XML** di modul: `data/` (mis. `noupdate="1"`) dan `demo/` untuk data contoh. XML masuk git, bisa di-review, dan hasilnya sama di setiap mesin. Lihat `custom_addons/starter_cats/data/seed_data.xml`.
- **Dump database** (`scripts/export_db`) hanya untuk backup pribadi atau memindahkan state sementara. Dump tidak di-commit dan tidak bisa di-review.

## Struktur folder

| Path | Isi |
|---|---|
| `custom_addons/` | Modul Anda (di-mount ke `/mnt/extras-addons`) |
| `config/odoo.conf` | Konfigurasi Odoo untuk development |
| `config/odoo.prod.conf.example` | Contoh konfigurasi deployment (tidak dipakai compose) |
| `dump/` | Hasil backup (di-ignore git) |
| `scripts/` | Skrip backup/restore (`.sh` dan `.cmd`) |
| `docs/` | Daftar bab guide |
| `DATA.md` | Pemetaan data pribadi untuk sistem Anda |
| `.env.example` | Contoh variabel lingkungan; salin ke `.env` |

## Modul starter: `starter_cats`

Contoh modul (domain kucing) berisi model dengan chatter, state machine dengan guard, constraint, group + ACL + record rule, view `<tree>`/form/search, data awal (`noupdate`), data demo, dan test. Pasang dengan perintah **Install modul** di atas; bila modul belum muncul di **Apps**, pilih **Update Apps List**.

## IDE dan lint

Salin source Odoo agar editor bisa autocomplete (hanya file yang dibutuhkan, ±70 MB; folder di-ignore git):

```bash
mkdir .odoo-src
docker compose run --rm -T --no-deps --entrypoint tar web cf - -C /usr/lib/python3/dist-packages --exclude=static --exclude=i18n --exclude=i18n_extra --exclude='l10n_*' --exclude='*.po' --exclude='*.pot' --exclude=demo --exclude=__pycache__ odoo | tar xf - -C .odoo-src
```

Karena `.vscode/` di-ignore, tambahkan sendiri di settings editor, mis. VS Code:

```json
{ "python.analysis.extraPaths": ["./.odoo-src"] }
```

Lint (opsional, perlu Python 3.11):

```bash
python3.11 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pylint --rcfile=.pylintrc custom_addons/starter_cats
```

## Troubleshooting

- **Port 8069 terpakai**: ubah `ODOO_PORT` di `.env`, lalu `docker compose up -d`.
- **Docker belum menyala**: jalankan Docker Desktop / daemon dulu.
- **`variable is missing a value`**: `.env` belum dibuat atau belum diisi.
- **Skrip `.sh` error `Permission denied` atau `\r`**: jalankan `chmod +x scripts/*.sh`; pastikan file memakai LF (`.gitattributes` sudah mengaturnya, clone ulang bila perlu).
- **Windows**: gunakan skrip `.cmd` dari Command Prompt, atau jalankan `.sh` di WSL.
- **Modul tidak muncul di Apps**: aktifkan Developer Mode, lalu **Apps → Update Apps List**.

## Keamanan: development vs deployment

Konfigurasi di repository ini untuk development lokal: kredensial dari `.env`, database tidak membuka port ke host, dan `admin_passwd` (master password database manager) sengaja tidak diset. Untuk deployment, mulai dari `config/odoo.prod.conf.example` (set `admin_passwd`, `list_db = False`, `proxy_mode`, worker, batas memori) dan jangan memakai `--dev`.
