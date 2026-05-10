from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator


class MatchConfig(BaseModel):
    category: str | None = None
    extensions: list[str] | None = None
    name_regex: str | None = None
    tags: list[str] | None = None
    min_size_gb: float | None = None
    max_size_gb: float | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_extensions(cls, data: dict) -> dict:
        if isinstance(data, dict) and "extensions" in data and data["extensions"] is not None:
            data["extensions"] = [e.lower().lstrip(".") for e in data["extensions"]]
        return data

    @model_validator(mode="after")
    def at_least_one_condition(self) -> MatchConfig:
        if not any([
            self.category,
            self.extensions,
            self.name_regex,
            self.tags,
            self.min_size_gb is not None,
            self.max_size_gb is not None,
        ]):
            raise ValueError("Rule match block must have at least one condition")
        return self


class DestinationConfig(BaseModel):
    path: str
    host: str | None = None
    user: str | None = None
    port: int = 22
    ssh_key: str | None = None

    @property
    def is_remote(self) -> bool:
        return self.host is not None

    def rsync_dest(self, subdir: str | None = None) -> str:
        path = self.path.rstrip("/")
        if subdir:
            path = f"{path}/{subdir}"
        path = path + "/"
        if self.is_remote:
            prefix = f"{self.user}@" if self.user else ""
            return f"{prefix}{self.host}:{path}"
        return path

    def ssh_args(self) -> list[str]:
        if not self.is_remote:
            return []
        opts = ["ssh"]
        if self.port != 22:
            opts += ["-p", str(self.port)]
        if self.ssh_key:
            opts += ["-i", self.ssh_key]
        return opts

    def user_host(self) -> str:
        if not self.is_remote:
            raise ValueError("Not a remote destination")
        prefix = f"{self.user}@" if self.user else ""
        return f"{prefix}{self.host}"


class RuleConfig(BaseModel):
    name: str
    match: MatchConfig
    dest: str  # key into AppConfig.destinations
    action: Literal["move", "copy"] | None = None


class AppConfig(BaseModel):
    default_action: Literal["move", "copy"] = "move"
    default_dest: str  # key into destinations
    log_file: str = "./tmp/torrent_router.log"
    destinations: dict[str, DestinationConfig] = Field(default_factory=dict)
    rules: list[RuleConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_dest_refs(self) -> AppConfig:
        keys = set(self.destinations.keys())
        if not self.default_dest.strip():
            raise ValueError("default_dest must not be empty")
        if self.default_dest not in keys:
            raise ValueError(
                f"default_dest '{self.default_dest}' not found in destinations"
            )
        for rule in self.rules:
            if rule.dest not in keys:
                raise ValueError(
                    f"Rule '{rule.name}': dest '{rule.dest}' not found in destinations"
                )
        return self

    def resolve_dest(self, key: str) -> DestinationConfig:
        return self.destinations[key]


def load_config(path: str | Path) -> AppConfig:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    raw = path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)

    if not isinstance(data, dict):
        raise ValueError(f"Config file must contain a YAML mapping, got {type(data).__name__}")

    return AppConfig.model_validate(data)
