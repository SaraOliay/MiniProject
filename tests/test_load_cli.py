"""CLI behaviour that must not touch PostgreSQL."""

from src.db.load import main


def test_missing_input_exits_2_without_connecting(monkeypatch, capsys):
    def connect(*args, **kwargs):
        raise AssertionError("the database must not be contacted for a missing file")

    monkeypatch.setattr("src.db.load.connect_with_retry", connect)
    code = main(["--input", "data/does_not_exist.csv"])
    captured = capsys.readouterr()
    assert code == 2
    assert "input file not found" in captured.err
    assert "data/does_not_exist.csv" in captured.err


def test_missing_rejected_file_exits_2_without_connecting(monkeypatch, capsys, tmp_path):
    clean = tmp_path / "clean.csv"
    clean.write_text("violation_id\n", encoding="utf-8")

    def connect(*args, **kwargs):
        raise AssertionError("the database must not be contacted for a missing file")

    monkeypatch.setattr("src.db.load.connect_with_retry", connect)
    code = main(["--input", str(clean), "--rejected", str(tmp_path / "missing.csv")])
    captured = capsys.readouterr()
    assert code == 2
    assert "rejected file not found" in captured.err
