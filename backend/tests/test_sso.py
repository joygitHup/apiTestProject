"""统一身份认证（OIDC 授权码 + PKCE）接口测试。

用本地 Stub IdP 模拟用户一体化平台：发现文档、JWKS、token 与 userinfo 端点，
并用真实 RSA 密钥签发 id_token，覆盖签名 / nonce / state 校验。
"""
import base64
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import override_settings
from jwt.algorithms import RSAAlgorithm
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.common.models import AuditLog
from tests.base import BaseAPITestCase

CLIENT_ID = "interface-automation-platform"
CLIENT_SECRET = "test-client-secret"
FRONTEND_ORIGIN = "http://127.0.0.1:3000"
REDIRECT_URI = "http://testserver/api/v1/auth/sso/callback/"
VIEWER_PERMISSIONS = {
    "project:read",
    "environment:read",
    "api:read",
    "case:read",
    "uielement:read",
    "dataset:read",
    "suite:read",
    "run:read",
    "notification:read",
    "user:read",
    "role:read",
    "setting:read",
    "audit:read",
}


class StubOidcHandler(BaseHTTPRequestHandler):
    """模拟用户一体化平台的最小 OIDC 服务。"""

    issuer = ""
    private_pem = b""
    public_jwk: dict = {}
    profile: dict = {}
    access_token = "stub-access-token"
    last_token_form: dict | None = None

    def log_message(self, *args):  # 静默访问日志
        return

    # ------------------------------------------------------------------
    def _send_json(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_form(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        return {key: values[0] for key, values in parse_qs(raw.decode("utf-8")).items()}

    # ------------------------------------------------------------------
    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/.well-known/openid-configuration":
            self._send_json(
                200,
                {
                    "issuer": self.issuer,
                    "authorization_endpoint": f"{self.issuer}/oauth2/authorize",
                    "token_endpoint": f"{self.issuer}/oauth2/token",
                    "userinfo_endpoint": f"{self.issuer}/oauth2/userinfo",
                    "jwks_uri": f"{self.issuer}/oauth2/jwks.json",
                    "end_session_endpoint": f"{self.issuer}/oauth2/logout",
                    "id_token_signing_alg_values_supported": ["RS256"],
                    "code_challenge_methods_supported": ["S256"],
                },
            )
            return
        if parsed.path == "/oauth2/jwks.json":
            self._send_json(200, {"keys": [self.public_jwk]})
            return
        if parsed.path == "/oauth2/userinfo":
            if self.headers.get("Authorization") != f"Bearer {self.access_token}":
                self._send_json(401, {"error": "invalid_token"})
                return
            self._send_json(200, self.profile)
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path != "/oauth2/token":
            self._send_json(404, {"error": "not_found"})
            return

        form = self._read_form()
        type(self).last_token_form = form
        expected = "Basic " + base64.b64encode(
            f"{CLIENT_ID}:{CLIENT_SECRET}".encode("utf-8")
        ).decode("utf-8")
        basic_ok = self.headers.get("Authorization") == expected
        post_ok = (
            form.get("client_id") == CLIENT_ID
            and form.get("client_secret") == CLIENT_SECRET
        )
        if not (basic_ok or post_ok):
            self._send_json(401, {"error": "invalid_client"})
            return

        if form.get("grant_type") != "authorization_code" or not form.get("code"):
            self._send_json(400, {"error": "invalid_request"})
            return
        if not form.get("code_verifier"):
            self._send_json(400, {"error": "invalid_request", "detail": "PKCE required"})
            return

        # code 形如 "<nonce>|<sub>"，由测试用授权请求中的 nonce 拼出
        nonce, _, sub = form["code"].partition("|")
        now = int(time.time())
        claims = {
            "iss": self.issuer,
            "sub": sub or "10086",
            "aud": CLIENT_ID,
            "nonce": nonce,
            "iat": now,
            "exp": now + 300,
            "name": self.profile.get("name", ""),
        }
        id_token = jwt.encode(
            claims, self.private_pem, algorithm="RS256", headers={"kid": "test-kid"}
        )
        self._send_json(
            200,
            {
                "access_token": self.access_token,
                "token_type": "Bearer",
                "expires_in": 3600,
                "id_token": id_token,
            },
        )


class SsoFlowTests(BaseAPITestCase):
    """授权码 + PKCE 全流程与异常分支。"""

    @classmethod
    def setUpClass(cls):
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        public_jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
        StubOidcHandler.private_pem = cls.private_pem
        StubOidcHandler.public_jwk = {
            **public_jwk,
            "kid": "test-kid",
            "alg": "RS256",
            "use": "sig",
        }

        cls.oidc_server = ThreadingHTTPServer(("127.0.0.1", 0), StubOidcHandler)
        cls.oidc_base = f"http://127.0.0.1:{cls.oidc_server.server_address[1]}"
        StubOidcHandler.issuer = cls.oidc_base
        cls.oidc_thread = threading.Thread(
            target=cls.oidc_server.serve_forever, daemon=True
        )
        cls.oidc_thread.start()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.oidc_server.shutdown()
        cls.oidc_server.server_close()

    def setUp(self):
        super().setUp()
        StubOidcHandler.profile = {
            "sub": "10086",
            "preferred_username": "zhangsan",
            "name": "张三",
            "email": "zhangsan@example.com",
            "department": "质量部",
            "position": "测试工程师",
            "status": "active",
            "roles": ["qa"],
        }
        StubOidcHandler.last_token_form = None
        self.anon = APIClient()
        self.sso_settings = override_settings(
            SSO_ENABLED=True,
            SSO_PROVIDER_NAME="统一身份认证",
            SSO_ISSUER=self.oidc_base,
            SSO_DISCOVERY_URL=f"{self.oidc_base}/.well-known/openid-configuration",
            SSO_AUTHORIZATION_ENDPOINT="",
            SSO_TOKEN_ENDPOINT="",
            SSO_USERINFO_ENDPOINT="",
            SSO_JWKS_URI="",
            SSO_CLIENT_ID=CLIENT_ID,
            SSO_CLIENT_SECRET=CLIENT_SECRET,
            SSO_SCOPE="openid profile email",
            SSO_TOKEN_AUTH_METHOD="client_secret_basic",
            SSO_REDIRECT_URI=REDIRECT_URI,
            SSO_FRONTEND_BASE_URL=FRONTEND_ORIGIN,
            SSO_ALLOWED_ORIGINS=[FRONTEND_ORIGIN, "http://localhost:3000"],
            SSO_DEFAULT_ROLE="viewer",
            SSO_AUTO_CREATE_USER=True,
            SSO_FORCE_SSO=False,
            SSO_HTTP_TIMEOUT=5,
        )
        self.sso_settings.enable()
        self.addCleanup(self.sso_settings.disable)

    # ------------------------------------------------------------------
    # 辅助方法
    # ------------------------------------------------------------------
    def _authorize(self, origin: str = FRONTEND_ORIGIN, next_path: str = "/runs/"):
        response = self.anon.get(
            "/api/v1/auth/sso/authorize/", {"origin": origin, "next": next_path}
        )
        self.assertEqual(response.status_code, 200, response.content)
        url = response.json()["authorize_url"]
        query = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        return url, query

    def _callback(self, state: str, nonce: str, sub: str = "10086"):
        return self.anon.get(
            "/api/v1/auth/sso/callback/",
            {"code": f"{nonce}|{sub}", "state": state},
        )

    def _ticket_from(self, response) -> str:
        self.assertEqual(response.status_code, 302, response.content)
        location = response["Location"]
        self.assertIn("/sso/callback", location)
        return parse_qs(urlparse(location).query)["ticket"][0]

    def _login(self, origin: str = FRONTEND_ORIGIN, next_path: str = "/runs/"):
        url, query = self._authorize(origin, next_path)
        self.assertTrue(url.startswith(f"{self.oidc_base}/oauth2/authorize?"))
        response = self._callback(query["state"], query["nonce"])
        ticket = self._ticket_from(response)
        exchanged = self.anon.post(
            "/api/v1/auth/sso/exchange/", {"ticket": ticket}, format="json"
        )
        self.assertEqual(exchanged.status_code, 200, exchanged.content)
        return exchanged.json(), response

    # ------------------------------------------------------------------
    # 配置与授权地址
    # ------------------------------------------------------------------
    def test_config_disabled_by_default(self):
        with override_settings(SSO_ENABLED=False):
            response = self.anon.get("/api/v1/auth/sso/config/")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["enabled"])

    def test_config_enabled(self):
        response = self.anon.get("/api/v1/auth/sso/config/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["enabled"])
        self.assertEqual(payload["provider_name"], "统一身份认证")
        self.assertFalse(payload["force_sso"])
        self.assertTrue(payload["auto_create_user"])

    def test_authorize_url_carries_pkce_and_registered_redirect(self):
        url, query = self._authorize(next_path="/runs?page=2")
        self.assertEqual(query["response_type"], "code")
        self.assertEqual(query["client_id"], CLIENT_ID)
        self.assertEqual(query["redirect_uri"], REDIRECT_URI)
        self.assertEqual(query["code_challenge_method"], "S256")
        self.assertTrue(query["code_challenge"])
        self.assertTrue(query["state"])
        self.assertTrue(query["nonce"])
        self.assertIn("openid", query["scope"])

    def test_authorize_rejected_when_disabled(self):
        with override_settings(SSO_ENABLED=False):
            response = self.anon.get("/api/v1/auth/sso/authorize/")
        self.assertEqual(response.status_code, 400)
        self.assertIn("未启用", response.json()["message"])

    # ------------------------------------------------------------------
    # 正常流程
    # ------------------------------------------------------------------
    def test_login_auto_provisions_viewer_account(self):
        payload, callback = self._login(next_path="/runs/")

        self.assertIn("access", payload)
        self.assertIn("refresh", payload)
        self.assertEqual(payload["user"]["username"], "10086")
        self.assertEqual(payload["user"]["role_code"], "viewer")
        self.assertEqual(payload["user"]["name"], "张三")

        user = User.objects.get(username="10086")
        self.assertEqual(user.external_provider, "oidc")
        self.assertEqual(user.external_id, "10086")
        self.assertFalse(user.has_usable_password())
        self.assertIsNotNone(user.sso_bound_at)
        self.assertEqual(set(user.permissions_list), VIEWER_PERMISSIONS)

        # 回跳携带 next，登录后能回到原页面
        location = callback["Location"]
        self.assertTrue(location.startswith(f"{FRONTEND_ORIGIN}/sso/callback?"))
        self.assertEqual(parse_qs(urlparse(location).query)["next"][0], "/runs/")

        # PKCE verifier 确实在换 token 时提交
        self.assertTrue(StubOidcHandler.last_token_form["code_verifier"])
        self.assertEqual(StubOidcHandler.last_token_form["redirect_uri"], REDIRECT_URI)

        # 审计：首次开通 + 登录
        self.assertTrue(
            AuditLog.objects.filter(action_code="sso_bind", username="10086").exists()
        )
        self.assertTrue(
            AuditLog.objects.filter(action_code="sso_login", username="10086").exists()
        )

        # 平台签发的 JWT 可直接访问业务接口
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {payload['access']}")
        me = api.get("/api/v1/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["username"], "10086")

    def test_second_login_reuses_account(self):
        first, _ = self._login()
        StubOidcHandler.profile = {**StubOidcHandler.profile, "name": "张三丰"}
        second, _ = self._login()

        self.assertEqual(first["user"]["id"], second["user"]["id"])
        self.assertEqual(User.objects.filter(username="10086").count(), 1)
        self.assertEqual(second["user"]["name"], "张三丰")
        self.assertEqual(
            AuditLog.objects.filter(action_code="sso_login", username="10086").count(), 2
        )

    def test_login_falls_back_to_default_origin_when_origin_not_allowed(self):
        _, query = self._authorize(origin="http://evil.example.com")
        response = self._callback(query["state"], query["nonce"])
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(f"{FRONTEND_ORIGIN}/sso/callback?"))

    # ------------------------------------------------------------------
    # 异常分支
    # ------------------------------------------------------------------
    def test_invalid_state_redirects_with_reason(self):
        response = self.anon.get(
            "/api/v1/auth/sso/callback/", {"code": "x|10086", "state": "bogus"}
        )
        self.assertEqual(response.status_code, 302)
        location = unquote(response["Location"])
        self.assertIn("/login?sso_error=", location)
        self.assertIn("登录会话已过期", location)
        self.assertTrue(
            AuditLog.objects.filter(action_code="sso_failed").exists()
        )
        self.assertFalse(User.objects.filter(username="10086").exists())

    def test_state_cannot_be_reused(self):
        _, query = self._authorize()
        first = self._callback(query["state"], query["nonce"])
        self.assertEqual(first.status_code, 302)
        second = self._callback(query["state"], query["nonce"])
        self.assertIn("登录会话已过期", unquote(second["Location"]))

    def test_nonce_mismatch_rejected(self):
        _, query = self._authorize()
        response = self._callback(query["state"], "tampered-nonce")
        self.assertIn("nonce", unquote(response["Location"]))
        self.assertFalse(User.objects.filter(username="10086").exists())

    def test_bad_client_secret_rejected(self):
        _, query = self._authorize()
        with override_settings(SSO_CLIENT_SECRET="wrong-secret"):
            response = self._callback(query["state"], query["nonce"])
        self.assertIn("授权码校验失败", unquote(response["Location"]))
        self.assertFalse(User.objects.filter(username="10086").exists())

    def test_username_conflict_reports_actionable_error(self):
        User.objects.create_user(username="10086", password="Local@123456")
        _, query = self._authorize()
        response = self._callback(query["state"], query["nonce"])
        self.assertIn("已存在同工号账号", unquote(response["Location"]))

    def test_disabled_account_in_idp_rejected(self):
        StubOidcHandler.profile = {**StubOidcHandler.profile, "status": "disabled"}
        _, query = self._authorize()
        response = self._callback(query["state"], query["nonce"])
        self.assertIn("已停用", unquote(response["Location"]))
        self.assertFalse(User.objects.filter(username="10086").exists())

    def test_auto_create_disabled_rejected(self):
        with override_settings(SSO_AUTO_CREATE_USER=False):
            _, query = self._authorize()
            response = self._callback(query["state"], query["nonce"])
        self.assertIn("尚未开通平台账号", unquote(response["Location"]))

    def test_deactivated_local_user_cannot_login(self):
        self._login()
        User.objects.filter(username="10086").update(is_active=False)
        _, query = self._authorize()
        response = self._callback(query["state"], query["nonce"])
        self.assertIn("已在平台停用", unquote(response["Location"]))

    def test_exchange_ticket_is_one_time(self):
        _, query = self._authorize()
        ticket = self._ticket_from(self._callback(query["state"], query["nonce"]))
        first = self.anon.post(
            "/api/v1/auth/sso/exchange/", {"ticket": ticket}, format="json"
        )
        self.assertEqual(first.status_code, 200)
        second = self.anon.post(
            "/api/v1/auth/sso/exchange/", {"ticket": ticket}, format="json"
        )
        self.assertEqual(second.status_code, 400)
        self.assertIn("票据已失效", second.json()["message"])

    def test_exchange_requires_valid_ticket(self):
        response = self.anon.post(
            "/api/v1/auth/sso/exchange/", {"ticket": "not-a-ticket"}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    # ------------------------------------------------------------------
    # 请求异常与降级
    # ------------------------------------------------------------------
    def test_idp_unreachable_reports_error(self):
        with override_settings(
            SSO_DISCOVERY_URL="http://127.0.0.1:1/.well-known/openid-configuration",
            SSO_AUTHORIZATION_ENDPOINT=f"{self.oidc_base}/oauth2/authorize",
            SSO_TOKEN_ENDPOINT="http://127.0.0.1:1/oauth2/token",
        ):
            _, query = self._authorize()
            response = self._callback(query["state"], query["nonce"])
        self.assertIn("无法连接统一身份认证服务", unquote(response["Location"]))

    def test_discovery_failure_falls_back_to_explicit_endpoints(self):
        with override_settings(
            SSO_DISCOVERY_URL="http://127.0.0.1:1/.well-known/openid-configuration",
            SSO_AUTHORIZATION_ENDPOINT=f"{self.oidc_base}/oauth2/authorize",
            SSO_TOKEN_ENDPOINT=f"{self.oidc_base}/oauth2/token",
            SSO_USERINFO_ENDPOINT=f"{self.oidc_base}/oauth2/userinfo",
            SSO_JWKS_URI=f"{self.oidc_base}/oauth2/jwks.json",
        ):
            payload, _ = self._login()
        self.assertEqual(payload["user"]["username"], "10086")

    def test_client_secret_post_supported(self):
        with override_settings(SSO_TOKEN_AUTH_METHOD="client_secret_post"):
            payload, _ = self._login()
        self.assertEqual(payload["user"]["username"], "10086")
        form = StubOidcHandler.last_token_form or {}
        self.assertEqual(form.get("client_id"), CLIENT_ID)
        self.assertEqual(form.get("client_secret"), CLIENT_SECRET)
