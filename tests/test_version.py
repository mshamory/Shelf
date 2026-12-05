"""The version Shelf shows: a release's number, or the commit anything else was built from."""

import json

from shelf import __version__, version

from .test_app import client  # noqa: F401  (fixture)


def test_describe():
    sha = "359f7ea654442c0859251c0ba94a492e5d7cd71b"
    assert version.describe(sha, ["v0.2.0"], False, "0.2.0") == "0.2.0"
    assert version.describe(sha, ["v0.2.0"], True, "0.2.0") == "0.2.0+g359f7ea.dirty"
    assert version.describe(sha, [], False, "0.2.0") == "0.2.0+g359f7ea"
    # A tag that isn't this version's (the version was bumped but not tagged yet).
    assert version.describe(sha, ["v0.1.0"], False, "0.2.0") == "0.2.0+g359f7ea"
    assert version.describe(None, [], False, "0.2.0") == "0.2.0+local"


def test_build_file(tmp_path, monkeypatch):
    build = tmp_path / "_build.json"
    monkeypatch.setattr(version, "BUILD_FILE", build)
    build.write_text(json.dumps({"commit": "abc1234def", "tags": [f"v{__version__}"],
                                 "dirty": False}))
    version.build_info.cache_clear()
    assert version.build_info() == {"version": __version__, "release": __version__,
                                    "commit": "abc1234def"}
    build.write_text("not json")
    version.build_info.cache_clear()
    assert version.build_info()["version"] == f"{__version__}+local"
    version.build_info.cache_clear()


def test_healthz_and_footer(client):  # noqa: F811
    info = version.build_info()
    health = client.get("/healthz").json()
    assert health == {"ok": True, **info} and health["release"] == __version__
    assert f"Shelf {info['version']}</span>" in client.get("/").text
