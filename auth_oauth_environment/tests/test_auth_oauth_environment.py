# Copyright 2024 Camptocamp (https://www.camptocamp.com).
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl.html)


from types import SimpleNamespace
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError

from odoo.addons.auth_oauth.controllers.main import OAuthLogin
from odoo.addons.server_environment.tests.common import ServerEnvironmentCase

custom_config = """
[auth_oauth.provider_google]
client_id = YOUR_OAUTH_GOOGLE_CLIENT_ID
enabled = True
"""


class TestAuthOAuthEnvironment(ServerEnvironmentCase):
    def setUp(self):
        super().setUp()
        self.google = self.env.ref("auth_oauth.provider_google")
        self.google.write({"enabled": False, "client_id": "database-client"})

    def test_auth_oauth_provider(self):
        with self.load_config(public=custom_config):
            self.google.invalidate_recordset(["client_id", "enabled"])
            self.assertEqual(self.google.client_id, "YOUR_OAUTH_GOOGLE_CLIENT_ID")
            self.assertTrue(self.google.enabled)
            default_field = self.google._server_env_default_fieldname("enabled")
            self.assertFalse(self.google[default_field])

    def test_enabled_search_uses_environment_not_database(self):
        providers = self.env["auth.oauth.provider"]
        with self.load_config(public=custom_config):
            self.google.invalidate_recordset(["enabled"])
            for operator, value, expected in (
                ("=", True, True),
                ("=", False, False),
                ("!=", True, False),
                ("!=", False, True),
                ("in", [True], True),
                ("in", [False], False),
                ("not in", [True], False),
                ("not in", [False], True),
                ("in", [True, False], True),
                ("in", [], False),
                ("not in", [], True),
                ("not in", [True, False], False),
            ):
                with self.subTest(operator=operator, value=value):
                    result = providers.search([("enabled", operator, value)])
                    self.assertEqual(self.google in result, expected)

    def test_environment_can_disable_database_enabled_provider(self):
        self.google.enabled = True
        with self.load_config(public=custom_config.replace("True", "False")):
            self.google.invalidate_recordset(["enabled"])
            self.assertFalse(self.google.enabled)
            self.assertNotIn(
                self.google,
                self.env["auth.oauth.provider"].search([("enabled", "=", True)]),
            )

    def test_login_page_lists_database_disabled_google_provider(self):
        request = SimpleNamespace(
            env=self.env,
            params={},
            session=SimpleNamespace(db=self.env.cr.dbname),
            httprequest=SimpleNamespace(url_root="http://localhost/"),
        )
        with (
            self.load_config(public=custom_config),
            patch("odoo.addons.auth_oauth.controllers.main.request", request),
        ):
            self.google.invalidate_recordset(["enabled", "client_id"])
            providers = OAuthLogin().list_providers()
            google = next(p for p in providers if p["id"] == self.google.id)
            self.assertIn("YOUR_OAUTH_GOOGLE_CLIENT_ID", google["auth_link"])

    def test_existing_google_user_signs_in_with_environment_client(self):
        users = self.env["res.users"]
        user = users.with_context(no_reset_password=True).create(
            {
                "name": "OAuth regression user",
                "login": "oauth-regression@example.test",
                "oauth_provider_id": self.google.id,
                "oauth_uid": "google-test-subject",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        validation = {
            "sub": user.oauth_uid,
            "email": user.login,
            "azp": "YOUR_OAUTH_GOOGLE_CLIENT_ID",
        }
        with (
            self.load_config(public=custom_config),
            patch.object(type(users), "_auth_oauth_rpc", return_value=validation),
        ):
            self.google.invalidate_recordset(["enabled", "client_id"])
            self.assertIn(
                self.google,
                self.env["auth.oauth.provider"].search([("enabled", "=", True)]),
            )
            result = users.auth_oauth(
                self.google.id, {"access_token": "test-oauth-token"}
            )
            self.assertEqual(
                result, (self.env.cr.dbname, user.login, "test-oauth-token")
            )

    def test_unsupported_search(self):
        with self.assertRaises(UserError):
            self.env["auth.oauth.provider"]._search_enabled("ilike", "True")
