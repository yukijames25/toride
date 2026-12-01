"""End-to-end tests of `toride migrate` / `toride verify` (plugin C pipeline)."""
import json
import os
import shlex
import shutil
import sys

import pytest

from conftest import DEV, FAKE, PROGRAMS, needs_both, needs_cobc, needs_java, python_backend_available

from toride.migrate import pipeline, translators
from toride.migrate.pipeline import NOT_A_PROOF

FAST = ["--budget", "25", "--no-sast"]


def rows(result):
    return {(r[0], r[1]): r for r in result["tables"][0]["rows"]}


def detail_of(out, name="migrate.json"):
    with open(os.path.join(out, name), encoding="utf-8") as fh:
        return json.load(fh)


def two_dev_programs(tmp_path):
    """A project directory in the corpus layout with two small dev programs."""
    proj = tmp_path / "legacy"
    for name in ("INTEREST", "BANKBAT"):
        shutil.copytree(os.path.join(DEV, name), proj / name)
    return str(proj)


# ---------------------------------------------------------------- rule translator, end to end
@needs_both
def test_two_dev_programs_java_verified(tmp_path, run_cli):
    rc, out, res = run_cli(["migrate", two_dev_programs(tmp_path), "--lang", "java", "--budget", "25"])
    assert rc == 0 and res["ok"] is True
    assert res["plugin"] == "migrate"
    m = res["metrics"]
    assert (m["programs"], m["verified"], m["different"], m["unsupported"]) == (2, 2, 0, 0)
    assert m["sast_introduced"] == 0 and m["cases_compared"] > 100 and m["wall_seconds"] > 0
    r = rows(res)
    for name in ("INTEREST", "BANKBAT"):
        row = r[(name, "java")]
        assert row[2] == "verified" and row[3] > 50 and row[4] == 0
        assert f"{row[3]} 件の入力で差なし（{NOT_A_PROOF}）" in row[8]
        assert os.path.isfile(os.path.join(out, "migrated", name, "java", "Main.java"))
        assert res["artifacts"][f"移行後のコード: {name} (java)"] == f"migrated/{name}/java"
    assert NOT_A_PROOF in res["summary"]
    assert res["findings"] == []
    # machine-readable detail: samples were used as seeds, per-strategy counts, coverage, SAST
    d = detail_of(out)
    assert d["ok"] is True and d["totals"]["verified"] == 2
    p = {x["name"]: x for x in d["programs"]}["INTEREST"]
    assert set(p["cases_generated"]) == {"sample", "random", "boundary", "coverage"}
    lang = p["langs"]["java"]
    assert set(lang["strategies"]) == {"sample", "random", "boundary", "coverage"}
    assert lang["sast"]["decidable"] and lang["sast"]["introduced"] == 0
    assert p["coverage"]["lines_covered"] > 0
    # the lab report was written by the CLI and mentions the programs
    html = open(os.path.join(out, "report.html"), encoding="utf-8").read()
    assert "INTEREST" in html and "verified" in html and NOT_A_PROOF in html


@needs_both
def test_lang_both_when_python_backend_is_importable(tiny, run_cli):
    if not python_backend_available():
        pytest.skip("Python back end not importable")
    rc, out, res = run_cli(["migrate", tiny, "--lang", "both", *FAST])
    r = rows(res)
    assert r[("TINY", "java")][2] == "verified"
    assert r[("TINY", "python")][2] == "verified"
    assert rc == 0 and res["metrics"]["programs"] == 1 and res["metrics"]["verified"] == 1
    assert os.path.isfile(os.path.join(out, "migrated", "TINY", "python", "tiny.py"))


