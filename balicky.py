# -*- coding: utf-8 -*-
"""Vyrobí deb, rpm nebo balíček pro Arch/Manjaro jen s Pythonem – bez dpkg, rpmbuild, makepkg a zstd. Volá package_linux.sh.

  python3 balicky.py deb  <strom souborů> <control>  <výstup.deb>
  python3 balicky.py rpm  <strom souborů> <verze-vydání> <výstup.rpm>
  python3 balicky.py arch <strom souborů> <.PKGINFO> <výstup bez přípony .zst/.xz>
"""
import gzip
import hashlib
import io
import lzma
import struct
import sys
import tarfile
import time
from pathlib import Path


def add(tar, name, data=None, mode=0o644):
    ti = tarfile.TarInfo(name)
    ti.mtime, ti.uname, ti.gname = int(time.time()), "root", "root"
    if data is None:
        ti.type, ti.mode = tarfile.DIRTYPE, 0o755
        tar.addfile(ti)
    else:
        ti.size, ti.mode = len(data), mode
        tar.addfile(ti, io.BytesIO(data))


def tree(root):
    """[(cesta, obsah nebo None u složky, práva)]"""
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        yield (rel, None, 0o755) if p.is_dir() else (rel, p.read_bytes(), 0o755 if rel.startswith("usr/bin/") else 0o644)


def make_tar(entries):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as t:
        for e in entries:
            add(t, *e)
    return buf.getvalue()


def deb(root, control, out):
    files = list(tree(root))
    size = sum(len(d) for _, d, _ in files if d is not None) // 1024 + 1
    ctl = control.read_text(encoding="utf-8").rstrip("\n")
    head, desc = ctl.split("\nDescription:", 1)
    ctl = f"{head}\nInstalled-Size: {size}\nDescription:{desc}\n"
    md5 = "".join(f"{hashlib.md5(d).hexdigest()}  {n}\n" for n, d, _ in files if d is not None)
    parts = [("debian-binary", b"2.0\n"),
             ("control.tar.gz", gzip.compress(make_tar([("./", None, 0o755), ("./control", ctl.encode(), 0o644), ("./md5sums", md5.encode(), 0o644)]))),
             ("data.tar.gz", gzip.compress(make_tar([("./", None, 0o755)] + [("./" + n, d, m) for n, d, m in files]), 6))]
    with open(out, "wb") as f:
        f.write(b"!<arch>\n")
        for name, data in parts:
            f.write(f"{name:<16}{int(time.time()):<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n".encode())
            f.write(data + (b"\n" if len(data) % 2 else b""))
    return out


def arch(root, pkginfo, out):
    raw = make_tar([(".PKGINFO", pkginfo.read_bytes(), 0o644)] + list(tree(root)))
    try:
        from compression import zstd  # Python 3.14+ (Fedora 43 a novější)
        data, ext = zstd.compress(raw, 15), ".zst"
    except ImportError:
        try:
            import zstandard
            data, ext = zstandard.ZstdCompressor(level=15).compress(raw), ".zst"
        except ImportError:
            data, ext = lzma.compress(raw, preset=3), ".xz"  # pacman umí i .xz
    out = out.with_name(out.name + ext)
    out.write_bytes(data)
    return out


# ---------------------------------------------------------------- RPM (formát v4: lead, podpisová hlavička, hlavička, cpio.gz)
I16, I32, STR, BIN, STRS, I18N = 3, 4, 6, 7, 8, 9


def rpm_header(region, tags):
    """tags = {číslo: (typ, hodnota)} -> binární hlavička s neměnnou oblastí (region 62 = podpisy, 63 = hlavička)."""
    index, store = b"", b""
    for tag in sorted(tags):
        typ, val = tags[tag]
        if typ in (I16, I32):
            val = val if isinstance(val, list) else [val]
            size = 2 if typ == I16 else 4
            store += b"\0" * (-len(store) % size)
            data, cnt = struct.pack(f">{len(val)}{'H' if typ == I16 else 'I'}", *val), len(val)
        elif typ == BIN:
            data, cnt = val, len(val)
        else:
            val = val if isinstance(val, list) else [val]
            data, cnt = b"".join(v.encode() + b"\0" for v in val), len(val)
        index += struct.pack(">IIII", tag, typ, len(store), cnt)
        store += data
    n = len(tags) + 1
    index = struct.pack(">IIII", region, BIN, len(store), 16) + index
    store += struct.pack(">IIiI", region, BIN, -n * 16, 16)
    return b"\x8e\xad\xe8\x01\0\0\0\0" + struct.pack(">II", n, len(store)) + index + store


