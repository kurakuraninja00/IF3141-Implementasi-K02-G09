from odoo import _, api, fields, models
from odoo.exceptions import UserError


class KisahWizardTinjauUsulan(models.TransientModel):
    _name = "kisah.wizard.tinjau.usulan"
    _description = "Wizard Peninjauan Usulan Koreksi"

    penyesuaian_id = fields.Many2one(
        "kisah.penyesuaian.stok",
        string="Usulan Koreksi",
        required=True,
    )
    total_bahan = fields.Integer(string="Total Bahan Baku", compute="_compute_ringkasan")
    total_penyesuaian = fields.Float(string="Total Penyesuaian", compute="_compute_ringkasan")
    catatan_peninjauan = fields.Text(string="Catatan Peninjauan")
    keputusan = fields.Selection(
        [
            ("setuju", "Setujui"),
            ("perlu_perbaikan", "Belum sesuai, perlu diperbaiki"),
        ],
        string="Keputusan",
        default="setuju",
        required=True,
    )

    @api.depends("penyesuaian_id")
    def _compute_ringkasan(self):
        for rec in self:
            if rec.penyesuaian_id:
                rec.total_bahan = len(rec.penyesuaian_id.line_ids)
                rec.total_penyesuaian = sum(rec.penyesuaian_id.line_ids.mapped("jumlah_penyesuaian"))
            else:
                rec.total_bahan = 0
                rec.total_penyesuaian = 0.0

    def action_konfirmasi(self):
        """Aturan B-11.2 & B-11.3: Konfirmasi keputusan peninjauan usulan koreksi."""
        self.ensure_one()
        usulan = self.penyesuaian_id

        if self.keputusan == "perlu_perbaikan":
            if not self.catatan_peninjauan:
                raise UserError(_("Catatan peninjauan wajib diisi jika usulan belum sesuai."))
            usulan.write({
                "state": "perlu_perbaikan",
                "catatan_peninjauan": self.catatan_peninjauan,
                "ditinjau_oleh": self.env.uid,
                "tanggal_tinjau": fields.Datetime.now(),
            })
            usulan.message_post(body=_("Usulan dikembalikan dengan status 'Perlu perbaikan'. Catatan: %s", self.catatan_peninjauan))
        else:
            usulan.write({
                "catatan_peninjauan": self.catatan_peninjauan or "",
            })
            usulan.terapkan_koreksi_ke_stok()

        return {"type": "ir.actions.act_window_close"}

