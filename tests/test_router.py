from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import call, patch

import pytest

from torrent_helper.config import DestinationConfig
from torrent_helper.router import RouteResult, route


def local_dest(path: str) -> DestinationConfig:
    return DestinationConfig(path=path)


def remote_dest(
    path: str,
    host: str = "nas.local",
    user: str = "media",
    port: int = 22,
    ssh_key: str | None = None,
) -> DestinationConfig:
    return DestinationConfig(path=path, host=host, user=user, port=port, ssh_key=ssh_key)


class TestDryRun:
    def test_dry_run_does_not_move(self, tmp_path: Path) -> None:
        source = tmp_path / "source_file.mkv"
        source.write_text("video content")
        dest = local_dest(str(tmp_path / "dest"))

        result = route(source, dest, "move", "TV Shows", dry_run=True)

        assert result.success is True
        assert result.dry_run is True
        assert result.action == "move"
        assert result.rule_name == "TV Shows"
        assert source.exists(), "Source should not be moved in dry run"
        assert not Path(dest.path).exists(), "Dest should not be created in dry run"

    def test_dry_run_copy(self, tmp_path: Path) -> None:
        source = tmp_path / "file.zip"
        source.write_text("zip content")
        dest = local_dest(str(tmp_path / "dest"))

        result = route(source, dest, "copy", None, dry_run=True)

        assert result.success is True
        assert result.dry_run is True
        assert result.action == "copy"
        assert result.rule_name is None

    def test_dry_run_remote_does_not_call_ssh(self, tmp_path: Path) -> None:
        source = tmp_path / "file.mkv"
        source.write_text("content")
        dest = remote_dest("/Media/TV")

        with patch("torrent_helper.router.subprocess.run") as mock_run:
            result = route(source, dest, "move", "TV", dry_run=True)

        mock_run.assert_not_called()
        assert result.success is True


class TestSourceValidation:
    def test_nonexistent_source(self, tmp_path: Path) -> None:
        source = tmp_path / "does_not_exist.mkv"
        dest = local_dest(str(tmp_path / "dest"))

        result = route(source, dest, "move", "Test", dry_run=False)

        assert result.success is False
        assert result.error is not None
        assert "does not exist" in result.error

    def test_nonexistent_source_dry_run(self, tmp_path: Path) -> None:
        source = tmp_path / "does_not_exist.mkv"
        dest = local_dest(str(tmp_path / "dest"))

        result = route(source, dest, "move", "Test", dry_run=True)

        assert result.success is False
        assert result.error is not None


class TestLocalRsync:
    def test_move_single_file(self, tmp_path: Path) -> None:
        source = tmp_path / "movie.mkv"
        source.write_bytes(b"\x00" * 1024)
        dest = local_dest(str(tmp_path / "dest"))

        result = route(source, dest, "move", "Movies", dry_run=False)

        assert result.success is True
        assert result.action == "move"
        assert (tmp_path / "dest" / "movie.mkv").exists()
        assert not source.exists()

    def test_copy_single_file(self, tmp_path: Path) -> None:
        source = tmp_path / "movie.mkv"
        source.write_bytes(b"\x00" * 1024)
        dest = local_dest(str(tmp_path / "dest"))

        result = route(source, dest, "copy", "Movies", dry_run=False)

        assert result.success is True
        assert (tmp_path / "dest" / "movie.mkv").exists()
        assert source.exists()

    def test_move_directory(self, tmp_path: Path) -> None:
        source_dir = tmp_path / "torrent_folder"
        source_dir.mkdir()
        (source_dir / "video.mkv").write_bytes(b"\x00" * 512)
        (source_dir / "sub.srt").write_bytes(b"\x00" * 128)
        dest = local_dest(str(tmp_path / "dest"))

        result = route(source_dir, dest, "move", "TV", dry_run=False)

        assert result.success is True
        assert (tmp_path / "dest" / "torrent_folder" / "video.mkv").exists()
        assert (tmp_path / "dest" / "torrent_folder" / "sub.srt").exists()

    def test_copy_directory(self, tmp_path: Path) -> None:
        source_dir = tmp_path / "album"
        source_dir.mkdir()
        (source_dir / "track01.flac").write_bytes(b"\x00" * 256)
        dest = local_dest(str(tmp_path / "dest"))

        result = route(source_dir, dest, "copy", "Music", dry_run=False)

        assert result.success is True
        assert (tmp_path / "dest" / "album" / "track01.flac").exists()
        assert source_dir.exists()

    def test_rsync_failure(self, tmp_path: Path) -> None:
        source = tmp_path / "file.mkv"
        source.write_bytes(b"\x00" * 64)
        dest = local_dest(str(tmp_path / "dest"))

        with patch("torrent_helper.router.subprocess.run") as mock_run:
            mock_run.return_value = subprocess.CompletedProcess(
                args=[], returncode=1, stdout="", stderr="rsync: error"
            )
            result = route(source, dest, "move", "Test", dry_run=False)

        assert result.success is False
        assert "rsync failed" in result.error


