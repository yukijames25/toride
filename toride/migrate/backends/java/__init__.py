"""Rule-based COBOL -> Java back end (see docs/BACKEND_JAVA.md)."""
from .gen import generate, translate_file

__all__ = ["generate", "translate_file"]
