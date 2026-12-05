from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase


class TestStockOpname(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Kelompok pengguna
        group_head = cls.env.ref("kisah_manis.group_head")
        group_sk = cls.env.ref("kisah_manis_stock_opname.group_stock_keeper")
        group_operator = cls.env.ref("kisah_manis.group_operations")
        cls.branch_sunda = cls.env.ref("kisah_manis.branch_sunda")
        cls.branch_dago = cls.env.ref("kisah_manis.branch_dago")

        cls.user_head = cls.env["res.users"].create({
            "name": "Head Tester",
            "login": "head_test",
            "groups_id": [(6, 0, [group_head.id])],
            "km_branch_ids": [(6, 0, cls.branch_sunda.ids)],
        })
        cls.user_operator = cls.env["res.users"].create({
            "name": "Operasional Tester",
            "login": "operator_test",
            "groups_id": [(6, 0, [group_operator.id])],
            "km_branch_ids": [(6, 0, cls.branch_sunda.ids)],
        })
        cls.user_sk1 = cls.env["res.users"].create({
            "name": "Stock Keeper 1",
            "login": "sk1_test",
            "groups_id": [(6, 0, [group_sk.id])],
        })
        cls.user_sk2 = cls.env["res.users"].create({
            "name": "Stock Keeper 2",
            "login": "sk2_test",
            "groups_id": [(6, 0, [group_sk.id])],
        })

        warehouse_location = cls.env.ref("kisah_manis.warehouse_sunda").stock_location_id
        cls.location_gudang = cls.env["stock.location"].create({
            "name": "Rak Uji Stock Opname",
            "usage": "internal",
            "location_id": warehouse_location.id,
            "company_id": warehouse_location.company_id.id,
        })

        cls.product_gula = cls.env.ref("kisah_manis_stock_opname.product_gula_pasir", raise_if_not_found=False)
        if not cls.product_gula:
            cls.product_gula = cls.env["product.product"].create({
                "name": "Gula Pasir Test",
                "type": "product",
            })

        # Saldo awal di stock.quant
        quant = cls.env["stock.quant"].search([
            ("product_id", "=", cls.product_gula.id),
            ("location_id", "=", cls.location_gudang.id),
        ], limit=1)
        if quant:
            quant.write({"quantity": 20.0})
        else:
            cls.env["stock.quant"].create({
                "product_id": cls.product_gula.id,
                "location_id": cls.location_gudang.id,
                "quantity": 20.0,
            })

    def test_01_hitung_selisih(self):
        """Uji B-10.1: Hitung selisih antara fisik rekap dan saldo quant."""
        so = self.env["kisah.stock.opname"].create({
            "name": "SO/TEST/01",
            "periode": "2026-11",
            "branch_id": self.branch_sunda.id,
            "state": "rekap_selesai",
            "line_ids": [(0, 0, {
                "product_id": self.product_gula.id,
                "location_id": self.location_gudang.id,
                "jumlah_fisik": 18.0,
            })],
        })

        so.action_hitung_selisih()
        self.assertEqual(len(so.selisih_ids), 1)
        selisih = so.selisih_ids[0]
        self.assertAlmostEqual(selisih.saldo_tercatat, 20.0)
        self.assertAlmostEqual(selisih.jumlah_fisik, 18.0)
        self.assertAlmostEqual(selisih.selisih, -2.0)
        self.assertEqual(selisih.state, "terbuka")

    def test_02_alur_investigasi_dan_cek_ulang(self):
        """Uji B-10.3 s.d. B-10.5: Investigasi -> Penugasan Cek Ulang -> Input Hasil."""
        so = self.env["kisah.stock.opname"].create({
            "name": "SO/TEST/02",
            "periode": "2026-11",
            "branch_id": self.branch_sunda.id,
            "state": "rekap_selesai",
            "line_ids": [(0, 0, {
                "product_id": self.product_gula.id,
                "location_id": self.location_gudang.id,
                "jumlah_fisik": 18.0,
            })],
        })
        so.action_hitung_selisih()
        selisih = so.selisih_ids[0]

        # 1. Catat Investigasi
        self.env["kisah.investigasi.selisih"].create({
            "selisih_id": selisih.id,
            "penyebab": "pemakaian_belum_dicatat",
            "hasil_investigasi": "Ada nota sirup belum dimasukkan kasir",
        })
        self.assertEqual(selisih.state, "diinvestigasi")

        # 2. Penugasan Cek Ulang
        tugas = self.env["kisah.hasil.cek.ulang"].create({
            "selisih_id": selisih.id,
            "penanggung_jawab_id": self.user_sk1.id,
            "catatan_penugasan": "Tolong cek ulang rak gula",
        })
        selisih.write({"state": "menunggu_cek_ulang", "cek_ulang_id": tugas.id})
        self.assertEqual(selisih.state, "menunggu_cek_ulang")

        # 3. Input Hasil Cek Ulang oleh SK1
        tugas.with_user(self.user_sk1).write({"jumlah_fisik_ulang": 19.0})
        tugas.with_user(self.user_sk1).action_simpan_hasil()

        self.assertEqual(tugas.state, "selesai")
        self.assertEqual(selisih.state, "sudah_dicek_ulang")
        self.assertAlmostEqual(selisih.jumlah_dasar_koreksi, 19.0)

    def test_03_usulan_koreksi_dan_pengarsipan(self):
        """Uji B-11.1 s.d. B-11.4: Usulan Koreksi -> Setujui -> Kunci & Arsipkan."""
        so = self.env["kisah.stock.opname"].create({
            "name": "SO/TEST/03",
            "periode": "2026-11",
            "branch_id": self.branch_sunda.id,
            "state": "rekap_selesai",
            "line_ids": [(0, 0, {
                "product_id": self.product_gula.id,
                "location_id": self.location_gudang.id,
                "jumlah_fisik": 19.0,
            })],
        })
        so.action_hitung_selisih()
        selisih = so.selisih_ids[0]
        selisih.state = "sudah_dicek_ulang"

        # Buat usulan koreksi
        action = so.action_buat_usulan_koreksi()
        usulan = self.env["kisah.penyesuaian.stok"].browse(action["res_id"])
        self.assertEqual(usulan.state, "draf")
        self.assertEqual(len(usulan.line_ids), 1)

        with self.assertRaisesRegex(AccessError, "Hanya Head Divisi"):
            usulan.with_user(self.user_operator).terapkan_koreksi_ke_stok()

        warehouse_dago = self.env["stock.warehouse"].create({
            "name": "Gudang Uji Dago",
            "code": "TSDGO",
            "company_id": self.location_gudang.company_id.id,
        })
        self.branch_dago.stock_warehouse_id = warehouse_dago
        line = usulan.line_ids
        so.branch_id = self.branch_dago
        line.location_id = warehouse_dago.lot_stock_id
        with self.assertRaisesRegex(AccessError, "di luar cakupan"):
            usulan.with_user(self.user_head).terapkan_koreksi_ke_stok()
        so.branch_id = self.branch_sunda

        with self.assertRaisesRegex(AccessError, "Lokasi koreksi"):
            usulan.with_user(self.user_head).terapkan_koreksi_ke_stok()
        line.location_id = self.location_gudang
        quant = self.env["stock.quant"]
        self.assertEqual(usulan.state, "draf")
        self.assertEqual(quant._get_available_quantity(self.product_gula, self.location_gudang, strict=True), 20)

        self.assertFalse(self.user_head.has_group("stock.group_stock_manager"))
        usulan.with_user(self.user_head).terapkan_koreksi_ke_stok()
        self.assertEqual(usulan.state, "disetujui")
        self.assertEqual(usulan.ditinjau_oleh, self.user_head)
        self.assertEqual(quant._get_available_quantity(self.product_gula, self.location_gudang, strict=True), 19)

        # Setujui & Arsipkan
        wizard = self.env["kisah.wizard.setujui.arsip"].with_user(self.user_head).create({
            "stock_opname_id": so.id,
            "setuju_kunci": True,
            "catatan_persetujuan": "Selesai dan disetujui",
        })
        wizard.action_setujui_arsipkan()

        self.assertEqual(so.state, "selesai")
        self.assertTrue(so.terkunci)
        self.assertTrue(bool(so.arsip_id))

        # Penguncian: write dilarang
        with self.assertRaises(UserError):
            so.write({"branch_id": self.branch_dago.id})

    def test_04_record_rule_isolasi_tugas(self):
        """Uji Record Rule: User SK2 tidak bisa melihat tugas milik SK1."""
        so = self.env["kisah.stock.opname"].create({
            "name": "SO/TEST/04",
            "periode": "2026-11",
            "branch_id": self.branch_sunda.id,
            "state": "rekap_selesai",
            "line_ids": [(0, 0, {
                "product_id": self.product_gula.id,
                "location_id": self.location_gudang.id,
                "jumlah_fisik": 15.0,
            })],
        })
        so.action_hitung_selisih()
        selisih = so.selisih_ids[0]

        tugas_sk1 = self.env["kisah.hasil.cek.ulang"].create({
            "selisih_id": selisih.id,
            "penanggung_jawab_id": self.user_sk1.id,
        })

        # SK1 bisa membaca
        self.assertTrue(tugas_sk1.with_user(self.user_sk1).read(["name"]))

        # SK2 tidak bisa mengakses
        with self.assertRaises(AccessError):
            tugas_sk1.with_user(self.user_sk2).read(["name"])

    def test_05_dafa_group_mapping(self):
        """Uji pemetaan grup kisah_manis ke grup kisah_manis_stock_opname."""
        pairs = [
            ("kisah_manis.group_keeper", "kisah_manis_stock_opname.group_stock_keeper"),
            ("kisah_manis.group_operations", "kisah_manis_stock_opname.group_staf_operasional"),
            ("kisah_manis.group_head", "kisah_manis_stock_opname.group_head_divisi"),
            ("kisah_manis.group_manager", "kisah_manis_stock_opname.group_pembaca"),
        ]
        for km_xmlid, so_xmlid in pairs:
            km_group = self.env.ref(km_xmlid)
            so_group = self.env.ref(so_xmlid)
            self.assertIn(so_group, km_group.trans_implied_ids)

