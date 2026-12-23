"""Minimal GIF reader used by the tests: frame delays straight from the file bytes."""
from __future__ import annotations


def gif_delays(path) -> tuple[int, int, list[int], int | None]:
    """Return (width, height, per-frame delays in ms, loop count or None)."""
    b = open(path, "rb").read()
    assert b[:6] in (b"GIF87a", b"GIF89a"), "not a GIF"
    width = int.from_bytes(b[6:8], "little")
    height = int.from_bytes(b[8:10], "little")
    flags = b[10]
    i = 13
    if flags & 0x80:
        i += 3 * (2 << (flags & 7))

    def skip_sub_blocks(i: int) -> int:
        while b[i] != 0:
            i += b[i] + 1
        return i + 1

    delays: list[int] = []
    pending: int | None = None
    loop: int | None = None
    while i < len(b):
        block = b[i]
        if block == 0x3B:  # trailer
            break
        if block == 0x21:  # extension
            label = b[i + 1]
            if label == 0xF9:  # graphic control: delay is in 1/100 s
                pending = int.from_bytes(b[i + 4:i + 6], "little") * 10
            elif label == 0xFF and b[i + 3:i + 14] == b"NETSCAPE2.0":
                loop = int.from_bytes(b[i + 17:i + 19], "little")
            i = skip_sub_blocks(i + 2)
        elif block == 0x2C:  # image descriptor
            f = b[i + 9]
            i += 10
            if f & 0x80:
                i += 3 * (2 << (f & 7))
            i += 1  # LZW minimum code size
            i = skip_sub_blocks(i)
            delays.append(pending or 0)
            pending = None
        else:
            raise ValueError(f"unexpected block {block:#x} at {i}")
    return width, height, delays, loop
