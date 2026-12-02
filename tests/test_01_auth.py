"""TC-AUTH-001 ~ TC-AUTH-012: 认证、注册、登录与 Token 鉴权测试。"""

from __future__ import annotations

import pytest

from tests.client import ApiClient
from tests.conftest import load_yaml

AUTH_DATA = load_yaml("auth_cases.yaml")


@pytest.mark.smoke
def test_auth_001_register_new_buyer_success(anon_client: ApiClient) -> None:
    """TC-AUTH-001: 合法用户名与密码注册新买家成功。"""
    resp = anon_client.register("charlie_qa", "Charlie@123")
    assert resp.status_code == 201
    data = resp.json()
    assert data["username"] == "charlie_qa"
    assert data["role"] == "buyer"
    assert "password_hash" not in data


@pytest.mark.regression
@pytest.mark.parametrize("case", AUTH_DATA["register_invalid"], ids=[c["case_id"] for c in AUTH_DATA["register_invalid"]])
def test_auth_002_to_005_register_invalid_inputs(anon_client: ApiClient, case: dict) -> None:
    """TC-AUTH-002~005: 注册参数边界与重复用户名校验。"""
    resp = anon_client.register(case["username"], case["password"])
    assert resp.status_code == case["expected_status"], f"{case['case_id']} failed: {resp.text}"


@pytest.mark.smoke
def test_auth_006_login_success_and_fetch_profile(anon_client: ApiClient) -> None:
    """TC-AUTH-006: 正确凭据登录返回 Bearer Token 且可读取当前用户信息。"""
    login_resp = anon_client.login("alice", "Alice@123")
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["username"] == "alice"

    me_resp = anon_client.me()
    assert me_resp.status_code == 200
    assert me_resp.json()["username"] == "alice"
    assert me_resp.json()["role"] == "buyer"


@pytest.mark.regression
@pytest.mark.parametrize("case", AUTH_DATA["login_invalid"], ids=[c["case_id"] for c in AUTH_DATA["login_invalid"]])
def test_auth_007_to_008_login_invalid_credentials(anon_client: ApiClient, case: dict) -> None:
    """TC-AUTH-007~008: 错误密码与不存在用户名登录被拒绝。"""
    resp = anon_client.login(case["username"], case["password"])
    assert resp.status_code == case["expected_status"]


@pytest.mark.security
def test_auth_009_me_without_token_returns_401(anon_client: ApiClient) -> None:
    """TC-AUTH-009: 未携带 Token 访问受保护接口返回 401。"""
    resp = anon_client.me()
    assert resp.status_code == 401


@pytest.mark.security
def test_auth_010_me_with_tampered_token_returns_401(base_url: str) -> None:
    """TC-AUTH-010: 携带篡改签名 Token 访问接口返回 401。"""
    client = ApiClient(base_url, token="invalid.header.signature")
    resp = client.me()
    assert resp.status_code == 401


@pytest.mark.security
def test_auth_011_register_then_login_immediately(anon_client: ApiClient) -> None:
    """TC-AUTH-011: 新注册用户立即可用该密码登录成功。"""
    reg = anon_client.register("david_qa", "David@123")
    assert reg.status_code == 201
    login = anon_client.login("david_qa", "David@123")
    assert login.status_code == 200
    assert login.json()["user"]["username"] == "david_qa"


@pytest.mark.smoke
def test_auth_012_health_endpoint(anon_client: ApiClient) -> None:
    """TC-AUTH-012: 健康检查接口正常返回服务状态。"""
    resp = anon_client.health()
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