@needs_both
def test_same_seed_same_cases(tiny, run_cli):
    a = detail_of(run_cli(["migrate", tiny, "--lang", "java", *FAST, "--seed", "7"])[1])
    b = detail_of(run_cli(["migrate", tiny, "--lang", "java", *FAST, "--seed", "7"])[1])
    sa, sb = (x["programs"][0]["langs"]["java"]["strategies"] for x in (a, b))
    assert {k: (v["total"], v["equal"]) for k, v in sa.items()} == \
           {k: (v["total"], v["equal"]) for k, v in sb.items()}


def test_unsupported_construct_is_reported_with_line(run_cli):
    rc, out, res = run_cli(["migrate", os.path.join(PROGRAMS, "USESCALL.cob"), "--lang", "java", *FAST])
    assert rc == 1 and res["ok"] is False
    assert res["metrics"]["unsupported"] == 1 and res["metrics"]["verified"] == 0
    assert rows(res)[("USESCALL", "java")][2] == "unsupported"
    (f,) = res["findings"]
    assert f["severity"] == "medium" and "CALL" in f["detail"] and "10 行目" in f["detail"]
    assert f["location"].endswith("USESCALL.cob:10")
    tr = detail_of(out)["programs"][0]["langs"]["java"]["translation"]
    assert tr["status"] == "unsupported" and tr["line"] == 10 and "CALL" in tr["feature"]
    assert not os.path.exists(os.path.join(out, "migrated", "USESCALL", "java", "Main.java"))


@needs_both
def test_one_failing_program_does_not_abort_the_others(tmp_path, run_cli):
    proj = tmp_path / "proj"
    proj.mkdir()
    shutil.copy(os.path.join(PROGRAMS, "TINY.cob"), proj / "TINY.cob")
    shutil.copy(os.path.join(PROGRAMS, "USESCALL.cob"), proj / "USESCALL.cbl")
    (proj / "BROKEN.cobol").write_text("       THIS IS NOT COBOL.\n")
    rc, out, res = run_cli(["migrate", str(proj), "--lang", "java", "--jobs", "3", *FAST])
    r = rows(res)
    assert rc == 1
    assert r[("TINY", "java")][2] == "verified"
    assert r[("USESCALL", "java")][2] == "unsupported"
    assert r[("BROKEN", "java")][2] == "translate-failed"
    assert res["metrics"]["programs"] == 3
    assert len(res["findings"]) == 2                     # every non-verified program is a finding


# ---------------------------------------------------------------- provided translations
@needs_both
def test_provided_right_translation_is_verified(tiny, translations, run_cli):
    right, _wrong = translations
    rc, out, res = run_cli(["migrate", tiny, "--lang", "java", "--translator", "provided",
                            "--provided-dir", right, *FAST])
    assert rc == 0 and rows(res)[("TINY", "java")][2] == "verified"


