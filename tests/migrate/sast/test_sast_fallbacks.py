"""The stdlib fallback engines (ast for Python, regex for Java) on their own."""
import textwrap

import pytest

from toride.migrate.sast import java_checks, python_checks


def py(code: str):
    return [(f.rule_id, f.cwe, f.severity) for f in python_checks.scan_source(textwrap.dedent(code), "m.py")]


def py_ids(code: str):
    return [r for r, _, _ in py(code)]


def java(body: str, members: str = ""):
    src = ("import java.io.*;\nimport java.nio.file.*;\npublic class Main {\n" + textwrap.dedent(members)
           + "    static int run(InputStream stdin, PrintStream stdout, Path workDir) throws Exception {\n"
           + "        BufferedReader in = new BufferedReader(new InputStreamReader(stdin));\n"
           + textwrap.indent(textwrap.dedent(body), "        ") + "\n        return 0;\n    }\n}\n")
    return [(f.rule_id, f.cwe, f.severity) for f in java_checks.scan_source(src, "Main.java")]


def java_ids(body: str, members: str = ""):
    return [r for r, _, _ in java(body, members)]


@pytest.mark.parametrize("module", [python_checks, java_checks])
def test_rule_metadata(module):
    for rid, rule in module.RULES.items():
        assert rid == rule.id and rule.cwe.startswith("CWE-") and rule.rationale
        assert rule.severity in ("info", "low", "medium", "high")
    assert {r.cwe for r in module.RULES.values()} >= {
        "CWE-78", "CWE-95", "CWE-89", "CWE-22", "CWE-502", "CWE-327", "CWE-330", "CWE-798", "CWE-611",
        "CWE-377", "CWE-532", "CWE-1339"}
    assert all(r.severity == "info" for r in module.RULES.values() if r.cwe == "CWE-1339")


# ================================ Python ==========================================================
def test_py_command_injection():
    assert py("import os\ndef f(x):\n    os.system('ls ' + x)\n") == [("PY-CMD-001", "CWE-78", "high")]
    assert py("import os\nos.system('date')\n") == [("PY-CMD-002", "CWE-78", "low")]
    assert py_ids("import subprocess\ndef f(x):\n    subprocess.run(f'ls {x}', shell=True)\n") == ["PY-CMD-001"]
    assert py_ids("import subprocess as sp\ndef f(x):\n    sp.Popen(x, shell=True)\n") == ["PY-CMD-001"]
    assert py_ids("from subprocess import check_output\ndef f(x):\n    check_output(x, shell=True)\n") == ["PY-CMD-001"]
    assert py_ids("from os import system as s\ndef f(x):\n    s(x)\n") == ["PY-CMD-001"]
    # no shell: argument vector, not a command line
    assert py_ids("import subprocess\ndef f(x):\n    subprocess.run(['ls', x])\n") == []
    assert py_ids("import subprocess\ndef f(x):\n    subprocess.run(['ls', x], shell=False)\n") == []


def test_py_eval_exec():
    assert py("def f(x):\n    return eval(x)\n") == [("PY-EVAL-001", "CWE-95", "high")]
    assert py_ids("def f(x):\n    exec('a = ' + x)\n") == ["PY-EVAL-001"]
    assert py_ids("x = eval('1 + 2')\n") == []
    assert py_ids("import ast\ndef f(x):\n    return ast.literal_eval(x)\n") == []


def test_py_sql_string_building():
    assert py("def f(c, n):\n    c.execute(f\"SELECT * FROM t WHERE n = '{n}'\")\n") == [("PY-SQL-001", "CWE-89", "high")]
    assert py_ids("def f(c, n):\n    q = 'DELETE FROM t WHERE n = ' + n\n    c.execute(q)\n") == ["PY-SQL-001"]
    assert py_ids("def f(c, n):\n    c.execute('UPDATE t SET a = %s' % n)\n") == ["PY-SQL-001"]
    assert py_ids("def f(c, n):\n    c.execute('INSERT INTO t VALUES ({})'.format(n))\n") == ["PY-SQL-001"]
    # parameterised query / constant text / non-SQL formatting
    assert py_ids("def f(c, n):\n    c.execute('SELECT * FROM t WHERE n = ?', (n,))\n") == []
    assert py_ids("def f(c):\n    c.execute('SELECT * ' + 'FROM t')\n") == []
    assert py_ids("def f(n):\n    return 'hello %s' % n\n") == []


