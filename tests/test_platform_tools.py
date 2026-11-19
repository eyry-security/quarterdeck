"""Captain's Eyry Pro platform tools against a mocked Pro API."""
from __future__ import annotations

import pytest

from quarterdeck.platform_tools import ProAPIError, _scope_status, platform_tools


class FakePro:
    def __init__(self):
        self.fail: set[str] = set()
        self.calls: list[tuple] = []
        self.activities: list[dict] = []
        self.scopes = [{
            "id": 1,
            "pattern": "*.example.com",
            "mode": "ownership",
            "verified": True,
            "verification_required": False,
            "scan_cadence": "daily",
            "hosts_count": 2,
            "findings_count": 2,
            "last_scan": {"id": 10, "status": "complete", "stage": "complete"},
        }]
        self.hosts = {
            "hosts": [{
                "host": "a.example.com",
                "first_seen": 1000,
                "last_probed_at": 2000,
                "probe_data": '{"ports": [443]}',
            }],
            "total": 1,
        }
        self.scans = [{
            "id": 10,
            "run_id": "run-10",
            "kind": "full",
            "status": "running",
            "stage": "probing",
            "hosts_found": 2,
            "hosts_probed": 1,
            "findings_count": 0,
            "created_at": 1000,
        }]
        self.findings = [
            {"id": 7, "scope_id": 1, "scope_pattern": "*.example.com",
             "host": "a.example.com", "severity": "high",
             "title": "Missing security header", "status": "open",
             "detail": "hidden list detail", "created_at": 1000},
            {"id": 8, "scope_id": 1, "scope_pattern": "*.example.com",
             "host": "b.example.com", "severity": "low",
             "title": "Server version leak", "status": "closed",
             "detail": "hidden list detail", "created_at": 900},
        ]
        self.events = [{
            "id": 1, "finding_id": 7, "old_status": "open",
            "new_status": "informative", "reason": "known",
            "created_at": 1200,
        }]
        self.schedule = {"cadence": "daily", "next_scan_at": 5000}
        self.review = {
            "scope_id": 1,
            "pattern": "*.example.com",
            "saved": False,
            "settings": {
                "ai_review_profile": "normal",
                "ai_host_timeout": 600,
                "ai_review_timeout": 7200,
                "max_iterations": 80,
                "credit_budget": 30000,
                "ai_credit_budget_per_host": 5000,
            },
            "hosts": ["a.example.com"],
            "host_overrides": {},
        }

    def _check(self, name):
        if name in self.fail:
            raise ProAPIError(f"{name} failed: mocked error")

    def list_scopes(self):
        self.calls.append(("list_scopes",))
        self._check("list_scopes")
        return [dict(s) for s in self.scopes]

    def list_hosts(self, scope_id, limit=50, offset=0):
        self.calls.append(("list_hosts", scope_id, limit, offset))
        self._check("list_hosts")
        return dict(self.hosts)

    def list_scans(self, scope_id, limit=20):
        self.calls.append(("list_scans", scope_id, limit))
        self._check("list_scans")
        return [dict(s) for s in self.scans]

    def get_scan(self, scan_id):
        self.calls.append(("get_scan", scan_id))
        self._check("get_scan")
        return dict(self.scans[0], id=scan_id)

    def get_schedule(self, scope_id):
        self.calls.append(("get_schedule", scope_id))
        self._check("get_schedule")
        return dict(self.schedule)

    def get_ai_review_settings(self, scope_id):
        self.calls.append(("get_ai_review_settings", scope_id))
        self._check("get_ai_review_settings")
        return {**self.review, "settings": dict(self.review["settings"]),
                "hosts": list(self.review["hosts"]),
                "host_overrides": dict(self.review["host_overrides"])}

    def set_ai_review_settings(self, scope_id, body):
        self.calls.append(("set_ai_review_settings", scope_id, dict(body)))
        self._check("set_ai_review_settings")
        profiles = {
            "lite": {"ai_host_timeout": 300, "ai_review_timeout": 1800,
                     "max_iterations": 40, "credit_budget": 10000,
                     "ai_credit_budget_per_host": 1500},
            "normal": {"ai_host_timeout": 600, "ai_review_timeout": 7200,
                       "max_iterations": 80, "credit_budget": 30000,
                       "ai_credit_budget_per_host": 5000},
            "aggressive": {"ai_host_timeout": 1800,
                           "ai_review_timeout": 21600,
                           "max_iterations": 200, "credit_budget": 100000,
                           "ai_credit_budget_per_host": 15000},
            "uncapped": {"ai_host_timeout": None, "ai_review_timeout": None,
                         "max_iterations": None, "credit_budget": None,
                         "ai_credit_budget_per_host": None},
        }
        fields = ("ai_host_timeout", "ai_review_timeout", "max_iterations",
                  "credit_budget", "ai_credit_budget_per_host")
        if body.get("clear_default"):
            profile = "normal"
            values = dict(profiles[profile])
            self.review["saved"] = False
        else:
            profile = body.get("ai_review_profile")
            if profile in profiles:
                values = dict(profiles[profile])
                if any(field in body and body[field] != values[field]
                       for field in fields):
                    profile = "custom"
            else:
                profile = profile or "custom"
                values = {field: self.review["settings"].get(field)
                          for field in fields}
            for field in fields:
                if field in body:
                    values[field] = body[field]
            self.review["saved"] = True
        self.review["settings"] = {"ai_review_profile": profile, **values}
        return self.get_ai_review_settings(scope_id)

    def get_finding(self, finding_id):
        self.calls.append(("get_finding", finding_id))
        self._check("get_finding")
        found = next(f for f in self.findings if f["id"] == finding_id)
        return {**found,
                "summary": "A missing header weakens transport security.",
                "repro_steps": ["curl -I https://a.example.com"],
                "impact": "Downgrade and injection risk.",
                "remediation": "Send the missing header.",
                "risk_type": "headers",
                "status_changed_at": 1100,
                "verify_evidence": "header still absent",
                "closed_reason": ""}

    def finding_events(self, limit=500):
        self.calls.append(("finding_events", limit))
        self._check("finding_events")
        return [dict(e) for e in self.events]

    def findings_for_scope(self, scope_id, limit=500, offset=0):
        self.calls.append(("findings_for_scope", scope_id, limit, offset))
        self._check("findings_for_scope")
        return {"findings": [dict(f) for f in self.findings], "total": 2}

    def findings_all(self, limit=500, offset=0, severity="", status=""):
        self.calls.append(("findings_all", limit, offset, severity, status))
        self._check("findings_all")
        return {"findings": [dict(f) for f in self.findings], "total": 2}

    def start_scan(self, scope_id):
        self.calls.append(("start_scan", scope_id))
        self._check("start_scan")
        return {"scan_id": "run-11", "run_id": "run-11", "status": "pending"}

    def set_schedule(self, scope_id, cadence):
        self.calls.append(("set_schedule", scope_id, cadence))
        self._check("set_schedule")
        return {"cadence": cadence, "next_scan_at": 6000}

    def verify_fix(self, finding_id):
        self.calls.append(("verify_fix", finding_id))
        self._check("verify_fix")
        return {"run_id": "run-12", "status": "pending"}

    def set_finding_status(self, finding_id, status, closed_reason="",
                           note=""):
        self.calls.append(("set_finding_status", finding_id, status,
                           closed_reason, note))
        self._check("set_finding_status")
        return {"id": finding_id, "status": status}

    def record_activity(self, action, target="", detail=""):
        self.calls.append(("record_activity", action, target, detail))
        self._check("record_activity")
        self.activities.append({"action": action, "target": target,
                                "detail": detail})


