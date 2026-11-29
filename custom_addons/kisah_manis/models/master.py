import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


DIVISIONS = [("bar", "Bar"), ("kitchen", "Kitchen")]


def check_quantity_input(vals):
    # Periksa sebelum Odoo membulatkan Float, agar NaN/Infinity menjadi pesan validasi.
    if "quantity" in vals:
        try:
            valid = math.isfinite(float(vals["quantity"])) and float(vals["quantity"]) > 0
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise ValidationError("Jumlah harus berupa angka terbatas yang lebih dari nol.")


class ScopedMaster(models.AbstractModel):
    _name = "km.scoped"
    _description = "Cakupan data Kisah Manis"

    branch_id = fields.Many2one("km.branch", string="Gerai", required=True, ondelete="restrict")

    @api.constrains("branch_id")
    def _check_branch(self):
        if not self.env.su and not self.env.user.has_group("kisah_manis.group_system"):
            for record in self:
                if record.branch_id not in self.env.user.km_branch_ids:
                    raise AccessError("Gerai berada di luar cakupan akun Anda.")

    def _check_division(self):
        if not self.env.su and not self.env.user.has_group("kisah_manis.group_system"):
            for record in self:
                if record.division != self.env.user.km_division:
                    raise AccessError("Perubahan acuan hanya diizinkan untuk divisi Anda.")


class Branch(models.Model):
    _name = "km.branch"
    _description = "Gerai"
    _order = "name"

    name = fields.Char(string="Nama Gerai", required=True)
    location_ids = fields.One2many("km.location", "branch_id", string="Lokasi Persediaan")

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.su:
            # Gerai baru masuk cakupan pembuatnya, tanpa memberikan peran admin Odoo.
            self.env.user.sudo().write({"km_branch_ids": [fields.Command.link(r.id) for r in records]})
        return records


class Location(models.Model):
    _name = "km.location"
    _inherit = "km.scoped"
    _description = "Lokasi Persediaan"
    _order = "branch_id, name"

    name = fields.Char(string="Nama Lokasi", required=True)
    kind = fields.Selection([("warehouse", "Gudang"), ("operational", "Area Operasional")],
                            string="Jenis Lokasi", required=True)
    division = fields.Selection(DIVISIONS, string="Divisi")

    @api.constrains("kind", "division")
    def _check_kind(self):
        for record in self:
            if record.kind == "operational" and not record.division:
                raise ValidationError("Divisi wajib diisi untuk area operasional.")


class Ingredient(models.Model):
    _name = "km.ingredient"
    _inherit = ["km.scoped", "mail.thread"]
    _description = "Acuan Bahan Baku"
    _order = "name"

    name = fields.Char(string="Nama Bahan Baku", required=True, tracking=True)
    specification = fields.Text(string="Spesifikasi", required=True, tracking=True)
    division = fields.Selection(DIVISIONS, string="Divisi Penanggung Jawab", required=True)
    receipt_uom_id = fields.Many2one("uom.uom", string="Satuan Penerimaan", required=True, ondelete="restrict")
    usage_uom_id = fields.Many2one("uom.uom", string="Satuan Pemakaian", required=True, ondelete="restrict")
    conversion = fields.Float(string="Faktor Konversi", compute="_compute_conversion", digits=(18, 8))
    conversion_label = fields.Char(string="Konversi", compute="_compute_conversion")
    state = fields.Selection([("draft", "Belum Tervalidasi"), ("validated", "Tervalidasi")],
                             string="Status Validasi", default="draft", required=True, tracking=True)
    validator_id = fields.Many2one("res.users", string="Divalidasi Oleh", readonly=True, tracking=True)
    validated_at = fields.Datetime(string="Waktu Validasi", readonly=True)
    recipe_ids = fields.One2many("km.recipe.line", "ingredient_id", string="Kebutuhan Bahan per Menu")

    @api.depends("receipt_uom_id", "usage_uom_id")
    def _compute_conversion(self):
        for record in self:
            same = (record.receipt_uom_id and record.usage_uom_id
                    and record.receipt_uom_id.category_id == record.usage_uom_id.category_id)
            record.conversion = record.receipt_uom_id._compute_quantity(1, record.usage_uom_id, round=False) if same else 0
            record.conversion_label = (f"1 {record.receipt_uom_id.name} = {record.conversion:g} {record.usage_uom_id.name}"
                                       if same else "Pilih satuan dalam kategori yang sama")

    @api.constrains("receipt_uom_id", "usage_uom_id", "division", "branch_id")
    def _check_reference(self):
        self._check_division()
        for record in self:
            if record.receipt_uom_id.category_id != record.usage_uom_id.category_id:
                raise ValidationError("Satuan penerimaan dan pemakaian harus dalam kategori yang sama.")
        self.recipe_ids._check_recipe()

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            for vals in vals_list:
                if vals.get("state", "draft") != "draft" or vals.get("validator_id") or vals.get("validated_at"):
                    raise AccessError("Acuan baru harus Belum Tervalidasi. Gunakan tindakan validasi Head Divisi.")
        records = super().create(vals_list)
        records._check_division()
        return records

    def write(self, vals):
        if not self.env.su and {"state", "validator_id", "validated_at"} & vals.keys():
            raise AccessError("Status validasi hanya dapat diubah melalui tindakan Head Divisi.")
        self._check_division()
        if {"name", "specification", "division", "branch_id", "receipt_uom_id", "usage_uom_id", "recipe_ids"} & vals.keys():
            vals = dict(vals, state="draft", validator_id=False, validated_at=False)
        result = super().write(vals)
        self._check_division()
        return result

    def _invalidate_reference(self):
        self.check_access_rights("write")
        self.check_access_rule("write")
        self._check_division()
        return super().write({"state": "draft", "validator_id": False, "validated_at": False})

    def action_validate(self):
        if not self.env.su and not self.env.user.has_group("kisah_manis.group_head"):
            raise AccessError("Hanya Head Divisi terkait yang dapat memvalidasi acuan.")
        self.check_access_rights("write")
        self.check_access_rule("write")
        self._check_branch()
        self._check_division()
        if any(record.state != "draft" for record in self):
            raise UserError("Acuan sudah tervalidasi.")
        return super().write({"state": "validated", "validator_id": self.env.uid,
                              "validated_at": fields.Datetime.now()})

    def unlink(self):
        if any(record.state != "draft" for record in self):
            raise UserError("Hanya acuan Belum Tervalidasi yang belum dirujuk yang dapat dihapus.")
        self._check_division()
        return super().unlink()


