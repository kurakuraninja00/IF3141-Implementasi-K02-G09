from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestReports(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env.ref("kisah_manis.branch_sunda")
        cls.other = cls.env.ref("kisah_manis.branch_dago")
        cls.location = cls.env.ref("kisah_manis.warehouse_sunda")
        cls.ingredient = cls.env.ref("kisah_manis.ingredient_milk_sunda")
        cls.manager = new_test_user(cls.env, "km_report_manager",
                                   groups="base.group_user,kisah_manis.group_manager",
                                   km_branch_ids=[Command.set(cls.branch.ids)])
        cls.operator = new_test_user(cls.env, "km_report_operator",
                                    groups="base.group_user,kisah_manis.group_operations",
                                    km_branch_ids=[Command.set(cls.branch.ids)])

    def _report(self, user=None, **values):
        return self.env["km.inventory.report"].with_user(user or self.manager).create(dict({
            "branch_ids": [Command.set(self.branch.ids)], "location_id": self.location.id,
            "ingredient_id": self.ingredient.id, "date_from": "2026-12-01", "date_to": "2026-12-02",
        }, **values))

    def test_new_form_read_and_saved_owner(self):
        for user in (self.operator, self.manager):
            model = self.env["km.inventory.report"].with_user(user)
            draft = model.new({"kind": "availability"})
            self.assertFalse(draft.read(["result"])[0]["result"])
            saved = self._report(user)
            saved.read(["result"])
            other = self.manager if user == self.operator else self.operator
            with self.assertRaises(AccessError):
                saved.with_user(other).read(["result"])
            with self.assertRaises(AccessError):
                model.with_user(other).new({}, origin=saved.with_user(other)).read(["result"])

    def test_stock_and_history_are_read_only(self):
        product = self.ingredient.product_id
        location = self.location.stock_location_id
        before = self.env["stock.quant"]._get_available_quantity(product, location, strict=True)
        self.env["stock.quant"]._update_available_quantity(product, location, 3)
        report = self._report()
        headers, rows = report._report_data()
        self.assertEqual(len(rows), 1)
        expected = product.uom_id._compute_quantity(before + 3, self.ingredient.usage_uom_id, round=False)
        self.assertAlmostEqual(rows[0][5], expected)
        count = self.env["stock.move"].search_count([])
        report.action_generate()
        self.assertIn("Stok Fisik", report.result)
        report.write({"kind": "history"})
        report.action_generate()
        self.assertEqual(self.env["stock.move"].search_count([]), count)
        self.assertEqual(self.env["stock.quant"]._get_available_quantity(product, location, strict=True), before + 3)

    def test_cross_branch_and_revoked_scope(self):
        report = self._report(branch_ids=[Command.set((self.branch | self.other).ids)])
        with self.assertRaises(AccessError):
            report.action_generate()
        report = self._report()
        report.action_generate()
        self.manager.km_branch_ids = [Command.clear()]
        report.invalidate_recordset(["result"])
        with self.assertRaises(AccessError):
            report.result

    def test_period_and_role_checks(self):
        report = self._report(kind="history", date_from="2026-12-03")
        with self.assertRaises(ValidationError):
            report.action_generate()
        for kind in ("usage", "variance", "procurement"):
            with self.assertRaises(AccessError):
                self._report(self.operator, kind=kind).action_generate()
        self._report(self.operator).action_generate()

    def test_unmapped_and_empty_variance(self):
        report = self._report(ingredient_id=self.env.ref("kisah_manis.ingredient_sugar").id)
        self.assertEqual(report._report_data()[1][0][3], "Belum dipetakan")
        report.kind = "variance"
        self.assertFalse(report._report_data()[1])

    def test_official_variance_and_approved_correction(self):
        product = self.ingredient.product_id
        native = self.location.stock_location_id
        opname = self.env["kisah.stock.opname"].create({
            "name": "SO-REPORT", "periode": "2026-12", "branch_id": self.branch.id,
            "tanggal_rekap": "2026-12-02"})
        line = self.env["kisah.selisih.stok"].create({
            "stock_opname_id": opname.id, "product_id": product.id, "location_id": native.id,
            "saldo_tercatat": 10, "jumlah_fisik": 8})
        self.env["stock.quant"]._update_available_quantity(product, native, 10)
        report = self._report(kind="variance")
        rows = report._report_data()[1]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][5:8], [10000, 8000, -2000])
        correction = self.env["kisah.penyesuaian.stok"].create({
            "stock_opname_id": opname.id,
            "line_ids": [Command.create({"selisih_id": line.id, "product_id": product.id,
                "location_id": native.id, "saldo_tercatat": 10,
                "jumlah_dasar": 8, "jumlah_penyesuaian": -2})]})
        head = new_test_user(self.env, "km_report_head", groups="kisah_manis.group_head",
                             km_branch_ids=[Command.set(self.branch.ids)])
        correction.with_user(head).terapkan_koreksi_ke_stok()
        rows = report._report_data()[1]
        self.assertEqual(rows[0][5:8], [10000, 8000, -2000])
        self.assertEqual(rows[0][10], -2000)
        report.kind = "availability"
        self.assertEqual(report._report_data()[1][0][3], 8000)
        report.write({"kind": "history", "date_from": "2020-01-01", "date_to": "2099-01-01"})
        self.assertTrue(any(row[4] == "Penyesuaian / Stok Awal" and row[5] == -2000
                            for row in report._report_data()[1]))
        report.write({"kind": "variance", "date_from": "2026-12-03"})
        self.assertFalse(report._report_data()[1])
        report.write({"date_from": "2026-12-01"})
        opname.branch_id = self.other
        self.assertFalse(report._report_data()[1])

    def test_html_escape_and_private_results(self):
        self.ingredient.name = "<script>alert(1)</script>"
        report = self._report()
        report.action_generate()
        self.assertNotIn("<script>", report.result)
        with self.assertRaises(AccessError):
            report.with_user(self.operator).read(["result"])

    def test_procurement_scope_and_usage_conversion(self):
        product = self.ingredient.product_id
        partner = self.env.ref("kisah_manis.supplier_dairy_farm").partner_id
        order = self.env["purchase.order"].create({
            "partner_id": partner.id, "date_order": "2026-12-01 10:00:00",
            "picking_type_id": self.branch.stock_warehouse_id.in_type_id.id,
            "order_line": [Command.create({"product_id": product.id, "product_qty": 2, "price_unit": 10})]})
        report = self._report(kind="procurement")
        rows = report._report_data()[1]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], order.name)
        self.assertAlmostEqual(rows[0][5], 2000)
        bar = self.env.ref("kisah_manis.bar_sunda")
        self.env["stock.quant"]._update_available_quantity(product, bar.stock_location_id, 3)
        move = self.env["stock.move"].create({
            "name": "Usage report test", "product_id": product.id, "product_uom": product.uom_id.id,
            "product_uom_qty": 1, "quantity": 1, "picked": True,
            "location_id": bar.stock_location_id.id,
            "location_dest_id": product.property_stock_production.id})
        move._action_done()
        move.date = "2026-12-01 12:00:00"
        report.write({"kind": "usage", "location_id": bar.id})
        self.assertAlmostEqual(report._report_data()[1][0][3], 1000)
        report.write({"kind": "history"})
        self.assertEqual(report._report_data()[1][0][4], "Pemakaian")
        self.assertAlmostEqual(report._report_data()[1][0][5], -1000)