@pytest.fixture()
def fake():
    return FakePro()


@pytest.fixture()
def tools(fake):
    return {tool.name: tool for tool in
            platform_tools("self", client=fake)}


def _call(tool, **kwargs):
    return tool.invoke(kwargs)


def test_list_scopes(tools):
    out = _call(tools["list_scopes"])
    assert "*.example.com" in out
    assert "ownership" in out
    assert "daily" in out
    assert "| ID | Pattern | Mode | Verification | Cadence | Hosts |" in out
    assert "| ---: | --- |" in out


def test_scope_status_never_reports_verification_needed():
    assert _scope_status({"verified": True}) == "verified"
    assert _scope_status({"verification_required": True}) == "unverified"
    assert _scope_status({"verified": False,
                          "verification_required": True}) == "unverified"
    assert _scope_status({}) == "unverified"


def test_list_hosts_by_pattern(tools, fake):
    out = _call(tools["list_hosts"], scope="*.example.com")
    assert "a.example.com" in out
    assert ("list_hosts", 1, 50, 0) in fake.calls


def test_scan_status_includes_live_progress(tools, fake):
    out = _call(tools["scan_status"], scope="1")
    assert "live:" in out
    assert "stage=probing" in out
    assert "| Run | Kind | Status | Stage | Probed | Found | Findings |" in out
    assert "| run-10 | full | running | probing | 1 | 2 | 0 |" in out
    assert ("get_scan", "run-10") in fake.calls