class Menu(models.Model):
    _name = "km.menu"
    _inherit = "km.scoped"
    _description = "Kebutuhan Bahan per Menu"

    name = fields.Char(string="Nama Menu", required=True)
    division = fields.Selection(DIVISIONS, string="Divisi", required=True)
    recipe_ids = fields.One2many("km.recipe.line", "menu_id", string="Jumlah Standar per Porsi")

    @api.constrains("division", "branch_id")
    def _check_menu(self):
        self._check_division()
        self.recipe_ids._check_recipe()

    def write(self, vals):
        self._check_division()
        return super().write(vals)


class RecipeLine(models.Model):
    _name = "km.recipe.line"
    _description = "Kebutuhan Bahan per Porsi"

    menu_id = fields.Many2one("km.menu", string="Menu", required=True, ondelete="restrict")
    ingredient_id = fields.Many2one("km.ingredient", string="Bahan Baku", required=True, ondelete="restrict")
    branch_id = fields.Many2one(related="menu_id.branch_id", store=True)
    quantity = fields.Float(string="Jumlah Standar per Porsi", required=True, digits=(14, 4))
    uom_id = fields.Many2one(related="ingredient_id.usage_uom_id", string="Satuan Pemakaian")

    @api.constrains("menu_id", "ingredient_id", "quantity")
    def _check_recipe(self):
        for record in self:
            record.menu_id._check_branch()
            record.menu_id._check_division()
            record.ingredient_id._check_division()
            if (record.menu_id.branch_id != record.ingredient_id.branch_id
                    or record.menu_id.division != record.ingredient_id.division):
                raise ValidationError("Menu dan bahan harus berasal dari gerai dan divisi yang sama.")
            if not math.isfinite(record.quantity) or record.quantity <= 0:
                raise ValidationError("Jumlah standar per porsi harus lebih dari nol.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            check_quantity_input(vals)
        records = super().create(vals_list)
        records.ingredient_id._invalidate_reference()
        return records

    def write(self, vals):
        check_quantity_input(vals)
        ingredients = self.ingredient_id
        self._check_recipe()
        result = super().write(vals)
        (ingredients | self.ingredient_id)._invalidate_reference()
        return result

    def unlink(self):
        self._check_recipe()
        if any(i.state != "draft" for i in self.ingredient_id):
            raise UserError("Ubah acuan menjadi Belum Tervalidasi sebelum menghapus rincian kebutuhan.")
        self.ingredient_id._invalidate_reference()
        return super().unlink()


class Supplier(models.Model):
    _name = "km.supplier"
    _inherit = "km.scoped"
    _description = "Pemasok dan Bahan yang Dipasok"

    name = fields.Char(string="Nama Pemasok", required=True)
    contact = fields.Char(string="Kontak Pemasok", required=True)
    supply_ids = fields.One2many("km.supply.line", "supplier_id", string="Bahan yang Dipasok")


class SupplyLine(models.Model):
    _name = "km.supply.line"
    _description = "Bahan Pemasok"

    supplier_id = fields.Many2one("km.supplier", string="Pemasok", required=True, ondelete="restrict")
    ingredient_id = fields.Many2one("km.ingredient", string="Bahan Tervalidasi", required=True, ondelete="restrict")
    branch_id = fields.Many2one(related="supplier_id.branch_id", store=True)
    specification = fields.Text(string="Spesifikasi Disepakati", required=True)
    lead_days = fields.Integer(string="Waktu Tunggu (hari)", required=True, default=1)

    _sql_constraints = [("supplier_ingredient_unique", "unique(supplier_id, ingredient_id)",
                         "Pasangan pemasok dan bahan sudah terdaftar.")]

    @api.constrains("supplier_id", "ingredient_id", "lead_days")
    def _check_supply(self):
        for record in self:
            record.supplier_id._check_branch()
            if record.ingredient_id.state != "validated":
                raise ValidationError("Pemasok hanya dapat dikaitkan dengan bahan tervalidasi.")
            if record.supplier_id.branch_id != record.ingredient_id.branch_id:
                raise ValidationError("Pemasok dan bahan harus berada pada gerai yang sama.")
            if record.lead_days < 0:
                raise ValidationError("Waktu tunggu tidak boleh negatif.")


class Opening(models.Model):
    _name = "km.opening"
    _inherit = "km.scoped"
    _description = "Pencatatan Stok Awal per Lokasi"
    _rec_name = "ingredient_id"

    ingredient_id = fields.Many2one("km.ingredient", string="Bahan Tervalidasi", required=True, ondelete="restrict")
    location_id = fields.Many2one("km.location", string="Lokasi Persediaan", required=True, ondelete="restrict")
    branch_id = fields.Many2one(related="location_id.branch_id", store=True, precompute=True)
    quantity = fields.Float(string="Jumlah Stok Awal Aktual", required=True, digits=(14, 4))
    uom_id = fields.Many2one("uom.uom", string="Satuan", required=True, ondelete="restrict")
    state = fields.Selection([("draft", "Draf, saldo belum tercatat")], default="draft", required=True,
                             string="Status Pencatatan", readonly=True)
    result = fields.Text(string="Hasil Pencatatan", compute="_compute_result")
    instruction = fields.Text(string="Petunjuk Berlaku", compute="_compute_result")

    _sql_constraints = [("opening_unique", "unique(ingredient_id, location_id)",
                         "Draf stok awal untuk bahan dan lokasi ini sudah ada. Buka draf yang sama.")]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            check_quantity_input(vals)
        return super().create(vals_list)

    def write(self, vals):
        check_quantity_input(vals)
        return super().write(vals)

    @api.depends("state")
    def _compute_result(self):
        instruction = self.env.ref("kisah_manis.config_opening").value
        for record in self:
            record.result = ("Draf tersimpan. Saldo belum tercatat karena layanan CatatanStokBersama belum tersedia."
                             if record.id else "Draf belum disimpan. Saldo belum tercatat.")
            record.instruction = instruction

    @api.constrains("ingredient_id", "location_id", "quantity", "uom_id")
    def _check_opening(self):
        self._check_branch()
        for record in self:
            location = record.location_id
            if not self.env.su:
                group = "group_keeper" if location.kind == "warehouse" else "group_operations"
                if not self.env.user.has_group("kisah_manis." + group):
                    raise AccessError("Peran Anda tidak berwenang mencatat stok awal pada jenis lokasi ini.")
                if location.kind == "operational" and location.division != self.env.user.km_division:
                    raise AccessError("Area operasional berada di luar divisi Anda.")
            if record.ingredient_id.state != "validated":
                raise ValidationError("Stok awal hanya menerima bahan Tervalidasi.")
            if record.ingredient_id.branch_id != location.branch_id:
                raise ValidationError("Gerai bahan dan lokasi harus sama.")
            if location.kind == "operational" and record.ingredient_id.division != location.division:
                raise ValidationError("Divisi bahan harus sesuai dengan area operasional.")
            if not math.isfinite(record.quantity) or record.quantity <= 0:
                raise ValidationError("Jumlah stok awal aktual harus lebih dari nol.")
            if record.uom_id.category_id != record.ingredient_id.usage_uom_id.category_id:
                raise ValidationError("Kategori satuan stok awal harus sesuai dengan satuan bahan.")

    def action_submit(self):
        self.check_access_rights("write")
        self.check_access_rule("write")
        self._check_opening()
        # shortcut: layanan stok Orang 3 belum ada, hubungkan setelah kontrak API disepakati tim.
        raise UserError("Saldo belum tercatat. Layanan CatatanStokBersama milik Orang 3 belum tersedia. Draf tetap tersimpan.")
