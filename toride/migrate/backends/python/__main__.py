"""CLI: python -m toride.migrate.backends.python file.cob -o out_dir"""
import argparse
import sys

from toride.migrate.cobol.errors import CobolError, UnsupportedFeature

from .gen import translate_file


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m toride.migrate.backends.python",
                                 description="Translate one COBOL program to Python.")
    ap.add_argument("source", help="COBOL source file (fixed format)")
    ap.add_argument("-o", "--out-dir", default=".", help="directory for NAME.py and toride_rt.py")
    args = ap.parse_args(argv)
    try:
        path = translate_file(args.source, args.out_dir)
    except UnsupportedFeature as e:
        print("unsupported: %s" % e, file=sys.stderr)
        return 2
    except CobolError as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
