from datetime import timedelta
from secrets import token_urlsafe

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase


class TestNativeInventory(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sunda = cls.env.ref("kisah_manis.branch_sunda")
        cls.dago = cls.env.ref("kisah_manis.branch_dago")
        cls.milk = cls.env.ref("kisah_manis.ingredient_milk_sunda")
        cls.dairy = cls.env.ref("kisah_manis.supplier_dairy_farm")
        cls.sunda_stock = cls.env.ref("kisah_manis.warehouse_sunda")

    def _role(self, role, branch):
        return self.env["res.users"].create({
            "name": role,
            "login": "km_native_" + role,
            "groups_id": [Command.set([self.env.ref("kisah_manis.group_" + role).id])],
            "km_branch_ids": [Command.set(branch.ids)],
            "km_managed": True,
        })

    def _opening(self, ingredient, quantity):
        return self.env["km.opening"].with_user(self._role("keeper", self.sunda)).create({
            "ingredient_id": ingredient.id,
            "location_id": self.sunda_stock.id,
            "uom_id": ingredient.receipt_uom_id.id,
            "quantity": quantity,
        })

    def _on_hand(self, product, location=None):
        return self.env["stock.quant"]._get_available_quantity(
            product, location or self.sunda_stock.stock_location_id, strict=True, allow_negative=True)

    def _po(self, branch, number):
        product = self.milk.product_id
        return self.env["purchase.order"].create({
            "name": number,
            "partner_id": self.dairy.partner_id.id,
            "picking_type_id": branch.stock_warehouse_id.in_type_id.id,
            "order_line": [Command.create({
                "product_id": product.id,
                "name": product.display_name,
                "product_qty": 10,
                "product_uom": product.uom_po_id.id,
                "price_unit": 16000,
                "date_planned": fields.Datetime.now(),
            })],
        })

    def _validate_picking(self, picking, quantity):
        picking.move_ids.quantity = quantity
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")

    def test_native_mapping_and_transaction_selection(self):
        ref = self.env.ref
        self.assertEqual(self.sunda.stock_warehouse_id, ref("stock.warehouse0"))
        self.assertEqual(self.sunda_stock.stock_location_id, ref("stock.stock_location_stock"))
        self.assertEqual(self.dago.stock_warehouse_id.lot_stock_id, ref("kisah_manis.stock_location_dago"))
        locations = self.sunda.location_ids | self.dago.location_ids
        self.assertEqual(len(locations.stock_location_id), 6)
        ingredients = self.env["km.ingredient"].search([("branch_id", "in", (self.sunda | self.dago).ids)])
        self.assertEqual((len(ingredients), len(ingredients.product_id)), (10, 9))
        self.assertFalse(ingredients.filtered(lambda record: not record.product_id))
        suppliers = self.env["km.supplier"].search([("branch_id", "in", (self.sunda | self.dago).ids)])
        self.assertEqual((len(suppliers), len(suppliers.partner_id)), (5, 5))
        self.assertEqual(len(suppliers.supply_ids.supplierinfo_id), 9)
        self.assertEqual(ref("kisah_manis.ingredient_coffee").product_id, ref("kisah_manis.ingredient_dago").product_id)
        seller = ref("kisah_manis.supply_dairy_milk").supplierinfo_id
        self.assertEqual((seller.partner_id, seller.product_id), (self.dairy.partner_id, self.milk.product_id))
        self.assertEqual(self.milk.receipt_uom_id, ref("uom.product_uom_litre"))
        self.assertEqual(self.milk.product_id.uom_po_id, self.milk.receipt_uom_id)
        self.assertEqual(self.milk.conversion, 1000)
        operator = self._role("operations", self.sunda)
        with self.assertRaises(AccessError):
            self.milk.with_user(operator).write({"product_id": False})

        native_user = self.env["res.users"].create({
            "name": "Petugas native",
            "login": "km_native_operator",
            "groups_id": [Command.set([ref("purchase.group_purchase_user").id, ref("stock.group_stock_user").id])],
        })
        self.assertIn(self.milk.product_id.id, dict(self.env["product.product"].with_user(native_user).name_search(
            "Susu", args=[("purchase_ok", "=", True)])))
        stock = self.sunda_stock.stock_location_id
        self.assertIn(stock.id, dict(self.env["stock.location"].with_user(native_user).name_search(
            stock.name, args=[("id", "=", stock.id), ("usage", "=", "internal")])))

    def test_ms4_milk_opening_receipt_and_return(self):
        product = self.milk.product_id
        opening = self._opening(self.milk, 20)
        self.assertEqual(self._on_hand(product), 0)
        opening.action_submit()
        self.assertEqual(self._on_hand(product), 20)
        self.assertEqual(opening.state, "posted")
        move = opening.sudo().stock_move_id
        self.assertTrue(move.is_inventory)
        self.assertEqual(move.state, "done")
        opening.action_submit()
        self.assertEqual(opening.sudo().stock_move_id, move)
        self.assertEqual(self._on_hand(product), 20)
        with self.assertRaises(UserError):
            opening.write({"quantity": 21})
        with self.assertRaises(UserError):
            opening.unlink()

        po = self._po(self.sunda, "P00001")
        po.button_confirm()
        self.assertEqual(po.state, "purchase")
        receipt = po.picking_ids
        self.assertEqual(receipt.location_dest_id, self.sunda_stock.stock_location_id)
        self.assertEqual(receipt.move_ids.product_id, product)
        self._validate_picking(receipt, 10)
        self.assertEqual(self._on_hand(product), 30)

        wizard = self.env["stock.return.picking"].with_context(
            active_id=receipt.id, active_ids=receipt.ids, active_model="stock.picking").create({"picking_id": receipt.id})
        wizard.product_return_moves.quantity = 2
        result = wizard.create_returns()
        returned = self.env["stock.picking"].browse(result["res_id"])
        self.assertEqual(returned.move_ids.origin_returned_move_id, receipt.move_ids)
        self._validate_picking(returned, 2)
        self.assertEqual(self._on_hand(product), 28)
        self.assertEqual(self._on_hand(product, self.dago.stock_warehouse_id.lot_stock_id), 0)

    def test_finance_read_only_by_branch_including_native_move_lines(self):
        system = self._role("system", self.sunda)
        wizard = self.env["km.account.wizard"].with_user(system).create({
            "login": "km_native_finance", "name": "Finance Sunda", "role": "finance",
            "branch_ids": [Command.set(self.sunda.ids)], "policy": "Pemeriksaan dokumen Sunda.",
            "password": token_urlsafe(24),
        })
        wizard.action_save()
        finance = self.env["res.users"].search([("login", "=", "km_native_finance")])
        self.assertTrue(finance.has_group("kisah_manis.group_finance"))
        self.assertFalse(finance.has_group("kisah_manis.group_member"))
        self.assertFalse(finance.has_group("purchase.group_purchase_user"))
        self.assertFalse(finance.has_group("stock.group_stock_user"))
        with self.assertRaises(AccessError):
            self.milk.with_user(finance).read(["name"])

        sunda_po = self._po(self.sunda, "P00001")
        dago_po = self._po(self.dago, "P00002")
        (sunda_po | dago_po).button_confirm()
        draft_po = self._po(self.sunda, "P00003")
        receipt = sunda_po.picking_ids
        receipt.move_ids.quantity = 10
        dago_po.picking_ids.move_ids.quantity = 10
        move_line = receipt.move_ids.move_line_ids
        self.assertEqual(sunda_po.with_user(finance).read(["name", "amount_total"])[0]["name"], "P00001")
        self.assertTrue(sunda_po.order_line.with_user(finance).read(["product_qty"]))
        self.assertTrue(receipt.with_user(finance).read(["purchase_id", "move_ids"]))
        self.assertTrue(receipt.move_ids.with_user(finance).read(["quantity"]))
        self.assertTrue(move_line.with_user(finance).read(["quantity"]))
        for model_name, view in (("purchase.order", "finance_po_form"), ("stock.picking", "finance_receipt_form")):
            spec = self.env[model_name].with_user(finance).get_views([
                (self.env.ref("kisah_manis." + view).id, "form"),
            ])
            self.assertIn('edit="0"', spec["views"]["form"]["arch"])
        for foreign in (dago_po, dago_po.order_line, dago_po.picking_ids, dago_po.picking_ids.move_ids,
                        dago_po.picking_ids.move_ids.move_line_ids):
            with self.assertRaises(AccessError):
                foreign.with_user(finance).read(["display_name"])
        unrelated = receipt.copy({"move_ids": [Command.clear()]})
        with self.assertRaises(AccessError):
            unrelated.with_user(finance).read(["name"])
        for operation in (
            lambda: self.env["purchase.order"].with_user(finance).create({"partner_id": self.dairy.partner_id.id}),
            lambda: draft_po.with_user(finance).write({"notes": "Perubahan dilarang"}),
            lambda: draft_po.with_user(finance).unlink(),
            lambda: draft_po.with_user(finance).button_confirm(),
            lambda: draft_po.with_user(finance).button_approve(),
            lambda: self.env["stock.picking"].with_user(finance).create(receipt.copy_data()[0]),
            lambda: receipt.with_user(finance).write({"origin": "Perubahan dilarang"}),
            lambda: receipt.with_user(finance).unlink(),
            lambda: receipt.with_user(finance).button_validate(),
            lambda: move_line.with_user(finance).create(move_line.copy_data()[0]),
            lambda: move_line.with_user(finance).write({"quantity": 1}),
            lambda: move_line.with_user(finance).unlink(),
        ):
            with self.assertRaises(AccessError), self.cr.savepoint():
                operation()
        self.assertEqual(draft_po.state, "draft")
        self.assertNotEqual(receipt.state, "done")
        finance.sudo().write({"km_branch_ids": [Command.set(self.dago.ids)]})
        with self.assertRaises(AccessError):
            sunda_po.with_user(finance).read(["name"])
        self.assertEqual(dago_po.with_user(finance).read(["name"])[0]["name"], "P00002")

    def test_ms4_min_max_native_replenishment(self):
        sugar = self.env.ref("kisah_manis.ingredient_sugar")
        sugar.action_validate()
        product = sugar.product_id
        product.name = "Gula Uji"
        self.env["product.supplierinfo"].create({
            "product_id": product.id,
            "partner_id": self.env.ref("kisah_manis.supplier_kopi").partner_id.id,
            "delay": 3,
            "price": 10000,
        })
        buy = self.env.ref("purchase_stock.route_warehouse0_buy")
        product.route_ids = [Command.link(buy.id)]
        self._opening(sugar, 3).action_submit()
        planner = self.env["res.users"].create({
            "name": "Perencana Stok",
            "login": "km_native_replenishment",
            "groups_id": [Command.set([self.env.ref("stock.group_stock_manager").id])],
        })
        rule = self.env["stock.warehouse.orderpoint"].with_user(planner).create({
            "product_id": product.id,
            "location_id": self.sunda_stock.stock_location_id.id,
            "warehouse_id": self.sunda.stock_warehouse_id.id,
            "route_id": buy.id,
            "trigger": "manual",
            "product_min_qty": 5,
            "product_max_qty": 20,
            "qty_multiple": 1,
        })
        rule._compute_qty()
        rule._compute_qty_to_order()
        self.assertEqual((rule.qty_on_hand, rule.qty_forecast, rule.qty_to_order), (3, 3, 17))
        rule.product_min_qty = 30
        rule._compute_qty_to_order()
        self.assertEqual((rule.product_min_qty, rule.product_max_qty, rule.qty_to_order), (30, 20, 27))
        rule.product_min_qty = 5
        rule.qty_to_order = 10
        rule.action_replenish()
        line = self.env["purchase.order.line"].search([("orderpoint_id", "=", rule.id)])
        self.assertEqual((line.order_id.state, line.product_id, line.product_qty), ("draft", product, 10))
        self.assertEqual(line.date_planned.date() - line.order_id.date_order.date(), timedelta(days=3))
        rule._compute_qty()
        rule._compute_qty_to_order()
        self.assertEqual((rule.qty_forecast, rule.qty_to_order), (13, 0))