class TestRemoteRsync:
    def _make_mock_run(self) -> object:
        return subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")

    def test_remote_move_file_calls_ssh_mkdir_then_rsync(self, tmp_path: Path) -> None:
        source = tmp_path / "movie.mkv"
        source.write_bytes(b"\x00" * 64)
        dest = remote_dest("/Media/Movies", host="nas.local", user="media")

        with patch("torrent_helper.router.subprocess.run") as mock_run:
            mock_run.return_value = self._make_mock_run()
            result = route(source, dest, "move", "Movies", dry_run=False)

        assert result.success is True
        calls = mock_run.call_args_list
        # first call: ssh mkdir
        assert calls[0].args[0] == ["ssh", "media@nas.local", "mkdir -p '/Media/Movies'"]
        # second call: rsync
        rsync_cmd = calls[1].args[0]
        assert rsync_cmd[0] == "rsync"
        assert "--remove-source-files" in rsync_cmd
        assert "media@nas.local:/Media/Movies/" in rsync_cmd

    def test_remote_copy_file_no_remove_source_files(self, tmp_path: Path) -> None:
        source = tmp_path / "doc.pdf"
        source.write_bytes(b"\x00" * 64)
        dest = remote_dest("/Docs", host="nas2.local", user="admin")

        with patch("torrent_helper.router.subprocess.run") as mock_run:
            mock_run.return_value = self._make_mock_run()
            route(source, dest, "copy", "Docs", dry_run=False)

        rsync_cmd = mock_run.call_args_list[1].args[0]
        assert "--remove-source-files" not in rsync_cmd

    def test_remote_custom_port_and_key(self, tmp_path: Path) -> None:
        source = tmp_path / "file.mkv"
        source.write_bytes(b"\x00" * 64)
        dest = remote_dest("/Media", host="offsite.nas", user="backup", port=2222, ssh_key="/home/user/.ssh/id_offsite")

        with patch("torrent_helper.router.subprocess.run") as mock_run:
            mock_run.return_value = self._make_mock_run()
            route(source, dest, "copy", "Backup", dry_run=False)

        calls = mock_run.call_args_list
        ssh_mkdir = calls[0].args[0]
        assert "-p" in ssh_mkdir
        assert "2222" in ssh_mkdir
        assert "-i" in ssh_mkdir
        assert "/home/user/.ssh/id_offsite" in ssh_mkdir

        rsync_cmd = calls[1].args[0]
        assert "-e" in rsync_cmd
        e_idx = rsync_cmd.index("-e")
        ssh_transport = rsync_cmd[e_idx + 1]
        assert "-p 2222" in ssh_transport
        assert "-i /home/user/.ssh/id_offsite" in ssh_transport

    def test_remote_directory_move_creates_subdir(self, tmp_path: Path) -> None:
        source_dir = tmp_path / "show_s01"
        source_dir.mkdir()
        (source_dir / "ep01.mkv").write_bytes(b"\x00" * 64)
        dest = remote_dest("/Media/TV", host="nas.local", user="media")

        with patch("torrent_helper.router.subprocess.run") as mock_run:
            mock_run.return_value = self._make_mock_run()
            route(source_dir, dest, "move", "TV", dry_run=False)

        ssh_mkdir = mock_run.call_args_list[0].args[0]
        assert "mkdir -p '/Media/TV/show_s01'" in " ".join(ssh_mkdir)

        rsync_cmd = mock_run.call_args_list[1].args[0]
        assert "media@nas.local:/Media/TV/show_s01/" in rsync_cmd

    def test_remote_ssh_failure_returns_error(self, tmp_path: Path) -> None:
        source = tmp_path / "file.mkv"
        source.write_bytes(b"\x00" * 64)
        dest = remote_dest("/Media", host="unreachable.nas", user="media")

        with patch("torrent_helper.router.subprocess.run") as mock_run:
            mock_run.return_value = subprocess.CompletedProcess(
                args=[], returncode=255, stdout="", stderr="Connection refused"
            )
            result = route(source, dest, "move", "Test", dry_run=False)

        assert result.success is False
        assert "Failed to create remote directory" in result.error


class TestRouteResult:
    def test_result_attributes(self, tmp_path: Path) -> None:
        source = tmp_path / "file.txt"
        source.touch()
        dest = local_dest("/some/dest")

        result = route(source, dest, "copy", "Rule1", dry_run=True)

        assert result.source == source
        assert result.destination == Path("/some/dest")
        assert result.action == "copy"
        assert result.rule_name == "Rule1"
        assert result.dry_run is True
        assert result.success is True
        assert result.error is None
