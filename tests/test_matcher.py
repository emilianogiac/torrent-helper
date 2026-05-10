from __future__ import annotations

from pathlib import Path

import pytest

from torrent_helper.config import AppConfig, DestinationConfig, MatchConfig, RuleConfig
from torrent_helper.matcher import evaluate_rule, find_matching_rule

_DESTINATIONS = {
    "default": DestinationConfig(path="/default"),
    "dest": DestinationConfig(path="/dest"),
    "tv": DestinationConfig(path="/tv"),
    "first": DestinationConfig(path="/first"),
    "second": DestinationConfig(path="/second"),
}


@pytest.fixture()
def fixtures_dir(tmp_path: Path) -> Path:
    return tmp_path


def _make_rule(name: str = "test", dest: str = "dest", **match_kwargs: object) -> RuleConfig:
    return RuleConfig(name=name, match=MatchConfig(**match_kwargs), dest=dest)


def _make_config(rules: list[RuleConfig] | None = None) -> AppConfig:
    return AppConfig(
        default_action="move",
        default_dest="default",
        destinations=_DESTINATIONS,
        rules=rules or [],
    )


class TestCategoryMatching:
    def test_exact_match(self, fixtures_dir: Path) -> None:
        rule = _make_rule(category="tv")
        f = fixtures_dir / "show.mkv"
        f.touch()
        assert evaluate_rule(rule, "My Show", f, "tv", [], 100) is True

    def test_case_insensitive(self, fixtures_dir: Path) -> None:
        rule = _make_rule(category="TV")
        f = fixtures_dir / "show.mkv"
        f.touch()
        assert evaluate_rule(rule, "My Show", f, "tv", [], 100) is True

    def test_no_match(self, fixtures_dir: Path) -> None:
        rule = _make_rule(category="movies")
        f = fixtures_dir / "show.mkv"
        f.touch()
        assert evaluate_rule(rule, "My Show", f, "tv", [], 100) is False


class TestExtensionMatching:
    def test_single_file_match(self, fixtures_dir: Path) -> None:
        rule = _make_rule(extensions=["mkv", "mp4"])
        f = fixtures_dir / "movie.mkv"
        f.touch()
        assert evaluate_rule(rule, "Movie", f, "", [], 100) is True

    def test_single_file_no_match(self, fixtures_dir: Path) -> None:
        rule = _make_rule(extensions=["mkv", "mp4"])
        f = fixtures_dir / "readme.txt"
        f.touch()
        assert evaluate_rule(rule, "Movie", f, "", [], 100) is False

    def test_folder_any_file_matches(self, fixtures_dir: Path) -> None:
        folder = fixtures_dir / "torrent_folder"
        folder.mkdir()
        (folder / "video.mkv").touch()
        (folder / "subtitle.srt").touch()
        (folder / "nfo.nfo").touch()

        rule = _make_rule(extensions=["mkv"])
        assert evaluate_rule(rule, "Movie Pack", folder, "", [], 100) is True

    def test_folder_no_match(self, fixtures_dir: Path) -> None:
        folder = fixtures_dir / "torrent_folder"
        folder.mkdir()
        (folder / "readme.txt").touch()
        (folder / "info.nfo").touch()

        rule = _make_rule(extensions=["mkv", "mp4"])
        assert evaluate_rule(rule, "Pack", folder, "", [], 100) is False

    def test_nested_folder(self, fixtures_dir: Path) -> None:
        folder = fixtures_dir / "nested"
        sub = folder / "sub"
        sub.mkdir(parents=True)
        (sub / "track.flac").touch()

        rule = _make_rule(extensions=["flac"])
        assert evaluate_rule(rule, "Album", folder, "", [], 100) is True


class TestRegexMatching:
    def test_match(self, fixtures_dir: Path) -> None:
        rule = _make_rule(name_regex=r"\bS\d{2}E\d{2}\b")
        f = fixtures_dir / "show.mkv"
        f.touch()
        assert evaluate_rule(rule, "My.Show.S01E05.720p", f, "", [], 100) is True

    def test_no_match(self, fixtures_dir: Path) -> None:
        rule = _make_rule(name_regex=r"\bS\d{2}E\d{2}\b")
        f = fixtures_dir / "show.mkv"
        f.touch()
        assert evaluate_rule(rule, "Movie.2024.1080p", f, "", [], 100) is False

    def test_case_insensitive(self, fixtures_dir: Path) -> None:
        rule = _make_rule(name_regex=r"ubuntu")
        f = fixtures_dir / "iso.iso"
        f.touch()
        assert evaluate_rule(rule, "Ubuntu-24.04-LTS", f, "", [], 100) is True


