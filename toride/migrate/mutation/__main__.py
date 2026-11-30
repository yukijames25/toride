"""python -m toride.migrate.mutation list FILE.cob [--json] [--rt] [--select K [--seed N]]
   python -m toride.migrate.mutation materialize FILE.cob MUTANT_ID -o DIR [--lang python|java]

Exit codes: 0 ok, 1 parse error / unknown mutant, 2 unsupported (source or stillborn mutant).
"""
from __future__ import annotations

import argparse
import json
import sys

from toride.migrate.cobol import CobolError, UnsupportedFeature, parse_file

from .core import DEFAULT_SEED, enumerate_mutants, materialize, select_mutants


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m toride.migrate.mutation",
                                 description="Inject one semantic difference into a migrated COBOL program.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list", help="list the mutants of a program")
    ls.add_argument("source")
    ls.add_argument("--json", action="store_true")
    ls.add_argument("--rt", action="store_true", help="also list RT- (run-time, Python only) mutants")
    ls.add_argument("--select", type=int, metavar="K", help="only the K mutants chosen by the protocol's rule")
    ls.add_argument("--seed", type=int, default=DEFAULT_SEED)
    mt = sub.add_parser("materialize", help="generate the mutated target program")
    mt.add_argument("source")
    mt.add_argument("mutant_id")
    mt.add_argument("-o", "--out-dir", required=True)
    mt.add_argument("--lang", choices=("python", "java"), default="python")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            ms = enumerate_mutants(parse_file(a.source), include_rt=a.rt)
            if a.select is not None:
                ms = select_mutants(ms, a.select, a.seed)
            if a.json:
                json.dump([m.to_dict() for m in ms], sys.stdout, indent=1)
                sys.stdout.write("\n")
            else:
                for m in ms:
                    print("%-24s %s" % (m.id, m.description))
                print("%d mutants" % len(ms), file=sys.stderr)
            return 0
        print(materialize(a.source, a.mutant_id, a.out_dir, a.lang))
        return 0
    except UnsupportedFeature as e:
        print("%s: %s" % (a.source, e), file=sys.stderr)
        return 2
    except (CobolError, KeyError, ValueError) as e:
        print("%s: %s" % (a.source, e), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