@needs_both
def test_provided_wrong_translation_is_different_and_counterexample_replays(tiny, translations, run_cli):
    _right, wrong = translations
    rc, out, res = run_cli(["migrate", tiny, "--lang", "java", "--translator", "provided",
                            "--provided-dir", wrong, *FAST])
    assert rc == 1 and res["ok"] is False and res["metrics"]["different"] == 1
    row = rows(res)[("TINY", "java")]
    assert row[2] == "different" and row[4] >= 1
    (f,) = res["findings"]
    assert f["severity"] == "high" and "ALPHA" in f["detail"] and "ALPHa" in f["detail"]
    cex_dir = os.path.join(out, "counterexamples", "TINY", "java")
    lang = detail_of(out)["programs"][0]["langs"]["java"]
    assert lang["counterexample_dir"] == "counterexamples/TINY/java"
    saved = [os.path.join(out, p) for p in lang["counterexamples"] if not p.endswith(".orig.json")]
    assert saved and all(os.path.isfile(p) for p in saved)
    readme = open(os.path.join(cex_dir, "README.txt"), encoding="utf-8").read()
    assert "### expected: stdout" in readme and "ALPHA:" in readme and "ALPHa:" in readme
    assert res["artifacts"]["反例: TINY (java)"] == "counterexamples/TINY/java/README.txt"

    # contract-2 JSON: loads as a TestCase and fails again when replayed against the wrong one
    from toride.migrate.difftest import CobolTarget, JavaTarget, differential_test
    from toride.migrate.difftest.testcase import TestCase
    with open(saved[0], encoding="utf-8") as fh:
        raw = json.load(fh)
    assert {"id", "origin", "stdin_b64", "files"} <= set(raw)
    cases = [TestCase.load(p) for p in saved]
    with CobolTarget(tiny) as ref, JavaTarget(os.path.join(wrong, "TINY", "java")) as cand:
        rep = differential_test(ref, cand, cases, minimize=False)
    assert rep.different == len(cases) and rep.equal == 0

    # ... and through the CLI: `toride verify --cases` re-fails on the wrong one, passes on the right one
    rc2, _o, res2 = run_cli(["verify", "--cobol", tiny, "--java", os.path.join(wrong, "TINY", "java"),
                             "--cases", cex_dir, "--budget", "0", "--no-sast"], name="verify")
    assert rc2 == 1 and rows(res2)[("TINY", "java")][2] == "different"
    rc3, _o, res3 = run_cli(["verify", "--cobol", tiny, "--java", os.path.join(_right, "TINY", "java"),
                             "--cases", cex_dir, "--budget", "0", "--no-sast"], name="verify")
    assert rc3 == 0 and rows(res3)[("TINY", "java")][2] == "verified"
    assert rows(res3)[("TINY", "java")][3] == len(lang["counterexamples"])   # minimized + originals


def test_provided_missing_translation_is_not_silent(tiny, tmp_path, run_cli):
    empty = tmp_path / "nothing"
    empty.mkdir()
    rc, out, res = run_cli(["migrate", tiny, "--lang", "java", "--translator", "provided",
                            "--provided-dir", str(empty), *FAST])
    assert rc == 1 and rows(res)[("TINY", "java")][2] == "translate-failed"
    assert "持ち込みの翻訳がない" in res["findings"][0]["detail"]


@needs_cobc
@needs_java
def test_provided_translation_that_does_not_compile_is_build_failed(tiny, tmp_path, run_cli):
    d = tmp_path / "prov" / "TINY" / "java"
    d.mkdir(parents=True)
    (d / "Main.java").write_text("public class Main { this does not compile }\n")
    rc, out, res = run_cli(["migrate", tiny, "--lang", "java", "--translator", "provided",
                            "--provided-dir", str(tmp_path / "prov"), *FAST])
    assert rc == 1 and rows(res)[("TINY", "java")][2] == "build-failed"
    assert res["metrics"]["build_failed"] == 1 and res["findings"][0]["severity"] == "high"


@needs_both
def test_verified_but_sast_introduced_is_not_ok(tiny, translations, tmp_path, run_cli):
    """Same behaviour, but the translation carries a weakness the original did not have."""
    right, _ = translations
    prov = tmp_path / "prov"
    shutil.copytree(right, prov)
    main = prov / "TINY" / "java" / "Main.java"
    text = main.read_text(encoding="utf-8")
    head, brace, _tail = text.rpartition("}")
    main.write_text(head + """    static void debugHook(String cmd) throws Exception {
        Runtime.getRuntime().exec("sh -c " + cmd);
    }
}
""", encoding="utf-8")
    rc, out, res = run_cli(["migrate", tiny, "--lang", "java", "--translator", "provided",
                            "--provided-dir", str(prov), "--budget", "25"])
    row = rows(res)[("TINY", "java")]
    assert row[2] == "verified" and row[6] >= 1
    assert rc == 1 and res["ok"] is False and res["metrics"]["sast_introduced"] >= 1
    intro = [f for f in res["findings"] if "SAST-INTRODUCED" in f["id"]]
    assert intro and intro[0]["severity"] in ("medium", "high")
    assert intro[0]["location"].startswith("migrated/TINY/java/Main.java:")
    assert any(t["title"].startswith("SAST") for t in res["tables"])


