"""Stand-in for a user's translator command (tests only; no network, no AI).

    fake_translator.py copy   PREPARED            SRC OUT LANG [FEEDBACK]
    fake_translator.py repair WRONG RIGHT         SRC OUT LANG [FEEDBACK]
    fake_translator.py fail   -                   SRC OUT LANG

copy:   copies PREPARED/<lang>/ into OUT.
repair: copies WRONG/<lang>/ on the first call and RIGHT/<lang>/ once a feedback file with
        counterexamples is given (what a real "ask the AI to fix it" script would do).
"""
import os
import shutil
import sys


def copy(src_dir, out):
    os.makedirs(out, exist_ok=True)
    for n in os.listdir(src_dir):
        shutil.copy(os.path.join(src_dir, n), os.path.join(out, n))


def main(argv):
    mode = argv[1]
    if mode == "fail":
        print("translator exploded on purpose")
        return 3
    if mode == "copy":
        prepared, (src, out, lang), rest = argv[2], argv[3:6], argv[6:]
        assert os.path.isfile(src), src
        copy(os.path.join(prepared, lang), out)
        return 0
    wrong, right, (src, out, lang), rest = argv[2], argv[3], argv[4:7], argv[7:]
    feedback = rest[0] if rest else ""
    with open(os.path.join(os.path.dirname(out.rstrip("/")), "calls.log"), "a") as log:
        log.write(f"{lang} feedback={'yes' if feedback else 'no'}\n")
    if feedback:
        text = open(feedback, encoding="utf-8").read()
        assert "counterexample 1" in text and "### expected: stdout" in text, text[:300]
        copy(os.path.join(right, lang), out)
    else:
        copy(os.path.join(wrong, lang), out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
