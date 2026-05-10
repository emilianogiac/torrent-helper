from __future__ import annotations

from pathlib import Path

import pytest

from torrent_helper.config import AppConfig, DestinationConfig, MatchConfig, RuleConfig, load_config


def make_app_config(**kwargs) -> AppConfig:
    defaults = {
        "default_action": "move",
        "default_dest": "inbox",
        "destinations": {
            "inbox": DestinationConfig(path="/mnt/nas/Inbox"),
            "tv": DestinationConfig(path="/mnt/nas/TV"),
            "movies": DestinationConfig(path="/mnt/nas/Movies"),
        },
        "rules": [],
    }
    defaults.update(kwargs)
    return AppConfig(**defaults)


class TestMatchConfigValidation:
    def test_empty_match_raises(self) -> None:
        with pytest.raises(ValueError, match="at least one condition"):
            MatchConfig()

    def test_single_condition_valid(self) -> None:
        m = MatchConfig(category="tv")
        assert m.category == "tv"

    def test_extensions_normalized(self) -> None:
        m = MatchConfig(extensions=[".MKV", "MP4", ".avi"])
        assert m.extensions == ["mkv", "mp4", "avi"]


class TestDestinationConfig:
    def test_local_is_not_remote(self) -> None:
        d = DestinationConfig(path="/mnt/nas/TV")
        assert not d.is_remote

    def test_remote_is_remote(self) -> None:
        d = DestinationConfig(path="/Media/TV", host="nas.local", user="media")
        assert d.is_remote

    def test_local_rsync_dest_file(self) -> None:
        d = DestinationConfig(path="/mnt/nas/TV")
        assert d.rsync_dest() == "/mnt/nas/TV/"

    def test_local_rsync_dest_subdir(self) -> None:
        d = DestinationConfig(path="/mnt/nas/TV")
        assert d.rsync_dest("Show.S01") == "/mnt/nas/TV/Show.S01/"

    def test_remote_rsync_dest(self) -> None:
        d = DestinationConfig(path="/Media/TV", host="nas.local", user="media")
        assert d.rsync_dest() == "media@nas.local:/Media/TV/"

    def test_remote_rsync_dest_subdir(self) -> None:
        d = DestinationConfig(path="/Media/TV", host="nas.local", user="media")
        assert d.rsync_dest("Show.S01") == "media@nas.local:/Media/TV/Show.S01/"

    def test_remote_rsync_dest_no_user(self) -> None:
        d = DestinationConfig(path="/Media/TV", host="nas.local")
        assert d.rsync_dest() == "nas.local:/Media/TV/"

    def test_ssh_args_local_empty(self) -> None:
        d = DestinationConfig(path="/mnt/nas/TV")
        assert d.ssh_args() == []

    def test_ssh_args_default_port(self) -> None:
        d = DestinationConfig(path="/Media", host="nas.local", user="media")
        assert d.ssh_args() == ["ssh"]

    def test_ssh_args_custom_port(self) -> None:
        d = DestinationConfig(path="/Media", host="nas.local", user="media", port=2222)
        assert d.ssh_args() == ["ssh", "-p", "2222"]

    def test_ssh_args_with_key(self) -> None:
        d = DestinationConfig(path="/Media", host="nas.local", user="media", ssh_key="/home/user/.ssh/id_nas")
        assert d.ssh_args() == ["ssh", "-i", "/home/user/.ssh/id_nas"]

    def test_ssh_args_port_and_key(self) -> None:
        d = DestinationConfig(path="/Media", host="nas.local", user="media", port=2222, ssh_key="/key")
        assert d.ssh_args() == ["ssh", "-p", "2222", "-i", "/key"]

    def test_user_host_remote(self) -> None:
        d = DestinationConfig(path="/Media", host="nas.local", user="media")
        assert d.user_host() == "media@nas.local"

    def test_user_host_no_user(self) -> None:
        d = DestinationConfig(path="/Media", host="nas.local")
        assert d.user_host() == "nas.local"

    def test_user_host_raises_for_local(self) -> None:
        d = DestinationConfig(path="/mnt/nas")
        with pytest.raises(ValueError, match="Not a remote"):
            d.user_host()


class TestRuleConfigValidation:
    def test_valid_rule(self) -> None:
        rule = RuleConfig(name="Test", match=MatchConfig(category="tv"), dest="tv")
        assert rule.name == "Test"
        assert rule.action is None

    def test_rule_with_action_override(self) -> None:
        rule = RuleConfig(name="Test", match=MatchConfig(category="tv"), dest="tv", action="copy")
        assert rule.action == "copy"

    def test_invalid_action(self) -> None:
        with pytest.raises(ValueError):
            RuleConfig(name="Test", match=MatchConfig(category="tv"), dest="tv", action="delete")


