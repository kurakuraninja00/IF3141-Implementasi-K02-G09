from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    # relasi yang sama dengan potongan B sehingga tautan terlihat dari kedua sisi (UC-06 langkah 5)
    km_request_ids = fields.Many2many(
        "km.material.request", "km_request_purchase_rel", "purchase_id", "request_id",
        string="Permintaan Bahan", copy=False, groups="kisah_manis.group_purchasing")

    # rincian diperiksa saat pengguna mengonfirmasi, data muatan skrip (su) dilewati (UC-06 langkah 6)
    def button_confirm(self):
        if not self.env.su:
            self._check_km_lines()
        return super().button_confirm()

    def _check_km_lines(self):
        for order in self:
            vendor = order.partner_id.commercial_partner_id
            for line in order.order_line.filtered(lambda l: not l.display_type):
                if float_compare(line.product_qty, 0, precision_rounding=line.product_uom.rounding) <= 0:
                    raise UserError(_("Jumlah %s harus lebih dari nol.", line.product_id.display_name))
                if vendor not in line.product_id.seller_ids.partner_id.commercial_partner_id:
                    raise UserError(_(
                        "Bahan %(product)s belum terdaftar dipasok oleh %(vendor)s. "
                        "Lengkapi daftar pemasok pada tab Purchase produk.",
                        product=line.product_id.display_name, vendor=order.partner_id.display_name))

    # pesanan baru boleh dikunci setelah seluruh jumlah diterima (UC-06 langkah 13)
    def button_done(self):
        if not self.env.su:
            for line in self.order_line.filtered(lambda l: not l.display_type and l.product_id.type != "service"):
                if float_compare(line.qty_received, line.product_qty, precision_rounding=line.product_uom.rounding) < 0:
                    raise UserError(_("Pesanan baru dapat dikunci setelah seluruh jumlah diterima."))
        return super().button_done()
