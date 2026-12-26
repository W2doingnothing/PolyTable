"""Collect licenses shipped with installed wheels for the portable folder."""
import importlib.metadata as meta
import sys
from pathlib import Path
out=Path("dist/TableChorus/licenses")
out.mkdir(exist_ok=True)
(out/"Python.txt").write_bytes((Path(sys.base_prefix)/"LICENSE.txt").read_bytes())
for d in meta.distributions():
    dest=out/d.name
    for entry in d.files or []:
        if entry.name.lower().startswith(("license","copying","notice","third_party_notices")):
            source=d.locate_file(entry)
            if source.is_file():
                dest.mkdir(exist_ok=True)
                (dest/entry.name).write_bytes(source.read_bytes())
