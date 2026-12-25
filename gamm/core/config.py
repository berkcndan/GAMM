"""Ayarlar: .env + ortam değişkenleri. Anahtarlar arayüze asla geri gönderilmez."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KEYS = {"groq": "GROQ_API_KEY", "gemini": "GEMINI_API_KEY", "discord": "DISCORD_BOT_TOKEN", "telefon": "GAMM_TELEFON_SIFRE"}


def read_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip("\"'")
    return out


@dataclass
class Config:
    root: Path = ROOT
    env: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, root: Path = ROOT) -> "Config":
        return cls(root, {**read_env(Path(os.environ.get("GAMM_ENV") or root / ".env")), **{k: v for k, v in os.environ.items()
                                                        if k.startswith(("GAMM_", "GROQ_", "GEMINI_", "OLLAMA_", "DISCORD_"))}})

    def get(self, key: str, default: str = "") -> str:
        return self.env.get(key) or default

    @property
    def data(self) -> Path:
        return Path(self.get("GAMM_DATA", str(self.root / "data")))

    @property
    def port(self) -> int:
        return int(self.get("GAMM_PORT", "8765"))

    @property
    def ollama_url(self) -> str:
        u = self.get("OLLAMA_HOST", "http://127.0.0.1:11434")
        u = u if "://" in u else f"http://{u}"
        return u.replace("//0.0.0.0", "//127.0.0.1").rstrip("/")

    def key(self, provider: str) -> str:
        return self.get(KEYS[provider])

    def set_key(self, provider: str, value: str) -> None:
        value = value.strip()
        if provider == "telefon":                                # SIP şifresi serbest biçimlidir
            if value and (len(value) > 128 or not value.isprintable() or value[0] in "\"'" or value[-1] in "\"'"):
                raise ValueError("Bu şifre kaydedilemiyor; tırnakla başlamayan, en çok 128 karakterlik bir şifre kullan.")
        elif value and not re.fullmatch(r"[\w.\-]{10,300}", value):
            raise ValueError("Bu bir API anahtarına benzemiyor.")
        name, path = KEYS[provider], Path(self.get("GAMM_ENV") or self.root / ".env")
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
        lines = [l for l in lines if not l.strip().startswith(name + "=")]
        if value:
            lines.append(f"{name}={value}")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass
        self.env[name] = value
