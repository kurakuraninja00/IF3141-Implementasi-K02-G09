from odoo import _, api, fields, models
from odoo.exceptions import UserError


class KisahSelisihStok(models.Model):
    _name = "kisah.selisih.stok"
    _description = "Baris Selisih Persediaan"
    _inherit = ["mail.thread"]
    _order = "stock_opname_id, location_id, product_id"

    stock_opname_id = fields.Many2one(
        "kisah.stock.opname",
        string="Stock Opname",
        required=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        "product.product",
        string="Bahan Baku",
        required=True,
    )
    location_id = fields.Many2one(
        "stock.location",
        string="Lokasi Persediaan",
        required=True,
    )
    jenis_lokasi = fields.Selection(
        [("gudang", "Gudang"), ("operasional", "Operasional")],
        string="Jenis Lokasi",
        required=True,
        default="gudang",
    )
    uom_id = fields.Many2one(
        "uom.uom",
        string="Satuan",
        related="product_id.uom_id",
        readonly=True,
    )
    jumlah_fisik = fields.Float(string="Fisik", digits="Product Unit of Measure")
    saldo_tercatat = fields.Float(string="Tercatat", digits="Product Unit of Measure")
    selisih = fields.Float(
        string="Selisih",
        compute="_compute_selisih",
        store=True,
        digits="Product Unit of Measure",
    )
    state = fields.Selection(
        [
            ("sesuai", "Sesuai"),
            ("terbuka", "Terbuka"),
            ("diinvestigasi", "Diinvestigasi"),
            ("menunggu_cek_ulang", "Menunggu Cek Ulang"),
            ("sudah_dicek_ulang", "Sudah Dicek Ulang"),
        ],
        string="Status",
        default="terbuka",
        tracking=True,
        required=True,
    )
    ada_transaksi_setelah_rekap = fields.Boolean(
        string="Peringatan Transaksi Setelah Rekap",
        default=False,
    )

    investigasi_ids = fields.One2many(
        "kisah.investigasi.selisih",
        "selisih_id",
        string="Riwayat Investigasi",
    )
    investigasi_terakhir_id = fields.Many2one(
        "kisah.investigasi.selisih",
        string="Investigasi Terakhir",
        compute="_compute_investigasi_terakhir",
        store=True,
    )
    penyebab = fields.Selection(
        related="investigasi_terakhir_id.penyebab",
        string="Penyebab",
        readonly=True,
    )
    hasil_investigasi = fields.Text(
        related="investigasi_terakhir_id.hasil_investigasi",
        string="Hasil Investigasi",
        readonly=True,
    )

    cek_ulang_id = fields.Many2one(
        "kisah.hasil.cek.ulang",
        string="Pemeriksaan Ulang Terakhir",
    )
    jumlah_fisik_ulang = fields.Float(
        string="Fisik Ulang",
        related="cek_ulang_id.jumlah_fisik_ulang",
        readonly=True,
    )
    jumlah_dasar_koreksi = fields.Float(
        string="Jumlah Dasar Koreksi",
        compute="_compute_jumlah_dasar_koreksi",
        store=True,
        digits="Product Unit of Measure",
    )
    selisih_akhir = fields.Float(
        string="Selisih Akhir",
        compute="_compute_selisih_akhir",
        store=True,
        digits="Product Unit of Measure",
    )

    @api.depends("jumlah_fisik", "saldo_tercatat")
    def _compute_selisih(self):
        for rec in self:
            rec.selisih = rec.jumlah_fisik - rec.saldo_tercatat

    @api.depends("investigasi_ids", "investigasi_ids.tanggal_investigasi")
    def _compute_investigasi_terakhir(self):
        for rec in self:
            if rec.investigasi_ids:
                rec.investigasi_terakhir_id = rec.investigasi_ids.sorted(
                    "tanggal_investigasi", reverse=True
                )[0]
            else:
                rec.investigasi_terakhir_id = False

    @api.depends("cek_ulang_id", "cek_ulang_id.state", "cek_ulang_id.jumlah_fisik_ulang", "jumlah_fisik")
    def _compute_jumlah_dasar_koreksi(self):
        for rec in self:
            if rec.cek_ulang_id and rec.cek_ulang_id.state == "selesai":
                rec.jumlah_dasar_koreksi = rec.cek_ulang_id.jumlah_fisik_ulang
            else:
                rec.jumlah_dasar_koreksi = rec.jumlah_fisik

    @api.depends("jumlah_dasar_koreksi", "saldo_tercatat")
    def _compute_selisih_akhir(self):
        for rec in self:
            rec.selisih_akhir = rec.jumlah_dasar_koreksi - rec.saldo_tercatat

    def write(self, vals):
        if not self.env.context.get("bypass_lock") and not self.env.context.get("install_mode"):
            for rec in self:
                if rec.stock_opname_id.terkunci:
                    raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
        return super().write(vals)

    def unlink(self):
        for rec in self:
            if rec.stock_opname_id.terkunci:
                raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
        return super().unlink()

    def action_investigasi(self):
        """Membuka formulir investigasi selisih (L-10.3)."""
        self.ensure_one()
        if self.state == "sesuai":
            raise UserError(_("Baris dengan status Sesuai tidak perlu diinvestigasi."))
        return {
            "name": _("Formulir Investigasi Selisih"),
            "type": "ir.actions.act_window",
            "res_model": "kisah.selisih.stok",
            "res_id": self.id,
            "view_mode": "form",
            "view_id": self.env.ref("kisah_manis_stock_opname.view_kisah_selisih_stok_form_investigasi").id,
            "target": "current",
        }