def test_py_path_from_input():
    assert py("""
        import os
        def run(stdin, stdout, workdir):
            name = stdin.readline().decode().strip()
            path = os.path.join(workdir, name)
            with open(path, "rb") as fh:
                return fh.read()
    """) == [("PY-PATH-001", "CWE-22", "medium")]
    assert py_ids("import sys\nopen(sys.argv[1])\n") == ["PY-PATH-001"]
    assert py_ids("name = input()\nfh = open('data/' + name)\n") == ["PY-PATH-001"]
    assert py_ids("import os\nos.remove(input())\n") == ["PY-PATH-001"]


def test_py_path_not_from_input_or_normalised():
    assert py_ids("""
        import os
        def run(stdin, stdout, workdir):
            name = stdin.readline().decode().strip()
            with open(os.path.join(workdir, "INPUT.DAT"), "rb") as fh:
                return fh.read() + name.encode()
    """) == []
    assert py_ids("""
        import os
        def run(stdin, stdout, workdir):
            name = os.path.basename(stdin.readline().decode().strip())
            return open(os.path.join(workdir, name), "rb")
    """) == []
    assert py_ids("""
        import os
        def run(stdin, stdout, workdir):
            name = stdin.readline().decode().strip()
            full = os.path.realpath(os.path.join(workdir, name))
            if os.path.commonpath([full, os.path.realpath(workdir)]) != os.path.realpath(workdir):
                return None
            return open(full, "rb")
    """) == []
    # taint does not leak between functions
    assert py_ids("def a():\n    name = input()\n    return name\ndef b(name):\n    return open(name)\n") == []


def test_py_deserialization():
    assert py("import pickle\ndef f(fh):\n    return pickle.load(fh)\n") == [("PY-DESER-001", "CWE-502", "medium")]
    assert py_ids("import marshal\ndef f(b):\n    return marshal.loads(b)\n") == ["PY-DESER-001"]
    assert py_ids("import yaml\ndef f(b):\n    return yaml.load(b)\n") == ["PY-DESER-001"]
    assert py_ids("import yaml\ndef f(b):\n    return yaml.load(b, Loader=yaml.SafeLoader)\n") == []
    assert py_ids("import json\ndef f(b):\n    return json.loads(b)\n") == []
    assert py_ids("import pickle\ndef f(o, fh):\n    pickle.dump(o, fh)\n") == []


def test_py_weak_hash_and_random():
    assert py("import hashlib\nh = hashlib.md5(b'x')\n") == [("PY-HASH-001", "CWE-327", "medium")]
    assert py_ids("import hashlib\nh = hashlib.new('sha1', b'x')\n") == ["PY-HASH-001"]
    assert py_ids("import hashlib\nh = hashlib.sha256(b'x')\n") == []
    assert py_ids("import hashlib\nh = hashlib.md5(b'x', usedforsecurity=False)\n") == []
    assert py("import random\nsession_token = random.getrandbits(64)\n") == [("PY-RAND-001", "CWE-330", "medium")]
    assert py_ids("import random\ndice = random.randint(1, 6)\n") == []
    assert py_ids("import secrets\nsession_token = secrets.token_hex(16)\n") == []


def test_py_hardcoded_credentials():
    assert py('db_password = "EXAMPLE-NOT-A-SECRET"\n') == [("PY-CRED-001", "CWE-798", "medium")]
    assert py_ids('class C:\n    API_KEY = "EXAMPLE-NOT-A-SECRET"\n') == ["PY-CRED-001"]
    assert py_ids('cfg = {}\ncfg["WS-PASSWORD"] = "EXAMPLE-NOT-A-SECRET"\n') == ["PY-CRED-001"]
    assert py_ids('def f(c):\n    c.login(user="u", password="EXAMPLE-NOT-A-SECRET")\n') == ["PY-CRED-001"]
    assert py_ids('def f(pw, password="EXAMPLE-NOT-A-SECRET"):\n    pass\n') == ["PY-CRED-001"]
    assert py_ids('def f(password):\n    return password == "EXAMPLE-NOT-A-SECRET"\n') == ["PY-CRED-001"]
    found = python_checks.scan_source('db_password = "EXAMPLE-NOT-A-SECRET"\n', "m.py")
    assert "EXAMPLE" not in found[0].snippet
    # placeholders, non-secret names, values read at run time
    assert py_ids('password = ""\npasswd = " " * 8\ntoken = "        "\n') == []
    assert py_ids('record_key = "ABCDEFGH"\nsort_key = "name"\ntitle = "password report"\n') == []
    assert py_ids('import os\npassword = os.environ["APP_PASSWORD"]\n') == []


