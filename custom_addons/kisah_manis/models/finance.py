from odoo import models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    def button_confirm(self):
        self.check_access_rights("write")
        self.check_access_rule("write")
        return super().button_confirm()

    def button_approve(self, force=False):
        self.check_access_rights("write")
        self.check_access_rule("write")
        return super().button_approve(force=force)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def button_validate(self):
        self.check_access_rights("write")
        self.check_access_rule("write")
        return super().button_validate()
