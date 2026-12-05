from odoo import _, api, fields, models
from odoo.exceptions import UserError


class KisahStockOpname(models.Model):
    _name = "kisah.stock.opname"
    _description = "Rekap Hasil Stock Opname"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "periode desc, name desc"

    name = fields.Char(
        string="Nomor Stock Opname",
        required=True,
        copy=False,
        default="New",
        tracking=True,
    )
    periode = fields.Char(
        string="Periode",
        required=True,
        tracking=True,
        help="Format YYYY-MM, contoh: 2026-11",
    )
    branch_id = fields.Many2one(
        "km.branch",
        string="Gerai",
        required=True,
        default=lambda self: self.env.ref("kisah_manis.branch_sunda", raise_if_not_found=False),
        ondelete="restrict",
        tracking=True,
    )
    gerai = fields.Char(
        string="Nama Gerai",
        related="branch_id.name",
        store=True,
        readonly=True,
    )
    tanggal_rekap = fields.Date(
        string="Tanggal Rekap Selesai",
        default=fields.Date.context_today,
        tracking=True,
    )
    head_divisi_id = fields.Many2one(
        "res.users",
        string="Head Divisi",
        default=lambda self: self.env.user,
        tracking=True,
    )
    state = fields.Selection(
        [
            ("draf", "Draf"),
            ("rekap_selesai", "Rekap Selesai"),
            ("selesai", "Selesai"),
        ],
        string="Status",
        default="rekap_selesai",
        tracking=True,
        required=True,
    )
    terkunci = fields.Boolean(
        string="Terkunci",
        default=False,
        tracking=True,
    )

    # Persetujuan dan arsip
    disetujui_oleh = fields.Many2one("res.users", string="Disetujui Oleh", readonly=True)
    tanggal_persetujuan = fields.Datetime(string="Tanggal Persetujuan", readonly=True)
    catatan_persetujuan = fields.Text(string="Catatan Persetujuan", readonly=True)
    arsip_id = fields.Many2one("kisah.arsip.stock.opname", string="Arsip Terkait", readonly=True)

    # Relasi
    line_ids = fields.One2many(
        "kisah.stock.opname.line",
        "stock_opname_id",
        string="Baris Rekap Penghitungan",
    )
    selisih_ids = fields.One2many(
        "kisah.selisih.stok",
        "stock_opname_id",
        string="Daftar Selisih Persediaan",
    )
    penyesuaian_ids = fields.One2many(
        "kisah.penyesuaian.stok",
        "stock_opname_id",
        string="Usulan Koreksi",
    )

    # Smart Buttons & Status Penanganan
    selisih_count = fields.Integer(string="Total Selisih", compute="_compute_counts")
    perlu_investigasi_count = fields.Integer(string="Perlu Investigasi", compute="_compute_counts")
    menunggu_cek_ulang_count = fields.Integer(string="Menunggu Cek Ulang", compute="_compute_counts")
    sudah_dicek_ulang_count = fields.Integer(string="Sudah Dicek Ulang", compute="_compute_counts")
    selisih_bukan_nol_count = fields.Integer(string="Selisih Bukan Nol", compute="_compute_counts")
    penyesuaian_count = fields.Integer(string="Jumlah Usulan", compute="_compute_counts")

    status_penanganan = fields.Char(
        string="Status Penanganan",
        compute="_compute_status_penanganan",
        store=True,
    )

    @api.depends("selisih_ids", "selisih_ids.state", "penyesuaian_ids")
    def _compute_counts(self):
        for rec in self:
            rec.selisih_count = len(rec.selisih_ids)
            rec.selisih_bukan_nol_count = len(rec.selisih_ids.filtered(lambda s: s.state != "sesuai"))
            rec.perlu_investigasi_count = len(rec.selisih_ids.filtered(lambda s: s.state == "terbuka"))
            rec.menunggu_cek_ulang_count = len(rec.selisih_ids.filtered(lambda s: s.state == "menunggu_cek_ulang"))
            rec.sudah_dicek_ulang_count = len(rec.selisih_ids.filtered(lambda s: s.state == "sudah_dicek_ulang"))
            rec.penyesuaian_count = len(rec.penyesuaian_ids)

    @api.depends("state", "selisih_ids", "selisih_ids.state")
    def _compute_status_penanganan(self):
        for rec in self:
            if rec.state == "selesai":
                rec.status_penanganan = "Diarsipkan"
            elif not rec.selisih_ids:
                rec.status_penanganan = "Belum dibandingkan"
            else:
                non_zero = rec.selisih_ids.filtered(lambda s: s.state != "sesuai")
                if not non_zero:
                    rec.status_penanganan = "Stok Sesuai"
                elif all(s.state == "sudah_dicek_ulang" for s in non_zero):
                    rec.status_penanganan = "Siap Koreksi"
                elif any(s.state == "menunggu_cek_ulang" for s in non_zero):
                    rec.status_penanganan = "Menunggu Cek Ulang"
                elif any(s.state == "diinvestigasi" for s in non_zero):
                    rec.status_penanganan = "Diinvestigasi"
                else:
                    rec.status_penanganan = "Terbuka"

    # akun tanpa email tetap boleh menulis catatan di chatter
    def _message_compute_author(self, author_id=None, email_from=None, raise_on_email=True):
        return super()._message_compute_author(author_id, email_from, raise_on_email=False)

    def write(self, vals):
        if not self.env.context.get("bypass_lock") and not self.env.context.get("install_mode"):
            for rec in self:
                if rec.terkunci:
                    allowed_fields = {"arsip_id"}
                    if not set(vals.keys()).issubset(allowed_fields):
                        raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat diubah."))
        return super().write(vals)

    def unlink(self):
        for rec in self:
            if rec.terkunci or rec.state == "selesai":
                raise UserError(_("Hasil stock opname sudah selesai dan tidak dapat dihapus."))
        return super().unlink()

    def action_view_selisih(self):
        self.ensure_one()
        return {
            "name": _("Selisih Persediaan"),
            "type": "ir.actions.act_window",
            "res_model": "kisah.selisih.stok",
            "view_mode": "tree,form",
            "domain": [("stock_opname_id", "=", self.id)],
            "target": "current",
        }

    def action_view_perlu_investigasi(self):
        self.ensure_one()
        return {
            "name": _("Perlu Investigasi"),
            "type": "ir.actions.act_window",
            "res_model": "kisah.selisih.stok",
            "view_mode": "tree,form",
            "domain": [("stock_opname_id", "=", self.id), ("state", "=", "terbuka")],
            "target": "current",
        }

    def action_view_menunggu_cek_ulang(self):
        self.ensure_one()
        return {
            "name": _("Menunggu Cek Ulang"),
            "type": "ir.actions.act_window",
            "res_model": "kisah.selisih.stok",
            "view_mode": "tree,form",
            "domain": [("stock_opname_id", "=", self.id), ("state", "=", "menunggu_cek_ulang")],
            "target": "current",
        }

    def action_view_sudah_dicek_ulang(self):
        self.ensure_one()
        return {
            "name": _("Sudah Dicek Ulang"),
            "type": "ir.actions.act_window",
            "res_model": "kisah.selisih.stok",
            "view_mode": "tree,form",
            "domain": [("stock_opname_id", "=", self.id), ("state", "=", "sudah_dicek_ulang")],
            "target": "current",
        }

    def action_hitung_selisih(self):
        """Aturan B-10.1: Bandingkan hasil fisik rekap dengan saldo stock.quant."""
        self.ensure_one()
        if self.state != "rekap_selesai":
            raise UserError(_("Rekap penghitungan belum selesai."))

        # Jika sudah ada investigasi, dilarang hitung ulang agar cuplikan tidak tertimpa
        if any(s.investigasi_ids for s in self.selisih_ids):
            raise UserError(_("Selisih sudah memiliki catatan investigasi dan tidak dapat dihitung ulang."))

        # Hapus selisih lama bila belum ada investigasi
        self.selisih_ids.unlink()

        selisih_vals = []
        for line in self.line_ids:
            # Ambil saldo tercatat dari stock.quant
            quants = self.env["stock.quant"].search([
                ("product_id", "=", line.product_id.id),
                ("location_id", "=", line.location_id.id),
            ])
            saldo = sum(quants.mapped("quantity"))
            selisih_val = line.jumlah_fisik - saldo

            # Tentukan jenis lokasi (gudang / operasional)
            jenis_lokasi = "gudang"
            loc_name = line.location_id.complete_name.lower()
            if "bar" in loc_name or "kitchen" in loc_name or "chiller" in loc_name or "operasional" in loc_name:
                jenis_lokasi = "operasional"

            # Cek apakah ada pergerakan stok (stock.move) setelah tanggal rekap
            ada_transaksi = False
            if line.stock_opname_id.tanggal_rekap:
                moves = self.env["stock.move"].search([
                    ("product_id", "=", line.product_id.id),
                    ("state", "=", "done"),
                    ("date", ">", fields.Datetime.to_datetime(line.stock_opname_id.tanggal_rekap)),
                    "|",
                    ("location_id", "=", line.location_id.id),
                    ("location_dest_id", "=", line.location_id.id),
                ], limit=1)
                if moves:
                    ada_transaksi = True

            selisih_state = "sesuai" if abs(selisih_val) < 0.0001 else "terbuka"

            selisih_vals.append({
                "stock_opname_id": self.id,
                "product_id": line.product_id.id,
                "location_id": line.location_id.id,
                "jenis_lokasi": jenis_lokasi,
                "jumlah_fisik": line.jumlah_fisik,
                "saldo_tercatat": saldo,
                "state": selisih_state,
                "ada_transaksi_setelah_rekap": ada_transaksi,
            })

        if selisih_vals:
            # Skenario 10.1 (langkah 15): Verifikasi bahan baku yang memiliki saldo tercatat
            # tetapi tidak ada pada rekap ditampilkan sebagai selisih kurang dengan jumlah fisik nol.
            recorded_pairs = set((line.product_id.id, line.location_id.id) for line in self.line_ids)
            locations = self.line_ids.mapped("location_id")
            if locations:
                unrecorded_quants = self.env["stock.quant"].search([
                    ("location_id", "in", locations.ids),
                    ("quantity", ">", 0),
                ])
                for q in unrecorded_quants:
                    if (q.product_id.id, q.location_id.id) not in recorded_pairs:
                        loc_name = q.location_id.complete_name.lower()
                        jenis_lokasi = "operasional" if any(w in loc_name for w in ["bar", "kitchen", "chiller", "operasional"]) else "gudang"
                        selisih_vals.append({
                            "stock_opname_id": self.id,
                            "product_id": q.product_id.id,
                            "location_id": q.location_id.id,
                            "jenis_lokasi": jenis_lokasi,
                            "jumlah_fisik": 0.0,
                            "saldo_tercatat": q.quantity,
                            "state": "terbuka",
                            "ada_transaksi_setelah_rekap": False,
                        })
                        recorded_pairs.add((q.product_id.id, q.location_id.id))

            self.env["kisah.selisih.stok"].create(selisih_vals)
            if all(v["state"] == "sesuai" for v in selisih_vals):
                self.message_post(body=_("Stok sesuai. Semua hasil fisik sama dengan saldo tercatat."))
            else:
                self.message_post(body=_("Selisih persediaan berhasil dihitung dan dicatat."))

    def action_minta_cek_ulang(self):
        """Aturan B-10.4: Membuka wizard penugasan pemeriksaan ulang."""
        self.ensure_one()
        return {
            "name": _("Minta Pemeriksaan Ulang"),
            "type": "ir.actions.act_window",
            "res_model": "kisah.wizard.minta.cek.ulang",
            "view_mode": "form",
            "target": "new",
            "context": {"default_stock_opname_id": self.id},
        }

    def action_buat_usulan_koreksi(self):
        """Aturan B-11.1: Menyusun usulan koreksi dari selisih yang sudah dicek ulang."""
        self.ensure_one()
        non_zero = self.selisih_ids.filtered(lambda s: s.state != "sesuai")
        if not non_zero:
            raise UserError(_("Stok sudah sesuai. Gunakan tombol 'Setujui & Arsipkan'."))

        if any(s.state != "sudah_dicek_ulang" for s in non_zero):
            raise UserError(_("Masih ada selisih yang belum selesai diperiksa ulang."))

        active_usulan = self.penyesuaian_ids.filtered(lambda u: u.state in ["draf", "perlu_perbaikan"])
        if active_usulan:
            return {
                "name": _("Formulir Usulan Koreksi"),
                "type": "ir.actions.act_window",
                "res_model": "kisah.penyesuaian.stok",
                "res_id": active_usulan[0].id,
                "view_mode": "form",
                "target": "current",
            }

        line_vals = []
        for s in non_zero:
            dasar = s.jumlah_dasar_koreksi
            penyesuaian = dasar - s.saldo_tercatat
            line_vals.append((0, 0, {
                "selisih_id": s.id,
                "product_id": s.product_id.id,
                "location_id": s.location_id.id,
                "saldo_tercatat": s.saldo_tercatat,
                "jumlah_dasar": dasar,
                "jumlah_penyesuaian": penyesuaian,
            }))

        usulan = self.env["kisah.penyesuaian.stok"].create({
            "name": f"KOR/{self.periode}/{len(self.penyesuaian_ids) + 1:02d}",
            "stock_opname_id": self.id,
            "diusulkan_oleh": self.env.uid,
            "tanggal_usulan": fields.Datetime.now(),
            "state": "draf",
            "line_ids": line_vals,
        })

        return {
            "name": _("Formulir Usulan Koreksi"),
            "type": "ir.actions.act_window",
            "res_model": "kisah.penyesuaian.stok",
            "res_id": usulan.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_buka_wizard_arsip(self):
        """Aturan B-11.4: Membuka wizard persetujuan dan pengarsipan."""
        self.ensure_one()
        return {
            "name": _("Setujui & Arsipkan Stock Opname"),
            "type": "ir.actions.act_window",
            "res_model": "kisah.wizard.setujui.arsip",
            "view_mode": "form",
            "target": "new",
            "context": {"default_stock_opname_id": self.id},
        }


class KisahStockOpnameLine(models.Model):
    _name = "kisah.stock.opname.line"
    _description = "Baris Rekap Hasil Stock Opname"
    _order = "product_id"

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
    uom_id = fields.Many2one(
        "uom.uom",
        string="Satuan",
        related="product_id.uom_id",
        readonly=True,
    )
    jumlah_fisik = fields.Float(
        string="Jumlah Fisik",
        required=True,
        default=0.0,
    )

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

