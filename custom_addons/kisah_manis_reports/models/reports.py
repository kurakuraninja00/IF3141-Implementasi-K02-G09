from datetime import datetime, time, timedelta

import pytz
from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


KINDS = [("availability", "Ketersediaan Persediaan"), ("history", "Riwayat Transaksi"),
         ("usage", "Pemakaian Bahan Baku"), ("variance", "Selisih Stok"),
         ("procurement", "Kegiatan Pengadaan")]


class InventoryReport(models.TransientModel):
    _name = "km.inventory.report"
    _description = "Ketersediaan dan Laporan Persediaan"

    name = fields.Char(default="Persediaan dan Pengadaan", readonly=True)
    kind = fields.Selection(KINDS, required=True, default="availability", string="Jenis Informasi")
    branch_ids = fields.Many2many("km.branch", string="Gerai",
                                 default=lambda self: self.env.user.km_branch_ids)
    location_id = fields.Many2one("km.location", string="Lokasi")
    ingredient_id = fields.Many2one("km.ingredient", string="Bahan Baku")
    supplier_id = fields.Many2one("km.supplier", string="Pemasok")
    date_from = fields.Date(string="Awal Periode", default=fields.Date.context_today)
    date_to = fields.Date(string="Akhir Periode", default=fields.Date.context_today)
    generated = fields.Boolean(default=False, readonly=True)
    result = fields.Html(string="Hasil", compute="_compute_result", sanitize=True)

    @api.onchange("kind")
    def _onchange_kind(self):
        if self.kind != "procurement":
            self.supplier_id = False

    def _check_report_owner(self):
        for report in self:
            # Onchange reads unsaved form records without create_uid. Existing
            # records (including their onchange copies) must retain ownership.
            persisted = report if report.id else report._origin
            if persisted and not self.env.su and persisted.sudo().create_uid != self.env.user:
                raise AccessError("Hasil laporan hanya dapat dibaca oleh pembuatnya.")

    def _authorize(self):
        self.ensure_one()
        self.check_access_rights("read")
        self.check_access_rule("read")
        user = self.env.user
        self._check_report_owner()
        roles = {role for role in ("operations", "keeper", "purchasing", "manager")
                 if user.has_group("kisah_manis.group_" + role)}
        if not self.env.su:
            allowed = bool(roles) if self.kind in ("availability", "history") else bool(
                roles & ({"purchasing", "manager"} if self.kind == "procurement"
                         else {"keeper", "purchasing", "manager"}))
            if not allowed:
                raise AccessError("Peran Anda tidak berwenang melihat jenis informasi ini.")
            if set(self.sudo().branch_ids.ids) - set(user.km_branch_ids.ids):
                raise AccessError("Gerai berada di luar cakupan akun Anda.")
        if not self.branch_ids:
            raise ValidationError("Pilih minimal satu gerai.")
        for record in (self.location_id, self.ingredient_id, self.supplier_id):
            if record:
                record.check_access_rights("read")
                record.check_access_rule("read")
                if record.branch_id not in self.branch_ids:
                    raise ValidationError("Lokasi, bahan, dan pemasok harus berada dalam gerai terpilih.")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValidationError("Tanggal akhir tidak boleh sebelum tanggal awal.")
        if self.kind != "availability" and not (self.date_from and self.date_to):
            raise ValidationError("Isi awal dan akhir periode.")
        if self.supplier_id and self.kind != "procurement":
            raise ValidationError("Filter pemasok hanya berlaku untuk kegiatan pengadaan.")

    def read(self, fields=None, load="_classic_read"):
        # Computed values may already be cached. Recheck scope on every RPC read.
        for report in self:
            report._check_report_owner()
            if report.generated:
                report._authorize()
        return super().read(fields=fields, load=load)

    def _period(self):
        zone = pytz.timezone(self.env.user.tz or "UTC")
        start = zone.localize(datetime.combine(self.date_from, time.min)).astimezone(pytz.UTC)
        end = zone.localize(datetime.combine(self.date_to + timedelta(days=1), time.min)).astimezone(pytz.UTC)
        return start.replace(tzinfo=None), end.replace(tzinfo=None)

    def _references(self):
        # Authorize before any elevated read. Native ACLs are deliberately not granted
        # to reporting users; only these scoped, scalar results leave this service.
        self._authorize()
        locations = self.env["km.location"].search([("branch_id", "in", self.branch_ids.ids)])
        ingredients = self.env["km.ingredient"].search([("branch_id", "in", self.branch_ids.ids)])
        if self.location_id:
            locations &= self.location_id
        if self.ingredient_id:
            ingredients &= self.ingredient_id
        return locations, ingredients

    def _availability(self, locations, ingredients):
        rows = []
        for location in locations:
            for ingredient in ingredients.filtered(lambda i: i.branch_id == location.branch_id):
                product, native = ingredient.product_id, location.stock_location_id
                if not product or not native:
                    rows.append([location.branch_id.name, location.name, ingredient.name,
                                 "Belum dipetakan", "—", "—", ingredient.usage_uom_id.name])
                    continue
                quants = self.env["stock.quant"].sudo().search([
                    ("product_id", "=", product.id), ("location_id", "=", native.id),
                    ("company_id", "in", self.env.companies.ids)])
                quantity = sum(quants.mapped("quantity"))
                reserved = sum(quants.mapped("reserved_quantity"))
                convert = lambda q: product.uom_id._compute_quantity(q, ingredient.usage_uom_id, round=False)
                rows.append([location.branch_id.name, location.name, ingredient.name,
                             convert(quantity), convert(reserved), convert(quantity - reserved),
                             ingredient.usage_uom_id.name])
        return ["Gerai", "Lokasi", "Bahan", "Stok Fisik Tercatat", "Direservasi", "Tersedia", "Satuan"], rows

    def _history(self, locations, ingredients, usage=False):
        start, end = self._period()
        rows, totals = [], {}
        for location in locations.filtered("stock_location_id"):
            materials = ingredients.filtered(lambda i: i.branch_id == location.branch_id and i.product_id)
            by_product = {i.product_id.id: i for i in materials}
            native = location.stock_location_id
            domain = [("state", "=", "done"), ("company_id", "in", self.env.companies.ids),
                      ("product_id", "in", list(by_product)), ("date", ">=", start), ("date", "<", end),
                      "|", ("location_id", "=", native.id), ("location_dest_id", "=", native.id)]
            for move in self.env["stock.move"].sudo().search(domain, order="date, id"):
                incoming = move.location_dest_id == native
                if move.location_id == move.location_dest_id:
                    continue
                other = move.location_id if incoming else move.location_dest_id
                category = ("Penerimaan" if incoming else "Retur Pemasok") if other.usage == "supplier" else (
                    "Penyesuaian / Stok Awal" if other.usage == "inventory" else (
                        "Pemakaian" if not incoming and other.usage == "production" else "Perpindahan"))
                ingredient = by_product[move.product_id.id]
                qty = move.product_uom._compute_quantity(move.quantity, ingredient.usage_uom_id, round=False)
                if usage:
                    if category != "Pemakaian":
                        continue
                    key = (location.id, ingredient.id)
                    if key not in totals:
                        totals[key] = [location.branch_id.name, location.name, ingredient.name, 0.0,
                                       ingredient.usage_uom_id.name]
                    totals[key][3] += qty
                else:
                    stamp = fields.Datetime.context_timestamp(self, move.date).strftime("%Y-%m-%d %H:%M:%S")
                    rows.append([stamp, location.branch_id.name, location.name, ingredient.name,
                                 category, qty if incoming else -qty, ingredient.usage_uom_id.name,
                                 move.reference or move.origin or move.name])
        if usage:
            return ["Gerai", "Lokasi", "Bahan", "Jumlah Pemakaian", "Satuan"], list(totals.values())
        rows.sort(key=lambda row: row[0])
        return ["Waktu", "Gerai", "Lokasi", "Bahan", "Jenis", "Jumlah (+ masuk / − keluar)", "Satuan", "Referensi"], rows

    def _procurement(self, locations, ingredients):
        start, end = self._period()
        rows = []
        for branch in self.branch_ids:
            warehouse = branch.stock_warehouse_id.sudo()
            if not warehouse:
                continue
            materials = ingredients.filtered(lambda i: i.branch_id == branch and i.product_id)
            by_product = {i.product_id.id: i for i in materials}
            domain = [("order_id.picking_type_id.warehouse_id", "=", warehouse.id),
                      ("company_id", "in", self.env.companies.ids), ("product_id", "in", list(by_product)),
                      ("order_id.date_order", ">=", start), ("order_id.date_order", "<", end)]
            if self.location_id and self.location_id.stock_location_id != warehouse.lot_stock_id:
                continue
            if self.supplier_id:
                if not self.supplier_id.partner_id or self.supplier_id.branch_id != branch:
                    continue
                domain.append(("order_id.partner_id", "=", self.supplier_id.partner_id.id))
            for line in self.env["purchase.order.line"].sudo().search(domain, order="order_id, id"):
                ingredient = by_product[line.product_id.id]
                convert = lambda q: line.product_uom._compute_quantity(q, ingredient.usage_uom_id, round=False)
                rows.append([branch.name, line.order_id.name, line.order_id.partner_id.name,
                             ingredient.name, line.order_id.state, convert(line.product_qty),
                             convert(line.qty_received), ingredient.usage_uom_id.name])
        return ["Gerai", "Pesanan", "Pemasok", "Bahan", "Status", "Dipesan", "Diterima (neto)", "Satuan"], rows

    def _variance(self, locations, ingredients):
        rows = []
        for location in locations.filtered("stock_location_id"):
            materials = ingredients.filtered(lambda i: i.branch_id == location.branch_id and i.product_id)
            by_product = {i.product_id.id: i for i in materials}
            lines = self.env["kisah.selisih.stok"].sudo().search([
                ("stock_opname_id.branch_id", "=", location.branch_id.id),
                ("stock_opname_id.state", "in", ["rekap_selesai", "selesai"]),
                ("stock_opname_id.tanggal_rekap", ">=", self.date_from),
                ("stock_opname_id.tanggal_rekap", "<=", self.date_to),
                ("location_id", "=", location.stock_location_id.id),
                ("location_id.company_id", "in", self.env.companies.ids),
                ("product_id", "in", list(by_product)),
            ], order="stock_opname_id, id")
            corrections = self.env["kisah.penyesuaian.stok.line"].sudo().search([
                ("selisih_id", "in", lines.ids), ("penyesuaian_id.state", "=", "disetujui")])
            for line in lines:
                ingredient = by_product[line.product_id.id]
                opname = line.stock_opname_id
                convert = lambda q: line.uom_id._compute_quantity(q, ingredient.usage_uom_id, round=False)
                approved = corrections.filtered(lambda c: c.selisih_id == line and c.penyesuaian_id.stock_opname_id == opname)
                rows.append([opname.tanggal_rekap, location.branch_id.name, location.name,
                             ingredient.name, opname.name, convert(line.saldo_tercatat),
                             convert(line.jumlah_fisik), convert(line.selisih),
                             convert(line.jumlah_fisik_ulang) if line.cek_ulang_id.state == "selesai" else "—",
                             convert(line.selisih_akhir), convert(sum(approved.mapped("jumlah_disahkan"))),
                             ingredient.usage_uom_id.name, dict(line._fields["state"].selection)[line.state],
                             "Diarsipkan" if opname.arsip_id else "Belum diarsipkan"])
        rows.sort(key=lambda row: (row[0], row[1], row[2], row[3]))
        return ["Tanggal Rekap", "Gerai", "Lokasi", "Bahan", "Stock Opname", "Snapshot Tercatat",
                "Fisik", "Selisih Awal", "Fisik Ulang", "Selisih Akhir", "Koreksi Disahkan",
                "Satuan", "Status Selisih", "Arsip"], rows

    def _report_data(self):
        locations, ingredients = self._references()
        if self.kind == "availability":
            return self._availability(locations, ingredients)
        if self.kind in ("history", "usage"):
            return self._history(locations, ingredients, usage=self.kind == "usage")
        if self.kind == "procurement":
            return self._procurement(locations, ingredients)
        if self.kind == "variance":
            return self._variance(locations, ingredients)
        raise ValidationError("Jenis laporan tidak dikenal.")

    @api.depends("kind", "branch_ids", "location_id", "ingredient_id", "supplier_id", "date_from", "date_to", "generated")
    def _compute_result(self):
        for report in self:
            if not report.generated:
                report.result = False
                continue
            headers, rows = report._report_data()
            cells = lambda values, tag: Markup("").join(
                Markup("<{0}>{1}</{0}>").format(tag, escape(format(v, ".4g") if isinstance(v, float) else v or "—"))
                for v in values)
            body = Markup("").join(Markup("<tr>{}</tr>").format(cells(row, "td")) for row in rows)
            note = "Periode berdasarkan tanggal rekap; selisih memakai snapshot resmi UC-10, bukan saldo terkini." if report.kind == "variance" else "Saldo terkini; filter periode tidak berlaku." if report.kind == "availability" else (
                "Periode berdasarkan tanggal pesanan; jumlah diterima adalah neto terkini." if report.kind == "procurement"
                else "Periode mengikuti zona waktu akun pengguna.")
            report.result = Markup('<p>{}</p><p>{} baris.</p><table class="table table-striped"><thead><tr>{}</tr></thead><tbody>{}</tbody></table>').format(
                note, len(rows), cells(headers, "th"), body or Markup('<tr><td>Tidak ada data sesuai kriteria.</td></tr>'))

    def action_generate(self):
        self._authorize()
        self.generated = True
        return {"type": "ir.actions.act_window", "res_model": self._name, "res_id": self.id,
                "view_mode": "form", "target": "current", "name": dict(KINDS)[self.kind]}
