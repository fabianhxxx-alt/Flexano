"""python -m flexano  →  derselbe Befehl wie `flexano` (siehe flexano/cli.py)."""
import os
import subprocess
import sys

if __name__ == "__main__":
    # Windows: Dateien immer als UTF-8 lesen/schreiben (sonst werden Umlaute zerstört)
    if sys.platform == "win32" and not sys.flags.utf8_mode:
        raise SystemExit(subprocess.call([sys.executable, "-X", "utf8", "-m", "flexano", *sys.argv[1:]],
                                         env={**os.environ, "PYTHONUTF8": "1"}))
    from .cli import main
    main()