def cpio(files, now):
    out = bytearray()

    def entry(name, data, mode, ino):
        nm = name.encode() + b"\0"
        f = (ino, mode, 0, 0, 1, now if ino else 0, len(data), 0, 0, 0, 0, len(nm), 0)
        out.extend(b"070701" + "".join(f"{v:08x}" for v in f).encode() + nm)
        out.extend(b"\0" * (-len(out) % 4))
        out.extend(data)
        out.extend(b"\0" * (-len(out) % 4))
    for i, (n, d, m) in enumerate(files, 1):
        entry("./" + n, d, 0o100000 | m, i)
    entry("TRAILER!!!", b"", 0, 0)
    return bytes(out)


def rpm(root, verrel, out):
    version, release = str(verrel).split("-", 1)
    now = int(time.time())
    files = [(n, d, m) for n, d, m in tree(root) if d is not None]
    n = len(files)
    raw = cpio(files, now)
    payload = gzip.compress(raw, 6)
    dirs = sorted({"/" + f[0].rsplit("/", 1)[0] + "/" for f in files})
    lib = 0x100000A  # rpmlib(...) <=
    h = rpm_header(63, {
        100: (STRS, "C"), 1000: (STR, "rozpocet"), 1001: (STR, version), 1002: (STR, release),
        1004: (I18N, "Rozpocet - sprava prijmu a vydaju"),
        1005: (I18N, "Rozpocet - sprava prijmu a vydaju (roky, mesice, kategorie, PDF export, zalohy).\nDatabaze se uklada do ~/.local/share/rozpocet."),
        1006: (I32, now), 1007: (STR, "localhost"), 1009: (I32, sum(len(f[1]) for f in files)), 1014: (STR, "Proprietary"),
        1015: (STR, "Marek Chromy"), 1016: (I18N, "Unspecified"), 1020: (STR, "https://github.com/krovak1/rozpocet"),
        1021: (STR, "linux"), 1022: (STR, "x86_64"),
        1028: (I32, [len(f[1]) for f in files]), 1030: (I16, [0o100000 | f[2] for f in files]), 1033: (I16, [0] * n),
        1034: (I32, [now] * n), 1035: (STRS, [hashlib.sha256(f[1]).hexdigest() for f in files]), 1036: (STRS, [""] * n),
        1037: (I32, [0] * n), 1039: (STRS, ["root"] * n), 1040: (STRS, ["root"] * n),
        1044: (STR, f"rozpocet-{version}-{release}.src.rpm"), 1045: (I32, [0xFFFFFFFF] * n),
        1047: (STRS, ["rozpocet"]), 1112: (I32, [8]), 1113: (STRS, [f"{version}-{release}"]),
        1048: (I32, [lib] * 3), 1050: (STRS, ["3.0.4-1", "4.6.0-1", "4.0-1"]),
        1049: (STRS, ["rpmlib(CompressedFileNames)", "rpmlib(FileDigests)", "rpmlib(PayloadFilesHavePrefix)"]),
        1064: (STR, "4.18.0"), 1095: (I32, [1] * n), 1096: (I32, list(range(1, n + 1))), 1097: (STRS, [""] * n),
        1116: (I32, [dirs.index("/" + f[0].rsplit("/", 1)[0] + "/") for f in files]),
        1117: (STRS, [f[0].rsplit("/", 1)[1] for f in files]), 1118: (STRS, dirs),
        1124: (STR, "cpio"), 1125: (STR, "gzip"), 1126: (STR, "6"), 5011: (I32, 8),
        5092: (STRS, [hashlib.sha256(payload).hexdigest()]), 5093: (I32, 8)})
    sig = rpm_header(62, {
        269: (STR, hashlib.sha1(h).hexdigest()), 273: (STR, hashlib.sha256(h).hexdigest()),
        1000: (I32, len(h) + len(payload)), 1004: (BIN, hashlib.md5(h + payload).digest()), 1007: (I32, len(raw))})
    lead = struct.pack(">4sBBHH66sHH16s", b"\xed\xab\xee\xdb", 3, 0, 0, 1, f"rozpocet-{version}-{release}".encode()[:65], 1, 5, b"")
    out.write_bytes(lead + sig + b"\0" * (-len(sig) % 8) + h + payload)
    return out


if __name__ == "__main__":
    kind, root_, meta, out_ = sys.argv[1], *map(Path, sys.argv[2:5])
    print({"deb": deb, "rpm": rpm, "arch": arch}[kind](root_, meta, out_))
