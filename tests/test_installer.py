import pytest

from atlas import installer


def test_setup_reuses_only_verified_install(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(installer.sys, "_MEIPASS", str(tmp_path), raising=False)
    (tmp_path / "uv").touch()

    def fake(args):
        calls.append(args)
        if "venv" in args:
            (args[-1] / "bin").mkdir()
            (args[-1] / "bin/mineru-kit").touch()
        return installer.VERSION

    monkeypatch.setattr(installer, "run", fake)
    path = installer.install(lambda _: None, tmp_path)
    assert path.is_file()
    assert installer.install(lambda _: None, tmp_path) == path
    assert sum("pip" in a for a in calls) == 1
    assert calls[1][-1] == "mineru==" + installer.VERSION
    monkeypatch.setattr(installer, "run", lambda args: "0.0")
    with pytest.raises(RuntimeError):
        installer.install(lambda _: None, tmp_path)
    assert path.exists()


def test_interrupted_install(tmp_path, monkeypatch):
    monkeypatch.setattr(installer.sys, "_MEIPASS", str(tmp_path), raising=False)
    (tmp_path / "uv").touch()

    def fail(args):
        raise RuntimeError("offline")

    monkeypatch.setattr(installer, "run", fail)
    with pytest.raises(RuntimeError, match="offline"):
        installer.install(lambda _: None, tmp_path)
    assert not installer.managed(tmp_path).exists()
    assert not list(tmp_path.glob("environment-*"))
