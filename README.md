# ASM1166 SPI readback on Linux

**Stuck at 2.5 GT/s x2?** On one TISHRIC TSR781 with an Intel H670 chipset, the link negotiated 8 GT/s x2 after a firmware change and reboot. Linux also stopped exposing L1.1 and L1.2 controls. No drives were attached. This is a single observation, with no throughput or long-term stability test.

Two experimental Python readers accompany the [H670 case report](CASE.md). No firmware files or flashing tools are included.

## Scope and risk

These scripts write controller registers to issue SPI read commands. They can disrupt the controller or hang the host. They do not issue flash erase or program commands. Use an isolated test system with a spare empty card, no attached disks, exclusive access and a recovery plan. Never use on a storage controller serving disks or a VM. Do not bypass kernel protections.

The original sessions used one ASM1166 rev 02 on Linux x86-64, BAR0 of 8 KiB, D0, memory decoding enabled, bus mastering off and AHCI detached. The backup logic comes from the script used on that host. The ID reader was reconstructed from the interactive test. These versions add checks and new filenames. They have not been retested on hardware.

## Check the link first

With AHCI still attached, run these commands in Bash on the Linux host. Use the full PCI address of the ASM1166 from the first command. If there are multiple cards, identify the slot before proceeding.

```bash
lspci -Dnn -d 1b21:1166
read -rp 'ASM1166 PCI address (domain:bus:slot.function) ' bdf
dev=/sys/bus/pci/devices/"$bdf"
lspci -Dnnk -s "$bdf"
upstream=$(dirname "$(realpath -e "$dev")")
for node in "$dev" "$upstream"; do
    echo "$node"
    grep -H . "$node"/{current,max}_link_{speed,width}
    if test -r "$node/aer_dev_correctable"; then
        cat "$node/aer_dev_correctable"
    fi
done
```

Compare current speed with maximum speed at both ends. Check RxErr again after a minute on the same boot. Missing AER statistics mean unknown, not zero. Check that kernel errors refer to this exact upstream port. **Stop here if you only want to diagnose the link.**

## Optional lab procedure for an empty card

Requires root, Linux x86-64 and Python 3.8+ (standard library). Review both files first. Keep them together in a trusted directory. Use a root shell there and keep the variables from above. The scripts cannot detect attached disks. Confirm independently that the card is physically empty, unused and outside any VM assignment. If unsure, stop.

Only detach the selected AHCI function. Never unload AHCI globally. The following checks assume the same PCI IDs as the test card.

```bash
scripts=$PWD
if [[ $(cat "$dev/vendor") == 0x1b21 && $(cat "$dev/device") == 0x1166 &&
      $(cat "$dev/revision") == 0x02 && $(readlink -f "$dev/driver") == /sys/bus/pci/drivers/ahci ]]; then
    printf '%s' "$bdf" > /sys/bus/pci/drivers/ahci/unbind
fi
lspci -Dvvk -s "$bdf"
```

Check for no driver in use, D0, Mem+, BusMaster- and an 8 KiB BAR0. Stop on unexpected state or timeout. Do not force PCI settings to bypass these checks.

```bash
python3 -I "$scripts/jedec_id.py" --device "$bdf" --empty-card
```

The ID command (0x9F) returned **68 40 13**. Only continue if you independently confirm a 512 KiB chip with this ID. The backup script rechecks the ID, then reads the chip twice (0x03). Run from a fresh private directory outside the checkout.

```bash
work=$(mktemp -d /root/asm1166-read.XXXXXXXX) &&
cd "$work" &&
python3 "$scripts/spi_backup.py" --device "$bdf" --empty-card &&
cmp read1.bin read2.bin && sha256sum read1.bin read2.bin
```

Keep both files private and copy them off the machine. Identical reads do not prove that a restore will work. After a normal read, reattach the same device if you detached it above. If the controller timed out or is in an unknown state, stop and recover the test host before using it.

```bash
printf '%s' "$bdf" > /sys/bus/pci/drivers/ahci/bind
lspci -Dnnk -s "$bdf"
```

Verify that the driver in use is ahci. On the test host it rebound at reboot.

**Cross-flash warning** — The vendor updater began erasing immediately after an unsupported chip warning. See the [case report](CASE.md) and [ServeTheHome discussion](https://forums.servethehome.com/index.php?threads/solved-asm1166-stuck-at-pcie-gen1-x2-on-asus-h670-gen3-x2-after-radxa-firmware-update.57080/) before considering firmware from another board.

## Observed SHA-256 values

These fingerprints apply to the files in this test. They do not authenticate a download.

- Original 512 KiB dump — `66839304486df97bafaf8312f6fbcae0d25b14f28f39db1c5f6381aaca50f2f0`
- Radxa 256 KiB file — `8d7e9fb1c8239649a9f4c0725ca0e73558ed1dd523f7cb4b30299782eb327dd5`
- Updated 512 KiB dump — `ce43a596c371f966f5da63f3061beaea519d4cc027e87790d54e1327118a980d`

## Attribution

Python adaptations of [AsmSataDevice.cs](https://github.com/galmok/ASMTool/blob/56566d49b8/AsmTool/AsmSataDevice.cs), Copyright (C) 2026 Bernhard Ege (galmok). Code under [Mozilla Public License 2.0](https://www.mozilla.org/MPL/2.0/). ChatGPT assisted with testing plans, Python adaptation and writing.
