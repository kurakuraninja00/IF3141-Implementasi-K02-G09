# IF3141 Sistem Informasi — Template Odoo

Template tugas besar IF3141: Odoo 17 + PostgreSQL 16 lewat Docker. Yang Anda buat adalah **modul (addon)** Odoo. Contoh modul yang benar ada di `custom_addons/starter_cats`.

## Kisah Manis | Fondasi MS5 Potongan A

Add-on `kisah_manis` menyediakan data acuan fiktif untuk Potongan A dan rujukan bagi FR-05/06, FR-08/09, serta FR-10/11. Jalankan dari root repo kelompok setelah checkout branch yang memuat add-on ini.

### Pasang dan jalankan

1. Jalankan Docker Desktop atau Docker Engine. Salin `.env.example` ke `.env` jika belum ada. Isi `POSTGRES_USER` dan `POSTGRES_PASSWORD` untuk PostgreSQL lokal. Jika volume sudah ada, gunakan kredensial volume tersebut.
2. Mulai PostgreSQL dan pasang add-on pada database kosong. Nama `km_m5_foundation_demo` memisahkan database latihan dari database utama.

   ```powershell
   docker compose up -d db
   docker compose run --rm -T web odoo -d km_m5_foundation_demo -i kisah_manis --stop-after-init --without-demo=all --no-http
   ```

   Rujukan bersama tersedia setelah langkah ini. Untuk memperbarui database latihan yang sudah memasang add-on, gunakan `-u kisah_manis` pada perintah yang sama.

3. Muat akun dan data latihan lewat Odoo shell. Tentukan sendiri kata sandi demo minimal 12 karakter. Semua akun demo di bawah memakai kata sandi tersebut pada proyek lokal ini. Pemuat mempertahankan data dan kata sandi bila fixture sudah dimuat.

   ```powershell
   $secure = Read-Host 'Kata sandi akun demo lokal' -AsSecureString
   $plain = [System.Net.NetworkCredential]::new('', $secure).Password
   $encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($plain))
   $source = Get-Content -Raw -Encoding UTF8 scripts/load_km_demo.py
   ("import base64`ndemo_password = base64.b64decode('$encoded').decode('utf-8')`n" + $source) |
     docker compose run --rm -T web odoo shell -d km_m5_foundation_demo --no-http
   Remove-Variable secure, plain, encoded, source
   ```

