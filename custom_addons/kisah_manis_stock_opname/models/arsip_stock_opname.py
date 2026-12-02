from odoo import _, fields, models
from odoo.exceptions import UserError


class KisahArsipStockOpname(models.Model):
    _name = "kisah.arsip.stock.opname"
    _description = "Arsip Hasil Stock Opname"
    _order = "tanggal_arsip desc, id desc"

    name = fields.Char(string="Referensi Arsip", required=True, readonly=True)
    stock_opname_id = fields.Many2one(
        "kisah.stock.opname",
        string="Stock Opname",
        readonly=True,
    )
    periode = fields.Char(string="Periode", readonly=True)
    branch_id = fields.Many2one("km.branch", string="Gerai", readonly=True)
    gerai = fields.Char(string="Nama Gerai", related="branch_id.name", store=True, readonly=True)
    tanggal_arsip = fields.Datetime(
        string="Tanggal Arsip",
        default=fields.Datetime.now,
        readonly=True,
    )
    diarsipkan_oleh = fields.Many2one(
        "res.users",
        string="Diarsipkan Oleh",
        default=lambda self: self.env.user,
        readonly=True,
    )
    jumlah_selisih = fields.Integer(string="Total Selisih", readonly=True)
    jumlah_koreksi_disetujui = fields.Integer(string="Koreksi Disetujui", readonly=True)
    ringkasan = fields.Html(string="Ringkasan Hasil", readonly=True)

    selisih_ids = fields.One2many(
        "kisah.selisih.stok",
        related="stock_opname_id.selisih_ids",
        string="Riwayat Selisih",
        readonly=True,
    )
    penyesuaian_ids = fields.One2many(
        "kisah.penyesuaian.stok",
        related="stock_opname_id.penyesuaian_ids",
        string="Riwayat Koreksi",
        readonly=True,
    )
    disetujui_oleh = fields.Many2one(
        "res.users",
        related="stock_opname_id.disetujui_oleh",
        string="Disetujui Oleh",
        readonly=True,
    )
    tanggal_persetujuan = fields.Datetime(
        related="stock_opname_id.tanggal_persetujuan",
        string="Tanggal Persetujuan",
        readonly=True,
    )
    catatan_persetujuan = fields.Text(
        related="stock_opname_id.catatan_persetujuan",
        string="Catatan Persetujuan",
        readonly=True,
    )

    def write(self, vals):
        if not self.env.context.get("bypass_lock") and not self.env.context.get("install_mode"):
            raise UserError(_("Arsip stock opname bersifat permanen dan tidak dapat diubah."))
        return super().write(vals)

    def unlink(self):
        raise UserError(_("Arsip stock opname tidak dapat dihapus."))

