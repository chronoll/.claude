#!/usr/bin/env python3
"""Guard playwright-cli named sessions from sandbox corruption."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def workspace_hash(workspace_dir: Path) -> str:
    sha1 = hashlib.sha1()
    sha1.update(str(workspace_dir).encode("utf-8"))
    return sha1.hexdigest()[:16]


def daemon_dir_for_workspace(workspace_dir: Path) -> Path:
    return Path.home() / "Library" / "Caches" / "ms-playwright" / "daemon" / workspace_hash(workspace_dir)


def session_file_for(workspace_dir: Path, session_name: str) -> Path:
    return daemon_dir_for_workspace(workspace_dir) / f"{session_name}.session"


@dataclass
class GuardResult:
    status: str
    message: str
    session_file: str | None = None
    socket_path: str | None = None
    error_code: str | None = None
    error_message: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "message": self.message,
            "session_file": self.session_file,
            "socket_path": self.socket_path,
            "error_code": self.error_code,
            "error_message": self.error_message,
        }


def read_session_config(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def probe_socket(socket_path: Path) -> tuple[bool, str | None, str | None]:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(0.5)
        sock.connect(str(socket_path))
        return True, None, None
    except OSError as exc:
        error_code = None
        if exc.errno is not None:
            error_code = errno.errorcode.get(exc.errno, str(exc.errno))
        return False, error_code, str(exc)
    finally:
        sock.close()


def guard_named_session(session_name: str, workspace_dir: Path) -> GuardResult:
    session_file = session_file_for(workspace_dir, session_name)
    if not session_file.exists():
        return GuardResult(
            status="session-missing",
            message="session file が無いため guard は介入しません。",
            session_file=str(session_file),
        )

    config = read_session_config(session_file)
    if not config or "socketPath" not in config:
        return GuardResult(
            status="invalid-session-file",
            message="session file を読めませんでした。",
            session_file=str(session_file),
        )

    socket_path = Path(str(config["socketPath"]))
    if not socket_path.exists():
        return GuardResult(
            status="socket-missing",
            message="session file はありますが socket がありません。",
            session_file=str(session_file),
            socket_path=str(socket_path),
        )

    ok, error_code, error_message = probe_socket(socket_path)
    if ok:
        return GuardResult(
            status="socket-reachable",
            message="named session socket に接続できます。",
            session_file=str(session_file),
            socket_path=str(socket_path),
        )

    if error_code in {"EPERM", "EACCES"}:
        return GuardResult(
            status="sandbox-blocked",
            message=(
                "この sandbox からは named session の Unix socket に接続できません。"
                " この状態で raw の playwright-cli -s=... を実行すると healthy な session を壊すことがあります。"
                " 同じコマンドを escalated permissions で再実行してください。"
            ),
            session_file=str(session_file),
            socket_path=str(socket_path),
            error_code=error_code,
            error_message=error_message,
        )

    return GuardResult(
        status="socket-unreachable",
        message="named session socket に接続できません。session が stale の可能性があります。",
        session_file=str(session_file),
        socket_path=str(socket_path),
        error_code=error_code,
        error_message=error_message,
    )
