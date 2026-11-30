import pytest

import adventofcode


@pytest.fixture(autouse=True, scope="session")
def isolated_cache(tmp_path_factory: pytest.TempPathFactory):
    """Keep the tests' inputs and answers out of the `.cache` in the working directory."""
    mp = pytest.MonkeyPatch()
    mp.setenv("AOC_CACHE", str(tmp_path_factory.mktemp("cache") / ".cache"))
    mp.setattr(adventofcode, "_cache", None)
    yield
    if adventofcode._cache is not None:
        adventofcode._cache.close()
    mp.undo()


@pytest.fixture(autouse=True)
def isolated_session(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch):
    """Never read (or overwrite) the session cookie saved on this computer; each test starts logged out."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("config")))
    monkeypatch.setattr(adventofcode, "AOC_SESSION", None)
