"""Uji model milik Potongan B; database uji Odoo 17 terisolasi."""
from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase
from odoo.tests import tagged


@tagged("post_install", "-at_install")
class TestPotonganB(TransactionCase):
    def setUp(self):
        super().setUp()
        self.branch = self.env.ref("kisah_manis.branch_sunda")
        self.ingredient = self.env.ref("kisah_manis.ingredient_milk_sunda")
        self.product = self.env.ref("kisah_manis_penerimaan.product_milk_native")
        # PO dibuat khusus di transaksi pengujian, tanpa bergantung pada hook/seed demo.
        partner = self.env.ref("kisah_manis_penerimaan.partner_dairy_native")
        warehouse = self.env.ref("stock.warehouse0")
        self.po = self.env["purchase.order"].create({
            "partner_id": partner.id,
            "picking_type_id": warehouse.in_type_id.id,
            "origin": "Pengujian otomatis Potongan B",
            "order_line": [(0, 0, {
                "name": self.product.display_name,
                "product_id": self.product.id,
                "product_qty": 10.0,
                "product_uom": self.product.uom_po_id.id,
                "price_unit": 18000.0,
                "date_planned": fields.Datetime.now(),
            })],
        })
        self.po.button_confirm()
        self.location = self.env.ref("kisah_manis.bar_sunda")

    def test_request_does_not_change_stock(self):
        before = self.product.qty_available
        request = self.env["km.material.request"].create({
            "branch_id": self.branch.id,
            "request_type": "operational",
            "destination_id": self.location.id,
            "line_ids": [(0, 0, {"ingredient_id": self.ingredient.id, "quantity": 5.0})],
        })
        request.action_submit()
        self.assertEqual(request.state, "submitted")
        self.assertEqual(self.product.qty_available, before)
        self.assertEqual(request.fulfillment_state, "none")
        with self.assertRaises(UserError):
            request.action_cancel() if request.fulfillment_state != "none" else request.write({"branch_id": False})

    def test_invalid_quantity(self):
        with self.assertRaises(ValidationError):
            self.env["km.material.request"].create({
                "branch_id": self.branch.id,
                "line_ids": [(0, 0, {"ingredient_id": self.ingredient.id, "quantity": -1.0})],
            })

    def test_inspection_requires_native_receipt_done(self):
        picking = self.po.picking_ids.filtered(lambda p: p.picking_type_id.code == "incoming")[:1]
        self.assertTrue(picking)
        line = self.po.order_line[:1]
        inspection = self.env["km.receipt.inspection"].create({
            "branch_id": self.branch.id,
            "purchase_id": self.po.id,
            "picking_id": picking.id,
            "line_ids": [(0, 0, {"purchase_line_id": line.id,
                                  "received_qty": 10, "accepted_qty": 10, "rejected_qty": 0})],
        })
        inspection.action_check()
        self.assertEqual(inspection.state, "checked")
        with self.assertRaises(UserError):
            inspection.action_finalize()

    def test_reject_invalid_inspection_quantities(self):
        picking = self.po.picking_ids.filtered(lambda p: p.picking_type_id.code == "incoming")[:1]
        with self.assertRaises(ValidationError):
            self.env["km.receipt.inspection"].create({
                "branch_id": self.branch.id,
                "purchase_id": self.po.id,
                "picking_id": picking.id,
                "line_ids": [(0, 0, {"purchase_line_id": self.po.order_line[:1].id,
                                      "received_qty": 10, "accepted_qty": 7,
                                      "rejected_qty": 2, "discrepancy_note": "Kemasan bocor"})],
            })
