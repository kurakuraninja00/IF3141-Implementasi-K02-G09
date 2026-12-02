from odoo import _, api, fields, models
from odoo.exceptions import UserError


class KisahInvestigasiSelisih(models.Model):
    _name = "kisah.investigasi.selisih"
    _description = "Catatan Investigasi Selisih"
    _order = "tanggal_investigasi desc, id desc"

    selisih_id = fields.Many2one(
        "kisah.selisih.stok",
        string="Selisih Persediaan",
        required=True,
        ondelete="cascade",
    )
    referensi_selisih = fields.Char(
        string="Referensi Selisih",
        help="Nomor dokumen pendukung atau faktur",
    )
    penyebab = fields.Selection(
        [
            ("kesalahan_pencatatan", "Kesalahan Pencatatan"),
            ("pemakaian_belum_dicatat", "Pemakaian Belum Dicatat"),
            ("kerusakan_kehilangan", "Kerusakan atau Kehilangan"),
            ("kesalahan_hitung", "Kesalahan Hitung"),
            ("lainnya", "Lainnya"),
        ],
        string="Penyebab",
        required=True,
    )
    hasil_investigasi = fields.Text(
        string="Hasil Investigasi",
        required=True,
    )
    diinvestigasi_oleh = fields.Many2one(
        "res.users",
        string="Diinvestigasi Oleh",
        default=lambda self: self.env.user,
        readonly=True,
    )
    tanggal_investigasi = fields.Datetime(
        string="Tanggal Investigasi",
        default=fields.Datetime.now,
        readonly=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            # Naikkan status selisih ke 'diinvestigasi' jika sebelumnya masih 'terbuka'
            if rec.selisih_id and rec.selisih_id.state == "terbuka":
                rec.selisih_id.state = "diinvestigasi"
        return records

    def write(self, vals):
        if not self.env.context.get("bypass_lock") and not self.env.context.get("install_mode"):
            for rec in self:
                if rec.selisih_id.stock_opname_id.terkunci:
                    raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
        return super().write(vals)

    def unlink(self):
        for rec in self:
            if rec.selisih_id.stock_opname_id.terkunci:
                raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
        return super().unlink()

