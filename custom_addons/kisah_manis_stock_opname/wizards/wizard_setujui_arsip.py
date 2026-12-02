from odoo import _, api, fields, models
from odoo.exceptions import UserError


class KisahWizardSetujuiArsip(models.TransientModel):
    _name = "kisah.wizard.setujui.arsip"
    _description = "Wizard Persetujuan dan Pengarsipan Stock Opname"

    stock_opname_id = fields.Many2one(
        "kisah.stock.opname",
        string="Stock Opname",
        required=True,
    )
    periode = fields.Char(related="stock_opname_id.periode", readonly=True)
    branch_id = fields.Many2one(related="stock_opname_id.branch_id", string="Gerai", readonly=True)
    gerai = fields.Char(related="stock_opname_id.gerai", readonly=True)
    jumlah_selisih = fields.Integer(string="Selisih", compute="_compute_stats")
    jumlah_koreksi_disetujui = fields.Integer(string="Koreksi Disetujui", compute="_compute_stats")
    semua_selesai = fields.Boolean(
        string="Semua selisih sudah diselesaikan",
        compute="_compute_stats",
    )
    catatan_persetujuan = fields.Text(string="Catatan Persetujuan")
    setuju_kunci = fields.Boolean(
        string="Saya menyetujui hasil stock opname ini dan mengunci hasilnya",
        default=False,
    )

    @api.depends("stock_opname_id")
    def _compute_stats(self):
        for rec in self:
            so = rec.stock_opname_id
            if so:
                non_zero = so.selisih_ids.filtered(lambda s: s.state != "sesuai")
                rec.jumlah_selisih = len(so.selisih_ids)
                disetujui_usulan = so.penyesuaian_ids.filtered(lambda u: u.state == "disetujui")
                rec.jumlah_koreksi_disetujui = sum(len(u.line_ids) for u in disetujui_usulan)
                # Selesai jika tidak ada selisih, atau semua selisih non-zero sudah disetujui
                if not non_zero:
                    rec.semua_selesai = True
                else:
                    rec.semua_selesai = bool(disetujui_usulan) and not any(
                        u.state in ["draf", "perlu_perbaikan"] for u in so.penyesuaian_ids
                    )
            else:
                rec.jumlah_selisih = 0
                rec.jumlah_koreksi_disetujui = 0
                rec.semua_selesai = False

    def action_setujui_arsipkan(self):
        """Aturan B-11.4: Persetujuan hasil dan penguncian stock opname."""
        self.ensure_one()
        so = self.stock_opname_id

        if not self.setuju_kunci:
            raise UserError(_("Anda wajib mencentang persetujuan dan penguncian hasil."))

        # Validasi prasyarat B-11.4
        pending_usulan = so.penyesuaian_ids.filtered(lambda u: u.state in ["draf", "perlu_perbaikan"])
        if pending_usulan:
            raise UserError(_("Masih ada usulan koreksi yang belum selesai ditinjau."))

        non_zero = so.selisih_ids.filtered(lambda s: s.state != "sesuai")
        if non_zero and not so.penyesuaian_ids.filtered(lambda u: u.state == "disetujui"):
            raise UserError(_("Masih ada selisih persediaan yang belum disetujui koreksinya."))

        # 1. Catat persetujuan dan kunci pada stock.opname
        so.with_context(bypass_lock=True).write({
            "disetujui_oleh": self.env.uid,
            "tanggal_persetujuan": fields.Datetime.now(),
            "catatan_persetujuan": self.catatan_persetujuan or "",
            "state": "selesai",
            "terkunci": True,
        })

        # 2. Buat arsip permanen
        ringkasan_html = f"""
            <table class="table table-bordered">
                <tr><th>Periode</th><td>{so.periode}</td></tr>
                <tr><th>Gerai</th><td>{so.branch_id.name}</td></tr>
                <tr><th>Total Selisih</th><td>{self.jumlah_selisih}</td></tr>
                <tr><th>Koreksi Disetujui</th><td>{self.jumlah_koreksi_disetujui}</td></tr>
                <tr><th>Catatan</th><td>{self.catatan_persetujuan or '-'}</td></tr>
            </table>
        """
        arsip = self.env["kisah.arsip.stock.opname"].create({
            "name": f"ARS/{so.periode}/{so.name}",
            "stock_opname_id": so.id,
            "periode": so.periode,
            "branch_id": so.branch_id.id,
            "diarsipkan_oleh": self.env.uid,
            "jumlah_selisih": self.jumlah_selisih,
            "jumlah_koreksi_disetujui": self.jumlah_koreksi_disetujui,
            "ringkasan": ringkasan_html,
        })

        so.with_context(bypass_lock=True).write({"arsip_id": arsip.id})
        so.message_post(body=_("Hasil stock opname telah disetujui, dikunci, dan diarsipkan."))

        return {
            "name": _("Arsip Stock Opname"),
            "type": "ir.actions.act_window",
            "res_model": "kisah.arsip.stock.opname",
            "res_id": arsip.id,
            "view_mode": "form",
            "target": "current",
        }

