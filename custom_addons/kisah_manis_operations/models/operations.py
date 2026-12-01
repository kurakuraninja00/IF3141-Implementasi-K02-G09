import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.float_utils import float_compare, float_is_zero, float_round


def require_role(env, role):
    if not env.su and not env.user.has_group("kisah_manis.group_" + role):
        raise AccessError("Peran Anda tidak berwenang menjalankan tindakan ini.")


class Count(models.Model):
    _name = "km.physical.count"
    _inherit = "km.scoped"
    _description = "Jadwal dan Rekap Penghitungan Fisik"
    _order = "period_start desc, id desc"

    name = fields.Char(string="Nomor Penghitungan", required=True, copy=False)
    period_start = fields.Date(string="Awal Periode", required=True)
    period_end = fields.Date(string="Akhir Periode", required=True)
    state = fields.Selection([
        ("draft", "Draf"), ("scheduled", "Penghitungan Berlangsung"),
        ("done", "Rekap Penghitungan Selesai"),
    ], default="draft", required=True, readonly=True, copy=False, string="Status")
    line_ids = fields.One2many("km.physical.count.line", "count_id", string="Jadwal dan Hasil per Bahan")
    completed_by = fields.Many2one("res.users", string="Disusun Oleh", readonly=True, copy=False)
    completed_at = fields.Datetime(string="Waktu Rekap", readonly=True, copy=False)
    progress = fields.Char(string="Kelengkapan", compute="_compute_progress")

    _sql_constraints = [
        ("branch_period_unique", "unique(branch_id, period_start, period_end)",
         "Gerai sudah memiliki penghitungan untuk periode ini."),
    ]

    @api.depends("line_ids.counted")
    def _compute_progress(self):
        for record in self:
            record.progress = "%s / %s bahan-lokasi" % (
                len(record.line_ids.filtered("counted")), len(record.line_ids))

    def _lock(self):
        if not self:
            return
        self.check_access_rights("read")
        self.check_access_rule("read")
        self.env.cr.execute("SELECT id FROM km_physical_count WHERE id IN %s ORDER BY id FOR UPDATE",
                            [tuple(self.ids)])
        self.invalidate_recordset()

    @api.constrains("period_start", "period_end", "branch_id")
    def _check_period(self):
        for record in self:
            if record.period_start > record.period_end:
                raise ValidationError("Awal periode harus sebelum atau sama dengan akhir periode.")
            record.line_ids._check_plan()

    @api.model_create_multi
    def create(self, vals_list):
        require_role(self.env, "head")
        if any(set(vals) & {"state", "completed_by", "completed_at"} for vals in vals_list):
            raise AccessError("Status diatur melalui tombol penjadwalan dan rekap.")
        return super().create([dict(vals, state="draft", completed_by=False, completed_at=False)
                               for vals in vals_list])

    def write(self, vals):
        require_role(self.env, "head")
        self._lock()
        if set(vals) & {"state", "completed_by", "completed_at"}:
            raise AccessError("Status diatur melalui tombol penjadwalan dan rekap.")
        if any(record.state != "draft" for record in self):
            raise UserError("Rencana yang sudah dijadwalkan terkunci. Isi hasil melalui baris penugasan.")
        return super().write(vals)

    def unlink(self):
        require_role(self.env, "head")
        self._lock()
        if any(record.state != "draft" for record in self):
            raise UserError("Hanya penghitungan draf yang dapat dihapus.")
        return super().unlink()

    def action_schedule(self):
        require_role(self.env, "head")
        self.check_access_rights("write")
        self._lock()
        for record in self:
            if record.state != "draft" or not record.line_ids:
                raise UserError("Isi rencana penghitungan pada status Draf terlebih dahulu.")
            record.line_ids._check_plan()
        return super().write({"state": "scheduled"})

    def action_complete(self):
        require_role(self.env, "head")
        self.check_access_rights("write")
        self._lock()
        for record in self:
            if record.state != "scheduled":
                raise UserError("Rekap hanya dapat disusun saat penghitungan berlangsung.")
            record.line_ids.invalidate_recordset()
            missing = record.line_ids.filtered(lambda line: not line.counted)
            if missing:
                raise UserError("Hasil belum lengkap untuk %s." % ", ".join(
                    "%s / %s" % (line.location_id.name, line.ingredient_id.name) for line in missing))
        return super().write({"state": "done", "completed_by": self.env.uid,
                              "completed_at": fields.Datetime.now()})


