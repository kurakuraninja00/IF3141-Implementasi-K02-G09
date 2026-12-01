from odoo import api, models
from odoo.exceptions import AccessError, ValidationError


class Branch(models.Model):
    _inherit = "km.branch"

    @api.model
    def _seed_operation_locations(self):
        if not self.env.su:
            raise AccessError("Lokasi awal hanya dapat dipasang oleh Odoo.")
        module = "kisah_manis_operations"
        xmlids = self.env["ir.model.data"]
        for suffix, code in (("sunda", "WH"), ("dago", "KMDG")):
            branch = self.env.ref("kisah_manis.branch_" + suffix)
            warehouse = branch.stock_warehouse_id
            if not warehouse:
                warehouse = self.env.ref("stock.warehouse0") if suffix == "sunda" else (
                    self.env.ref(module + ".stock_warehouse_dago", raise_if_not_found=False)
                    or self.env.ref("kisah_manis.stock_warehouse_dago", raise_if_not_found=False)
                    or self.env["stock.warehouse"].search([
                        ("code", "=", code), ("company_id", "=", self.env.company.id)]))
                if len(warehouse) > 1:
                    raise ValidationError("Terdapat lebih dari satu gudang Dago. Periksa pemetaan gerai.")
                if not warehouse:
                    warehouse = self.env["stock.warehouse"].create({
                        "name": "Gudang Dago", "code": code, "company_id": self.env.company.id})
            targets = {"stock_warehouse_" + suffix: warehouse,
                       "stock_location_" + suffix: warehouse.lot_stock_id}
            # Tautkan gudang terlebih dahulu agar validasi lokasi gerai memiliki acuan.
            warehouse_xmlid = module + ".stock_warehouse_" + suffix
            existing = self.env.ref(warehouse_xmlid, raise_if_not_found=False)
            if existing and existing != warehouse:
                raise ValidationError("ID gudang modul berbeda dari pemetaan gerai. Tinjau integrasi dahulu.")
            if not existing:
                xmlids.create({"module": module, "name": "stock_warehouse_" + suffix,
                               "model": warehouse._name, "res_id": warehouse.id, "noupdate": True})
            self._seed_native_links([("branch_" + suffix, "stock_warehouse_id", warehouse_xmlid)])
            for division in ("bar", "kitchen"):
                key = "stock_location_" + division + "_" + suffix
                reference = self.env.ref("kisah_manis." + division + "_" + suffix)
                location = (reference.stock_location_id
                            or self.env.ref(module + "." + key, raise_if_not_found=False)
                            or self.env.ref("kisah_manis." + key, raise_if_not_found=False)
                            or self.env["stock.location"].search([
                                ("location_id", "in", (warehouse.view_location_id | warehouse.lot_stock_id).ids),
                                ("name", "=", division.title()), ("usage", "=", "internal")]))
                if len(location) > 1:
                    raise ValidationError("Terdapat lokasi operasional ganda. Periksa pemetaan gerai.")
                if not location:
                    location = self.env["stock.location"].create({
                        "name": division.title(), "usage": "internal",
                        "location_id": warehouse.view_location_id.id, "company_id": warehouse.company_id.id})
                if location.warehouse_id != warehouse or location.usage != "internal":
                    raise ValidationError("Lokasi operasional harus berada dalam gudang gerai yang sama.")
                # Pisahkan lokasi versi lama tanpa mengganti ID, saldo, atau riwayat mutasinya.
                if location.location_id == warehouse.lot_stock_id:
                    location.location_id = warehouse.view_location_id
                targets[key] = location
            for name, record in targets.items():
                existing = self.env.ref(module + "." + name, raise_if_not_found=False)
                if existing and existing != record:
                    raise ValidationError("ID lokasi modul berbeda dari pemetaan gerai. Tinjau integrasi dahulu.")
                if not existing:
                    xmlids.create({"module": module, "name": name, "model": record._name,
                                   "res_id": record.id, "noupdate": True})
            self._seed_native_links([
                ("warehouse_" + suffix, "stock_location_id", module + ".stock_location_" + suffix),
                ("bar_" + suffix, "stock_location_id", module + ".stock_location_bar_" + suffix),
                ("kitchen_" + suffix, "stock_location_id", module + ".stock_location_kitchen_" + suffix),
            ])