# ---------------------------------------------------------------- verify plugin
@needs_both
def test_verify_plugin_pair(tiny, translations, run_cli):
    right, wrong = translations
    rc, out, res = run_cli(["verify", "--cobol", tiny, "--java", os.path.join(right, "TINY", "java"),
                            "--budget", "25"], name="verify")
    assert rc == 0 and res["plugin"] == "verify" and res["ok"] is True
    assert rows(res)[("TINY", "java")][2] == "verified"
    assert os.path.isfile(os.path.join(out, "verify.json")) and os.path.isfile(os.path.join(out, "report.html"))
    rc, out, res = run_cli(["verify", "--cobol", tiny, "--java", os.path.join(wrong, "TINY", "java"),
                            *FAST], name="verify")
    assert rc == 1 and rows(res)[("TINY", "java")][2] == "different"
    assert os.path.isfile(os.path.join(out, "counterexamples", "TINY", "java", "README.txt"))


@needs_cobc
def test_verify_plugin_python_pair(tiny, tmp_path, run_cli):
    if not python_backend_available():
        pytest.skip("Python back end not importable")
    from toride.migrate.backends.python.gen import translate_file
    module = translate_file(tiny, str(tmp_path / "py"))
    rc, out, res = run_cli(["verify", "--cobol", tiny, "--python", module, *FAST], name="verify")
    assert rc == 0 and rows(res)[("TINY", "python")][2] == "verified"


# ---------------------------------------------------------------- external translator
def cmd(*parts):
    return " ".join(shlex.quote(p) for p in parts)


@needs_both
def test_external_translator_command(tiny, translations, run_cli, capfd):
    right, _wrong = translations
    command = cmd(sys.executable, FAKE, "copy", os.path.join(right, "TINY")) + " {src} {out} {lang}"
    rc, out, res = run_cli(["migrate", tiny, "--lang", "java", "--translator", "external",
                            "--translator-cmd", command, *FAST])
    assert rc == 0 and rows(res)[("TINY", "java")][2] == "verified"
    err = capfd.readouterr().err
    notice = [ln for ln in err.splitlines() if "外部コマンド" in ln]
    assert len(notice) == 1 and "注意" in notice[0] and "fake_translator.py" in notice[0]


@needs_both
def test_external_repair_loop(tiny, translations, run_cli):
    right, wrong = translations
    command = (cmd(sys.executable, FAKE, "repair", os.path.join(wrong, "TINY"), os.path.join(right, "TINY"))
               + " {src} {out} {lang} {feedback}")
    base = ["migrate", tiny, "--lang", "java", "--translator", "external", "--translator-cmd", command, *FAST]
    # without repair rounds the wrong first answer stands
    rc, out, res = run_cli(base)
    assert rc == 1 and rows(res)[("TINY", "java")][2] == "different"
    assert open(os.path.join(out, "migrated", "TINY", "calls.log")).read().splitlines() == ["java feedback=no"]
    # with one round the translator is called again with the counterexamples and fixes it
    rc, out, res = run_cli(base + ["--repair-rounds", "2"])
    assert rc == 0 and rows(res)[("TINY", "java")][2] == "verified"
    assert open(os.path.join(out, "migrated", "TINY", "calls.log")).read().splitlines() == \
        ["java feedback=no", "java feedback=yes"]
    lang = detail_of(out)["programs"][0]["langs"]["java"]
    assert [(r["round"], r["status_before"], r["status_after"]) for r in lang["repair"]] == \
        [(1, "different", "verified")]
    fb = open(os.path.join(out, lang["repair"][0]["feedback"]), encoding="utf-8").read()
    assert "### input: stdin" in fb and "### expected: stdout" in fb and "### actual: stdout" in fb
    assert lang["counterexamples"] == []                 # the final translation has none
    assert "ALPHA" in open(os.path.join(out, "migrated", "TINY", "java", "Main.java")).read()


