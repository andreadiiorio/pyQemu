#!/bin/bash
#pci passthrough of all devices on a iommu_group (only one isn't possible)

VM_USER=${VM_USER-'libvirt-qemu'}

chown libvirt-qemu /dev/bus/usb/003/001
chown libvirt-qemu /dev/bus/usb/003/