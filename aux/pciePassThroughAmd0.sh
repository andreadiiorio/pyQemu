#!/bin/bash
#pyQemu, QEMU command-line and tap scripts generator for minimal&secure virtual machines creation.
#Copyright (C) 2025 Andrea Di Iorio
#
#This program is free software: you can redistribute it and/or modify
#it under the terms of the GNU General Public License as published by
#the Free Software Foundation, either version 3 of the License, or
#(at your option) any later version.
#
#This program is distributed in the hope that it will be useful,
#but WITHOUT ANY WARRANTY; without even the implied warranty of
#MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#GNU General Public License for more details.
#
#You should have received a copy of the GNU General Public License
#along with this program.  If not, see <https://www.gnu.org/licenses/>.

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