def test_list_findings_summary_and_filters(tools):
    out = _call(tools["list_findings"], scope="*.example.com",
                severity="high", host="a.example")
    assert "#7" in out
    assert "#8" not in out
    assert "hidden list detail" not in out
    assert "| ID | Severity | Status | Host | Title | Scope |" in out
    assert "| #7 | high | open | a.example.com |" in out


def test_list_findings_all_scopes(tools):
    out = _call(tools["list_findings"], status="closed")
    assert "#8" in out
    assert "#7" not in out


def test_summary_tools_emit_markdown_tables_not_json(tools):
    calls = {
        "list_scopes": {},
        "scan_status": {"scope": "1"},
        "list_findings": {"scope": "1"},
        "list_schedules": {},
    }
    for name, kwargs in calls.items():
        out = _call(tools[name], **kwargs)
        lines = out.splitlines()
        assert "{" not in out and "}" not in out
        assert ":" in lines[0]
        assert any(line.startswith("| ") for line in lines)
        assert any(line.startswith("| ---") for line in lines)
        assert len(lines) >= 3


def test_get_finding_full_record_and_history(tools):
    out = _call(tools["get_finding"], finding_id=7)
    for expected in ("summary:", "reproduction:", "impact:", "remediation:",
                     "evidence:", "history:", "curl -I", "informative"):
        assert expected in out


def test_start_scan_success_and_audit(tools, fake):
    fake.scans = []
    out = _call(tools["start_scan"], scope="*.example.com")
    assert "run-11" in out
    assert fake.activities[-1]["action"] == "start_scan"


def test_start_scan_refuses_when_running(tools, fake):
    out = _call(tools["start_scan"], scope="*.example.com")
    assert out.startswith("error:")
    assert "already running" in out
    assert not any(call[0] == "start_scan" for call in fake.calls)


def test_list_schedules_for_all_scopes(tools):
    out = _call(tools["list_schedules"])
    assert "daily" in out
    assert "| ID | Pattern | Cadence | Enabled | Next scan |" in out
    assert "| #1 | *.example.com | daily | yes |" in out


def test_set_schedule_enabled_and_disabled(tools, fake):
    out = _call(tools["set_schedule"], scope="*.example.com",
                cadence="weekly", enabled=True)
    assert "cadence=weekly" in out
    assert ("set_schedule", 1, "weekly") in fake.calls
    assert fake.activities[-1]["action"] == "set_schedule"

    out = _call(tools["set_schedule"], scope="*.example.com", enabled=False)
    assert "cadence=off" in out
    assert ("set_schedule", 1, "off") in fake.calls


def test_set_schedule_rejects_bad_cadence(tools):
    out = _call(tools["set_schedule"], scope="*.example.com",
                cadence="every-minute")
    assert out.startswith("error:")


def test_recheck_finding(tools, fake):
    out = _call(tools["recheck_finding"], finding_id=7)
    assert "run-12" in out
    assert fake.activities[-1]["action"] == "recheck_finding"


def test_finding_lifecycle_mutations(tools, fake):
    resolve = _call(tools["resolve_finding"], finding_id=7, note="fixed")
    assert "closed" in resolve
    assert fake.activities[-1]["action"] == "resolve_finding"

    reopen = _call(tools["reopen_finding"], finding_id=8)
    assert "reopened" in reopen
    assert fake.activities[-1]["action"] == "reopen_finding"

    mark = _call(tools["mark_informative"], finding_id=7, note="known")
    assert "informative" in mark
    assert fake.activities[-1]["action"] == "mark_informative"

    unmark = _call(tools["unmark_informative"], finding_id=7)
    assert "returned to open" in unmark
    assert fake.activities[-1]["action"] == "unmark_informative"


def test_set_scope_review_applies_profile_and_reads_back(tools, fake):
    out = _call(tools["set_scope_review"], scope="*.example.com",
                profile="aggressive")
    assert "aggressive" in out
    assert "| Layer | Profile |" in out
    assert "Scope default" in out
    assert "Effective new scan" in out
    assert "1800" in out
    assert "15000" in out
    assert ("set_ai_review_settings", 1, {
        "save_default": True, "ai_review_profile": "aggressive",
    }) in fake.calls
    assert ("get_ai_review_settings", 1) in fake.calls
    assert fake.activities[-1]["action"] == "set_scope_review"


def test_set_scope_review_explicit_limits_imply_custom(tools, fake):
    out = _call(tools["set_scope_review"], scope="1", profile="lite",
                host_timeout=42, iterations="10", credit_budget=999)
    assert "custom" in out
    body = next(call[2] for call in fake.calls
                if call[0] == "set_ai_review_settings")
    assert body["ai_host_timeout"] == 42
    assert body["max_iterations"] == 10
    assert body["credit_budget"] == 999
    assert "42" in out and "10" in out and "999" in out


