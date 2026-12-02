{
    "name": "Kisah Manis - Stock Opname",
    "summary": "Modul Stock Opname Kisah Manis — UC-10 (Kelola Selisih Persediaan) & UC-11 (Kelola Koreksi dan Arsip)",
    "version": "17.0.1.0.0",
    "license": "LGPL-3",
    "author": "IF3141 Kelompok Tubes",
    "category": "Inventory/Inventory",
    "depends": ["base", "mail", "stock", "kisah_manis"],
    "application": True,
    # Urutan data: Security -> Wizards -> Views -> Menus
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/wizard_views.xml",
        "views/selisih_stok_views.xml",
        "views/hasil_cek_ulang_views.xml",
        "views/penyesuaian_stok_views.xml",
        "views/arsip_stock_opname_views.xml",
        "views/stock_opname_views.xml",
        "views/menus.xml",
    ],
    # Data demo untuk pengujian langsung alur UC-10 & UC-11
    "demo": [
        "data/seed_data.xml",
        "demo/demo_users.xml",
        "data/dummy_data.xml",
        "demo/demo.xml",
    ],
}

