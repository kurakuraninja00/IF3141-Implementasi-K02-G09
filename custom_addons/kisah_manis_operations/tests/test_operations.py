from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOperations(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.branch = cls.env.ref("kisah_manis.branch_sunda")
        cls.warehouse = cls.env.ref("kisah_manis.warehouse_sunda")
        cls.bar = cls.env.ref("kisah_manis.bar_sunda")
        cls.ingredient = cls.env.ref("kisah_manis.ingredient_coffee")
        cls.kg = cls.env.ref("uom.product_uom_kgm")
        cls.product = cls.env["product.product"].create({
            "name": "Kopi Uji Potongan E", "detailed_type": "product",
            "uom_id": cls.kg.id, "uom_po_id": cls.kg.id})
        cls.ingredient.product_id = cls.product
        cls.head = cls._user("e_head", "head")
        cls.keeper = cls._user("e_keeper", "keeper")
        cls.operator = cls._user("e_operator", "operations")
        cls.other = cls._user("e_other", "operations")
        cls.request = cls.env["km.material.request"].create({
            "branch_id": cls.branch.id, "request_type": "operational", "destination_id": cls.bar.id,
            "requester_id": cls.operator.id,
            "line_ids": [Command.create({"ingredient_id": cls.ingredient.id, "quantity": 5})]})
        cls.request.action_submit()

    @classmethod
    def _user(cls, login, role):
        return cls.env["res.users"].with_context(no_reset_password=True).create({
            "name": login, "login": login, "km_managed": True, "km_division": "bar",
            "km_branch_ids": [Command.set(cls.branch.ids)],
            "groups_id": [Command.set([cls.env.ref("base.group_user").id,
                                        cls.env.ref("kisah_manis.group_" + role).id])],
        })

    def _count(self):
        return self.env["km.physical.count"].with_user(self.head).create({
            "name": "SO-E-TEST", "branch_id": self.branch.id,
            "period_start": "2026-12-01", "period_end": "2026-12-07",
            "line_ids": [Command.create({
                "location_id": location.id, "ingredient_id": self.ingredient.id,
                "assigned_user_id": user.id, "scheduled_date": "2026-12-01",
            }) for location, user in [(self.warehouse, self.keeper), (self.bar, self.operator)]],
        })

    def test_complete_and_freeze(self):
        self.env["stock.quant"]._update_available_quantity(self.product, self.warehouse.stock_location_id, 20)
        moves_before = self.env["stock.move"].search_count([("product_id", "=", self.product.id)])
        count = self._count()
        count.action_schedule()
        with self.assertRaises(UserError):
            count.action_complete()
        for line in count.line_ids:
            assigned = line.with_user(line.assigned_user_id)
            assigned.quantity = 14500 if line.location_id == self.warehouse else 0
            assigned.action_save_count()
        count.action_complete()
        self.assertEqual(count.state, "done")
        self.assertEqual(count.completed_by, self.head)
        self.assertTrue(all(count.line_ids.mapped("counted")))
        self.assertEqual(self._balance(self.warehouse), 20)
        self.assertEqual(self.env["stock.move"].search_count([("product_id", "=", self.product.id)]), moves_before)
        with self.assertRaises(UserError):
            count.write({"name": "changed"})
        with self.assertRaises(AccessError):
            count.line_ids[0].with_user(self.keeper).write({"quantity": 10})
        with self.assertRaises(UserError):
            count.action_complete()

    def test_assignment_and_no_state_bypass(self):
        count = self._count()
        count.action_schedule()
        line = count.line_ids.filtered(lambda item: item.location_id == self.bar)
        with self.assertRaises(AccessError):
            line.with_user(self.other).write({"quantity": 5})
        with self.assertRaises(AccessError):
            line.with_user(self.operator).write({"counted": True})
        with self.assertRaises(AccessError):
            line.with_user(self.head).write({"branch_id": self.branch.id})
        with self.assertRaises(AccessError):
            count.with_user(self.keeper).action_complete()
        with self.assertRaises(AccessError):
            count.write({"state": "done"})
        with self.assertRaises(ValidationError):
            line.with_user(self.operator).write({"quantity": -1})
        with self.assertRaises(ValidationError):
            line.with_user(self.operator).write({"quantity": float("nan")})
        line.with_user(self.operator).write({"quantity": 5})
        line.with_user(self.operator).action_save_count()
        self.assertTrue(line.counted)
        line.with_user(self.operator).write({"quantity": 6})
        self.assertFalse(line.counted)

    def test_branch_and_dates(self):
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.env["km.physical.count"].with_user(self.head).create({
                "name": "WRONG", "branch_id": self.env.ref("kisah_manis.branch_dago").id,
                "period_start": "2026-12-01", "period_end": "2026-12-07",
            })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["km.physical.count"].with_user(self.head).create({
                "name": "WRONG", "branch_id": self.branch.id,
                "period_start": "2026-12-07", "period_end": "2026-12-01",
            })

    def _transfer(self):
        return self.env["km.material.transaction"].with_user(self.keeper).create({
            "name": "TR-E-001", "kind": "transfer", "branch_id": self.branch.id,
            "request_id": self.request.id, "source_id": self.warehouse.id,
            "destination_id": self.bar.id, "ingredient_id": self.ingredient.id,
            "quantity": 5, "uom_id": self.kg.id,
        })

    def _balance(self, location):
        return self.env["stock.quant"]._get_available_quantity(
            self.product, location.stock_location_id, strict=True)

    def test_transfer_usage_and_retry(self):
        self.env["stock.quant"]._update_available_quantity(self.product, self.warehouse.stock_location_id, 20)
        self.env["stock.quant"]._update_available_quantity(self.product, self.bar.stock_location_id, 2)
        transaction = self._transfer()
        self.assertEqual(transaction.request_reference, self.request.name)
        self.assertEqual(self.request.with_user(self.operator).fulfillment_state, "progress")
        self.assertEqual(self._balance(self.warehouse), 20)
        self.assertEqual(self._balance(self.bar), 2)
        with self.assertRaises(AccessError):
            transaction.action_post()
        transaction.with_user(self.operator).action_post()
        move = transaction.sudo().stock_move_id
        self.assertEqual((self._balance(self.warehouse), self._balance(self.bar)), (15, 7))
        self.assertEqual(move.state, "done")
        self.assertEqual(transaction.sudo().stock_picking_id, self.request.sudo().picking_ids)
        self.assertEqual(transaction.sudo().stock_picking_id.state, "done")
        self.assertEqual(self.request.with_user(self.operator).fulfillment_state, "done")
        transaction.with_user(self.operator).action_post()
        self.assertEqual(transaction.sudo().stock_move_id, move)
        self.assertEqual((self._balance(self.warehouse), self._balance(self.bar)), (15, 7))
        usage = self.env["km.material.transaction"].with_user(self.operator).create({
            "name": "PK-E-001", "kind": "usage", "branch_id": self.branch.id,
            "source_id": self.bar.id, "ingredient_id": self.ingredient.id,
            "quantity": 3000, "uom_id": self.env.ref("uom.product_uom_gram").id,
            "note": "Persiapan produksi"})
        usage.action_post()
        usage.action_post()
        self.assertEqual((self._balance(self.warehouse), self._balance(self.bar)), (15, 4))
        with self.assertRaises(UserError):
            usage.write({"quantity": 1})
        with self.assertRaises(UserError):
            usage.unlink()
        with self.assertRaises(AccessError):
            transaction.write({"state": "draft"})

    def test_partial_fulfillment_and_overdelivery(self):
        self.env["stock.quant"]._update_available_quantity(self.product, self.warehouse.stock_location_id, 20)
        first = self._transfer()
        first.quantity = 2
        first.with_user(self.operator).action_post()
        self.assertEqual(self.request.with_user(self.operator).fulfillment_state, "progress")
        second = self._transfer()
        second.quantity = 4
        with self.assertRaisesRegex(UserError, "sisa kebutuhan"):
            second.with_user(self.operator).action_post()
        self.assertFalse(second.sudo().stock_picking_id)
        second.quantity = 3
        second.with_user(self.operator).action_post()
        second.with_user(self.operator).action_post()
        self.assertEqual(self.request.with_user(self.operator).fulfillment_state, "done")
        self.assertEqual(len(self.request.sudo().picking_ids), 2)
        self.assertEqual((self._balance(self.warehouse), self._balance(self.bar)), (15, 5))

    def test_request_must_be_submitted_and_match_destination(self):
        draft = self.env["km.material.request"].create({
            "branch_id": self.branch.id, "request_type": "operational", "destination_id": self.bar.id,
            "line_ids": [Command.create({"ingredient_id": self.ingredient.id, "quantity": 5})]})
        transaction = self._transfer()
        with self.assertRaises(ValidationError), self.cr.savepoint():
            transaction.write({"request_id": draft.id})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            transaction.write({"request_id": False})
        with self.assertRaises(UserError):
            self.request.action_cancel()
        transaction.unlink()
        self.assertEqual(self.request.fulfillment_state, "none")
        self.request.action_cancel()
        self.assertEqual(self.request.state, "cancel")

    def test_all_requested_materials_must_be_fulfilled(self):
        milk = self.env.ref("kisah_manis.ingredient_milk_sunda")
        request = self.env["km.material.request"].create({
            "branch_id": self.branch.id, "request_type": "operational", "destination_id": self.bar.id,
            "line_ids": [Command.create({"ingredient_id": self.ingredient.id, "quantity": 5}),
                         Command.create({"ingredient_id": milk.id, "quantity": 2})]})
        request.action_submit()
        quants = self.env["stock.quant"]
        quants._update_available_quantity(self.product, self.warehouse.stock_location_id, 20)
        quants._update_available_quantity(milk.product_id, self.warehouse.stock_location_id, 10)
        coffee_transfer = self._transfer()
        coffee_transfer.write({"request_id": request.id})
        coffee_transfer.with_user(self.operator).action_post()
        self.assertEqual(request.with_user(self.operator).fulfillment_state, "progress")
        milk_transfer = self.env["km.material.transaction"].with_user(self.keeper).create({
            "name": "TR-MILK", "kind": "transfer", "branch_id": self.branch.id,
            "request_id": request.id, "source_id": self.warehouse.id, "destination_id": self.bar.id,
            "ingredient_id": milk.id, "quantity": 2, "uom_id": milk.receipt_uom_id.id})
        milk_transfer.with_user(self.operator).action_post()
        self.assertEqual(request.with_user(self.operator).fulfillment_state, "done")

    def test_insufficient_stock_and_missing_mapping(self):
        transaction = self._transfer()
        with self.assertRaises(UserError):
            transaction.with_user(self.operator).action_post()
        self.assertEqual(transaction.state, "draft")
        self.assertFalse(transaction.sudo().stock_move_id)
        self.assertEqual(self._balance(self.warehouse), 0)
        self.ingredient.product_id = False
        with self.assertRaisesRegex(UserError, "Petakan"):
            transaction.with_user(self.operator).action_post()

    def test_native_locations_are_seeded_once(self):
        ref = self.env.ref
        self.assertEqual(self.warehouse.stock_location_id, ref("stock.stock_location_stock"))
        for suffix in ("sunda", "dago"):
            branch = ref("kisah_manis.branch_" + suffix)
            self.assertTrue(branch.stock_warehouse_id)
            for kind in ("warehouse", "bar", "kitchen"):
                location = ref("kisah_manis." + kind + "_" + suffix).stock_location_id
                self.assertEqual(location.warehouse_id, branch.stock_warehouse_id)
                self.assertEqual(location.usage, "internal")
        before = self.env["stock.location"].search([])
        self.env["km.branch"]._seed_operation_locations()
        self.assertEqual(self.env["stock.location"].search([]), before)
        if "po_lock" in self.env.company._fields:
            self.assertEqual(self.env.company.po_lock, "edit")

    def test_bar_and_kitchen_are_separate_assignments(self):
        count = self._count()
        kitchen = self._user("e_kitchen", "operations")
        kitchen.km_division = "kitchen"
        self.env["km.physical.count.line"].with_user(self.head).create({
            "count_id": count.id, "location_id": self.env.ref("kisah_manis.kitchen_sunda").id,
            "ingredient_id": self.env.ref("kisah_manis.ingredient_flour_sunda").id,
            "assigned_user_id": kitchen.id, "scheduled_date": "2026-12-01"})
        count.action_schedule()
        self.assertEqual(len(count.line_ids.location_id), 3)
        for line in count.line_ids:
            line.with_user(line.assigned_user_id).action_save_count()
        count.action_complete()
        self.assertEqual(count.state, "done")

    def test_transaction_input_guards(self):
        transaction = self.env["km.material.transaction"].with_user(self.keeper).create({
            "name": "TR-E-001", "kind": "transfer", "branch_id": self.branch.id,
            "request_id": self.request.id, "source_id": self.warehouse.id,
            "destination_id": self.bar.id, "ingredient_id": self.ingredient.id,
            "quantity": 5, "uom_id": self.kg.id,
        })
        with self.assertRaises(AccessError):
            transaction.write({"state": "done"})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            transaction.write({"quantity": -5})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            transaction.write({"quantity": float("inf")})
        with self.assertRaises(AccessError), self.cr.savepoint():
            transaction.write({"destination_id": self.env.ref("kisah_manis.bar_dago").id})
        with self.assertRaises(AccessError), self.cr.savepoint():
            self._transfer().with_user(self.operator).write({"quantity": 2})

    def test_context_cannot_preconfirm_records(self):
        transaction = self.env["km.material.transaction"].with_context(default_state="done", default_posted_by=self.head.id)
        transfer = transaction.with_user(self.keeper).create({
            "name": "CONTEXT", "kind": "transfer", "branch_id": self.branch.id,
            "source_id": self.warehouse.id, "destination_id": self.bar.id,
            "ingredient_id": self.ingredient.id, "quantity": 1, "uom_id": self.kg.id,
            "request_id": self.request.id})
        self.assertEqual(transfer.state, "draft")
        self.assertFalse(transfer.posted_by)
        count = self.env["km.physical.count"].with_user(self.head).with_context(default_state="done").create({
            "name": "CONTEXT", "branch_id": self.branch.id,
            "period_start": "2026-12-01", "period_end": "2026-12-07"})
        self.assertEqual(count.state, "draft")

    def test_mapped_material_can_be_delivered_before_unmapped_sibling(self):
        milk = self.env.ref("kisah_manis.ingredient_milk_sunda")
        milk.product_id = False
        request = self.env["km.material.request"].create({
            "branch_id": self.branch.id, "request_type": "operational", "destination_id": self.bar.id,
            "line_ids": [Command.create({"ingredient_id": self.ingredient.id, "quantity": 5}),
                         Command.create({"ingredient_id": milk.id, "quantity": 2})]})
        request.action_submit()
        self.env["stock.quant"]._update_available_quantity(self.product, self.warehouse.stock_location_id, 20)
        transaction = self._transfer()
        transaction.request_id = request
        transaction.with_user(self.operator).action_post()
        self.assertEqual(request.fulfillment_state, "progress")
        self.assertEqual(self._balance(self.bar), 5)

    def test_count_checks_current_role_and_division(self):
        count = self._count()
        count.action_schedule()
        bar_line = count.line_ids.filtered(lambda line: line.location_id == self.bar)
        self.operator.km_division = "kitchen"
        with self.assertRaises(ValidationError), self.cr.savepoint():
            bar_line.with_user(self.operator).write({"quantity": 5})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            bar_line.with_user(self.operator).action_save_count()
        warehouse_line = count.line_ids - bar_line
        self.keeper.groups_id = [Command.set([self.env.ref("base.group_user").id,
                                             self.env.ref("kisah_manis.group_operations").id])]
        with self.assertRaises(ValidationError), self.cr.savepoint():
            warehouse_line.with_user(self.keeper).write({"quantity": 5})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            warehouse_line.with_user(self.keeper).action_save_count()

    def test_transaction_reference_cannot_be_forged(self):
        transaction = self._transfer()
        with self.assertRaises(ValidationError), self.cr.savepoint():
            transaction.write({"request_reference": "FAKE-999"})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["km.material.transaction"].with_user(self.operator).create({
                "name": "USAGE-FAKE", "kind": "usage", "branch_id": self.branch.id,
                "source_id": self.bar.id, "ingredient_id": self.ingredient.id,
                "quantity": 1, "uom_id": self.kg.id, "request_reference": "FAKE-999"})

    def test_warehouse_reports_exclude_operational_locations(self):
        warehouse = self.branch.stock_warehouse_id
        bar = self.bar.stock_location_id
        kitchen = self.env.ref("kisah_manis.kitchen_sunda").stock_location_id
        self.assertEqual(bar.location_id, warehouse.view_location_id)
        self.assertEqual(kitchen.location_id, warehouse.view_location_id)
        self.env["stock.quant"]._update_available_quantity(self.product, self.warehouse.stock_location_id, 20)
        self.env["stock.quant"]._update_available_quantity(self.product, bar, 2)
        self.assertEqual(self.env["stock.quant"]._get_available_quantity(
            self.product, self.warehouse.stock_location_id), 20)
        # Upgrade keeps location IDs, quantities and native history while separating the old layout.
        bar.location_id = warehouse.lot_stock_id
        self.env["km.branch"]._seed_operation_locations()
        self.assertEqual(self.bar.stock_location_id, bar)
        self.assertEqual(bar.location_id, warehouse.view_location_id)
        self.assertEqual(self._balance(self.bar), 2)

    def test_request_cannot_reset_or_drop_posted_transfer_links(self):
        self.env["stock.quant"]._update_available_quantity(self.product, self.warehouse.stock_location_id, 20)
        transaction = self._transfer()
        transaction.with_user(self.operator).action_post()
        with self.assertRaises(UserError), self.cr.savepoint():
            self.request.with_user(self.operator).write({"state": "draft"})
        with self.assertRaises(UserError), self.cr.savepoint():
            self.request.with_user(self.operator).write({"picking_ids": [Command.clear()]})
        self.assertEqual(self.request.fulfillment_state, "done")

    def test_request_mismatch_and_reserved_stock(self):
        transaction = self._transfer()
        kitchen = self.env.ref("kisah_manis.kitchen_sunda")
        with self.assertRaises(ValidationError), self.cr.savepoint():
            transaction.write({"destination_id": kitchen.id})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            transaction.write({"ingredient_id": self.env.ref("kisah_manis.ingredient_milk_sunda").id})
        with self.assertRaises(AccessError), self.cr.savepoint():
            self.other.km_division = "kitchen"
            transaction.with_user(self.other).action_post()
        self.env["stock.quant"]._update_available_quantity(self.product, self.warehouse.stock_location_id, 6)
        self.env["stock.quant"]._update_reserved_quantity(self.product, self.warehouse.stock_location_id, 2)
        with self.assertRaisesRegex(UserError, "Saldo tersedia"):
            transaction.with_user(self.operator).action_post()

    def test_count_line_context_and_empty_locks(self):
        self.env["km.physical.count"]._lock()
        self.env["km.material.transaction"]._lock()
        count = self._count()
        kitchen = self._user("e_context_kitchen", "operations")
        kitchen.km_division = "kitchen"
        line = self.env["km.physical.count.line"].with_user(self.head).with_context(default_count_id=count.id).create({
            "location_id": self.env.ref("kisah_manis.kitchen_sunda").id,
            "ingredient_id": self.env.ref("kisah_manis.ingredient_flour_sunda").id,
            "assigned_user_id": kitchen.id, "scheduled_date": "2026-12-01"})
        self.assertEqual(line.count_id, count)
        self.assertFalse(count.with_user(self.keeper).check_access_rights("write", raise_exception=False))
