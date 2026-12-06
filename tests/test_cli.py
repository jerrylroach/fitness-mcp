from fitness_mcp.cli import main


def test_chart_renders_png(tmp_path, capsys):
    out = tmp_path / "c.png"
    main(["chart", "--out", str(out)])
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_list(capsys):
    main(["list"])
    assert "TSS" in capsys.readouterr().out
