from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from torrent_helper.config import load_config
from torrent_helper.matcher import find_matching_rule
from torrent_helper.router import route

logger = logging.getLogger("torrent_helper")


def _setup_logging(log_file: str | None, verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    logger.setLevel(level)


def _parse_tags(tags_str: str) -> list[str]:
    if not tags_str or not tags_str.strip():
        return []
    return [t.strip() for t in tags_str.split(",") if t.strip()]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="torrent-router",
        description="Post-download file router for qBittorrent",
    )
    parser.add_argument("--name", required=True, help="Torrent name (%%N)")
    parser.add_argument("--path", required=True, help="Content path (%%F)")
    parser.add_argument("--category", default="", help="Category label (%%L)")
    parser.add_argument("--tags", default="", help="Comma-separated tags (%%G)")
    parser.add_argument("--size", type=int, required=True, help="Size in bytes (%%Z)")
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Path to config file (default: config.yaml)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Log actions without moving files")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    _setup_logging(config.log_file, verbose=args.verbose)

    content_path = Path(args.path)
    tags = _parse_tags(args.tags)

    logger.info(
        "Processing torrent: name=%r path=%r category=%r tags=%r size=%d",
        args.name,
        args.path,
        args.category,
        tags,
        args.size,
    )

    matched_rule = find_matching_rule(
        config=config,
        torrent_name=args.name,
        content_path=content_path,
        category=args.category,
        tags=tags,
        size_bytes=args.size,
    )

    if matched_rule:
        dest = config.resolve_dest(matched_rule.dest)
        action = matched_rule.action or config.default_action
        rule_name = matched_rule.name
        logger.info("Matched rule: %s", rule_name)
    else:
        dest = config.resolve_dest(config.default_dest)
        action = config.default_action
        rule_name = None
        logger.info("No rule matched, using default destination: %s", dest.path)

    result = route(
        source=content_path,
        dest=dest,
        action=action,
        rule_name=rule_name,
        dry_run=args.dry_run,
    )

    if result.success:
        return 0

    logger.error("Routing failed: %s", result.error)
    return 1


if __name__ == "__main__":
    sys.exit(main())
