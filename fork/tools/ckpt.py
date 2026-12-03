"""An openEMS state file (tools/checkpoint.cpp): list its parts, or zero the parts whose name has a given text (the
checksums made to fit), for negative controls.  python ckpt.py <file> [zero <text>]"""
import struct
import sys
import zlib


def read(path):
    b = open(path, "rb").read()
    assert b[:8] == b"OEMSCKPT"
    ver, hlen = struct.unpack_from("<II", b, 8)
    p = 16
    header = b[p:p + hlen].decode()
    p += hlen
    (count,) = struct.unpack_from("<I", b, p)
    p += 4
    parts = []
    for _ in range(count):
        (nlen,) = struct.unpack_from("<I", b, p)
        p += 4
        name = b[p:p + nlen].decode()
        p += nlen
        (size,) = struct.unpack_from("<Q", b, p)
        p += 8
        parts.append((name, p, size))
        p += size + 4
    return bytearray(b), header, parts


b, header, parts = read(sys.argv[1])
if len(sys.argv) == 2:
    print(header)
    for name, at, size in parts:
        nonzero = any(b[at:at + size])
        print(f"{size:>10}  {'' if nonzero else '(all 0) '}{name}")
    sys.exit(0)
text = sys.argv[3]
hit = [x for x in parts if text in x[0]]
for name, at, size in hit:
    b[at:at + size] = bytes(size)
    struct.pack_into("<I", b, at + size, zlib.crc32(bytes(b[at:at + size])) & 0xFFFFFFFF)
    print(f"zeroed {name} ({size} bytes)")
if not hit:
    sys.exit(f"no part named with {text!r}")
open(sys.argv[1], "wb").write(b)
