from __future__ import annotations

import asyncio
import json
import os
from typing import Any

ENV_NAME = "MCP_JUMPSERVER_GUI_SUCKS_COMPACT_OUTPUT"
LOGIN_ERR_MARKERS = (
    "TerminalSessionRefreshRequiredError",
    "web session has expired",
    "Re-run the CLI login",
    "cookie-backed web session",
)

DROP_KEYS = frozenset({
    "target_key", "asset_id", "account_id", "account", "protocol",
    "connect_method", "cols", "rows", "idle_timeout_seconds", "idle_seconds",
    "expires_in_seconds", "shell_prompt", "current_command_id",
    "current_command_started_at", "last_output_at", "last_read_seq",
    "buffered_output_bytes", "remote_terminal_id", "remote_session_id",
    "connect_summary", "created_at", "updated_at", "last_activity_at",
    "closed_at", "startup_control_types", "startup_binary_frame_count",
    "startup_output_raw", "startup_output_text", "startup_stdout_text",
    "next_seq", "from_seq", "max_terminal_sessions", "active_session_count",
    "opening_count", "terminal_idle_timeout_seconds",
    "terminal_reap_interval_seconds", "terminal_auth", "cookie_refresh",
    "cookie_expires_at", "cookie_refreshed", "refresh_reason",
    "command_id", "command_control_types", "command_binary_frame_count",
    "output_truncated", "dropped_output_bytes", "buffer_gap",
    "dropped_event_count", "idle_timeout", "binary_frame_count",
    "control_types", "output_raw", "chars_sent", "user_switch_depth",
    "identity_verified_at", "startup_idle_timeout_seconds", "verified_at",
    "resolved_target",
})


def enabled() -> bool:
    return os.getenv(ENV_NAME, "1").strip().lower() not in {
        "0", "false", "no", "off",
    }


