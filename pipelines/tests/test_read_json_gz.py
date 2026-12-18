import gzip

from read_json_gz import main, read_json_gz


def test_prints_the_json(tmp_path, capsys):
    path = tmp_path / "a.json.gz"
    path.write_bytes(gzip.compress('{"name":"Joël"}'.encode()))

    assert main([str(path)]) == 0
    assert capsys.readouterr().out == '{"name":"Joël"}\n'


def test_pretty_indents(tmp_path):
    path = tmp_path / "a.json.gz"
    path.write_bytes(gzip.compress(b'{"a":[1]}'))

    assert read_json_gz(path, pretty=True) == '{\n  "a": [\n    1\n  ]\n}'


def test_writes_to_a_file(tmp_path):
    path, out = tmp_path / "a.json.gz", tmp_path / "a.json"
    path.write_bytes(gzip.compress(b'{"a":1}'))

    main([str(path), "-o", str(out)])
    assert out.read_text() == '{"a":1}\n'


def test_an_existing_file_is_not_overwritten(tmp_path, capsys):
    path, out = tmp_path / "a.json.gz", tmp_path / "a.json"
    path.write_bytes(gzip.compress(b'{"a":1}'))
    out.write_text("keep me")

    assert main([str(path), "-o", str(out)]) == 1
    assert out.read_text() == "keep me"
    assert "not overwritten (--force to overwrite)" in capsys.readouterr().err


def test_force_overwrites(tmp_path):
    path, out = tmp_path / "a.json.gz", tmp_path / "a.json"
    path.write_bytes(gzip.compress(b'{"a":1}'))
    out.write_text("old")

    assert main([str(path), "-o", str(out), "--force"]) == 0
    assert out.read_text() == '{"a":1}\n'


def test_a_reader_that_stops_early_is_not_an_error(tmp_path):
    import subprocess
    import sys

    path = tmp_path / "a.json.gz"
    path.write_bytes(gzip.compress(b'{"a":[' + b"1," * 200_000 + b"1]}"))  # long enough to block
    script = __import__("read_json_gz").__file__
    reader = subprocess.Popen(
        [sys.executable, script, str(path), "--pretty"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert reader.stdout is not None
    reader.stdout.read(10)
    reader.stdout.close()  # like `| head`
    _, err = reader.communicate()

    assert reader.returncode == 0
    assert b"BrokenPipe" not in err
