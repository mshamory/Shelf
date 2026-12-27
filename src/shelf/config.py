from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configured via environment variables prefixed with SHELF_."""

    model_config = SettingsConfigDict(env_prefix="SHELF_", env_file=".env", extra="ignore")

    library_dir: Path = Path("./library")  # where .wacz files live (scanned recursively)
    data_dir: Path = Path("./data")  # database + downloaded covers
    scan_on_startup: bool = True
    allow_uploads: bool = True  # allow uploading .wacz files through the web UI
    fetch_covers: bool = True  # download cover images referenced by metadata
    definitions: bool = True  # the reader's Define button: asks English Wiktionary
    # Sign-in (see auth.py). Neither set: Shelf is open to anyone who can reach it.
    password: SecretStr | None = None
    auth_header: str = ""  # e.g. "Remote-User", set by a login proxy in front of Shelf
    # Addresses the reverse proxy connects from (IPs, networks like 172.16.0.0/12, or *):
    # their auth header and X-Forwarded-For/-Proto are believed.
    trusted_proxies: str = "127.0.0.1,::1"
    # The names Shelf is opened by, e.g. "localhost,127.0.0.1": other names, and changes sent
    # by other websites, are refused (see origins.py). Empty: no check.
    allowed_hosts: str = ""
    # Machine translation (see translate.py): libretranslate, deepl, google or azure.
    translator: str = ""
    translator_url: str = ""  # LibreTranslate's address; for the others, to use another endpoint
    translator_key: SecretStr | None = None
    translator_region: str = ""  # Azure: the Translator resource's region
    translate_to: str = "en"
    host: str = "0.0.0.0"
    port: int = 8000

    @property
    def db_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'shelf.db'}"

    @property
    def covers_dir(self) -> Path:
        return self.data_dir / "covers"


settings = Settings()
