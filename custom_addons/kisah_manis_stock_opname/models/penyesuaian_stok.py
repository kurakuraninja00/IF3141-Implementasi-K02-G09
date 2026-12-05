from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class KisahPenyesuaianStok(models.Model):
    _name = "kisah.penyesuaian.stok"
    _description = "Usulan Koreksi Persediaan"
    _inherit = ["mail.thread"]
    _order = "tanggal_usulan desc, id desc"

    name = fields.Char(
        string="Nomor Usulan",
        required=True,
        default="New",
        copy=False,
    )
    stock_opname_id = fields.Many2one(
        "kisah.stock.opname",
        string="Stock Opname",
        required=True,
        ondelete="cascade",
    )
    state = fields.Selection(
        [
            ("draf", "Draf"),
            ("perlu_perbaikan", "Perlu Perbaikan"),
            ("disetujui", "Disetujui"),
        ],
        string="Status",
        default="draf",
        tracking=True,
        required=True,
    )
    diusulkan_oleh = fields.Many2one(
        "res.users",
        string="Diusulkan Oleh",
        default=lambda self: self.env.user,
        readonly=True,
    )
    tanggal_usulan = fields.Datetime(
        string="Tanggal Usulan",
        default=fields.Datetime.now,
        readonly=True,
    )
    ditinjau_oleh = fields.Many2one(
        "res.users",
        string="Ditinjau Oleh",
        readonly=True,
    )
    tanggal_tinjau = fields.Datetime(
        string="Tanggal Tinjau",
        readonly=True,
    )
    catatan_peninjauan = fields.Text(
        string="Catatan Peninjauan",
        readonly=True,
    )
    alasan_koreksi = fields.Text(string="Alasan Koreksi")

    line_ids = fields.One2many(
        "kisah.penyesuaian.stok.line",
        "penyesuaian_id",
        string="Baris Usulan Koreksi",
    )

    @api.constrains("alasan_koreksi", "line_ids")
    def _check_alasan_koreksi(self):
        """Skenario 11.3 (langkah 70): Wajib mengisi alasan jika penyesuaian diubah."""
        for rec in self:
            for line in rec.line_ids:
                penyesuaian_awal = line.jumlah_dasar - line.saldo_tercatat
                if abs(line.jumlah_penyesuaian - penyesuaian_awal) > 0.0001 and not rec.alasan_koreksi:
                    raise ValidationError(_("Alasan koreksi wajib diisi bila jumlah penyesuaian diubah dari nilai awal."))

    # akun tanpa email tetap boleh menulis catatan di chatter
    def _message_compute_author(self, author_id=None, email_from=None, raise_on_email=True):
        return super()._message_compute_author(author_id, email_from, raise_on_email=False)

    def write(self, vals):
        if not self.env.context.get("bypass_lock") and not self.env.context.get("install_mode"):
            for rec in self:
                if rec.stock_opname_id.terkunci:
                    raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
                # Skenario 11.4 (langkah 77): Perbaiki usulan lalu simpan -> Status kembali menjadi Draf
                if rec.state == "perlu_perbaikan" and "state" not in vals:
                    vals["state"] = "draf"
        return super().write(vals)

    def unlink(self):
        for rec in self:
            if rec.stock_opname_id.terkunci:
                raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
        return super().unlink()

    def action_buka_wizard_tinjau(self):
        """Aturan B-11.2: Membuka wizard peninjauan usulan (L-11.3)."""
        self.ensure_one()
        return {
            "name": _("Tinjau Usulan Koreksi"),
            "type": "ir.actions.act_window",
            "res_model": "kisah.wizard.tinjau.usulan",
            "view_mode": "form",
            "target": "new",
            "context": {"default_penyesuaian_id": self.id},
        }

    def terapkan_koreksi_ke_stok(self):
        """Aturan B-11.3: Menerapkan koreksi ke stock.quant Odoo."""
        self.ensure_one()
        if not self.env.user.has_group("kisah_manis_stock_opname.group_head_divisi"):
            raise AccessError(_("Hanya Head Divisi yang dapat menyetujui koreksi."))
        self.check_access_rights("write")
        self.check_access_rule("write")
        branch = self.stock_opname_id.branch_id
        if branch not in self.env.user.km_branch_ids:
            raise AccessError(_("Gerai usulan koreksi berada di luar cakupan akun Anda."))
        warehouse = branch.stock_warehouse_id
        locations = self.line_ids.location_id
        if not warehouse or warehouse.company_id not in self.env.companies or any(
            location.usage != "internal" or location.warehouse_id != warehouse
            or location.company_id != warehouse.company_id
            for location in locations
        ):
            raise AccessError(_("Lokasi koreksi harus berada di gudang Odoo gerai usulan."))
        if self.state != "draf":
            raise UserError(_("Hanya usulan berstatus Draf yang dapat disetujui."))

        # Validasi alasan koreksi jika ada penyesuaian yang diubah dari dasar
        for line in self.line_ids:
            penyesuaian_awal = line.jumlah_dasar - line.saldo_tercatat
            if abs(line.jumlah_penyesuaian - penyesuaian_awal) > 0.0001 and not self.alasan_koreksi:
                raise UserError(_("Alasan koreksi wajib diisi bila jumlah penyesuaian diubah dari dasar fisik ulang."))

        with self.env.cr.savepoint():
            for line in self.line_ids:
                hasil = line.saldo_tercatat + line.jumlah_penyesuaian
                if hasil < 0:
                    raise ValidationError(_("Hasil koreksi untuk %s tidak boleh negatif.", line.product_id.name))

                # Ambil atau buat quant
                quant = self.env["stock.quant"].with_user(SUPERUSER_ID).search([
                    ("product_id", "=", line.product_id.id),
                    ("location_id", "=", line.location_id.id),
                ], limit=1)

                if quant:
                    # Validasi pencegahan race condition
                    if abs(quant.quantity - line.saldo_tercatat) > 0.0001:
                        raise UserError(_(
                            "Saldo %s berubah sejak selisih dihitung. Hitung ulang selisih atau perbarui usulan.",
                            line.product_id.name,
                        ))
                    quant.with_context(inventory_mode=True).write({"inventory_quantity": hasil})
                    quant.action_apply_inventory()
                else:
                    # Jika belum ada quant di lokasi tersebut
                    quant = self.env["stock.quant"].with_user(SUPERUSER_ID).create({
                        "product_id": line.product_id.id,
                        "location_id": line.location_id.id,
                        "inventory_quantity": hasil,
                    })
                    quant.action_apply_inventory()

                line.jumlah_disahkan = line.jumlah_penyesuaian

            self.write({
                "state": "disetujui",
                "ditinjau_oleh": self.env.uid,
                "tanggal_tinjau": fields.Datetime.now(),
            })
            self.message_post(body=_("Koreksi disetujui dan saldo persediaan berhasil diperbarui."))


