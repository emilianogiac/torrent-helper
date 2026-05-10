from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Literal

from torrent_helper.config import DestinationConfig

logger = logging.getLogger("torrent_helper")


class RouteResult:
    def __init__(
        self,
        source: Path,
        destination: Path,
        action: Literal["move", "copy"],
        rule_name: str | None,
        dry_run: bool,
        success: bool,
        error: str | None = None,
    ) -> None:
        self.source = source
        self.destination = destination
        self.action = action
        self.rule_name = rule_name
        self.dry_run = dry_run
        self.success = success
        self.error = error


def _ensure_remote_dir(dest: DestinationConfig, subdir: str | None = None) -> None:
    path = dest.path.rstrip("/")
    if subdir:
        path = f"{path}/{subdir}"

    ssh_cmd = ["ssh"]
    if dest.port != 22:
        ssh_cmd += ["-p", str(dest.port)]
    if dest.ssh_key:
        ssh_cmd += ["-i", dest.ssh_key]
    ssh_cmd += [dest.user_host(), f"mkdir -p '{path}'"]

    logger.info("Ensuring remote dir: %s", " ".join(ssh_cmd))
    result = subprocess.run(ssh_cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"Failed to create remote directory: {result.stderr.strip()}")


def _run_rsync(source: Path, dest: DestinationConfig, remove_source: bool) -> None:
    subdir = source.name if source.is_dir() else None

    if dest.is_remote:
        _ensure_remote_dir(dest, subdir)
    else:
        local_path = Path(dest.path)
        target_dir = local_path / subdir if subdir else local_path
        target_dir.mkdir(parents=True, exist_ok=True)

    source_str = str(source)
    if source.is_dir():
        source_str = source_str.rstrip("/") + "/"

    target = dest.rsync_dest(subdir)

    cmd = ["rsync", "-av"]
    ssh_args = dest.ssh_args()
    if ssh_args:
        cmd += ["-e", " ".join(ssh_args)]
    if remove_source:
        cmd.append("--remove-source-files")
    cmd += [source_str, target]

    logger.info("Running: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)

    if result.returncode != 0:
        raise RuntimeError(f"rsync failed (exit {result.returncode}): {result.stderr.strip()}")

    logger.debug("rsync stdout: %s", result.stdout)

    if remove_source and source.is_dir():
        _cleanup_empty_dirs(source)


def _cleanup_empty_dirs(root: Path) -> None:
    cmd = ["find", str(root), "-type", "d", "-empty", "-delete"]
    logger.info("Cleaning empty dirs: %s", " ".join(cmd))
    subprocess.run(cmd, capture_output=True, text=True, check=False)

    if root.exists() and root.is_dir() and not any(root.iterdir()):
        root.rmdir()


def route(
    source: Path,
    dest: DestinationConfig,
    action: Literal["move", "copy"],
    rule_name: str | None,
    dry_run: bool = False,
) -> RouteResult:
    dest_path = Path(dest.path)

    if not source.exists():
        error_msg = f"Source path does not exist: {source}"
        logger.error(error_msg)
        return RouteResult(
            source=source,
            destination=dest_path,
            action=action,
            rule_name=rule_name,
            dry_run=dry_run,
            success=False,
            error=error_msg,
        )

    remove_source = action == "move"

    if dry_run:
        logger.info(
            "[DRY RUN] Would %s '%s' -> '%s' (rule: %s)",
            action,
            source,
            dest.rsync_dest(source.name if source.is_dir() else None),
            rule_name or "default",
        )
        return RouteResult(
            source=source,
            destination=dest_path,
            action=action,
            rule_name=rule_name,
            dry_run=True,
            success=True,
        )

    try:
        _run_rsync(source, dest, remove_source=remove_source)
        logger.info(
            "Successfully %s '%s' -> '%s' (rule: %s)",
            "moved" if action == "move" else "copied",
            source,
            dest.rsync_dest(source.name if source.is_dir() else None),
            rule_name or "default",
        )
        return RouteResult(
            source=source,
            destination=dest_path,
            action=action,
            rule_name=rule_name,
            dry_run=False,
            success=True,
        )
    except RuntimeError as exc:
        logger.error("Route failed: %s", exc)
        return RouteResult(
            source=source,
            destination=dest_path,
            action=action,
            rule_name=rule_name,
            dry_run=False,
            success=False,
            error=str(exc),
        )
