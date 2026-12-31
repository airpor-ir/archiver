import pytest

from board_archive import cli


def test_every_command_has_a_function(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    commands = capsys.readouterr().out.split("{", 1)[1].split("}", 1)[0].split(",")
    assert {"poll", "backup", "backup-all", "dataset"} <= {command.strip() for command in commands}
    assert all(callable(getattr(cli, f"_{command.strip().replace('-', '_')}")) for command in commands)


def test_backups_without_keys_are_skipped(make_archive, tmp_path, monkeypatch, capsys):
    for name in ("IA_ACCESS_KEY", "IA_SECRET_KEY", "ZENODO_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    archive = make_archive("THR")
    assert cli.main(["--root", str(archive.root), "backup", "zenodo"]) == 0
    assert cli.main(["backup-all", "--dir", str(tmp_path / "new")]) == 0
    assert capsys.readouterr().out.count("skipped") == 2 and not (tmp_path / "new").exists()
