from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.float_utils import float_compare


class MaterialRequest(models.Model):
    _inherit = "km.material.request"

    operation_ids = fields.One2many("km.material.transaction", "request_id", string="Transaksi Pemenuhan")

    def write(self, vals):
        self.check_access_rights("write")
        self.check_access_rule("write")
        if set(vals) & {"state", "name", "branch_id", "requester_id", "request_type",
                        "destination_id", "line_ids", "required_at"} and any(self.sudo().mapped("operation_ids")):
            raise UserError("Permintaan yang memiliki transaksi pemenuhan terkunci. Hapus draf perpindahan dahulu.")
        result = super().write(vals)
        if "picking_ids" in vals:
            for record in self.sudo():
                posted = record.operation_ids.filtered(lambda operation: operation.state == "done").stock_picking_id
                if posted - record.picking_ids:
                    raise UserError("Tautan perpindahan terkonfirmasi tidak dapat dilepas dari permintaan.")
        return result

    def _operational_quantities(self):
        self.ensure_one()
        requested = {}
        delivered = {}
        for line in self.line_ids:
            product = line.ingredient_id.product_id
            if not product:
                continue
            quantity = line.uom_id._compute_quantity(line.quantity, product.uom_id, round=False)
            requested[product.id] = requested.get(product.id, 0) + quantity
        # Hak baca permintaan telah diperiksa sebelum mengambil rincian Inventory lintas peran.
        # Transaksi E terkunci menjadi sumber jumlah, bukan tautan picking yang dapat disunting modul hulu.
        moves = self.sudo().operation_ids.filtered(lambda operation: operation.state == "done").stock_move_id
        destination = self.destination_id.stock_location_id
        for move in moves.filtered(lambda move: move.state == "done" and move.location_dest_id == destination):
            quantity = move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id, round=False)
            delivered[move.product_id.id] = delivered.get(move.product_id.id, 0) + quantity
        return requested, delivered

    @api.depends("request_type", "state", "line_ids.quantity", "line_ids.ingredient_id.product_id",
                 "destination_id.stock_location_id", "operation_ids", "operation_ids.state",
                 "operation_ids.stock_move_id.state", "operation_ids.stock_move_id.quantity",
                 "purchase_order_ids.state", "purchase_order_ids.order_line.qty_received",
                 "picking_ids.state", "picking_ids.move_ids.state", "picking_ids.move_ids.quantity",
                 "picking_ids.move_ids.product_id", "picking_ids.move_ids.product_uom",
                 "picking_ids.move_ids.location_dest_id")
    def _compute_fulfillment(self):
        linked = self.filtered(lambda record: record.request_type == "operational" and record.operation_ids)
        super(MaterialRequest, self - linked)._compute_fulfillment()
        for record in linked:
            if record.state != "submitted":
                record.fulfillment_state = "none"
                continue
            requested, delivered = record._operational_quantities()
            complete = bool(requested) and all(line.ingredient_id.product_id for line in record.line_ids) and all(
                float_compare(delivered.get(product_id, 0), quantity,
                              precision_rounding=self.env["product.product"].browse(product_id).uom_id.rounding) >= 0
                for product_id, quantity in requested.items())
            record.fulfillment_state = "done" if complete else "progress"
