# [SOLVED] ASM1166 stuck at PCIe Gen1 x2 on ASUS H670 — Gen3 x2 after Radxa firmware update

My ASM1166 was running at 2.5 GT/s x2 with no SATA drives attached. Both ends of the link advertised 8 GT/s, and the Intel root port already targeted 8 GT/s. After I flashed Radxa firmware 241025-0000-05 and rebooted, the same card in the same slot came up at **8 GT/s x2**. The root port reported zero receiver errors at the first check.

The trade-off was unexpected. ASPM L1 stayed enabled, but Linux stopped exposing L1.1 and L1.2 on the card.

**Test setup**

- ASUS TUF GAMING H670-PRO WIFI D4, Core i3-13100T, Proxmox VE, Linux AHCI driver
- TISHRIC PCIe SATA card (listed as TSR781 on AliExpress), ASMedia ASM1166 rev 02, PCI ID 1b21:1166, subsystem 1b21:2116
- Intel root port 00:1c.4, endpoint 06:00.0 on this machine
- SPI flash ID 68 40 13, consistent with a Boya BY25Q40B, 512 KiB

**What I tried before flashing**

The kernel reported 4.000 Gb/s of available PCIe bandwidth out of a possible 15.752 Gb/s. The root port logged correctable physical-layer receiver errors. Two “retraining failed” messages were for other root ports. Checking the PCI addresses saved me from chasing those.

The RxErr counter held at 72 for a minute at idle. A manual Gen3 retrain left the link at Gen1 and raised the count to 73. Targeting Gen2 also left it at Gen1. After restoring the Gen3 target, I disabled ASPM L1.2, then L1.1, then L1 itself, retraining after each change. The speed stayed at 2.5 GT/s x2 and RxErr stayed at 73. I restored the original power settings before flashing.

**How I checked the flash**

On Linux, ASMTool 0.6 detected the controller but stopped at LinuxAsmIO.MapAsmIO with a NotImplementedException. With the card empty and only its AHCI function unbound, I used Python to access BAR0 and read the SPI chip using the sequence in [galmok’s ASMTool](https://github.com/galmok/ASMTool/blob/56566d49b8/AsmTool/AsmSataDevice.cs).

Two independent 512 KiB dumps matched byte for byte. The original firmware signature was at offset 0x16010. Everything from 0x20000 onward was FF. I saved both dumps off the host. A 128 KiB copy padded back to 512 KiB with FF also matched the original. I have never tested a restore.

**Important risk:** Radxa distributes this image for its own adapter. On my board, 116xfwdl v1.1.1.0 reported that JEDEC ID 68 40 13 was outside its supported list and proceeded straight to erase. There was no confirmation prompt. A failed cross-flash could require an external programmer.

I used [Radxa’s ASM1166_10250005.ROM](https://dl.radxa.com/accessories/m2-to-hexa-sata-adapter/tools/). Before rebooting, I read the chip twice again. Both reads matched the 256 KiB file followed by 256 KiB of FF, with zero differing bytes. After reboot, 116xfwdl -S reported 24 10 25 00 00 05 and AHCI had rebound.

**First check after reboot**

```text
                         Original boot       After update
Firmware                 221118-0048-00      241025-0000-05
PCIe negotiated speed    2.5 GT/s x2         8 GT/s x2
Root-port RxErr          72 at first check   0 at first check
ASPM L1 / Clock PM       enabled             enabled
L1.1 / L1.2 controls      present             absent
```

These are separate boot counters. I have yet to measure throughput with disks attached, repeated cold boots, or idle power. The result leaves open whether the missing L1 substates explain the change. Disabling them on a running system did not reproduce it.

[Discussion on ServeTheHome](https://forums.servethehome.com/index.php?threads/solved-asm1166-stuck-at-pcie-gen1-x2-on-asus-h670-gen3-x2-after-radxa-firmware-update.57080/)

Thanks to the [Win-Raid contributors](https://winraid.level1techs.com/t/latest-firmware-for-asm1064-1166-sata-controllers/98543/44) and [the reports on Matt Gadient’s blog](https://mattgadient.com/7-watts-idle-on-intel-12th-13th-gen-the-foundation-for-building-a-low-power-server-nas/). I ran the tests on my own server. I used ChatGPT to help investigate, adapt the Python scripts and write this report.
