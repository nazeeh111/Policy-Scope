"""Verify checksums, archive contents and source fidelity of downloaded release files."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import tarfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify(folder: Path) -> str:
    """Compare package contents across builders independently of archive compression."""
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    stem = "policy_scope-" + version
    wheel = stem + "-py3-none-any.whl"
    source = stem + ".tar.gz"
    traces = {"airline.json", "airline.html", "decisions.html"}
    expected = {wheel, source, *traces}
    seen = set()
    contents = []

    def bind(asset, member, body):
        contents.append([asset, member, len(body), hashlib.sha256(body).hexdigest()])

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
        if name in traces:
            bind(name, "", body)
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
        for path in archive.namelist():
            if Path(path).is_absolute() or ".." in Path(path).parts:
                raise ValueError("unexpected wheel member")
            body = archive.read(path)
            bind(wheel, path, body)
            if path in files and files[path] != body:
                raise ValueError(f"wheel differs at {path}")
    with tarfile.open(folder / source, "r:gz") as archive:
        sources = {stem + "/src/" + n: body for n, body in files.items()}
        sources.update({stem + "/traces/" + name: (folder / name).read_bytes() for name in traces})
        members = set()
        for member in archive.getmembers():
            if member.isdir():
                continue
            rel = Path(member.name)
            if not member.isfile() or ".." in rel.parts or rel.parts[0] != stem:
                raise ValueError("unexpected source archive member")
            content = archive.extractfile(member)
            if content is None or member.name in members:
                raise ValueError("missing or duplicate source member")
            members.add(member.name)
            body = content.read()
            bind(source, member.name, body)
            if member.name in sources and sources.pop(member.name) != body:
                raise ValueError(f"source archive differs at {member.name}")
        if sources:
            raise ValueError("source archive incomplete")
    print(
        f"Verified {len(seen)} checksums, both archives, all library files and three public traces."
    )
    encoded = json.dumps(sorted(contents), separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--expected-content")
    args = parser.parse_args()
    digest = verify(args.folder)
    print("Content SHA-256", digest)
    if args.expected_content is not None and digest != args.expected_content:
        raise SystemExit("different release contents")