class CountLine(models.Model):
    _name = "km.physical.count.line"
    _description = "Formulir Hasil Hitung Fisik"
    _rec_name = "ingredient_id"
    _order = "location_id, ingredient_id"

    count_id = fields.Many2one("km.physical.count", required=True, ondelete="cascade", string="Penghitungan")
    branch_id = fields.Many2one(related="count_id.branch_id", store=True)
    location_id = fields.Many2one("km.location", string="Lokasi", required=True, ondelete="restrict")
    ingredient_id = fields.Many2one("km.ingredient", string="Bahan", required=True, ondelete="restrict")
    assigned_user_id = fields.Many2one("res.users", string="Penanggung Jawab", required=True, ondelete="restrict")
    scheduled_date = fields.Date(string="Tanggal Hitung", required=True)
    quantity = fields.Float(string="Jumlah Fisik", digits=(14, 4))
    uom_id = fields.Many2one(related="ingredient_id.usage_uom_id", string="Satuan")
    counted = fields.Boolean(string="Hasil Tersimpan", readonly=True, copy=False)
    counted_at = fields.Datetime(string="Waktu Pencatatan", readonly=True, copy=False)
    state = fields.Selection(related="count_id.state", string="Status")

    _sql_constraints = [("count_location_ingredient_unique", "unique(count_id, location_id, ingredient_id)",
                         "Bahan dan lokasi hanya boleh muncul satu kali dalam penghitungan.")]

    @api.constrains("location_id", "ingredient_id", "assigned_user_id", "scheduled_date", "count_id")
    def _check_plan(self):
        for line in self:
            count = line.count_id
            location = line.location_id
            ingredient = line.ingredient_id
            user = line.assigned_user_id
            if location.branch_id != count.branch_id or ingredient.branch_id != count.branch_id:
                raise ValidationError("Bahan, lokasi, dan jadwal harus berasal dari gerai yang sama.")
            if ingredient.state != "validated":
                raise ValidationError("Bahan harus tervalidasi.")
            if location.kind == "operational" and location.division != ingredient.division:
                raise ValidationError("Divisi bahan harus sesuai dengan lokasi operasional.")
            if not count.period_start <= line.scheduled_date <= count.period_end:
                raise ValidationError("Tanggal hitung harus berada dalam periode penghitungan.")
            role = "group_keeper" if location.kind == "warehouse" else "group_operations"
            if not user.active or count.branch_id not in user.km_branch_ids or not user.has_group("kisah_manis." + role):
                raise ValidationError("Petugas harus aktif serta memiliki peran dan cakupan gerai yang sesuai.")
            if location.kind == "operational" and user.km_division != location.division:
                raise ValidationError("Divisi petugas harus sesuai dengan lokasi operasional.")

    @api.model_create_multi
    def create(self, vals_list):
        require_role(self.env, "head")
        for vals in vals_list:
            if set(vals) & {"quantity", "counted", "counted_at", "state", "branch_id", "uom_id"}:
                raise AccessError("Isi hasil setelah jadwal dijalankan.")
        parent_ids = [vals.get("count_id", self.env.context.get("default_count_id")) for vals in vals_list]
        if not all(parent_ids):
            raise ValidationError("Pilih jadwal penghitungan terlebih dahulu.")
        parents = self.env["km.physical.count"].browse(parent_ids)
        parents._lock()
        if any(parent.state != "draft" for parent in parents):
            raise UserError("Rencana hanya dapat ditambah saat Draf.")
        return super().create([dict(vals, quantity=0, counted=False, counted_at=False) for vals in vals_list])

    def write(self, vals):
        self.check_access_rights("write")
        self.check_access_rule("write")
        self.count_id._lock()
        if set(vals) & {"counted", "counted_at", "count_id", "state", "branch_id", "uom_id"}:
            raise AccessError("Penanda hasil diatur melalui tombol Simpan Hasil.")
        if set(vals) == {"quantity"}:
            self._check_plan()
            for line in self:
                if line.state != "scheduled" or (not self.env.su and line.assigned_user_id != self.env.user):
                    raise AccessError("Hasil hanya diisi petugas yang ditugaskan selama penghitungan berlangsung.")
            try:
                quantity = float(vals["quantity"])
            except (ValueError, TypeError):
                raise ValidationError("Jumlah fisik harus berupa angka.") from None
            if not math.isfinite(quantity) or quantity < 0:
                raise ValidationError("Jumlah fisik harus terbatas dan tidak negatif.")
            # Perubahan jumlah membatalkan kelengkapan sampai petugas menyimpan hasil kembali.
            vals = dict(vals, counted=False, counted_at=False)
        else:
            require_role(self.env, "head")
            if "quantity" in vals or any(line.state != "draft" for line in self):
                raise UserError("Rencana hanya dapat diubah saat Draf.")
        return super().write(vals)

    def action_save_count(self):
        self.check_access_rights("write")
        self.check_access_rule("write")
        self.count_id._lock()
        self.invalidate_recordset()
        self._check_plan()
        for line in self:
            if line.state != "scheduled" or (not self.env.su and line.assigned_user_id != self.env.user):
                raise AccessError("Hanya petugas penugasan aktif yang dapat menyimpan hasil.")
            if not math.isfinite(line.quantity) or line.quantity < 0:
                raise ValidationError("Jumlah fisik harus terbatas dan tidak negatif.")
        return super().write({"counted": True, "counted_at": fields.Datetime.now()})

    def unlink(self):
        require_role(self.env, "head")
        self.count_id._lock()
        if any(line.state != "draft" for line in self):
            raise UserError("Baris yang sudah dijadwalkan tidak dapat dihapus.")
        return super().unlink()


