# Copyright 2017 Camptocamp SA
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).


from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain


class AuthOAuthProvider(models.Model):
    _name = "auth.oauth.provider"
    _inherit = ["auth.oauth.provider", "server.env.techname.mixin", "server.env.mixin"]

    enabled = fields.Boolean(search="_search_enabled")

    @property
    def _server_env_fields(self):
        base_fields = super()._server_env_fields
        oauth_fields = {
            "client_id": {},
            "enabled": {},
        }
        oauth_fields.update(base_fields)
        return oauth_fields

    @api.model
    def _server_env_global_section_name(self):
        return "auth_oauth"

    @api.model
    def _search_enabled(self, operator, value):
        if operator in ("=", "!=") and isinstance(value, bool):
            values = {value}
        elif operator in ("in", "not in") and isinstance(value, (list, tuple)):
            if not all(isinstance(item, bool) for item in value):
                raise UserError(self.env._("Operation not supported"))
            values = set(value)
        else:
            raise UserError(self.env._("Operation not supported"))
        if operator in ("!=", "not in"):
            values = {True, False} - values
        if not values:
            return Domain.FALSE
        if values == {True, False}:
            return Domain.TRUE
        # OAuth providers are configuration records. Their environment-computed
        # enabled flag cannot be filtered in SQL.
        enabled = self.search([]).filtered(lambda p: p.enabled)  # pylint: disable=no-search-all
        return Domain("id", "in" if True in values else "not in", enabled.ids)
