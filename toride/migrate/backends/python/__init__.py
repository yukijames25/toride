"""COBOL -> Python back end. See docs/BACKEND_PYTHON.md."""
from .gen import generate, translate_file

__all__ = ["generate", "translate_file"]
