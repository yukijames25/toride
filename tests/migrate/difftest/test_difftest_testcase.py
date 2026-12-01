import json

import pytest

from toride.migrate.difftest.testcase import (Diff, Observation, TestCase, compare, diff_bytes,
                                              load_cases, save_cases)


def test_json_round_trip_is_contract_2():
    sjis = "東京都".encode("cp932")
    case = TestCase(id="rand-000017", origin="random", stdin=b"\x00\xff\n" + sjis,
                    files={"INPUT.DAT": b"\x81\x5c\r\n", "B.DAT": b""})
    d = json.loads(case.to_json())
    assert set(d) == {"id", "origin", "stdin_b64", "files"}
    assert d["id"] == "rand-000017" and d["origin"] == "random"
    assert d["stdin_b64"] == "AP8Kk4yLnpNz"            # base64 of the raw bytes
    assert d["files"] == {"INPUT.DAT": "gVwNCg==", "B.DAT": ""}
    assert TestCase.from_json(case.to_json()) == case


def test_load_accepts_hand_written_contract_json(tmp_path):
    p = tmp_path / "c.json"
    p.write_text('{"id": "m1", "origin": "manual", "stdin_b64": "QUJD", "files": {"INPUT.DAT": "MTIz"}}')
    case = TestCase.load(p)
    assert case.stdin == b"ABC" and case.files == {"INPUT.DAT": b"123"} and case.origin == "manual"
    case.save(tmp_path / "again.json")
    assert TestCase.load(tmp_path / "again.json") == case


def test_jsonl_and_array_files(tmp_path):
    cases = [TestCase(id=f"c{i}", stdin=bytes([i, 10])) for i in range(5)]
    assert save_cases(cases, tmp_path / "s.jsonl") == 5
    assert load_cases(tmp_path / "s.jsonl") == cases
    (tmp_path / "a.json").write_text(json.dumps([c.to_dict() for c in cases]))
    assert load_cases(tmp_path / "a.json") == cases


@pytest.mark.parametrize("name", ["../x", "/etc/passwd", "a/../../b", "", "a//b", "x\x00y"])
def test_unsafe_file_names_rejected(name):
    with pytest.raises(ValueError):
        TestCase(id="x", files={name: b""})


def test_invalid_base64_rejected():
    with pytest.raises(Exception):
        TestCase.from_dict({"id": "x", "stdin_b64": "@@@"})


def test_compare_equal():
    a = Observation(stdout=b"A\n", exit_code=0, files={"O": b"1"}, stderr_tail="noise")
    b = Observation(stdout=b"A\n", exit_code=0, files={"O": b"1"}, stderr_tail="other noise")
    d = compare(a, b)
    assert not d and d.channels == []          # stderr is recorded, never compared


def test_compare_stdout_offset_and_line():
    ref = Observation(stdout=b"LINE1\nTOTAL 10.50\nEND\n", exit_code=0)
    cand = Observation(stdout=b"LINE1\nTOTAL 10.49\nEND\n", exit_code=0)
    d = compare(ref, cand)
    assert d.channel_names == ["stdout"]
    ch = d.channels[0]
    assert ch.offset == 15 and ch.line == 2   # "LINE1\n" is 6 bytes, the 10th byte of line 2 differs
    assert "TOTAL 10.50" in ch.expected and "TOTAL 10.49" in ch.actual
    text = d.render()
    assert "offset 15" in text and "line 2" in text and "expected" in text


def test_compare_prefix_and_trailing_space():
    d = compare(Observation(stdout=b"AB \n", exit_code=0), Observation(stdout=b"AB\n", exit_code=0))
    assert d and d.channels[0].offset == 2
    d = compare(Observation(stdout=b"AB\n", exit_code=0), Observation(stdout=b"AB\nX\n", exit_code=0))
    assert d.channels[0].offset == 3 and "actual has more data" in d.channels[0].message


def test_compare_exit_code_and_files():
    ref = Observation(stdout=b"", exit_code=4, files={"A": b"x\ny\n", "ONLYREF": b"1"})
    cand = Observation(stdout=b"", exit_code=0, files={"A": b"x\nz\n", "ONLYCAND": b"2"})
    d = compare(ref, cand)
    assert d.channel_names == ["exit_code", "file:A", "file:ONLYCAND", "file:ONLYREF"]
    file_a = d.channels[1]
    assert file_a.offset == 2 and file_a.line == 2


def test_compare_shows_non_ascii_bytes_unambiguously():
    d = diff_bytes("stdout", "表".encode("cp932") + b"\n", b"\x95\n")
    assert d.offset == 1
    assert "\\x95\\\\" in d.expected          # 0x95 0x5C rendered as \x95 and an escaped backslash
    assert d.actual == '"\\x95"'


def test_candidate_timeout_and_error_always_differ():
    ref = Observation(stdout=b"", exit_code=0)
    assert "timeout" in compare(ref, Observation(timed_out=True)).channel_names
    d = compare(ref, Observation(stdout=b"", exit_code=0, error="ValueError: boom"))
    assert d.channel_names == ["error"]
    assert isinstance(d, Diff) and "boom" in str(d)


def test_large_outputs_compare_quickly():
    a = b"x" * 3_000_000 + b"1"
    b = b"x" * 3_000_000 + b"2"
    assert diff_bytes("stdout", a, b).offset == 3_000_000
