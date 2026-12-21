"""A private timing review can survive between invocations of the exporter."""
import sys
import zipfile

import pytest

from scripts import blackout


def test_existing_review_is_checked_even_without_flag(tmp_path, monkeypatch, capsys):
    def export(archive, out, review_timing=False):
        (out / "dispatch.csv").write_bytes(b"same orders")
        if review_timing:
            (out / "dispatch_timing.csv").write_bytes(b"current")
        return {}

    monkeypatch.setattr(blackout, "run", export)
    args = ["blackout.py", "exercise.zip", "--out", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", args)
    blackout.main()
    timing = tmp_path / "dispatch_timing.csv"
    assert not timing.exists()
    timing.write_bytes(b"previous")
    blackout.main()
    assert "dispatch_timing.csv" in capsys.readouterr().err
    assert timing.read_bytes() == b"previous"
    monkeypatch.setattr(sys, "argv", args + ["--verify"])
    with pytest.raises(ValueError, match="dispatch_timing.csv"):
        blackout.main()
    timing.write_bytes(b"current")
    blackout.main()
    assert "outputs match" in capsys.readouterr().out


def test_submission_zip_is_identical_across_host_tags(tmp_path, monkeypatch):
    from fireline.blackout_run import package_submission

    names = ["predictions.csv", "dispatch.csv", "audit.json", "development.json"]
    for name in names + ["dispatch_timing.csv"]:
        (tmp_path / name).write_bytes(name.encode())

    class HostInfo(zipfile.ZipInfo):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.create_system = host

    monkeypatch.setattr(zipfile, "ZipInfo", HostInfo)
    archive = tmp_path / "Fireline-Blackout.zip"
    host = 0
    package_submission(tmp_path)
    expected = archive.read_bytes()
    host = 3
    package_submission(tmp_path)
    assert archive.read_bytes() == expected
    with zipfile.ZipFile(archive) as result:
        assert result.namelist() == names
        for name in names:
            assert result.read(name) == name.encode()