def test_set_scope_review_clear_inherits_normal(tools, fake):
    out = _call(tools["set_scope_review"], scope="*.example.com",
                profile="inherit")
    assert "inherits Normal" in out
    assert "normal" in out
    body = next(call[2] for call in fake.calls
                if call[0] == "set_ai_review_settings")
    assert body == {"save_default": True, "clear_default": True}


def test_set_scope_review_rejects_bad_profile_and_empty_change(tools):
    out = _call(tools["set_scope_review"], scope="*.example.com",
                profile="turbo")
    assert out.startswith("error:")
    out = _call(tools["set_scope_review"], scope="*.example.com")
    assert out.startswith("error:")
    assert "profile or at least one" in out


def test_set_scope_review_clear_rejects_explicit_limits(tools):
    out = _call(tools["set_scope_review"], scope="*.example.com",
                profile="inherit", host_timeout=5)
    assert out.startswith("error:")
    assert "cannot be combined" in out


ERROR_CASES = [
    ("list_scopes", {}, "list_scopes"),
    ("list_hosts", {"scope": "*.example.com"}, "list_hosts"),
    ("scan_status", {"scope": "*.example.com"}, "list_scans"),
    ("list_findings", {"scope": "*.example.com"}, "findings_for_scope"),
    ("get_finding", {"finding_id": 7}, "get_finding"),
    ("start_scan", {"scope": "*.example.com"}, "list_scans"),
    ("list_schedules", {"scope": "*.example.com"}, "get_schedule"),
    ("set_schedule", {"scope": "*.example.com", "cadence": "daily"},
     "get_schedule"),
    ("set_scope_review", {"scope": "*.example.com", "profile": "lite"},
     "set_ai_review_settings"),
    ("recheck_finding", {"finding_id": 7}, "verify_fix"),
    ("resolve_finding", {"finding_id": 7}, "set_finding_status"),
    ("reopen_finding", {"finding_id": 7}, "set_finding_status"),
    ("mark_informative", {"finding_id": 7}, "set_finding_status"),
    ("unmark_informative", {"finding_id": 7}, "set_finding_status"),
]


@pytest.mark.parametrize("tool_name,kwargs,failing_method", ERROR_CASES)
def test_every_tool_returns_readable_error(tools, fake, tool_name, kwargs,
                                           failing_method):
    fake.fail = {failing_method}
    out = _call(tools[tool_name], **kwargs)
    assert out.startswith("error:")
    assert "Traceback" not in out
    assert failing_method in out


def test_unknown_scope_is_readable_error(tools):
    out = _call(tools["list_hosts"], scope="nope.example.org")
    assert out.startswith("error:")
    assert "not found" in out


class _Response:
    def __init__(self, body: bytes):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_pro_client_uses_env_url_and_service_token(monkeypatch):
    from quarterdeck.platform_tools import ProClient

    seen = {}

    def opener(request, timeout=None):
        seen["url"] = request.full_url
        seen["auth"] = request.get_header("Authorization")
        seen["actor"] = request.get_header("X-eyry-actor")
        return _Response(b'{"scopes": []}')

    monkeypatch.setenv("QD_PRO_API_URL", "http://127.0.0.1:9999/")
    monkeypatch.setenv("QD_SERVICE_TOKEN", "secret-token")
    client = ProClient(opener=opener)
    assert client.list_scopes() == []
    assert seen["url"] == "http://127.0.0.1:9999/api/scopes/summary"
    assert seen["auth"] == "Bearer secret-token"
    assert seen["actor"] == "self via quarterdeck"


def test_pro_client_defaults_to_loopback_8431(monkeypatch):
    from quarterdeck.platform_tools import ProClient

    monkeypatch.delenv("QD_PRO_API_URL", raising=False)
    monkeypatch.delenv("QD_SERVICE_TOKEN", raising=False)
    client = ProClient()
    assert client.base_url == "http://127.0.0.1:8431"
    assert client.token == ""


def test_pro_client_surfaces_http_detail(monkeypatch):
    import io
    import urllib.error

    from quarterdeck.platform_tools import ProAPIError, ProClient

    def opener(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 409, "Conflict", {},
            io.BytesIO(b'{"detail": "a scan is already running"}'))

    client = ProClient(opener=opener)
    with pytest.raises(ProAPIError) as exc:
        client.start_scan(1)
    assert "409" in str(exc.value)
    assert "already running" in str(exc.value)


def test_list_findings_bad_pagination_is_readable(tools):
    # Raw function call: LangChain's own schema rejects a non-integer first.
    out = tools["list_findings"].func(limit="not-a-number")
    assert out.startswith("error:")
    assert "Traceback" not in out
