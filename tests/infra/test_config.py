from pathlib import Path

import pytest

from unicode.config import Settings, get_settings


def test_settings_default_values(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "UNICODE_DATABASE_URL",
        "UNICODE_MIGRATIONS_DATABASE_URL",
        "UNICODE_DB_POOL_MIN_SIZE",
        "UNICODE_DB_POOL_MAX_SIZE",
        "UNICODE_QUESTIONS_DIR",
        "UNICODE_WORKSPACES_DIR",
        "UNICODE_DAEMON_SOCKET_PATH",
        "UNICODE_ADMIN_PASSWORD",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = Settings(_env_file=None)

    assert (
        settings.database_url
        == "postgresql://unicode_daemon:unicode_daemon@127.0.0.1:5433/unicode"
    )
    assert (
        settings.migrations_database_url
        == "postgresql://unicode_owner:unicode_owner@127.0.0.1:5433/unicode"
    )
    assert settings.db_pool_min_size == 1
    assert settings.db_pool_max_size == 10
    assert settings.questions_dir == Path("questions")
    assert settings.workspaces_dir == Path("/srv/unicode/workspaces")
    assert settings.daemon_socket_path == Path("/run/unicode/daemon.sock")
    assert settings.admin_password == "change-me-in-prod"


def test_settings_override_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UNICODE_DATABASE_URL", "postgresql://user:pass@db:5432/test_db")
    monkeypatch.setenv("UNICODE_QUESTIONS_DIR", "/opt/unicode/questions")
    monkeypatch.setenv("UNICODE_ADMIN_PASSWORD", "secret-123")

    settings = get_settings()

    assert settings.database_url == "postgresql://user:pass@db:5432/test_db"
    assert settings.questions_dir == Path("/opt/unicode/questions")
    assert settings.admin_password == "secret-123"


def test_pool_sizes_override_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UNICODE_DB_POOL_MIN_SIZE", "2")
    monkeypatch.setenv("UNICODE_DB_POOL_MAX_SIZE", "20")

    settings = Settings(_env_file=None)

    assert settings.db_pool_min_size == 2
    assert settings.db_pool_max_size == 20


def test_sandbox_settings_defaults_and_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("UNICODE_SANDBOX_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("UNICODE_SANDBOX_MEMORY_MB", raising=False)
    monkeypatch.delenv("UNICODE_SANDBOX_CPUS", raising=False)
    s = Settings(_env_file=None)
    assert s.sandbox_image == "unicode-sandbox"
    assert s.sandbox_timeout_seconds == 10
    assert s.sandbox_memory_mb == 256
    assert s.sandbox_cpus == 1.0
    assert s.sandbox_pids_limit == 64

    monkeypatch.setenv("UNICODE_SANDBOX_TIMEOUT_SECONDS", "15")
    monkeypatch.setenv("UNICODE_SANDBOX_MEMORY_MB", "128")
    monkeypatch.setenv("UNICODE_SANDBOX_CPUS", "0.5")
    s2 = Settings(_env_file=None)
    assert s2.sandbox_timeout_seconds == 15
    assert s2.sandbox_memory_mb == 128
    assert s2.sandbox_cpus == 0.5


def test_session_and_student_workspace_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    assert s.session_ttl_seconds == 14400
    assert s.student_workspace_dir == Path(".")

    monkeypatch.setenv("UNICODE_SESSION_TTL_SECONDS", "7200")
    monkeypatch.setenv("UNICODE_STUDENT_WORKSPACE_DIR", "/home/aluno")
    s2 = get_settings()
    assert s2.session_ttl_seconds == 7200
    assert s2.student_workspace_dir == Path("/home/aluno")


def test_login_and_student_shell_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    assert s.login_rate_limit_max_failures == 5
    assert s.login_rate_limit_window_seconds == 60
    assert s.student_shell_image == "unicode-aluno-shell"
    assert s.student_shell_memory_mb == 512
    assert s.student_shell_cpus == 1.0
    assert s.student_shell_pids_limit == 128
    assert s.student_shell_user == "1000:1000"

    monkeypatch.setenv("UNICODE_LOGIN_RATE_LIMIT_MAX_FAILURES", "3")
    monkeypatch.setenv("UNICODE_LOGIN_RATE_LIMIT_WINDOW_SECONDS", "120")
    monkeypatch.setenv("UNICODE_STUDENT_SHELL_IMAGE", "custom-shell:latest")
    monkeypatch.setenv("UNICODE_STUDENT_SHELL_MEMORY_MB", "256")
    monkeypatch.setenv("UNICODE_STUDENT_SHELL_CPUS", "0.5")
    monkeypatch.setenv("UNICODE_STUDENT_SHELL_PIDS_LIMIT", "64")
    monkeypatch.setenv("UNICODE_STUDENT_SHELL_USER", "2000:2000")
    s2 = get_settings()
    assert s2.login_rate_limit_max_failures == 3
    assert s2.login_rate_limit_window_seconds == 120
    assert s2.student_shell_image == "custom-shell:latest"
    assert s2.student_shell_memory_mb == 256
    assert s2.student_shell_cpus == 0.5
    assert s2.student_shell_pids_limit == 64
    assert s2.student_shell_user == "2000:2000"


def test_panel_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("UNICODE_PANEL_DATABASE_URL", raising=False)
    monkeypatch.delenv("UNICODE_ADMIN_EMAIL", raising=False)
    monkeypatch.delenv("UNICODE_WEB_DIST_DIR", raising=False)
    settings = Settings(_env_file=None)
    assert (
        settings.panel_database_url
        == "postgresql://unicode_panel:unicode_panel@127.0.0.1:5433/unicode"
    )
    assert settings.admin_email == "admin@unicode.local"
    assert settings.web_dist_dir == Path("web/dist")

