import hashlib

import pytest

from conftest import program
from toride.migrate.difftest.generators import STRATEGIES, base, boundary_gen, generate, random_gen
from toride.migrate.difftest.inputspec import FieldSpec, extract_input_spec
from toride.migrate.difftest.testcase import TestCase


@pytest.fixture(scope="module")
def calc_spec():
    return extract_input_spec(program("calc.cob"))


@pytest.fixture(scope="module")
def filesum_spec():
    return extract_input_spec(program("filesum.cob"))


def fake_feedback(case: TestCase):
    """Deterministic stand-in for a coverage probe: features depend on the
    command codes present and on the number of lines (bucketed)."""
    lines = case.stdin.split(b"\n")
    feats = {("code", l[:3]) for l in lines if l[:3] in (b"ADD", b"SUB", b"RST", b"END")}
    feats.add(("lines", min(len(lines), 8)))
    feats.add(("digest", hashlib.sha1(case.stdin).digest()[0] % 4))
    return frozenset(feats)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_deterministic_for_a_seed(strategy, calc_spec):
    kw = {"feedback": fake_feedback}
    # boundary: the structural and one-at-a-time cases are fixed; the seed only
    # orders the pairwise combinations, so use a budget that reaches them
    n = 600 if strategy == "boundary" else 120
    a = list(generate(strategy, calc_spec, n, seed=7, **kw))
    b = list(generate(strategy, calc_spec, n, seed=7, **kw))
    c = list(generate(strategy, calc_spec, n, seed=8, **kw))
    assert a == b
    assert [x.stdin for x in a] != [x.stdin for x in c]
    assert 0 < len(a) <= n
    assert len({x.id for x in a}) == len(a)
    assert all(x.origin == strategy for x in a)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_deterministic_with_files(strategy, filesum_spec):
    kw = {"feedback": lambda c: frozenset({len(c.files.get("SALES.DAT", b"")) % 7, len(c.stdin)})}
    a = list(generate(strategy, filesum_spec, 80, seed=3, **kw))
    b = list(generate(strategy, filesum_spec, 80, seed=3, **kw))
    assert a == b and len(a) > 20


def test_random_is_well_formed_by_default(calc_spec):
    cases = list(generate("random", calc_spec, 300, seed=1))
    assert len(cases) == 300
    n_lines = set()
    saw_sjis = False
    for c in cases:
        assert c.files == {}
        lines = c.stdin.split(b"\n")
        assert lines[-1] == b""                      # every line is newline terminated
        body = lines[:-1]
        n_lines.add(len(body))
        for line in body:
            assert len(line) <= 17
            if line.startswith(b"END") or len(line) < 17:
                continue                             # end marker / stripped trailing blanks
            assert line[3:17].isdigit(), line        # 9(3), 9(5)V99, 9V999 hold digits only
            saw_sjis = saw_sjis or any(b >= 0x80 for b in line[:3])
    assert len(n_lines) > 10                         # the number of records varies
    assert saw_sjis                                  # some X fields carry cp932 bytes


def test_random_malformed_rate(calc_spec):
    clean = list(generate("random", calc_spec, 200, seed=5, malformed_rate=0.0))
    dirty = list(generate("random", calc_spec, 200, seed=5, malformed_rate=1.0))

    def ill_formed(c):
        lines = c.stdin.split(b"\n")
        if lines[-1] != b"":
            return True
        return any(len(l) > 17 or (len(l) == 17 and not l[3:17].isdigit()) or b"\x00" in l for l in lines)

    assert sum(map(ill_formed, clean)) == 0
    assert sum(map(ill_formed, dirty)) > 60          # corruption that hits a visible property


def test_random_literal_rate_uses_harvested_codes(calc_spec):
    def share_with_code(cases):
        hits = sum(1 for c in cases for l in c.stdin.split(b"\n")[:-2] if l[:3] in (b"ADD", b"SUB", b"RST"))
        total = sum(max(0, len(c.stdin.split(b"\n")) - 2) for c in cases)
        return hits / max(1, total)

    pure = list(generate("random", calc_spec, 200, seed=2))
    dict_ = list(generate("random", calc_spec, 200, seed=2, literal_rate=0.5))
    assert share_with_code(pure) < 0.01              # the pure baseline does not guess codes
    assert share_with_code(dict_) > 0.2


def test_boundary_values_cover_the_edges(calc_spec):
    lay = calc_spec.accepts[0].layout
    price = lay.field("IN-PRICE")
    nums = boundary_gen.numeric_boundaries(price, calc_spec)
    # 0, 1, max, max-1, all nines
    assert {0, 1, 9999999, 9999998} <= set(nums)
    # literal 1000 at the field's scale (1000.00) and +-1 unit; also as raw digits
    assert {100000, 99999, 100001, 1000, 999, 1001} <= set(nums)
    assert {1000000, 999999, 1000001} <= set(nums)   # literal 10000
    assert all(0 <= v <= 9999999 for v in nums)
    code = lay.field("IN-CODE")
    texts = boundary_gen.text_boundaries(code, calc_spec, True)
    assert {b"END", b"ADD", b"SUB", b"RST", b"", b"A", b"ABC", b"AB", b"ABCD"} <= set(texts)
    assert b"add" in texts
    # a double-byte character whose second byte falls outside the 3-byte field
    assert any(len(t) == 4 and t[2] >= 0x81 for t in texts)
    assert any(len(t) == 2 and t[0] >= 0x81 for t in texts)      # whole SJIS character


