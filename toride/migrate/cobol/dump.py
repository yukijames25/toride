"""``python -m toride.migrate.cobol.dump file.cob`` prints the IR as JSON."""
from __future__ import annotations

import sys

from .errors import CobolError, UnsupportedFeature
from .parser import parse_file


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python -m toride.migrate.cobol.dump FILE.cob", file=sys.stderr)
        return 64
    try:
        prog = parse_file(argv[0])
    except UnsupportedFeature as e:
        print(f"{argv[0]}: {e}", file=sys.stderr)
        return 2
    except CobolError as e:
        print(f"{argv[0]}: parse error: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"{argv[0]}: {e}", file=sys.stderr)
        return 1
    print(prog.to_json())
    return 0


if __name__ == "__main__":
    sys.exit(main())
