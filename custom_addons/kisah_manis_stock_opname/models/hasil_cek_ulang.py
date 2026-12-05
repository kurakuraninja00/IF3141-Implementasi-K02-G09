from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class KisahHasilCekUlang(models.Model):
    _name = "kisah.hasil.cek.ulang"
    _description = "Penugasan dan Hasil Pemeriksaan Ulang"
    _inherit = ["mail.thread"]
    _order = "tanggal_penugasan desc, id desc"

    name = fields.Char(string="Referensi Tugas", compute="_compute_name", store=True)

    selisih_id = fields.Many2one(
        "kisah.selisih.stok",
        string="Selisih Persediaan",
        required=True,
        ondelete="cascade",
    )
    stock_opname_id = fields.Many2one(
        "kisah.stock.opname",
        string="Stock Opname",
        related="selisih_id.stock_opname_id",
        store=True,
        readonly=True,
    )
    product_id = fields.Many2one(
        "product.product",
        string="Bahan Baku",
        related="selisih_id.product_id",
        store=True,
        readonly=True,
    )
    location_id = fields.Many2one(
        "stock.location",
        string="Lokasi",
        related="selisih_id.location_id",
        store=True,
        readonly=True,
    )
    uom_id = fields.Many2one(
        "uom.uom",
        string="Satuan",
        related="selisih_id.uom_id",
        readonly=True,
    )
    penanggung_jawab_id = fields.Many2one(
        "res.users",
        string="Penanggung Jawab",
        required=True,
        tracking=True,
    )
    ditugaskan_oleh = fields.Many2one(
        "res.users",
        string="Ditugaskan Oleh",
        default=lambda self: self.env.user,
        readonly=True,
    )
    tanggal_penugasan = fields.Datetime(
        string="Tanggal Penugasan",
        default=fields.Datetime.now,
        readonly=True,
    )
    catatan_penugasan = fields.Text(string="Catatan Head Divisi")

    # Diisi oleh penanggung jawab (L-10.6)
    jumlah_fisik_ulang = fields.Float(
        string="Jumlah Hasil Pemeriksaan Ulang",
        digits="Product Unit of Measure",
    )
    catatan = fields.Text(string="Catatan Pemeriksa")
    tanggal_hasil = fields.Datetime(string="Tanggal Selesai", readonly=True)

    state = fields.Selection(
        [("ditugaskan", "Ditugaskan"), ("selesai", "Selesai")],
        string="Status",
        default="ditugaskan",
        tracking=True,
        required=True,
    )

    @api.depends("stock_opname_id.name", "product_id.name")
    def _compute_name(self):
        for rec in self:
            so_name = rec.stock_opname_id.name or "SO"
            prod_name = rec.product_id.name or "Item"
            rec.name = f"CKU/{so_name}/{prod_name}"

    def write(self, vals):
        if not self.env.context.get("bypass_lock") and not self.env.context.get("install_mode"):
            for rec in self:
                if rec.sudo().stock_opname_id.terkunci:
                    raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
        return super().write(vals)

    def unlink(self):
        for rec in self:
            if rec.sudo().stock_opname_id.terkunci:
                raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
        return super().unlink()

    def action_simpan_hasil(self):
        """Aturan B-10.5: Simpan hasil pemeriksaan ulang fisik."""
        self.ensure_one()
        # Periksa hak: hanya penanggung jawab atau manager/admin
        is_manager = self.env.user.has_group("kisah_manis_stock_opname.group_head_divisi") or self.env.is_admin()
        if self.penanggung_jawab_id != self.env.user and not is_manager:
            raise UserError(_("Hanya penanggung jawab yang ditunjuk yang dapat mengisi hasil."))

        if self.jumlah_fisik_ulang < 0:
            raise ValidationError(_("Jumlah hasil pemeriksaan ulang tidak boleh negatif."))

        self.write({
            "state": "selesai",
            "tanggal_hasil": fields.Datetime.now(),
        })

        # Hubungkan ke selisih dan naikkan status selisih ke 'sudah_dicek_ulang'
        if self.selisih_id:
            self.selisih_id.sudo().write({
                "cek_ulang_id": self.id,
                "state": "sudah_dicek_ulang",
            })

