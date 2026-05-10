from __future__ import annotations

import re
from pathlib import Path

from torrent_helper.config import AppConfig, RuleConfig

BYTES_PER_GB = 1_073_741_824


def _match_category(rule_category: str, torrent_category: str) -> bool:
    return rule_category.lower() == torrent_category.lower()


def _collect_extensions(content_path: Path) -> set[str]:
    if content_path.is_file():
        ext = content_path.suffix.lower().lstrip(".")
        return {ext} if ext else set()
    extensions: set[str] = set()
    for f in content_path.rglob("*"):
        if f.is_file():
            ext = f.suffix.lower().lstrip(".")
            if ext:
                extensions.add(ext)
    return extensions


def _match_extensions(rule_extensions: list[str], content_path: Path) -> bool:
    file_extensions = _collect_extensions(content_path)
    rule_set = {e.lower() for e in rule_extensions}
    return bool(file_extensions & rule_set)


def _match_name_regex(pattern: str, torrent_name: str) -> bool:
    return re.search(pattern, torrent_name, re.IGNORECASE) is not None


def _match_tags(rule_tags: list[str], torrent_tags: list[str]) -> bool:
    torrent_set = {t.lower().strip() for t in torrent_tags}
    return all(t.lower().strip() in torrent_set for t in rule_tags)


def _match_size(
    min_gb: float | None,
    max_gb: float | None,
    size_bytes: int,
) -> bool:
    size_gb = size_bytes / BYTES_PER_GB
    if min_gb is not None and size_gb < min_gb:
        return False
    if max_gb is not None and size_gb > max_gb:
        return False
    return True


def evaluate_rule(
    rule: RuleConfig,
    torrent_name: str,
    content_path: Path,
    category: str,
    tags: list[str],
    size_bytes: int,
) -> bool:
    m = rule.match

    if m.category is not None:
        if not _match_category(m.category, category):
            return False

    if m.extensions is not None:
        if not _match_extensions(m.extensions, content_path):
            return False

    if m.name_regex is not None:
        if not _match_name_regex(m.name_regex, torrent_name):
            return False

    if m.tags is not None:
        if not _match_tags(m.tags, tags):
            return False

    if m.min_size_gb is not None or m.max_size_gb is not None:
        if not _match_size(m.min_size_gb, m.max_size_gb, size_bytes):
            return False

    return True


def find_matching_rule(
    config: AppConfig,
    torrent_name: str,
    content_path: Path,
    category: str,
    tags: list[str],
    size_bytes: int,
) -> RuleConfig | None:
    for rule in config.rules:
        if evaluate_rule(rule, torrent_name, content_path, category, tags, size_bytes):
            return rule
    return None
