"""Verify checksums, archive contents and source fidelity of downloaded release files."""

from __future__ import annotations

import hashlib
import re
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify(folder: Path) -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    stem = "policy_scope-" + version
    wheel = stem + "-py3-none-any.whl"
    source = stem + ".tar.gz"
    traces = {"airline.json", "airline.html", "decisions.html"}
    expected = {wheel, source, *traces}
    seen = set()
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9._-]+)", line)
        if not match or match[2] not in expected or match[2] in seen:
            raise ValueError("unexpected or repeated release entry")
        name = match[2]
        body = (folder / name).read_bytes()
        if hashlib.sha256(body).hexdigest() != match[1]:
            raise ValueError(f"checksum mismatch for {name}")
        if name in traces and body != (ROOT / "traces" / name).read_bytes():
            raise ValueError(f"checked-in trace differs for {name}")
        seen.add(name)
    if seen != expected:
        raise ValueError("missing release asset")
    package = ROOT / "src" / "policy_scope"
    files = {
        p.relative_to(ROOT / "src").as_posix(): p.read_bytes()
        for p in package.iterdir()
        if p.is_file() and (p.suffix == ".py" or p.name in {"viewer.html", "py.typed"})
    }
    with zipfile.ZipFile(folder / wheel) as archive:
        if len(set(archive.namelist())) != len(archive.namelist()) or archive.testzip() is not None:
            raise ValueError("invalid wheel structure")
        found = {n for n in archive.namelist() if not n.startswith(stem + ".dist-info/")}
        if found != set(files):
            raise ValueError("wheel package members differ from the tagged sources")
        for path, body in files.items():
            if archive.read(path) != body:
                raise ValueError(f"wheel differs at {path}")
    with tarfile.open(folder / source, "r:gz") as archive:
        sources = {stem + "/src/" + n: body for n, body in files.items()}
        sources.update({stem + "/traces/" + name: (folder / name).read_bytes() for name in traces})
        for member in archive.getmembers():
            if member.isdir():
                continue
            rel = Path(member.name)
            if not member.isfile() or ".." in rel.parts or rel.parts[0] != stem:
                raise ValueError("unexpected source archive member")
            if member.name in sources:
                content = archive.extractfile(member)
                if content is None or content.read() != sources.pop(member.name):
                    raise ValueError(f"source archive differs at {member.name}")
        if sources:
            raise ValueError("source archive incomplete")
    print(
        f"Verified {len(seen)} checksums, both archives, all library files and three public traces."
    )


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