4. Jalankan Odoo demo pada port lokal dan buka [Login](http://127.0.0.1:8070/web/login?db=km_m5_foundation_demo), lalu pilih aplikasi **Kisah Manis**.

   ```powershell
   docker compose run -d --name kisah-manis-m5-foundation -p 127.0.0.1:8070:8069 web odoo -d km_m5_foundation_demo '--db-filter=^km_m5_foundation_demo$' --no-database-list --without-demo=all
   ```

   Jika port 8070 terpakai, ganti port di kiri pemetaan dan pada URL. Pada sesi berikutnya gunakan `docker start kisah-manis-m5-foundation`. Hentikan demo dengan `docker stop kisah-manis-m5-foundation`.

| Login demo | Peran dan cakupan |
| --- | --- |
| `km_operations` | Operasional Bar Sunda |
| `km_dago` | Operasional Bar Dago |
| `km_head`, `km_kitchen` | Head Bar Sunda dan Head Kitchen Sunda |
| `km_keeper` | Stock Keeper Sunda |
| `km_purchasing` | Purchasing Sunda |
| `km_manager` | Store Manager Sunda dan Dago |
| `km_system` | Pengelola Sistem Sunda dan Dago |

Pemetaan grup Finance pada pembelian dan penerimaan masih menunggu tim.

### Rujukan XML lintas potongan

Semua ID pada tabel memiliki awalan `kisah_manis.` dan dimuat dari [data/shared_master.xml](custom_addons/kisah_manis/data/shared_master.xml), termasuk pada pemasangan dengan `--without-demo=all`. Tambahkan `kisah_manis` ke `depends` di manifest add-on yang memakai rujukan ini. Pada field yang menunjuk ke model yang sesuai, gunakan XML ID seperti `ref="kisah_manis.ingredient_coffee"`.

| Gerai (`km.branch`) | Gudang, Bar, Kitchen (`km.location`) |
| --- | --- |
| `branch_sunda` | `warehouse_sunda`, `bar_sunda`, `kitchen_sunda` |
| `branch_dago` | `warehouse_dago`, `bar_dago`, `kitchen_dago` |

| Acuan bahan (`km.ingredient`) | Gerai / divisi | Satuan terima → pakai | Pemasok dan pasangan |
| --- | --- | --- | --- |
| Biji Kopi Arabika · `ingredient_coffee` | Sunda / Bar | kg → g | `supplier_kopi` / `supply_kopi` (3 hari) |
| Gula Aren Bubuk · `ingredient_sugar` | Sunda / Bar | kg → g | Draf untuk peninjauan |
| Susu UHT · `ingredient_milk_sunda` | Sunda / Bar | L → mL | `supplier_kopi` / `supply_milk_sunda` (2 hari) |
| Sirup Vanila · `ingredient_vanilla_sunda` | Sunda / Bar | L → mL | `supplier_kopi` / `supply_vanilla_sunda` (3 hari) |
| Tepung Terigu · `ingredient_flour_sunda` | Sunda / Kitchen | kg → g | `supplier_baking_sunda` / `supply_flour_sunda` (2 hari) |
| Mentega Tawar · `ingredient_butter_sunda` | Sunda / Kitchen | kg → g | `supplier_baking_sunda` / `supply_butter_sunda` (3 hari) |
| Biji Kopi Arabika Dago · `ingredient_dago` | Dago / Bar | kg → g | Draf pembanding cakupan |
| Teh Hitam · `ingredient_tea_dago` | Dago / Bar | kg → g | `supplier_beverage_dago` / `supply_tea_dago` (4 hari) |
| Bubuk Kakao · `ingredient_cocoa_dago` | Dago / Kitchen | kg → g | `supplier_kitchen_dago` / `supply_cocoa_dago` (3 hari) |
| Beras Putih · `ingredient_rice_dago` | Dago / Kitchen | kg → g | `supplier_kitchen_dago` / `supply_rice_dago` (2 hari) |

`supplier_*` merujuk ke `km.supplier`, `supply_*` ke `km.supply.line`. Takaran mL tersedia sebagai `kisah_manis.uom_millilitre` pada kategori Volume Odoo. Delapan bahan yang memiliki pemasok sudah tervalidasi sebagai bagian dari pemasangan data fiktif.

Gunakan gerai, lokasi, dan bahan tervalidasi untuk rujukan FR-08/09 serta FR-10/11. FR-05/06 juga dapat merujuk pasangan pemasok dan bahan. Model `km.*` merupakan data acuan proyek. Pemetaan ke produk, lokasi stok, pembelian, dan catatan transaksi Odoo mengikuti kontrak integrasi tim. Masing-masing potongan memuat contoh dokumen atau transaksi hulu di XML miliknya sendiri.

[Data demo](custom_addons/kisah_manis/demo/demo.xml) menambahkan akun, resep Kopi Hitam Arabika 18 g per porsi (`menu_kopi`, `recipe_kopi`), dan dua draf stok awal (`opening_warehouse`, `opening_bar`). Referensi gerai, lokasi, bahan, dan pemasok tetap berasal dari data bersama. Pemuat demo memvalidasi kembali acuan kopi setelah memasang resep latihan. Draf tidak mengisi saldo atau riwayat. CatatanStokBersama masih menunggu kontrak Potongan B. Gunakan XML, bukan dump database, untuk membagikan data tim.

### Jalankan uji Potongan A

```powershell
docker compose run --rm -T web odoo -d km_m5_foundation_test -i kisah_manis --test-enable --test-tags /kisah_manis --stop-after-init --without-demo=all --no-http
```

Gunakan database uji terpisah. Pada pengulangan di database yang sama, gunakan `-u kisah_manis`. Suite memeriksa ID XML data bersama dan regresi A-05 → A-02 ketika izin Ubah Operasional dicabut.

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