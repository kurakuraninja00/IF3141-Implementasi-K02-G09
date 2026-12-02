from odoo import _, api, fields, models
from odoo.exceptions import UserError


class KisahWizardMintaCekUlang(models.TransientModel):
    _name = "kisah.wizard.minta.cek.ulang"
    _description = "Wizard Minta Pemeriksaan Ulang"

    stock_opname_id = fields.Many2one(
        "kisah.stock.opname",
        string="Stock Opname",
        required=True,
    )
    catatan_penugasan = fields.Text(string="Catatan untuk Pemeriksa")
    line_ids = fields.One2many(
        "kisah.wizard.minta.cek.ulang.line",
        "wizard_id",
        string="Pilihan Selisih",
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        so_id = self.env.context.get("default_stock_opname_id")
        if so_id:
            so = self.env["kisah.stock.opname"].browse(so_id)
            # Ambil kelompok user untuk default penanggung jawab
            keeper_group = self.env.ref("kisah_manis_stock_opname.group_stock_keeper", raise_if_not_found=False)
            staf_group = self.env.ref("kisah_manis_stock_opname.group_staf_operasional", raise_if_not_found=False)
            default_keeper = keeper_group.users[0].id if keeper_group and keeper_group.users else False
            default_staf = staf_group.users[0].id if staf_group and staf_group.users else False

            lines = []
            for selisih in so.selisih_ids.filtered(lambda s: s.state == "diinvestigasi"):
                pj_id = default_keeper if selisih.jenis_lokasi == "gudang" else default_staf
                lines.append((0, 0, {
                    "selisih_id": selisih.id,
                    "product_id": selisih.product_id.id,
                    "location_id": selisih.location_id.id,
                    "jenis_lokasi": selisih.jenis_lokasi,
                    "penanggung_jawab_id": pj_id,
                    "selected": True,
                }))
            res["line_ids"] = lines
        return res

    def action_tugaskan(self):
        """Aturan B-10.4: Mencatat penugasan pemeriksaan ulang."""
        self.ensure_one()
        selected_lines = self.line_ids.filtered(lambda l: l.selected)
        if not selected_lines:
            raise UserError(_("Pilih minimal satu selisih yang akan diperiksa ulang."))

        sk_group = self.env.ref("kisah_manis_stock_opname.group_stock_keeper", raise_if_not_found=False)
        so_group = self.env.ref("kisah_manis_stock_opname.group_staf_operasional", raise_if_not_found=False)

        for line in selected_lines:
            if not line.penanggung_jawab_id:
                raise UserError(_("Penanggung jawab wajib dipilih untuk setiap baris."))

            # Skenario 10.4 (langkah 35): Satu selisih hanya boleh memiliki satu penugasan aktif
            if line.selisih_id.cek_ulang_id and line.selisih_id.cek_ulang_id.state == "ditugaskan":
                raise UserError(_("Satu selisih hanya boleh memiliki satu penugasan aktif."))

            # Skenario 10.4 (langkah 32): Validasi wewenang penanggung jawab berdasarkan jenis lokasi
            pj = line.penanggung_jawab_id
            if line.jenis_lokasi == "gudang":
                if sk_group and sk_group not in pj.groups_id:
                    raise UserError(_("Penanggung jawab tidak berwenang atas lokasi ini."))
            elif line.jenis_lokasi == "operasional":
                if so_group and so_group not in pj.groups_id:
                    raise UserError(_("Penanggung jawab tidak berwenang atas lokasi ini."))

            # Buat record hasil cek ulang
            cek_ulang = self.env["kisah.hasil.cek.ulang"].create({
                "selisih_id": line.selisih_id.id,
                "penanggung_jawab_id": line.penanggung_jawab_id.id,
                "ditugaskan_oleh": self.env.uid,
                "tanggal_penugasan": fields.Datetime.now(),
                "catatan_penugasan": self.catatan_penugasan,
                "state": "ditugaskan",
            })

            # Ubah status selisih ke 'menunggu_cek_ulang'
            line.selisih_id.write({
                "state": "menunggu_cek_ulang",
                "cek_ulang_id": cek_ulang.id,
            })

        self.stock_opname_id.message_post(
            body=_("%(count)d selisih telah ditugaskan untuk pemeriksaan ulang.", count=len(selected_lines))
        )
        return {"type": "ir.actions.act_window_close"}


class KisahWizardMintaCekUlangLine(models.TransientModel):
    _name = "kisah.wizard.minta.cek.ulang.line"
    _description = "Baris Pilihan Wizard Pemeriksaan Ulang"

    wizard_id = fields.Many2one(
        "kisah.wizard.minta.cek.ulang",
        string="Wizard",
        ondelete="cascade",
    )
    selected = fields.Boolean(string="Pilih", default=True)
    selisih_id = fields.Many2one("kisah.selisih.stok", string="Selisih", required=True)
    product_id = fields.Many2one("product.product", string="Bahan Baku", readonly=True)
    location_id = fields.Many2one("stock.location", string="Lokasi", readonly=True)
    jenis_lokasi = fields.Selection(
        [("gudang", "Gudang"), ("operasional", "Operasional")],
        string="Jenis",
        readonly=True,
    )
    penanggung_jawab_id = fields.Many2one("res.users", string="Penanggung Jawab")