def test_py_xml_and_tempfile():
    assert py("import xml.etree.ElementTree as ET\ndef f(p):\n    return ET.parse(p)\n") == [("PY-XXE-001", "CWE-611", "medium")]
    assert py_ids("from xml.dom import minidom\ndef f(s):\n    return minidom.parseString(s)\n") == ["PY-XXE-001"]
    assert py_ids("import defusedxml.ElementTree as ET\ndef f(p):\n    return ET.parse(p)\n") == []
    assert py("import tempfile\nname = tempfile.mktemp()\n") == [("PY-TMP-001", "CWE-377", "medium")]
    assert py("fh = open('/tmp/toride.work', 'w')\n") == [("PY-TMP-002", "CWE-377", "low")]
    assert py_ids("import tempfile\nfh = tempfile.NamedTemporaryFile()\n") == []


def test_py_sensitive_logging():
    assert py("def f(password):\n    print('pw', password)\n") == [("PY-LOG-001", "CWE-532", "medium")]
    assert py_ids("import logging\ndef f(u):\n    logging.info('token=%s', u.api_token)\n") == ["PY-LOG-001"]
    assert py_ids("def run(stdin, stdout, workdir, st):\n    stdout.write(st['WS-PASSWORD'])\n") == ["PY-LOG-001"]
    assert py_ids("def run(stdout, rt):\n    stdout.write(rt.get('WS-DB-PASSWORD'))\n") == ["PY-LOG-001"]
    # a label that merely contains the word, and writing to an ordinary file object
    assert py_ids("def f(user):\n    print('password accepted for', user)\n") == []
    assert py_ids("def f(fh, record):\n    fh.write(record)\n") == []


def test_py_float_money_is_info():
    assert py("def f(x):\n    balance = float(x) * 1.05\n    return balance\n") == [("PY-FLOAT-001", "CWE-1339", "info")]
    assert py_ids("from decimal import Decimal\ndef f(x):\n    balance = Decimal(x) * Decimal('1.05')\n") == []
    assert py_ids("def f(x):\n    ratio = float(x) * 1.05\n") == []


def test_py_syntax_error_is_raised_not_swallowed():
    with pytest.raises(SyntaxError):
        python_checks.scan_source("def f(:\n", "bad.py")


def test_py_findings_carry_engine_file_line_snippet():
    found = python_checks.scan_source("import os\n\ndef f(x):\n    os.system(\n        'ls ' + x)\n", "m.py")
    assert [(f.tool, f.file, f.line, f.end_line, f.category) for f in found] == [
        ("toride-python", "m.py", 4, 5, "command-injection")]
    assert found[0].snippet == "os.system("


# ================================ Java ============================================================
def test_java_command_injection():
    assert java('String n = in.readLine();\nRuntime.getRuntime().exec("ls " + n);') == [("JAVA-CMD-001", "CWE-78", "high")]
    assert java('Runtime.getRuntime().exec("date");') == [("JAVA-CMD-002", "CWE-78", "low")]
    assert java_ids('String n = in.readLine();\nnew ProcessBuilder("sh", "-c", n).start();') == ["JAVA-CMD-001"]
    assert java_ids('String n = in.readLine();\nnew ProcessBuilder("sh", "-c", "echo " + n).start();') == ["JAVA-CMD-001"]
    assert java('String[] cmd = buildCommand();\nRuntime.getRuntime().exec(cmd);') == [("JAVA-CMD-001", "CWE-78", "medium")]
    assert java_ids('// Runtime.getRuntime().exec("ls " + n);\n/* new ProcessBuilder(n) */\nint x = 1;') == []
    assert java_ids('String s = "Runtime.getRuntime().exec(x + y)";') == []      # code-shaped text in a literal


def test_java_sql_string_building():
    assert java('String n = in.readLine();\nString q = "SELECT * FROM T WHERE N = \'" + n + "\'";') == [
        ("JAVA-SQL-001", "CWE-89", "high")]
    assert java_ids('String q = String.format("DELETE FROM T WHERE N = %s", in.readLine());') == ["JAVA-SQL-001"]
    assert java_ids('StringBuilder sb = new StringBuilder();\nsb.append("UPDATE T SET A = ").append(in.readLine());') == ["JAVA-SQL-001"]
    assert java_ids('String q = "SELECT * FROM T WHERE N = ?";') == []
    assert java_ids('String q = "SELECT * " + "FROM T";') == []