class KisahPenyesuaianStokLine(models.Model):
    _name = "kisah.penyesuaian.stok.line"
    _description = "Baris Usulan Koreksi Persediaan"

    penyesuaian_id = fields.Many2one(
        "kisah.penyesuaian.stok",
        string="Usulan Koreksi",
        required=True,
        ondelete="cascade",
    )
    selisih_id = fields.Many2one(
        "kisah.selisih.stok",
        string="Selisih Asal",
    )
    product_id = fields.Many2one(
        "product.product",
        string="Bahan Baku",
        required=True,
    )
    location_id = fields.Many2one(
        "stock.location",
        string="Lokasi",
        required=True,
    )
    uom_id = fields.Many2one(
        "uom.uom",
        string="Satuan",
        related="product_id.uom_id",
        readonly=True,
    )
    saldo_tercatat = fields.Float(
        string="Tercatat",
        readonly=True,
        digits="Product Unit of Measure",
    )
    jumlah_dasar = fields.Float(
        string="Dasar (Fisik Ulang)",
        readonly=True,
        digits="Product Unit of Measure",
    )
    jumlah_penyesuaian = fields.Float(
        string="Jml Penyesuaian",
        required=True,
        digits="Product Unit of Measure",
    )
    jumlah_disahkan = fields.Float(
        string="Disahkan",
        readonly=True,
        digits="Product Unit of Measure",
    )
    hasil = fields.Float(
        string="Hasil",
        compute="_compute_hasil",
        store=True,
        digits="Product Unit of Measure",
    )

    @api.depends("saldo_tercatat", "jumlah_penyesuaian")
    def _compute_hasil(self):
        for rec in self:
            rec.hasil = rec.saldo_tercatat + rec.jumlah_penyesuaian

    @api.constrains("hasil")
    def _check_hasil_tidak_negatif(self):
        """Skenario 11.3 (langkah 71): Hasil koreksi tidak boleh negatif."""
        for rec in self:
            if rec.hasil < 0:
                raise ValidationError(_("Hasil koreksi tidak boleh negatif."))

    def write(self, vals):
        if not self.env.context.get("bypass_lock") and not self.env.context.get("install_mode"):
            for rec in self:
                if rec.penyesuaian_id.stock_opname_id.terkunci:
                    raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
        return super().write(vals)

    def unlink(self):
        for rec in self:
            if rec.penyesuaian_id.stock_opname_id.terkunci:
                raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
        return super().unlink()