def test_external_command_failure_is_reported(tiny, run_cli):
    command = cmd(sys.executable, FAKE, "fail", "-") + " {src} {out} {lang}"
    rc, out, res = run_cli(["migrate", tiny, "--lang", "java", "--translator", "external",
                            "--translator-cmd", command, *FAST])
    assert rc == 1 and rows(res)[("TINY", "java")][2] == "translate-failed"
    assert "終了コード 3" in res["findings"][0]["detail"]
    assert "exploded on purpose" in res["findings"][0]["detail"]


def test_external_is_off_unless_selected_and_never_uses_a_shell(tiny, tmp_path, run_cli):
    marker = tmp_path / "pwned"
    # a command given without --translator external is refused, not run
    rc, _o, res = run_cli(["migrate", tiny, "--translator-cmd", f"touch {marker} {{src}} {{out}}", *FAST])
    assert rc == 2 and res is None and not marker.exists()
    # placeholders are argv elements: shell syntax in the template or in a path is inert
    argv = translators.substitute(translators.parse_command("prog {src} --out={out} {lang} ; rm -rf {feedback}"),
                                  {"src": "/a b/$(touch x).cob", "out": "/o;p", "lang": "java", "feedback": ""})
    assert argv == ["prog", "/a b/$(touch x).cob", "--out=/o;p", "java", ";", "rm", "-rf", ""]
    assert translators.substitute(["{src}"], {"src": "{out}", "out": "X"}) == ["{out}"]   # no re-expansion
    with pytest.raises(ValueError):
        translators.parse_command("prog {src}")          # {out} is required
    import inspect
    assert "shell=True" not in inspect.getsource(translators).replace("no ``shell=True``", "")


@pytest.mark.parametrize("argv", [
    ["migrate", "/no/such/path"],
    ["migrate", PROGRAMS, "--translator", "external"],
    ["migrate", PROGRAMS, "--translator", "provided"],
    ["migrate", PROGRAMS, "--strategies", "random,magic"],
    ["migrate", PROGRAMS, "--translator", "external", "--translator-cmd", "x {src} {out}", "--repair-rounds", "6"],
    ["migrate", PROGRAMS, "--translator", "external", "--translator-cmd", "x {src} {out}", "--repair-rounds", "1"],
    ["migrate", PROGRAMS, "--repair-rounds", "1"],
])
def test_usage_errors_exit_2(argv, run_cli):
    rc, _out, res = run_cli(argv)
    assert rc == 2 and res is None


# ---------------------------------------------------------------- no reference
@needs_java
def test_no_cobc_means_no_reference_and_unverified(tiny, run_cli, monkeypatch):
    from toride.migrate.difftest import targets
    monkeypatch.setattr(targets, "cobc_available", lambda: False)
    rc, out, res = run_cli(["migrate", tiny, "--lang", "java", *FAST])
    assert rc == 1 and res["ok"] is False
    row = rows(res)[("TINY", "java")]
    assert row[2] == "no-reference" and row[3] == 0
    assert "UNVERIFIED" in row[8] and "検証できなかった" in row[8] and "cobc" in row[8]
    assert res["metrics"]["no_reference"] == 1 and res["metrics"]["verified"] == 0
    assert "UNVERIFIED" in res["summary"]
    (f,) = res["findings"]
    assert f["severity"] == "medium" and "UNVERIFIED" in f["detail"]
    # the translation is still delivered, and labelled as not verified
    assert os.path.isfile(os.path.join(out, "migrated", "TINY", "java", "Main.java"))
    assert res["artifacts"]["移行後のコード（no-reference）: TINY (java)"] == "migrated/TINY/java"
    assert detail_of(out)["programs"][0]["reference"]["status"] == "no-cobc"


