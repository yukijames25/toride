"""Run the practice app: python -m toride.attack.practice_app [--fixed] [--port N]."""
from __future__ import annotations

import argparse

from toride.attack.practice_app import serve


def main() -> None:
    ap = argparse.ArgumentParser(prog="toride.attack.practice_app",
                                 description="わざと穴を開けた練習用 Web アプリ（127.0.0.1 限定）")
    ap.add_argument("--fixed", action="store_true", help="全ての穴を塞いだ版で起動")
    ap.add_argument("--port", type=int, default=8000, help="待受ポート（既定 8000）")
    args = ap.parse_args()
    serve(fixed=args.fixed, port=args.port)


if __name__ == "__main__":
    main()
