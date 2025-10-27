#!/bin/bash
#pci passthrough of all devices on a iommu_group (only one isn't possible)

VM_USER=${VM_USER-'libvirt-qemu'}

modprobe vfio-pci

#get iommu group of target dev
__iommuGrp=$(readlink '/sys/bus/pci/devices/0000:06:00.0/iommu_group/')
iommuGrp=$(basename "$__iommuGrp")

#change ownership of target iommuGrp
chown $VM_USER "/dev/vfio/$iommuGrp"

#unbind pci devices from dflt driver
echo 0000:05:00.0 > /sys/bus/pci/drivers/iwlwifi/unbind
echo 0000:06:00.0 > /sys/bus/pci/drivers/igc/unbind

#rebind pci devices to vfio-pci module
echo 8086 15f3 > /sys/bus/pci/drivers/vfio-pci/new_id
echo 8086 0024 > /sys/bus/pci/drivers/vfio-pci/new_id