class MaterialTransaction(models.Model):
    _name = "km.material.transaction"
    _inherit = "km.scoped"
    _description = "Perpindahan dan Pemakaian Bahan"

    name = fields.Char(string="Nomor Transaksi", required=True)
    kind = fields.Selection([("transfer", "Perpindahan"), ("usage", "Pemakaian")], required=True, string="Jenis")
    request_reference = fields.Char(string="Referensi Permintaan Operasional")
    request_id = fields.Many2one("km.material.request", string="Permintaan Operasional",
                                 ondelete="restrict", copy=False, index=True)
    date = fields.Date(string="Tanggal", required=True, default=fields.Date.context_today)
    source_id = fields.Many2one("km.location", string="Lokasi Asal", required=True, ondelete="restrict")
    destination_id = fields.Many2one("km.location", string="Lokasi Tujuan", ondelete="restrict")
    ingredient_id = fields.Many2one("km.ingredient", string="Bahan", required=True, ondelete="restrict")
    quantity = fields.Float(string="Jumlah", digits=(14, 4), required=True)
    uom_id = fields.Many2one("uom.uom", string="Satuan", required=True, ondelete="restrict")
    note = fields.Text(string="Keterangan Pemakaian")
    state = fields.Selection([("draft", "Dicatat"), ("done", "Dikonfirmasi")],
                             default="draft", readonly=True, copy=False, string="Status")
    stock_move_id = fields.Many2one("stock.move", string="Mutasi Inventory", readonly=True,
                                   copy=False, ondelete="restrict")
    stock_picking_id = fields.Many2one("stock.picking", string="Perpindahan Inventory", readonly=True,
                                      copy=False, ondelete="restrict")
    posted_by = fields.Many2one("res.users", string="Dikonfirmasi Oleh", readonly=True, copy=False)
    posted_at = fields.Datetime(string="Waktu Konfirmasi", readonly=True, copy=False)
    source_balance = fields.Float(string="Saldo Tersedia Asal", compute="_compute_balances", digits=(14, 4))
    destination_balance = fields.Float(string="Saldo Tersedia Tujuan", compute="_compute_balances", digits=(14, 4))
    stock_uom_id = fields.Many2one(related="ingredient_id.product_id.uom_id", string="Satuan Stok")

    @api.depends("ingredient_id", "source_id", "destination_id", "state")
    def _compute_balances(self):
        inventory = self.env["stock.quant"].sudo()
        for record in self:
            product = record.ingredient_id.product_id
            source = record.source_id.stock_location_id
            destination = record.destination_id.stock_location_id
            record.source_balance = inventory._get_available_quantity(product, source, strict=True) if product and source else 0
            record.destination_balance = inventory._get_available_quantity(product, destination, strict=True) if product and destination else 0

    @api.model
    def _check_quantity_values(self, vals):
        if "quantity" in vals:
            try:
                valid = math.isfinite(float(vals["quantity"])) and float(vals["quantity"]) > 0
            except (TypeError, ValueError):
                valid = False
            if not valid:
                raise ValidationError("Jumlah harus terbatas dan lebih dari nol.")

    @api.onchange("request_id")
    def _onchange_request(self):
        if self.request_id:
            self.branch_id = self.request_id.branch_id
            self.destination_id = self.request_id.destination_id
            self.request_reference = self.request_id.name

    @api.onchange("kind")
    def _onchange_kind(self):
        if self.kind == "usage":
            self.request_id = False
            self.request_reference = False
            self.destination_id = False

    def _check_request(self):
        for record in self.filtered(lambda item: item.kind == "transfer" and item.request_id):
            request = record.request_id
            request.check_access_rights("read")
            request.check_access_rule("read")
            if (request.state != "submitted" or request.request_type != "operational"
                    or request.branch_id != record.branch_id or request.destination_id != record.destination_id):
                raise ValidationError("Pilih permintaan operasional Diajukan dengan gerai dan tujuan yang sama.")
            if record.ingredient_id not in request.line_ids.ingredient_id:
                raise ValidationError("Bahan tidak tercantum pada rincian permintaan.")
            if record.request_reference != request.name:
                raise ValidationError("Referensi harus sesuai dengan nomor permintaan yang dipilih.")

    @api.constrains("kind", "source_id", "destination_id", "ingredient_id", "quantity", "uom_id", "branch_id", "request_reference", "request_id")
    def _check_transaction(self):
        for record in self:
            locations = record.source_id | record.destination_id
            if any(location.branch_id != record.branch_id for location in locations) or record.ingredient_id.branch_id != record.branch_id:
                raise ValidationError("Bahan dan lokasi harus berada pada gerai transaksi.")
            if record.ingredient_id.state != "validated":
                raise ValidationError("Bahan harus tervalidasi.")
            if record.uom_id.category_id != record.ingredient_id.usage_uom_id.category_id:
                raise ValidationError("Kategori satuan tidak sesuai dengan bahan.")
            if not math.isfinite(record.quantity) or record.quantity <= 0:
                raise ValidationError("Jumlah harus terbatas dan lebih dari nol.")
            if record.kind == "transfer":
                if not record.request_reference or record.source_id.kind != "warehouse" or record.destination_id.kind != "operational":
                    raise ValidationError("Perpindahan memerlukan referensi permintaan, gudang asal, dan lokasi operasional tujuan.")
            elif record.source_id.kind != "operational" or record.destination_id:
                raise ValidationError("Pemakaian harus berasal dari area operasional tanpa lokasi tujuan.")
            operational = record.destination_id if record.kind == "transfer" else record.source_id
            if operational.division != record.ingredient_id.division:
                raise ValidationError("Divisi bahan harus sesuai dengan lokasi operasional.")
            if record.kind == "usage" and (record.request_id or record.request_reference):
                raise ValidationError("Referensi permintaan hanya dipakai pada perpindahan bahan.")
        self._check_request()

    def _check_editor(self):
        for record in self:
            require_role(self.env, "keeper" if record.kind == "transfer" else "operations")
            if not self.env.su and record.kind == "usage" and self.env.user.km_division != record.source_id.division:
                raise AccessError("Pemakaian hanya dapat dicatat untuk divisi Anda.")

    def _lock(self):
        if not self:
            return
        self.check_access_rights("read")
        self.check_access_rule("read")
        self.env.cr.execute("SELECT id FROM km_material_transaction WHERE id IN %s ORDER BY id FOR UPDATE",
                            [tuple(self.ids)])
        self.invalidate_recordset()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_quantity_values(vals)
            request_id = vals.get("request_id", self.env.context.get("default_request_id"))
            kind = vals.get("kind", self.env.context.get("default_kind"))
            if kind == "transfer" and not request_id:
                raise ValidationError("Pilih permintaan operasional yang menjadi acuan perpindahan.")
            if request_id:
                vals["request_reference"] = self.env["km.material.request"].browse(request_id).name
        if any(set(vals) & {"state", "stock_move_id", "stock_picking_id", "posted_by", "posted_at"} for vals in vals_list):
            raise AccessError("Status diatur melalui tindakan konfirmasi.")
        records = super().create([dict(vals, state="draft", stock_move_id=False, stock_picking_id=False, posted_by=False, posted_at=False)
                                  for vals in vals_list])
        records._check_editor()
        return records

    def write(self, vals):
        self._check_editor()
        self._lock()
        if set(vals) & {"state", "stock_move_id", "stock_picking_id", "posted_by", "posted_at"}:
            raise AccessError("Status diatur melalui tindakan konfirmasi.")
        if any(record.state != "draft" for record in self):
            raise UserError("Transaksi terkonfirmasi terkunci.")
        self._check_quantity_values(vals)
        if vals.get("request_id"):
            vals = dict(vals, request_reference=self.env["km.material.request"].browse(vals["request_id"]).name)
        result = super().write(vals)
        if any(record.kind == "transfer" and not record.request_id for record in self):
            raise ValidationError("Pilih permintaan operasional yang menjadi acuan perpindahan.")
        self._check_editor()
        return result

    def action_post(self):
        self.ensure_one()
        require_role(self.env, "operations")
        self.check_access_rights("write")
        self.check_access_rule("write")
        self._lock()
        operational = self.destination_id if self.kind == "transfer" else self.source_id
        if not self.env.su and self.env.user.km_division != operational.division:
            raise AccessError("Hanya petugas divisi tujuan/pemakaian yang dapat mengonfirmasi.")
        self._check_branch()
        if self.state == "done":
            return True
        self._check_transaction()
        request = self.request_id
        if self.kind == "transfer":
            if not request:
                raise UserError("Tautkan draf lama ke permintaan operasional sebelum konfirmasi.")
            request.check_access_rights("write")
            request.check_access_rule("write")
            self.env.cr.execute("SELECT id FROM km_material_request WHERE id = %s FOR UPDATE", [request.id])
            request.invalidate_recordset()
            self._check_request()
        product = self.ingredient_id.product_id
        source = self.source_id.stock_location_id
        destination = self.destination_id.stock_location_id if self.kind == "transfer" else False
        if not product or not source or (self.kind == "transfer" and not destination):
            raise UserError("Petakan bahan dan lokasi ke Inventory Odoo sebelum konfirmasi.")
        (self.source_id | self.destination_id)._check_native_location()
        self.ingredient_id._check_native_product()
        company = source.company_id
        if company not in self.env.companies or product.company_id not in (self.env["res.company"], company):
            raise AccessError("Produk dan lokasi harus berada di perusahaan yang diizinkan.")
        if self.kind == "usage":
            destination = product.with_company(company).property_stock_production
        if not destination or destination.company_id not in (self.env["res.company"], company):
            raise ValidationError("Lokasi tujuan/pemakaian Inventory tidak sesuai perusahaan.")
        if product.tracking != "none":
            raise UserError("Produk dengan lot atau nomor seri memerlukan alur Inventory terlacak.")
        quantity = self.uom_id._compute_quantity(self.quantity, product.uom_id, round=False)
        rounded = float_round(quantity, precision_rounding=product.uom_id.rounding)
        if rounded <= 0 or not float_is_zero(quantity - rounded, precision_digits=8):
            raise ValidationError("Jumlah tidak sesuai dengan pembulatan satuan Inventory.")
        if request:
            requested, delivered = request._operational_quantities()
            remaining = requested.get(product.id, 0) - delivered.get(product.id, 0)
            if float_compare(rounded, remaining, precision_rounding=product.uom_id.rounding) > 0:
                raise UserError("Jumlah perpindahan melebihi sisa kebutuhan permintaan.")
        # Satu kunci produk menyelaraskan pemeriksaan saldo antarkonfirmasi Potongan E.
        self.env.cr.execute("SELECT id FROM product_product WHERE id = %s FOR UPDATE", [product.id])
        inventory = self.env["stock.quant"].sudo().with_company(company)
        inventory.invalidate_model()
        available = inventory._get_available_quantity(product, source, strict=True)
        if float_compare(available, rounded, precision_rounding=product.uom_id.rounding) < 0:
            raise UserError("Saldo tersedia di lokasi asal tidak mencukupi.")
        move_values = {
            "name": self.name, "origin": self.request_reference or self.name,
            "product_id": product.id, "product_uom": product.uom_id.id,
            "product_uom_qty": rounded, "quantity": rounded, "picked": True,
            "location_id": source.id, "location_dest_id": destination.id,
            "company_id": company.id, "date": fields.Datetime.now(),
        }
        picking = self.env["stock.picking"]
        if request:
            warehouse = self.branch_id.stock_warehouse_id
            if not warehouse or not warehouse.int_type_id:
                raise UserError("Petakan gudang dan jenis perpindahan internal gerai sebelum konfirmasi.")
            picking = picking.sudo().with_company(company).create({
                "picking_type_id": warehouse.int_type_id.id, "origin": request.name,
                "location_id": source.id, "location_dest_id": destination.id, "company_id": company.id,
                "move_ids": [fields.Command.create(move_values)],
            })
            picking.action_confirm()
            picking.button_validate()
            move = picking.move_ids
            request.write({"picking_ids": [fields.Command.link(picking.id)]})
        else:
            move = self.env["stock.move"].sudo().with_company(company).create(move_values)
            move._action_done()
        if move.state != "done":
            raise UserError("Mutasi Inventory belum selesai.")
        return super().write({"state": "done", "stock_move_id": move.id, "stock_picking_id": picking.id,
                              "posted_by": self.env.uid, "posted_at": fields.Datetime.now()})

    def unlink(self):
        self._check_editor()
        self._lock()
        if any(record.state != "draft" for record in self):
            raise UserError("Transaksi terkonfirmasi tidak dapat dihapus.")
        return super().unlink()
