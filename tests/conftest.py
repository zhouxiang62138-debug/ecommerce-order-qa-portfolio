"""Pytest fixtures, SUT process lifecycle, and built-in Chinese HTML/JSON reporter."""

from __future__ import annotations

import html
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pytest
import requests
import yaml

from tests.client import ApiClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_DATA_DIR = PROJECT_ROOT / "test_data"
REPORTS_DIR = PROJECT_ROOT / "reports"


def load_yaml(filename: str) -> Dict[str, Any]:
    return yaml.safe_load((TEST_DATA_DIR / filename).read_text(encoding="utf-8"))


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_health(base_url: str, timeout_sec: float = 15.0) -> None:
    deadline = time.time() + timeout_sec
    last_err: Exception | None = None
    while time.time() < deadline:
        try:
            r = requests.get(f"{base_url}/api/health", timeout=1.0)
            if r.status_code == 200:
                return
        except Exception as exc:
            last_err = exc
        time.sleep(0.15)
    raise RuntimeError(f"SUT server failed to become healthy at {base_url}: {last_err}")


@pytest.fixture(scope="session")
def db_path(tmp_path_factory: pytest.TempPathFactory) -> str:
    tmp_dir = tmp_path_factory.mktemp("sut_db")
    return str(tmp_dir / "ecommerce_test.db")


@pytest.fixture(scope="session")
def base_url(db_path: str) -> str:
    port = _find_free_port()
    url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env["DB_PATH"] = db_path
    env["ENABLE_TEST_HOOKS"] = "1"
    env["PYTHONPATH"] = str(PROJECT_ROOT)

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "sut.app:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        _wait_for_health(url)
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)


@pytest.fixture(autouse=True)
def reset_state(base_url: str) -> None:
    resp = requests.post(f"{base_url}/api/test/reset", timeout=5.0)
    assert resp.status_code == 200, f"Reset hook failed: {resp.status_code} {resp.text}"


@pytest.fixture()
def anon_client(base_url: str) -> ApiClient:
    return ApiClient(base_url)


@pytest.fixture()
def alice_client(base_url: str) -> ApiClient:
    client = ApiClient(base_url)
    r = client.login("alice", "Alice@123")
    assert r.status_code == 200
    return client


@pytest.fixture()
def bob_client(base_url: str) -> ApiClient:
    client = ApiClient(base_url)
    r = client.login("bob", "Bob@123")
    assert r.status_code == 200
    return client


@pytest.fixture()
def admin_client(base_url: str) -> ApiClient:
    client = ApiClient(base_url)
    r = client.login("admin", "Admin@123")
    assert r.status_code == 200
    return client


# ---------------------------------------------------------------------------
# Built-in HTML + JSON Report Generator (zero external plugin dependency)
# ---------------------------------------------------------------------------

_REPORT_RECORDS: List[Dict[str, Any]] = []
_SESSION_START: float = 0.0


