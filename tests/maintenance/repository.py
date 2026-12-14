"""Offline repository checks. Never print a suspect value or environment data."""

# SPDX-License-Identifier: Apache-2.0
import binascii
import json
import posixpath
import re
import struct
import subprocess
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit


def git(*args):
    return subprocess.check_output(["git", *args])


def safe(data):
    rules = [
        rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----",
        rb"(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{25,}",
        rb"(?<![A-Z])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Z])",
        rb"(?:https?|ssh)://[^/@\s:]+:[^/@\s]+@",
        rb"(?i)(?:Bearer|Basic) [A-Za-z0-9+/_.=-]{24,}",
        rb"(?:/Users/|/home/|[A-Z]:\\Users\\)[\w.-]+[/\\]",
        rb"(?:^|\n)(?:API_KEY|GH_TOKEN|GITHUB_TOKEN|PASSWORD|AWS_SECRET_ACCESS_KEY)=[A-Za-z0-9_+/-]{8,}",
    ]
    return not any(re.search(pattern, data) for pattern in rules)


def png(data):
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    assert 57 <= len(data) <= 1_500_000
    assert data[8:16] == b"\x00\x00\x00\rIHDR"
    width, height = struct.unpack(">II", data[16:24])
    assert 0 < width <= 4096 and 0 < height <= 8192 and width * height <= 10_000_000
    offset = 8
    payload = False
    while offset < len(data):
        assert offset + 12 <= len(data)
        size = struct.unpack(">I", data[offset : offset + 4])[0]
        kind = data[offset + 4 : offset + 8]
        assert kind in {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"sRGB", b"gAMA", b"cHRM", b"pHYs", b"tRNS"}
        assert (kind == b"IHDR") == (offset == 8)
        end = offset + 8 + size
        assert end + 4 <= len(data)
        assert binascii.crc32(data[offset + 4 : end]) == int.from_bytes(data[end : end + 4], "big")
        payload |= kind == b"IDAT" and size > 0
        offset = end + 4
        if kind == b"IEND":
            assert payload and size == 0
            break
    assert kind == b"IEND" and offset == len(data)


@lru_cache(maxsize=None)
def anchors(path):
    # This project's headings use plain ATX form. Ignore shell comments
    # inside examples. Check a section even when its file still exists.
    result = set()
    fence = ""
    for line in Path(path).read_text().splitlines():
        if fence:
            if re.fullmatch(re.escape(fence) + r"\s*", line):
                fence = ""
            continue
        if match := re.match(r"^(`{3,}|~{3,})", line):
            fence = match[1]
            continue
        if heading := re.match(r"^#{1,6}\s+(.+)", line):
            base = re.sub(r"[^\w -]", "", heading[1].strip().lower()).replace(" ", "-")
            slug, count = base, 0
            while slug in result:
                count += 1
                slug = f"{base}-{count}"
            result.add(slug)
    return result


def markdown(name, data, names):
    for link in re.findall(r"!?\[[^\]]*\]\(([^)\s]+)", data):
        url = urlsplit(link)
        if url.scheme:
            assert url.scheme in ("https", "http") and not url.username and not url.password
            continue
        if url.netloc:
            raise SystemExit("Ambiguous repository link in " + name)
        path = name
        if url.path:
            path = posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(url.path)))
        if not (path in names or any(n.startswith(path + "/") for n in names)):
            raise SystemExit("Broken repository link in " + name)
        if url.fragment and path in names and path.endswith(".md"):
            if Path(path).is_symlink() or unquote(url.fragment) not in anchors(path):
                raise SystemExit("Missing repository section in " + name)


def check(name, data, names=None):
    if len(data) > 2_000_000 or not safe(data):
        raise SystemExit("Check for sensitive or oversized material in a repository object")
    if name.endswith(".png"):
        png(data)
        return
    text = data.decode("utf-8")
    assert "\0" not in text
    if name.endswith(".svg"):
        assert not re.search(r"<script|<foreignObject|(?:href|src)\s*=|on[a-z]+\s*=", text, re.I)
    if name.endswith(".md") and names is not None:
        markdown(name, text, names)


def outgoing():
    seen = set()
    revisions = git("rev-list", "HEAD").splitlines()
    for sha in revisions:
        # Include prior names and blobs even when later commits removed them.
        metadata = git("show", "-s", "--format=%B", sha)
        if not safe(metadata):
            raise SystemExit("Review commit message")
        for line in git("ls-tree", "-rz", sha).split(b"\0"):
            if not line:
                continue
            meta, path = line.split(b"\t", 1)
            mode, kind, oid = meta.split()
            if mode not in [b"100644", b"100755"] or kind != b"blob" or not safe(path):
                raise SystemExit("Review repository object kind")
            if oid not in seen:
                check(path.decode(), git("cat-file", "blob", oid))
                seen.add(oid)
    print(len(revisions), "reachable commits and", len(seen), "unique file objects checked")


def audit():
    names = set(git("ls-files", "-z").decode().strip("\0").split("\0"))
    for name in sorted(names):
        path = Path(name)
        assert not path.is_symlink() and not path.is_absolute() and ".." not in path.parts
        assert path.parts[0] not in (".local", "build", "dist", "data", ".env")
        assert path.suffix not in {".pem", ".pfx", ".key", ".sqlite", ".parquet", ".lcr", ".log", ".pyc"}
        check(name, path.read_bytes(), names)
    for link in ("#missing-heading-in-example", "README.md#missing-heading-in-example", "//invalid"):
        try:
            markdown("README.md", f"[example]({link})", names)
        except SystemExit:
            continue
        raise AssertionError("A broken link passed review")
    assert "Apache License" in Path("LICENSE").read_text()
    notice = Path("NOTICE").read_text()
    assert all(token in notice for token in ("CC0-1.0", "Apache-2.0", "CC-BY-4.0"))
    assert Path(".dockerignore").read_text().startswith("**\n")
    for line in Path(".dockerignore").read_text().splitlines():
        assert not line.startswith(("!.git", "!.local", "!data", "!build", "!tests", "!**", "!docs"))
    lock = json.loads(Path("packaging/runtime.lock.json").read_text())
    assert set(lock) == set(json.loads(Path("packaging/runtime.tree.json").read_text()))
    for items in lock.values():
        assert len(items) == 4
        for key, url in items:
            assert re.fullmatch("[a-f0-9]{64}", key)
            parsed = urlsplit(url)
            assert parsed.netloc in ("github.com", "files.pythonhosted.org")
            assert not parsed.query and not parsed.fragment and parsed.scheme == "https"
    for fixture in [
        b"gh" + "p_".encode() + b"x" * 36,
        b"-----BEGIN " + b"PRIVATE KEY-----",
        b"Bearer " + b"z" * 32,
    ]:
        assert not safe(fixture)
    outgoing()


if __name__ == "__main__":
    audit()
