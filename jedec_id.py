# SPDX-License-Identifier: MPL-2.0
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. See https://mozilla.org/MPL/2.0/.
# Adapted from AsmTool/AsmSataDevice.cs by Bernhard Ege (galmok), 2026.
# Experimental: writes controller registers. See README.md before running.
import argparse
import ctypes
import mmap
import os
import platform
import re
import sys
import time
from contextlib import contextmanager
from pathlib import Path

DATA   = 0x1B00
STATUS = 0x1B04
GRANT  = 0x1B06
MISC   = 0x1B11


@contextmanager
def controller():
    parser = argparse.ArgumentParser(description="Experimental ASM1166 lab reader")
    parser.add_argument("--device", required=True, help="Full PCI address, including domain")
    parser.add_argument("--empty-card", action="store_true", required=True,
                        help="Confirm no disks are connected")
    args = parser.parse_args()
    if sys.platform != "linux" or platform.machine() != "x86_64" or os.geteuid() != 0:
        raise SystemExit("Requires root on Linux x86-64")
    if not re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{2}:[01][0-9a-f]\.[0-7]", args.device):
        raise SystemExit("Invalid PCI address")
    dev = Path("/sys/bus/pci/devices") / args.device
    if not dev.is_dir() or (dev / "driver").is_symlink():
        raise SystemExit("Missing device or driver still bound")
    if (dev / "vendor").read_text().strip() != "0x1b21" or (dev / "device").read_text().strip() != "0x1166":
        raise SystemExit("Expected 1b21:1166")
    if (dev / "resource0").stat().st_size != 8192 or (dev / "power_state").read_text().strip() != "D0":
        raise SystemExit("Unexpected BAR0 size or power state")
    if (dev / "revision").read_text().strip() != "0x02":
        raise SystemExit("Expected revision 02")
    with (dev / "config").open("rb", buffering=0) as cfg:
        cfg.seek(4)
        flags = cfg.read(1)
        if not flags or flags[0] & 6 != 2:
            raise SystemExit("Expected Mem+ and BusMaster-")


    with open(dev / "resource0", "r+b", buffering=0) as f:
        with mmap.mmap(f.fileno(), 8192) as m:
            if m[GRANT] != 0 or m[MISC] != 0x40 or m[STATUS] not in (0x10, 0x13, 0x14):
                raise SystemExit("Unexpected initial SPI state")
            yield m


def wait_ready(m):
    end = time.monotonic() + 0.1
    while m[STATUS] & 0x20:
        if time.monotonic() > end:
            raise TimeoutError("SPI busy")

def acquire(m):
    if m[GRANT] != 0 or m[MISC] != 0x40:
        raise RuntimeError("Unexpected SPI state")

    wait_ready(m)
    m[GRANT] |= 1
    end = time.monotonic() + 0.2

    while not (m[GRANT] & 2):
        if time.monotonic() > end:
            raise TimeoutError("SPI grant")

    m[GRANT] &= 0xFE


def identify(m):
    try:
        acquire(m)
        m[STATUS] &= 0xEF
        wait_ready(m)
        ctypes.c_uint32.from_buffer(m, DATA).value = 0x9F
        _ = m[STATUS]
        m[STATUS] = 0x29
        wait_ready(m)
        m[STATUS] = 0x23
        wait_ready(m)
        result = ctypes.c_uint32.from_buffer(m, DATA).value
        return result.to_bytes(4, "little")[:3]
    finally:
        if not m[STATUS] & 0x20:
            m[STATUS] |= 0x10
        m[GRANT] &= 0xFE


if __name__ == "__main__":
    with controller() as registers:
        print("JEDEC ID:", identify(registers).hex(" ").upper())
