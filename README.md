PyQEMU
------

Simple QEMU command-line and tap scripts generator
for minimal virtual machines creation.

# Features
It wraps QEMU options for:
- (block) devices pass-through,
- various memory and CPU configurations.
- networking via SLiRP (user networking) and basicly configured TAPs
  (configured via generated aux scripts, ment to preconfigure the virtual IFs
  compatibly with SLiRP)
- graphic support with GTK, or just through a serial console or nothing


It's included also a script to prepare an arch Linux virtual machines from scratch.
Execute as root `prepareVM.sh`, to create a raw img file, bootable as a MBR vm.
(nothing else is required to be done beyond having basic installer packages)

# Project goals
The targets of this project are:
- achieving high security and isolation of the virtual machines
- use of advanced options for devices pass-through and networks creations
- generation of a human readable script, easy to review and edit for safe execution,
- simple and compact codebase in python for simple
  review, additions and modifications.
- creation of extreeme minimal virtualization environments for
  root-less and network-less execution
- full control on the executed code thanks the easy to review generated scripts.

I've started this project as a "container" for all the advanced options of QEMU
I was studing, wrapped in a easy to review/extend python script.

# WIP
- pcie pass-through,
  I managed to prepare the environment for my AMD desktop but I couldn't succed as with libvirt
- usb safe-most pass-through (identify best approach and automatize it)
- ARMv8(+) support / optimizations
- further security opts improve for mem and cpu

# Alternatives
There are several other amazing projects in this topic like
[quickemu](https://github.com/quickemu-project/quickemu)
with a lot of options but much bigger codebase and more difficult fine control
over the executed commands.


# Usage
__Run a guest with OS in `/tmp/vm.img' in snapshot mode,
with serial monitor, with user mode networking
pass-through of a block device as additional data disk (not in readonly)__

`python3 qemu.py /tmp/vm.img:off:on --graphicMode SERIAL --addDisk /dev/mmcblk1p2:off:off`

```
CommandComponents:
CPU     	-> -smp 8 -enable-kvm -cpu host,migratable=no -sandbox on
MEM     	-> -m 8g \

MAIN_DISK	-> -drive file='/tmp/vm.img',if=virtio,format=raw,readonly=off,snapshot=on,cache=none,aio=native
OTH_DISKS	-> -drive file='/dev/mmcblk1p2',if=virtio,format=raw,readonly=off,cache=none,discard=ignore
NET     	-> -device virtio-net-pci,netdev=net0 -netdev user,id=net0,restrict=off,hostfwd=tcp::2222-:22
GRAPHIC 	-> -nographic -serial mon:stdio
INSTALL 	->
MONITOR 	->

INFO:__main__:written /tmp/qemuCmd.sh
```

in `/tmp/qemuCmd.sh`:
```
#!/bin/bash
set -exo pipefail
qemu-system-x86_64 -smp 8 -enable-kvm -cpu host,migratable=no -sandbox on \
 -m 8g \
 \
 -drive file='/tmp/vm.img',if=virtio,format=raw,readonly=off,snapshot=on,cache=none,aio=native \
 -drive file='/dev/mmcblk1p2',if=virtio,format=raw,readonly=off,cache=none,discard=ignore \
 -device virtio-net-pci,netdev=net0 -netdev user,id=net0,restrict=off,hostfwd=tcp::2222-:22 \
 -nographic -serial mon:stdio
```

__Run a guest with OS in `/tmp/vm.img' in readonly+snapshot mode, with GTK video, with TAP networking,
pass-through of a block device as additional data disk (not in readonly)__

`python3 qemu.py /tmp/vm.img:on:on --graphicMode GTK --addDisk /dev/mmcblk1p2:off:off  --netMode TAP`
```
WARNING:__main__:using netMode != UNET but not configured with special permission with later drop.
Add permissions?	[y]/N

ERROR:__main__:caller can NOT RD /tmp/vm.img
ERROR:__main__:caller can NOT RD /dev/mmcblk1p2
INFO:__main__:

CommandComponents:
CPU     	-> -smp 8 -enable-kvm -cpu host,migratable=no -sandbox on
MEM     	-> -m 8g \

MAIN_DISK	-> -drive file='/tmp/vm.img',if=virtio,format=raw,readonly=on,snapshot=on,cache=none,aio=native
OTH_DISKS	-> -drive file='/dev/mmcblk1p2',if=virtio,format=raw,readonly=off,cache=none,discard=ignore
NET     	-> -device virtio-net-pci,netdev=net0 -netdev tap,id=net0,ifname=tap0,script=/home/u/tap_script.sh,downscript=/home/u/tap_downscript.sh
GRAPHIC 	-> -display gtk
INSTALL 	->
MONITOR 	-> -monitor stdio

INFO:__main__:written /tmp/qemuCmd.sh
```
in `/tmp/qemuCmd.sh`:
```
#!/bin/bash
set -exo pipefail
sudo qemu-system-x86_64 -run-with user=$(whoami),async-teardown=on -smp 8 -enable-kvm -cpu host,migratable=no -sandbox on \
 -m 8g \
 \
 -drive file='/tmp/vm.img',if=virtio,format=raw,readonly=on,snapshot=on,cache=none,aio=native \
 -drive file='/dev/mmcblk1p2',if=virtio,format=raw,readonly=off,cache=none,discard=ignore \
 -device virtio-net-pci,netdev=net0 -netdev tap,id=net0,ifname=tap0,script=/home/u/tap_script.sh,downscript=/home/u/tap_downscript.sh \
 -display gtk \
 \
 -monitor stdio
```
Notice that TAP networking require sudo, so it's prompted from the program if it's desired to add
sudo + privilege drop option to the qemu commandline.

in `~/tap_script.sh`
```
#!/bin/bash
set -exo pipefail
ip tuntap add tap0 mode tap user u || true; ip l set dev tap0 up;ip a add 10.0.2.2/24 dev tap0;⏎                                                                                             :D  /home/u/roba-all/scripts-quick/vm/qemu  [23:27:25] (0)
```

in `~/tap_downscript.sh`
```
#!/bin/bash
set -exo pipefail
ip l set down tap0;ip l del tap0
```