# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. See https://mozilla.org/MPL/2.0/.
# Adapted from AsmTool/AsmSataDevice.cs by Bernhard Ege (galmok), 2026.
# Experimental: writes controller registers. See README.md before running.
import ctypes
import hashlib
import os
import time
from pathlib import Path

from jedec_id import DATA, GRANT, STATUS, acquire, controller, identify, wait_ready

SIZE = 524288
CHUNK = 4096


def read_region(m, offset, size):
    wait_ready(m)
    m[STATUS] &= 0xEF

    try:
        cmd = b'\x03' + offset.to_bytes(3, "big")
        wait_ready(m)
        ctypes.c_uint32.from_buffer(m, DATA).value = int.from_bytes(cmd, "little")
        _ = m[STATUS]
        m[STATUS] = 0x2C
        wait_ready(m)

        data = bytearray()

        for _ in range(size // 4):
            wait_ready(m)
            m[STATUS] = (m[STATUS] & 7) | 0x20
            wait_ready(m)
            val = ctypes.c_uint32.from_buffer(m, DATA).value
            data.extend(val.to_bytes(4, "little"))

        return data

    finally:
        if not m[STATUS] & 0x20:
            m[STATUS] |= 0x10

def dump(m, filename):
    if Path(filename).exists():
        raise FileExistsError(filename)

    data = bytearray()

    try:
        acquire(m)

        for offset in range(0, SIZE, CHUNK):
            data.extend(read_region(m, offset, CHUNK))

            if len(data) % 65536 == 0:
                print(f"  {len(data)//1024} / 512 KiB")

    finally:
        m[GRANT] &= 0xFE

    if len(data) != SIZE or len(set(data)) < 2:
        raise RuntimeError("Invalid read")

    with open(filename, "xb") as out:
        out.write(data)

    digest = hashlib.sha256(data).hexdigest()
    print("SHA256:", digest)

    return data


if __name__ == "__main__":
    os.umask(0o077)
    with controller() as m:
        if Path("read1.bin").exists() or Path("read2.bin").exists():
            raise SystemExit("Use a fresh working directory")
        chip = identify(m)
        print("JEDEC ID:", chip.hex(" ").upper())
        if chip != bytes.fromhex("68 40 13"):
            raise SystemExit("Unknown flash for this reader. Stopping before backup.")
        a = dump(m, "read1.bin")
        time.sleep(1)
        b = dump(m, "read2.bin")
        if a != b:
            raise SystemExit("Mismatch: do not rely on these dumps")
        print("Two identical reads. Verify the image independently.")
