"""``python -m toride.migrate.backends.java file.cob -o out_dir``"""
import sys

from .gen import main

if __name__ == "__main__":
    sys.exit(main())