def test_boundary_signed_field_values(filesum_spec):
    amt = filesum_spec.files[0].layouts[0].field("S-AMOUNT")
    nums = boundary_gen.numeric_boundaries(amt, filesum_spec)
    assert {0, 1, -1, 9999999, -9999999, 5, -5, 15, 25} <= set(nums)
    assert base.render_number(amt, -1234) == b"-0001234"
    assert base.render_number(amt, 9999999) == b"+9999999"


def test_boundary_cases_structure(calc_spec):
    cases = list(generate("boundary", calc_spec, 2000, seed=0))
    stdins = [c.stdin for c in cases]
    assert len(set(stdins)) == len(stdins)           # no duplicates
    assert b"" in stdins                             # empty input
    assert any(s.count(b"\n") >= 100 for s in stdins)        # many records
    assert any(not s.endswith(b"\n") for s in stdins)        # no final newline
    end = b"END00100001001000\n"                     # nominal record carrying the end marker
    assert b"ADD00101000001000\n" + end in stdins    # the off-by-one spot: 1 x 1000.00
    assert b"ADD00100999991000\n" + end in stdins    # ... and one unit below it
    assert b"ADD00101000011000\n" + end in stdins    # ... and one unit above it
    first_lines = {s.split(b"\n")[0] for s in stdins}
    assert any(len(l) == 18 for l in first_lines)    # one byte longer than the record
    assert any(len(l) == 16 for l in first_lines)    # one byte shorter
    assert any(l[3:6] == b"   " for l in first_lines)        # blank numeric field


def test_boundary_respects_small_budget(calc_spec, filesum_spec):
    for spec in (calc_spec, filesum_spec):
        for budget in (0, 1, 7, 50):
            assert len(list(generate("boundary", spec, budget, seed=0))) == budget


def test_boundary_file_cases(filesum_spec):
    cases = list(generate("boundary", filesum_spec, 400, seed=0))
    contents = [c.files.get("SALES.DAT") for c in cases]
    assert None in contents                          # missing input file
    assert b"" in contents                           # empty file
    assert any(c and c.count(b"\n") >= 100 for c in contents)
    assert any(c and not c.endswith(b"\n") for c in contents)
    assert any(c and b"-9999999" in c for c in contents)     # most negative amount
    assert all(set(c.files) <= {"SALES.DAT"} for c in cases)


def test_render_number_forms():
    zoned = FieldSpec("N", 0, 4, "numeric", "S9(4)", digits=4, signed=True)
    assert base.render_number(zoned, 12) == b"0012"
    assert base.render_number(zoned, -12) == b"001r"         # GnuCOBOL overpunch: -2 -> 'r'
    lead = FieldSpec("N", 0, 4, "numeric", "S9(4)", digits=4, signed=True, sign_leading=True)
    assert base.render_number(lead, -1234) == b"q234"
    packed = FieldSpec("N", 0, 3, "binary", "S9(5)", digits=5, signed=True, usage="COMP-3")
    assert base.render_number(packed, -123) == bytes.fromhex("00123D")
    binary = FieldSpec("N", 0, 2, "binary", "9(4)", digits=4, usage="COMP")
    assert base.render_number(binary, 258) == b"\x01\x02"
    dec = FieldSpec("N", 0, 5, "numeric", "S9(3)V99", digits=5, scale=2, signed=True)
    assert base.render_number_text(dec, -150) == b"-1.50"
    assert base.render_number(dec, 99999999) == b"99999"     # clamped to the PIC


def test_coverage_generator_keeps_inputs_that_add_features(calc_spec):
    gen = generate("coverage", calc_spec, 300, seed=4, feedback=fake_feedback)
    cases = list(gen)
    assert len(cases) == 300 == gen.executions
    assert 3 < len(gen.corpus) < 100
    assert all(c in cases for c in gen.corpus)
    covered = set()
    for c in gen.corpus:                              # every kept input added something new
        f = fake_feedback(c)
        assert not f <= covered
        covered |= f
    assert covered == gen.features
    for code in (b"ADD", b"SUB", b"RST", b"END"):
        assert ("code", code) in gen.features


def test_coverage_generator_needs_feedback(calc_spec):
    with pytest.raises((TypeError, ValueError)):
        list(generate("coverage", calc_spec, 10, seed=0))
    with pytest.raises(ValueError):
        generate("nope", calc_spec, 10, seed=0)


def test_coverage_generator_survives_missing_feedback(calc_spec):
    gen = generate("coverage", calc_spec, 50, seed=1, feedback=lambda c: None)
    assert len(list(gen)) == 50 and gen.corpus == [] and gen.no_feedback == 50


def test_required_end_marker_is_never_dropped():
    """A program that only stops on "END" would loop forever at end of input:
    every strategy must keep the marker (also in malformed and mutated inputs)."""
    from toride.migrate.difftest.inputspec import extract_input_spec_from_text
    with open(program("calc.cob")) as fh:
        text = fh.read()
    strict = text.replace("PERFORM UNTIL IS-END OR IN-REC = SPACES", "PERFORM UNTIL IS-END")
    strict = strict.replace("                   OR WS-LINES >= 2000\n", "")
    assert strict != text and "WS-LINES >= 2000" not in strict
    spec = extract_input_spec_from_text(strict)
    assert [(t.field, t.value) for t in spec.terminators if t.strong] == [("IN-CODE", "END")]
    suites = {
        "random": generate("random", spec, 300, seed=1, malformed_rate=0.6),
        "boundary": generate("boundary", spec, 300, seed=1),
        "coverage": generate("coverage", spec, 300, seed=1, feedback=fake_feedback),
    }
    for name, cases in suites.items():
        cases = list(cases)
        assert len(cases) > 100
        for c in cases:
            last = c.stdin.rstrip(b"\n").split(b"\n")[-1]
            assert last.startswith(b"END"), (name, c.stdin)
