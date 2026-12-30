from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Global configuration for UniCode loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="UNICODE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql://unicode_daemon:unicode_daemon@127.0.0.1:5433/unicode"
    migrations_database_url: str = (
        "postgresql://unicode_owner:unicode_owner@127.0.0.1:5433/unicode"
    )
    panel_database_url: str = (
        "postgresql://unicode_panel:unicode_panel@127.0.0.1:5433/unicode"
    )
    db_pool_min_size: int = 1
    db_pool_max_size: int = 10
    questions_dir: Path = Path("questions")
    workspaces_dir: Path = Path("/srv/unicode/workspaces")
    student_workspace_dir: Path = Path(".")
    daemon_socket_path: Path = Path("/run/unicode/daemon.sock")
    session_ttl_seconds: int = 14400
    login_rate_limit_max_failures: int = 5
    login_rate_limit_window_seconds: int = 60
    student_shell_image: str = "unicode-aluno-shell"
    student_shell_memory_mb: int = 512
    student_shell_cpus: float = 1.0
    student_shell_pids_limit: int = 128
    student_shell_user: str = "1000:1000"
    admin_email: str = "admin@unicode.local"
    admin_password: str = "change-me-in-prod"
    web_dist_dir: Path = Path("web/dist")
    sandbox_image: str = "unicode-sandbox"
    sandbox_timeout_seconds: int = 10
    sandbox_memory_mb: int = 256
    sandbox_cpus: float = 1.0
    sandbox_pids_limit: int = 64


def get_settings() -> Settings:
    """Return a new configuration instance loaded from current environment."""
    return Settings()