class TestTagsMatching:
    def test_all_tags_present(self, fixtures_dir: Path) -> None:
        rule = _make_rule(tags=["important", "keep"])
        f = fixtures_dir / "file.zip"
        f.touch()
        assert evaluate_rule(rule, "Archive", f, "", ["important", "keep", "extra"], 100) is True

    def test_missing_tag(self, fixtures_dir: Path) -> None:
        rule = _make_rule(tags=["important", "keep"])
        f = fixtures_dir / "file.zip"
        f.touch()
        assert evaluate_rule(rule, "Archive", f, "", ["important"], 100) is False

    def test_case_insensitive(self, fixtures_dir: Path) -> None:
        rule = _make_rule(tags=["Important"])
        f = fixtures_dir / "file.zip"
        f.touch()
        assert evaluate_rule(rule, "Archive", f, "", ["IMPORTANT"], 100) is True

    def test_empty_torrent_tags(self, fixtures_dir: Path) -> None:
        rule = _make_rule(tags=["required"])
        f = fixtures_dir / "file.zip"
        f.touch()
        assert evaluate_rule(rule, "File", f, "", [], 100) is False


class TestSizeMatching:
    def test_min_size_pass(self, fixtures_dir: Path) -> None:
        rule = _make_rule(min_size_gb=10)
        f = fixtures_dir / "big.iso"
        f.touch()
        size = int(11 * 1_073_741_824)
        assert evaluate_rule(rule, "Big ISO", f, "", [], size) is True

    def test_min_size_fail(self, fixtures_dir: Path) -> None:
        rule = _make_rule(min_size_gb=10)
        f = fixtures_dir / "small.zip"
        f.touch()
        size = int(5 * 1_073_741_824)
        assert evaluate_rule(rule, "Small", f, "", [], size) is False

    def test_max_size_pass(self, fixtures_dir: Path) -> None:
        rule = _make_rule(max_size_gb=5)
        f = fixtures_dir / "file.zip"
        f.touch()
        size = int(3 * 1_073_741_824)
        assert evaluate_rule(rule, "File", f, "", [], size) is True

    def test_max_size_fail(self, fixtures_dir: Path) -> None:
        rule = _make_rule(max_size_gb=5)
        f = fixtures_dir / "big.zip"
        f.touch()
        size = int(8 * 1_073_741_824)
        assert evaluate_rule(rule, "Big", f, "", [], size) is False

    def test_range(self, fixtures_dir: Path) -> None:
        rule = _make_rule(min_size_gb=1, max_size_gb=5)
        f = fixtures_dir / "mid.zip"
        f.touch()
        size = int(3 * 1_073_741_824)
        assert evaluate_rule(rule, "Mid", f, "", [], size) is True


class TestMultipleConditions:
    def test_all_conditions_met(self, fixtures_dir: Path) -> None:
        rule = _make_rule(category="movies", extensions=["mkv"])
        f = fixtures_dir / "movie.mkv"
        f.touch()
        assert evaluate_rule(rule, "My Movie", f, "movies", [], 100) is True

    def test_one_condition_fails(self, fixtures_dir: Path) -> None:
        rule = _make_rule(category="movies", extensions=["mkv"])
        f = fixtures_dir / "movie.avi"
        f.touch()
        # Category matches but extension is avi, not mkv... wait, avi is not in the rule
        # Actually let me re-check: extensions=["mkv"] and file is .avi => no match
        assert evaluate_rule(rule, "My Movie", f, "movies", [], 100) is False

    def test_category_and_size(self, fixtures_dir: Path) -> None:
        rule = _make_rule(category="linux", min_size_gb=1)
        f = fixtures_dir / "ubuntu.iso"
        f.touch()
        size = int(2 * 1_073_741_824)
        assert evaluate_rule(rule, "Ubuntu", f, "linux", [], size) is True

    def test_category_and_size_too_small(self, fixtures_dir: Path) -> None:
        rule = _make_rule(category="linux", min_size_gb=1)
        f = fixtures_dir / "ubuntu.iso"
        f.touch()
        size = int(0.5 * 1_073_741_824)
        assert evaluate_rule(rule, "Ubuntu", f, "linux", [], size) is False


class TestFindMatchingRule:
    def test_first_match_wins(self, fixtures_dir: Path) -> None:
        rule1 = _make_rule(name="First", dest="first", category="tv")
        rule2 = _make_rule(name="Second", dest="second", category="tv")
        config = _make_config([rule1, rule2])

        f = fixtures_dir / "show.mkv"
        f.touch()

        result = find_matching_rule(config, "Show", f, "tv", [], 100)
        assert result is not None
        assert result.name == "First"
        assert result.dest == "first"

    def test_no_match_returns_none(self, fixtures_dir: Path) -> None:
        rule = _make_rule(category="movies")
        config = _make_config([rule])

        f = fixtures_dir / "show.mkv"
        f.touch()

        result = find_matching_rule(config, "Show", f, "tv", [], 100)
        assert result is None

    def test_skips_non_matching_rules(self, fixtures_dir: Path) -> None:
        rule1 = _make_rule(name="Movies", dest="dest", category="movies")
        rule2 = _make_rule(name="TV", dest="tv", category="tv")
        config = _make_config([rule1, rule2])

        f = fixtures_dir / "show.mkv"
        f.touch()

        result = find_matching_rule(config, "Show", f, "tv", [], 100)
        assert result is not None
        assert result.name == "TV"

    def test_empty_rules(self, fixtures_dir: Path) -> None:
        config = _make_config([])
        f = fixtures_dir / "file.txt"
        f.touch()

        result = find_matching_rule(config, "File", f, "", [], 100)
        assert result is None