class TestAppConfigValidation:
    def test_valid_config(self) -> None:
        config = make_app_config(
            rules=[RuleConfig(name="TV", match=MatchConfig(category="tv"), dest="tv")]
        )
        assert config.default_action == "move"
        assert len(config.rules) == 1

    def test_empty_default_dest_raises(self) -> None:
        with pytest.raises(ValueError, match="must not be empty"):
            AppConfig(
                default_action="move",
                default_dest="  ",
                destinations={"inbox": DestinationConfig(path="/mnt")},
            )

    def test_unknown_default_dest_raises(self) -> None:
        with pytest.raises(ValueError, match="not found in destinations"):
            AppConfig(
                default_action="move",
                default_dest="nonexistent",
                destinations={"inbox": DestinationConfig(path="/mnt")},
            )

    def test_rule_unknown_dest_raises(self) -> None:
        with pytest.raises(ValueError, match="not found in destinations"):
            AppConfig(
                default_action="move",
                default_dest="inbox",
                destinations={"inbox": DestinationConfig(path="/mnt")},
                rules=[RuleConfig(name="TV", match=MatchConfig(category="tv"), dest="nonexistent")],
            )

    def test_invalid_default_action(self) -> None:
        with pytest.raises(ValueError):
            AppConfig(default_action="delete", default_dest="inbox")

    def test_empty_rules_allowed(self) -> None:
        config = make_app_config(rules=[])
        assert config.rules == []

    def test_resolve_dest(self) -> None:
        config = make_app_config()
        d = config.resolve_dest("tv")
        assert d.path == "/mnt/nas/TV"


class TestLoadConfig:
    def test_load_valid_config(self, tmp_path: Path) -> None:
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
default_action: move
default_dest: inbox
log_file: /tmp/test.log
destinations:
  inbox:
    path: /mnt/nas/Inbox
  tv:
    path: /mnt/nas/TV
  movies:
    path: /mnt/nas/Movies
rules:
  - name: TV Shows
    match:
      category: tv
    dest: tv
  - name: Movies
    match:
      category: movies
      extensions: [mkv, mp4]
    dest: movies
""")
        config = load_config(config_file)
        assert config.default_dest == "inbox"
        assert len(config.rules) == 2
        assert config.rules[0].name == "TV Shows"
        assert config.rules[1].match.extensions == ["mkv", "mp4"]

    def test_load_remote_destination(self, tmp_path: Path) -> None:
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
default_dest: inbox
destinations:
  inbox:
    path: /mnt/nas/Inbox
  offsite:
    path: /Backup
    host: offsite.nas
    user: backup
    port: 2222
    ssh_key: /home/user/.ssh/id_offsite
rules: []
""")
        config = load_config(config_file)
        offsite = config.resolve_dest("offsite")
        assert offsite.is_remote
        assert offsite.host == "offsite.nas"
        assert offsite.user == "backup"
        assert offsite.port == 2222
        assert offsite.ssh_key == "/home/user/.ssh/id_offsite"

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError, match="Config file not found"):
            load_config(tmp_path / "nonexistent.yaml")

    def test_invalid_yaml_content(self, tmp_path: Path) -> None:
        config_file = tmp_path / "config.yaml"
        config_file.write_text("just a string")
        with pytest.raises(ValueError, match="YAML mapping"):
            load_config(config_file)

    def test_missing_required_field(self, tmp_path: Path) -> None:
        config_file = tmp_path / "config.yaml"
        config_file.write_text("default_action: move\nrules: []\n")
        with pytest.raises(ValueError):
            load_config(config_file)

    def test_config_with_all_match_types(self, tmp_path: Path) -> None:
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
default_action: copy
default_dest: inbox
destinations:
  inbox:
    path: /default
  isos:
    path: /isos
rules:
  - name: Complex rule
    match:
      category: linux
      extensions: [iso]
      name_regex: "ubuntu"
      tags: [verified]
      min_size_gb: 1
      max_size_gb: 10
    dest: isos
    action: move
""")
        config = load_config(config_file)
        rule = config.rules[0]
        assert rule.match.category == "linux"
        assert rule.match.extensions == ["iso"]
        assert rule.match.name_regex == "ubuntu"
        assert rule.match.tags == ["verified"]
        assert rule.match.min_size_gb == 1
        assert rule.match.max_size_gb == 10
        assert rule.action == "move"