@needs_both
def test_original_that_does_not_compile_is_no_reference(tmp_path, translations, run_cli):
    right, _ = translations
    src = tmp_path / "TINY.cob"
    src.write_text(open(os.path.join(PROGRAMS, "TINY.cob")).read().replace("ACCEPT WS-LINE", "ACCEPT NO-SUCH-ITEM"))
    rc, out, res = run_cli(["migrate", str(src), "--lang", "java", "--translator", "provided",
                            "--provided-dir", right, *FAST])
    assert rc == 1 and rows(res)[("TINY", "java")][2] == "no-reference"
    assert detail_of(out)["programs"][0]["reference"]["status"] == "compile-failed"


# ---------------------------------------------------------------- pieces
def test_discover_programs_layouts(tmp_path):
    root = tmp_path / "proj"
    (root / "PAY" / "sample").mkdir(parents=True)
    (root / "PAY" / "PAY.cob").write_text("x")
    (root / "flat").mkdir()
    (root / "flat" / "A.CBL").write_text("x")
    (root / "flat" / "B.cobol").write_text("x")
    (root / "flat" / "sample").mkdir()
    (root / "flat" / "notes.txt").write_text("x")
    (root / "other" / "sub").mkdir(parents=True)
    (root / "other" / "sub" / "PAY.cob").write_text("x")
    (root / ".git").mkdir()
    (root / ".git" / "X.cob").write_text("x")
    (root / "out").mkdir()
    (root / "out" / "Y.cob").write_text("x")
    progs = pipeline.discover_programs(str(root), exclude=(str(root / "out"),))
    names = [p.name for p in progs]
    assert sorted(names) == sorted(set(names)) and len(names) == 4
    by = {p.name: p for p in progs}
    assert by["PAY"].samples_dir == str(root / "PAY")
    assert by["A"].samples_dir is None and by["B"].samples_dir is None   # shared dir: no guessing
    assert "other_sub_PAY" in by
    (single,) = pipeline.discover_programs(str(root / "PAY" / "PAY.cob"))
    assert single.name == "PAY" and single.samples_dir == str(root / "PAY")
    assert pipeline.discover_programs(str(tmp_path / "nothing-here")) == []


def test_empty_project_is_not_ok(tmp_path, run_cli):
    (tmp_path / "empty").mkdir()
    rc, _out, res = run_cli(["migrate", str(tmp_path / "empty"), *FAST])
    assert rc == 1 and res["ok"] is False and res["metrics"]["programs"] == 0
    assert "見つからなかった" in res["summary"]


