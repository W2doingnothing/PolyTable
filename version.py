"""Desktop title, HTTP metadata and the Windows build share one version."""
from pathlib import Path
import re
import sys

FILE = Path(__file__).with_name("VERSION")
VERSION = FILE.read_text(encoding="ascii").strip()
if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", VERSION):
    raise ValueError("Invalid VERSION")
NAME = "围谈 · TableChorus"

if __name__ == "__main__":
    if sys.argv[1:] == ["--bump"]:
        prefix, patch = VERSION.rsplit(".", 1)
        version = f"{prefix}.{int(patch)+1}"
        FILE.write_text(version+"\n", encoding="ascii")
        print(version)
    else:
        print(VERSION)
