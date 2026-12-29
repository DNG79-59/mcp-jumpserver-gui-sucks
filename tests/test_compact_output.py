import json

import pytest

from mcp_jumpserver_gui_sucks import compact_output


def test_acquire_terminal_session_keeps_only_actionable_fields() -> None:
    payload = {
        "opened": True,
        "reused_existing": False,
        "session_handle": "handle-1",
        "target_key": "asset:account:ssh:web_cli",
        "shell_prompt": "hs-ops@host:~$ ",
        "startup_output_raw": "noise",
        "terminal_auth": {"refreshed": True},
        "resolved_target": {
            "asset": {"id": "asset-1", "name": "host", "address": "192.168.1.1"},
            "account": {
                "id": "account-1",
                "name": "hs-ops",
                "action_values": ["connect", "download"],
            },
            "available_protocols": ["sftp", "ssh"],
        },
    }
    result = compact_output.compact_payload(
        "jms_acquire_terminal_session", payload
    )
    assert result == {
        "opened": True,
        "reused_existing": False,
        "session_handle": "handle-1",
        "asset": "host",
        "account": "hs-ops",
        "actions": ["connect", "download"],
    }


def test_run_terminal_command_reports_success_and_output() -> None:
    payload = {
        "command": "whoami",
        "command_completed": True,
        "timed_out": False,
        "exit_status": 0,
        "command_stdout_text": "hs-ops",
        "command_output_text": "hs-ops",
        "max_terminal_sessions": 8,
        "session_handle": "handle-1",
    }
    assert compact_output.compact_payload("jms_run_terminal_command", payload) == {
        "ok": True,
        "exit_status": 0,
        "timed_out": False,
        "output": "hs-ops",
    }
    payload["exit_status"] = 1
    assert compact_output.compact_payload("jms_run_terminal_command", payload)["ok"] is False


def test_status_compact_verbose_and_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "authenticated": True,
        "cookie_session_authenticated": True,
        "state": {"cookie_session_expires_in_seconds": 86400.0, "exists": True},
        "paths": {"state_file": "/tmp/state"},
    }
    monkeypatch.delenv("MCP_JUMPSERVER_GUI_SUCKS_STATUS_DETAIL", raising=False)
    assert compact_output.compact_payload("jms_status", payload) == {
        "authenticated": True,
        "cookie_session_authenticated": True,
        "cookie_expires_in_hours": 24.0,
    }
    assert compact_output.compact_payload("jms_status", payload, {"verbose": True}) == payload
    monkeypatch.setenv("MCP_JUMPSERVER_GUI_SUCKS_STATUS_DETAIL", "1")
    assert compact_output.compact_payload("jms_status", payload) == payload

    monkeypatch.delenv("MCP_JUMPSERVER_GUI_SUCKS_STATUS_DETAIL")
    failed = {
        "authenticated": False,
        "cookie_session_authenticated": False,
        "cookie_session_probe": {"ok": False, "error": "HTTP 403"},
        "state": {"exists": True, "auth_modes": ["cookie"]},
    }
    compact = compact_output.compact_payload("jms_status", failed)
    assert compact["authenticated"] is False
    assert compact["reason"] == "HTTP 403"
    assert compact["auth_modes"] == ["cookie"]


def test_compact_can_be_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MCP_JUMPSERVER_GUI_SUCKS_COMPACT_OUTPUT", "0")
    assert compact_output.enabled() is False
    monkeypatch.delenv("MCP_JUMPSERVER_GUI_SUCKS_COMPACT_OUTPUT")
    assert compact_output.enabled() is True


def test_compact_text_serializes_as_single_line() -> None:
    text = json.dumps({"opened": True, "session_handle": "h"}, indent=2)
    assert compact_output._compact_text("jms_acquire_terminal_session", text) == (
        '{"opened":true,"session_handle":"h"}'
    )