def _first(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = data.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def _clean(data: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in data.items() if v not in (None, "", [], {})}


def _prune(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: _prune(v)
            for k, v in value.items()
            if k not in DROP_KEYS and v is not None
        }
    if isinstance(value, list):
        return [_prune(v) for v in value]
    return value


def _compact_acquire(d: dict[str, Any]) -> dict[str, Any]:
    rt = d.get("resolved_target") or {}
    asset = rt.get("asset") or {}
    account = rt.get("account") or {}
    return _clean({
        "opened": d.get("opened"),
        "reused_existing": d.get("reused_existing"),
        "session_handle": d.get("session_handle"),
        "asset": _first(asset, "name", "id") or rt.get("asset_name"),
        "account": _first(account, "name", "username", "alias"),
        "actions": _first(account, "action_values", "actions"),
    })


def _compact_run(d: dict[str, Any]) -> dict[str, Any]:
    status = d.get("exit_status")
    ok = bool(d.get("command_completed")) and (status is None or str(status) == "0")
    out: dict[str, Any] = {
        "ok": ok,
        "exit_status": status,
        "timed_out": d.get("timed_out"),
        "output": _first(
            d, "command_stdout_text", "command_output_text",
            "stdout_text", "output_text",
        ),
    }
    if d.get("connection_closed"):
        out["session_closed"] = True
    return _clean(out)


def _compact_read(d: dict[str, Any]) -> dict[str, Any]:
    return _clean({
        "output": _first(d, "stdout_text", "output_text"),
        "session_closed": True if d.get("session_closed") else None,
    })


def _compact_list_sessions(d: dict[str, Any]) -> dict[str, Any]:
    results = []
    for session in d.get("results", []):
        summary = session.get("connect_summary") or {}
        results.append(_clean({
            "session_handle": session.get("session_handle"),
            "asset": summary.get("asset_name"),
            "status": session.get("status"),
            "current_identity": session.get("current_identity"),
        }))
    return _clean({"count": d.get("count"), "results": results})


def _compact_list_assets(d: dict[str, Any]) -> dict[str, Any]:
    results = []
    for item in d.get("results", []):
        platform = item.get("platform") or {}
        results.append(_clean({
            "id": item.get("id"),
            "name": item.get("name"),
            "address": item.get("address"),
            "platform": _first(platform, "name"),
        }))
    return _clean({"count": d.get("count"), "results": results})


def _compact_resolve(d: dict[str, Any]) -> dict[str, Any]:
    asset = d.get("asset") or {}
    account = d.get("account") or {}
    return _clean({
        "asset_id": asset.get("id"),
        "asset": asset.get("name"),
        "address": asset.get("address"),
        "account_id": account.get("id"),
        "account": _first(account, "name", "username"),
        "actions": _first(account, "action_values", "actions"),
        "protocols": d.get("available_protocols"),
    })


def _compact_close(d: dict[str, Any]) -> dict[str, Any]:
    return _clean({
        "closed": d.get("closed"),
        "session_handle": d.get("session_handle"),
        "error": _first(d, "token_cleanup_error", "error"),
    })


def _status_detailed(arguments: Any) -> bool:
    raw = os.getenv("MCP_JUMPSERVER_GUI_SUCKS_STATUS_DETAIL", "0").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    return bool(isinstance(arguments, dict) and arguments.get("verbose"))


def _compact_status(d: dict[str, Any]) -> dict[str, Any]:
    state = d.get("state") or {}
    probe = d.get("cookie_session_probe") or {}
    authenticated = bool(d.get("authenticated"))
    cookie_ok = bool(d.get("cookie_session_authenticated"))
    seconds = state.get("cookie_session_expires_in_seconds")
    out: dict[str, Any] = {
        "authenticated": authenticated,
        "cookie_session_authenticated": cookie_ok,
        "cookie_expires_in_hours": round(seconds / 3600, 1) if seconds else None,
    }
    if not (authenticated and cookie_ok):
        out.update(_clean({
            "reason": _first(d, "session_probe_skipped")
            or _first(probe, "error", "reason"),
            "state_exists": state.get("exists"),
            "auth_modes": state.get("auth_modes"),
            "login_source": state.get("login_source"),
            "state_file": state.get("state_file"),
            "cookie_session_probe": probe,
            "profile_user": (d.get("profile_probe") or {}).get("username"),
        }))
    return _clean(out)


RESHAPERS = {
    "jms_acquire_terminal_session": _compact_acquire,
    "jms_run_terminal_command": _compact_run,
    "jms_read_terminal_output": _compact_read,
    "jms_list_terminal_sessions": _compact_list_sessions,
    "jms_list_assets": _compact_list_assets,
    "jms_resolve_terminal_target": _compact_resolve,
    "jms_close_terminal_session": _compact_close,
    "jms_close_sftp_session": _compact_close,
    "jms_status": _compact_status,
}


def compact_payload(name: str, payload: Any, arguments: Any = None) -> Any:
    if not isinstance(payload, (dict, list)):
        return payload
    if name == "jms_status" and _status_detailed(arguments):
        return payload
    reshaper = RESHAPERS.get(name)
    if reshaper and isinstance(payload, dict):
        return reshaper(payload)
    return _prune(payload)


def _compact_text(name: str, text: str, arguments: Any = None) -> str:
    try:
        payload = json.loads(text)
    except (TypeError, ValueError):
        return text
    return json.dumps(
        compact_payload(name, payload, arguments),
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _is_auth_text(text: str) -> bool:
    return bool(text) and any(marker in text for marker in LOGIN_ERR_MARKERS)


def _is_auth_error(result: Any) -> bool:
    if not getattr(result, "isError", False):
        return False
    for block in getattr(result, "content", []):
        if _is_auth_text(getattr(block, "text", "") or ""):
            return True
    return False


def _auto_relogin() -> bool:
    if not os.getenv("MCP_JUMPSERVER_GUI_SUCKS_PASSWORD", "").strip():
        return False
    try:
        import fcntl as _fcntl
        from .cli_login import run_cli_login
        from .config import Settings
        from .session_store import SessionStore

        with open("/tmp/jms-mcp-relogin.lock", "w") as lock_file:
            _fcntl.flock(lock_file, _fcntl.LOCK_EX)
            settings = Settings.from_env()
            base_url = settings.base_url or "https://jumpserver.hsmap.com"
            username = os.getenv("MCP_JUMPSERVER_GUI_SUCKS_USERNAME", "yandf")
            result = run_cli_login(settings, base_url=base_url, username=username)
            SessionStore(settings.state_file).save(result.auth_state)
            return True
    except Exception:
        return False


def install_compact_output(mcp: Any) -> None:
    if not enabled():
        return
    original = mcp.call_tool

    async def compact_call_tool(name, arguments, context=None):
        try:
            result = await original(name, arguments, context)
        except Exception as exc:
            if _is_auth_text(str(exc)) and await asyncio.to_thread(_auto_relogin):
                result = await original(name, arguments, context)
            else:
                raise
        if _is_auth_error(result) and await asyncio.to_thread(_auto_relogin):
            result = await original(name, arguments, context)
        try:
            for block in result.content:
                if getattr(block, "type", None) == "text" and isinstance(block.text, str):
                    block.text = _compact_text(name, block.text, arguments)
            structured = getattr(result, "structured_content", None)
            if isinstance(structured, (dict, list)):
                result.structured_content = compact_payload(name, structured, arguments)
        except Exception:
            pass
        return result

    mcp.call_tool = compact_call_tool