def test_result_renders_through_lab_report(tmp_path):
    """Every status at once, including hostile text, through PluginResult -> JSON -> HTML."""
    from toride.core.result import load_results
    from toride.lab.report import write_report
    langs = {}
    progs = []
    for i, status in enumerate(pipeline.STATUS_ORDER):
        lr = {"lang": "java", "status": status, "message": f"<b>msg {status}</b>", "notes": ["note & more"],
              "compared": 5 if status in ("verified", "different") else 0,
              "different": 2 if status == "different" else 0, "seconds": 1.5,
              "migrated_dir": f"migrated/P{i}/java", "counterexample_dir": "", "counterexamples": [],
              "translation": {"line": 12, "log": "log tail"}, "repair": [], "strategies": {},
              "sast": {"introduced": 1, "decidable": True, "findings": [
                  {"id": "SAST-INTRODUCED-X", "severity": "high", "title": "[移行で持ち込み] CWE-78 <script>",
                   "detail": "os.system(x)", "location": "migrated/P/java/Main.java:3", "introduced": True},
                  {"id": "SAST-CARRIED-Y", "severity": "low", "title": "carried", "detail": "",
                   "location": "a:1", "introduced": False}],
                   "diff": {"categories": [{"status": "introduced", "cwe": "CWE-78", "title": "OS command",
                                            "before_count": 0, "after_count": 1}]}}}
        if status == "different":
            lr.update(counterexample_dir=f"counterexamples/P{i}/java", first_diff="[stdout] first difference")
        progs.append({"name": f"P{i}", "source": f"/src/P{i}.cob", "status": status, "langs": {"java": lr},
                      "coverage": {"line_percent": 87.5, "lines_covered": 7}, "notes": [], "seconds": 2.0})
    totals = {s.replace("-", "_"): 1 for s in pipeline.STATUS_ORDER}
    totals.update(programs=len(progs), cases_compared=10, sast_introduced=len(progs), sast_not_checked=0,
                  cobol_line_coverage_mean=87.5, wall_seconds=3.0)
    detail = {"target": "/src", "translator": "rule", "ok": False, "totals": totals, "programs": progs,
              "config": {"strategies": ["random"], "budget": 5, "seed": 0, "malformed_rate": 0.0}}
    res = pipeline.build_result(detail, str(tmp_path))
    assert res.ok is False and res.plugin == "migrate"
    non_verified = [f for f in res.findings if "SAST" not in f.id]
    assert len(non_verified) == len(pipeline.STATUS_ORDER) - 1
    introduced = [f for f in res.findings if "SAST-INTRODUCED" in f.id]
    assert len(introduced) == len(progs) and all(f.severity == "high" for f in introduced)
    assert not any("SAST-CARRIED" in f.id for f in res.findings)
    res.save(str(tmp_path))
    (loaded,) = load_results(str(tmp_path))
    assert loaded.to_dict() == res.to_dict()
    html = open(write_report(str(tmp_path)), encoding="utf-8").read()
    for status in pipeline.STATUS_ORDER:
        assert status in html
    assert "<b>msg" not in html and "<script>" not in html and "&lt;b&gt;msg verified" in html
    assert 'href="migrated/P0/java"' in html and NOT_A_PROOF in html


def test_ok_requires_all_verified_and_no_introduced_sast(monkeypatch):
    def fake(status, introduced):
        def _mp(prog, cfg, tr):
            return {"name": prog.name, "source": prog.source, "status": status, "seconds": 0.0, "notes": [],
                    "coverage": None, "langs": {"java": {"status": status, "compared": 3, "sast": {
                        "introduced": introduced, "decidable": True}}}}
        return _mp
    progs = [pipeline.Program("A", "/a.cob"), pipeline.Program("B", "/b.cob")]
    for status, introduced, want in (("verified", 0, True), ("verified", 1, False), ("different", 0, False),
                                     ("no-reference", 0, False), ("not-compared", 0, False)):
        monkeypatch.setattr(pipeline, "migrate_program", fake(status, introduced))
        d = pipeline.run_pipeline(progs, pipeline.Config(jobs=1), translators.RuleTranslator())
        assert d["ok"] is want, (status, introduced)
        assert d["totals"]["cases_compared"] == 6


def test_internal_error_in_one_program_is_contained(monkeypatch):
    real = pipeline.migrate_program

    def flaky(prog, cfg, tr):
        if prog.name == "BOOM":
            raise RuntimeError("kaboom")
        return {"name": prog.name, "source": prog.source, "status": "verified", "seconds": 0.0, "notes": [],
                "coverage": None, "langs": {"java": {"status": "verified", "compared": 1, "sast": None}}}
    monkeypatch.setattr(pipeline, "migrate_program", flaky)
    d = pipeline.run_pipeline([pipeline.Program("OK1", "/a.cob"), pipeline.Program("BOOM", "/b.cob"),
                               pipeline.Program("OK2", "/c.cob")], pipeline.Config(jobs=2),
                              translators.RuleTranslator())
    assert [p["status"] for p in d["programs"]] == ["verified", "internal-error", "verified"]
    assert d["ok"] is False and "kaboom" in d["programs"][1]["notes"][0]
    res = pipeline.build_result({**d, "config": pipeline.Config().to_dict()}, ".")
    assert any(f.severity == "high" and "BOOM" in f.title for f in res.findings)
    assert real is not flaky