def pytest_sessionstart(session: pytest.Session) -> None:
    global _REPORT_RECORDS, _SESSION_START
    _REPORT_RECORDS = []
    _SESSION_START = time.time()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]):
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" or (rep.when == "setup" and rep.failed):
        markers = [m.name for m in item.iter_markers() if m.name not in ("parametrize",)]
        doc = (item.obj.__doc__ or "").strip().splitlines()[0] if getattr(item, "obj", None) and item.obj.__doc__ else ""
        _REPORT_RECORDS.append(
            {
                "nodeid": item.nodeid,
                "module": item.nodeid.split("::")[0],
                "name": item.name,
                "description": doc,
                "markers": markers,
                "outcome": rep.outcome,
                "duration_ms": round(rep.duration * 1000, 2),
                "longrepr": str(rep.longrepr) if rep.failed else "",
            }
        )


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    if not _REPORT_RECORDS:
        return
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    total = len(_REPORT_RECORDS)
    passed = sum(1 for r in _REPORT_RECORDS if r["outcome"] == "passed")
    failed = sum(1 for r in _REPORT_RECORDS if r["outcome"] == "failed")
    skipped = sum(1 for r in _REPORT_RECORDS if r["outcome"] == "skipped")
    duration_sec = round(time.time() - _SESSION_START, 2)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    summary = {
        "project": "电商订单与库存管理系统自动化测试",
        "generated_at": generated_at,
        "bug_mode": os.environ.get("BUG_MODE", "NONE") or "NONE",
        "total": total,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "pass_rate": round((passed / total * 100) if total else 0.0, 2),
        "duration_sec": duration_sec,
        "cases": _REPORT_RECORDS,
    }
    (REPORTS_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    rows_html = []
    for idx, rec in enumerate(_REPORT_RECORDS, start=1):
        badge_cls = "pass" if rec["outcome"] == "passed" else ("fail" if rec["outcome"] == "failed" else "skip")
        err_block = (
            f"<details><summary>失败堆栈</summary><pre>{html.escape(rec['longrepr'])}</pre></details>"
            if rec["longrepr"]
            else ""
        )
        tags = " ".join(f"<span class='tag'>{html.escape(m)}</span>" for m in rec["markers"])
        rows_html.append(
            f"<tr>"
            f"<td>{idx}</td>"
            f"<td><code>{html.escape(rec['module'])}</code></td>"
            f"<td><code>{html.escape(rec['name'])}</code>{err_block}</td>"
            f"<td>{html.escape(rec['description'])}</td>"
            f"<td>{tags}</td>"
            f"<td><span class='badge {badge_cls}'>{rec['outcome'].upper()}</span></td>"
            f"<td>{rec['duration_ms']} ms</td>"
            f"</tr>"
        )

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>电商订单与库存管理系统 · 自动化测试报告</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Microsoft YaHei', sans-serif; margin: 24px; color: #1f2937; background: #f8fafc; }}
    .container {{ max-width: 1200px; margin: 0 auto; background: #fff; padding: 24px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.06); }}
    h1 {{ margin: 0 0 6px 0; font-size: 22px; }}
    .meta {{ color: #64748b; font-size: 13px; margin-bottom: 20px; }}
    .cards {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 20px; }}
    .card {{ background: #f1f5f9; border-radius: 8px; padding: 14px; }}
    .card .num {{ font-size: 24px; font-weight: 700; margin-top: 4px; }}
    .card.pass .num {{ color: #16a34a; }}
    .card.fail .num {{ color: #dc2626; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ border-bottom: 1px solid #e2e8f0; padding: 9px 10px; text-align: left; vertical-align: top; }}
    th {{ background: #f8fafc; font-weight: 600; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; }}
    .badge.pass {{ background: #dcfce7; color: #166534; }}
    .badge.fail {{ background: #fee2e2; color: #991b1b; }}
    .badge.skip {{ background: #fef9c3; color: #854d0e; }}
    .tag {{ display: inline-block; background: #e0e7ff; color: #3730a3; padding: 1px 6px; border-radius: 4px; font-size: 11px; margin-right: 4px; }}
    pre {{ background: #0f172a; color: #e2e8f0; padding: 10px; border-radius: 6px; overflow-x: auto; font-size: 12px; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>电商订单与库存管理系统 · Pytest 自动化测试报告</h1>
    <div class="meta">生成时间：{generated_at} ｜ BUG_MODE：{html.escape(summary['bug_mode'])} ｜ 总耗时：{duration_sec}s</div>
    <div class="cards">
      <div class="card"><div>总用例数</div><div class="num">{total}</div></div>
      <div class="card pass"><div>通过 (PASSED)</div><div class="num">{passed}</div></div>
      <div class="card fail"><div>失败 (FAILED)</div><div class="num">{failed}</div></div>
      <div class="card"><div>通过率</div><div class="num">{summary['pass_rate']}%</div></div>
      <div class="card"><div>执行耗时</div><div class="num">{duration_sec}s</div></div>
    </div>
    <table>
      <thead>
        <tr><th>#</th><th>测试模块</th><th>用例名称</th><th>测试说明</th><th>标签</th><th>结果</th><th>耗时</th></tr>
      </thead>
      <tbody>
        {"".join(rows_html)}
      </tbody>
    </table>
  </div>
</body>
</html>
"""
    (REPORTS_DIR / "test_report.html").write_text(html_doc, encoding="utf-8")