def test_java_path_from_input():
    assert java('String n = in.readLine();\nPath p = workDir.resolve(n);') == [("JAVA-PATH-001", "CWE-22", "medium")]
    assert java_ids('String n = in.readLine().trim();\nString f = "DATA-" + n;\nnew FileInputStream(f);') == ["JAVA-PATH-001"]
    assert java_ids('new File(in.readLine());') == ["JAVA-PATH-001"]
    assert java_ids('String n = in.readLine();\nPath p = workDir.resolve("INPUT.DAT");') == []
    assert java_ids('int n = Integer.parseInt(in.readLine());\nPath p = workDir.resolve("F" + n);') == []
    assert java_ids(
        'String n = in.readLine();\nPath p = workDir.resolve(n).normalize();\n'
        'if (!p.startsWith(workDir)) { return 8; }') == []


def test_java_deserialization_hash_random_xml_tmp():
    assert java('ObjectInputStream o = new ObjectInputStream(stdin);\nObject r = o.readObject();') == [
        ("JAVA-DESER-001", "CWE-502", "medium")]
    assert java('java.security.MessageDigest.getInstance("MD5");') == [("JAVA-HASH-001", "CWE-327", "medium")]
    assert java_ids('javax.crypto.Cipher.getInstance("AES/ECB/PKCS5Padding");') == ["JAVA-HASH-001"]
    assert java_ids('java.security.MessageDigest.getInstance("SHA-256");') == []
    assert java('long sessionToken = new java.util.Random().nextLong();') == [("JAVA-RAND-001", "CWE-330", "medium")]
    assert java_ids('int dice = new java.util.Random().nextInt(6);') == []
    assert java('javax.xml.parsers.DocumentBuilderFactory f = javax.xml.parsers.DocumentBuilderFactory.newInstance();') == [
        ("JAVA-XXE-001", "CWE-611", "medium")]
    assert java_ids(
        'javax.xml.parsers.DocumentBuilderFactory f = javax.xml.parsers.DocumentBuilderFactory.newInstance();\n'
        'f.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);') == []
    assert java('File t = File.createTempFile("a", "b");') == [("JAVA-TMP-001", "CWE-377", "low")]


def test_java_hardcoded_credentials_and_logging():
    members = '    private static final String DB_PASSWORD = "EXAMPLE-NOT-A-SECRET";\n'
    assert java("int x = 1;", members) == [("JAVA-CRED-001", "CWE-798", "medium")]
    assert java_ids('String apiKey = "EXAMPLE-NOT-A-SECRET";') == ["JAVA-CRED-001"]
    assert java_ids('String pw = in.readLine();\nif ("EXAMPLE-NOT-A-SECRET".equals(password)) { }') == ["JAVA-CRED-001"]
    assert java_ids('String password = "";\nString recordKey = "ABCDEFGH";\nString title = "password";') == []
    assert java('String password = in.readLine();\nstdout.println("pw=" + password);') == [("JAVA-LOG-001", "CWE-532", "medium")]
    assert java_ids('String password = in.readLine();\nSystem.err.println(password);') == ["JAVA-LOG-001"]
    assert java_ids('stdout.println("password accepted");') == []
    found = java_checks.scan_source('class A { String dbPassword = "EXAMPLE-NOT-A-SECRET"; }', "A.java")
    assert "EXAMPLE" not in found[0].snippet and found[0].tool == "toride-java"


def test_java_float_money_is_info():
    assert java("double balance = 1.0;") == [("JAVA-FLOAT-001", "CWE-1339", "info")]
    assert java_ids("java.math.BigDecimal balance = java.math.BigDecimal.ONE;\ndouble ratio = 0.5;") == []


def test_java_comment_blanking_keeps_line_numbers():
    src = "class A {\n  /* a\n     b */\n  // c\n  void f(String n) throws Exception {\n    Runtime.getRuntime().exec(\"x\" + n);\n  }\n}\n"
    assert java_checks.blank_comments(src).count("\n") == src.count("\n")
    found = java_checks.scan_source(src, "A.java")
    assert [(f.rule_id, f.line) for f in found] == [("JAVA-CMD-001", 6)]
    assert java_checks.blank_comments('String s = "// not a comment";') == 'String s = "// not a comment";'
