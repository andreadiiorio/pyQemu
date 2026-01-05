#!/usr/bin/python3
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

"""
QEMU command line generator
"""

from os import environ as env
from os import system, cpu_count
from os import path

from collections import namedtuple

from argparse import ArgumentParser,RawTextHelpFormatter
import logging
DBGLV   = int(env.get("DBGLV", logging.INFO))
LOG     = logging.getLogger(__name__)
logging.basicConfig(level=DBGLV)

#TODO RED COLORS FORMATTER FOR WARN!
_warn   = lambda *args:  LOG.warning(*args)
_err    = lambda *args:  LOG.error(*args)

YES         = ('Y', 'S', '1',)
SPACE_NEWL  = ' \\\n'

envIsYes    = lambda s: any(s.strip().upper()[0] in k for k in YES)
toInt       = lambda s: int("".join((c for c in s if c.isdigit())))
BOOL_QEMU   = {True:'on', False:'off'}

USER, HOME  = env['USER'], env.get('HOME', '/tmp')
DEBUG = envIsYes(env.get('DEBUG',"False"))

BASH_SHBANG = "#!/bin/bash\n"
BASH_SCRIPT_HEAD = "{BASH_SHBANG}set -exo pipefail\n".format(**globals())

##### CONFIGURATIONS

### DISK
DISK_SAFE = "cache=none,aio=native"
DISK_DFLT_RO, DISK_DFLT_SNAP = 'on', 'off'
DISK = "-drive file='%s',if=virtio,format=%s,readonly=%s"

_DISK = namedtuple("_DISK", "diskPath readonly snapshot opts")
DISKSPEC = "<blokDevicePath>[:doRO:doSnapshot:extraOpts]"
_DISKSPEC = "\n\t\t\t\t\t(defaults are [:{DISK_DFLT_RO}:{DISK_DFLT_SNAP}:{DISK_SAFE}])".format(**globals())


#TODO cache may be optimized ?
DISK_BDEV_PASSTH_SAFE = env.get("DISK_BDEV_PASSTH_SAFE",'cache=none,discard=ignore')
#TODO alternatives that leads to file not found like error
#-blockdev driver=raw,file=/dev/sda2,node-name=drive0,read-only=off,discard=ignore,
#-device virtio-blk-pci,drive=drive0

DISK_OPTS = {"DISK_SAFE":DISK_SAFE,"DISK_BDEV_PASSTH_SAFE":DISK_BDEV_PASSTH_SAFE}

fileRd = lambda fpath: system('bash -c "test -r \'%s\'"' % fpath) == 0
fileWr = lambda fpath: system('bash -c "test -w \'%s\'"' % fpath) == 0

def whichExists(fpath):
    return system("which '%s'" % fpath) == 0

def getDiskType(dPath):
    _ext = dPath.split('.')[-1]
    if 'qcow' in _ext.lower():
        return 'qcow2'
    else:
        return 'raw'

def getDisk(disk, opts=None):
    out = DISK % (_dp:=disk.diskPath, getDiskType(_dp), disk.readonly)
    _dp = disk.diskPath

    if not fileRd(_dp):  _err("caller can NOT RD %s", _dp)
    if not fileWr(_dp) and not disk.readonly: _warn("caller can NOT WR %s", _dp)

    if disk.snapshot == BOOL_QEMU[True]:   out+=',snapshot=on'

    _opts = disk.opts
    if opts != None:    _opts = opts
    out +=',%s' % _opts

    LOG.debug("add disk with cfg: %s\n%s", str((disk,opts)), out)

    return out

def isBlkDev(diskPath):
    _ISBLKDEV_CMD = "test $(ls -l $(realpath %s) 2>/dev/null |head -c 1) == \'b\'"
    _cmd = 'bash -c "{_ISBLKDEV_CMD}" 2>/dev/null'.format(**locals())
    return system(_cmd % diskPath) == 0

def _parseDisk(dStr):
    _dPath, _isBlkDev   = dStr, False,
    _ro, _snap, _dOpts  = DISK_DFLT_RO, DISK_DFLT_SNAP, DISK_SAFE

    _d = dStr.split(":")
    assert len(_d) in range(len(DISKSPEC.split(":"))+1), \
           "diskSpec (%s) must be %s" % (dStr, DISKSPEC)

    if len(_d) > 1:
        _dPath = _d[0]
        _isBlkDev = isBlkDev(_dPath)
        if _isBlkDev:   _dOpts = DISK_BDEV_PASSTH_SAFE

        _ro = BOOL_QEMU[_boolParse(_d[1])]

    if len(_d) > 2:
        _snap = BOOL_QEMU[_boolParse(_d[2])]

        assert (_ro and _snap) or (not _snap), 'misconf ro|snap at %s' % dStr

    if len(_d) > 3:
        _dOpts = _d[3]
        if _dOpts in DISK_OPTS.keys():  _dOpts = DISK_OPTS[_dOpts]

    out = _DISK(_dPath, _ro, _snap, _dOpts)
    LOG.debug("adding DISK: %s", out)

    return out


### MISC - AUX
def _boolParse(s):
    out = False
    _s = s.upper()
    assert any(x in _s for x in ('T', 'F', 'ON', 'OFF')), s
    if 'T' in _s or 'ON' in _s:  out = True

    return out

def fmtDict(d):
    out = ''
    for k,v in d.items():   out += '%s -> %s' % (str(k), str(v))
    return out

def mapKOf(v, d):
    """Returns key maping value @v of dict @d"""
    assert v in d.values(), (v,d)
    for _k, _v in d.items():
        if _v == v:     return _k

    assert False, "Shouldn't be here!"

def mapK(d, k):
    assert k in d, "K:%s not in %s" % (str(k), str(d.keys()))
    return d[k]

def argParseDictOpts(parser, name, d, dflt):
    parser.add_argument(name, default = mapKOf(dflt, d),
                        type = lambda k: mapK(d,k), choices = d.values())

#UEFI
UEFI_SYS = env.get("UEFI_SYS", "-drive if=pflash,format=raw,readonly=on,file=%s")
UEFI_USR = env.get("UEFI_SYS", "-drive if=pflash,format=raw,file=%s")
UEFI_FD_PATH = env.get("UEFI_FD_PATH", "/usr/share/edk2/x64/OVMF_CODE.4m.fd")
_UEFI_FD_DIR = path.dirname(UEFI_FD_PATH)
_UEFI_FD_NAME = path.basename(UEFI_FD_PATH)

# NET
NETDEV = "net0"
NETDEV_BASE = "-device virtio-net-pci,netdev={NETDEV}".format(**globals())

## get TAP_FREE_IDX
TAP_FREE_IDX = 0
while system('bash -c "set -e -o pipefail;(ip l | grep %s)&>/dev/null"' \
              % (TAPIF := 'tap%d' % TAP_FREE_IDX)) == 0:
    TAP_FREE_IDX += 1


TAP = 'TAP'
_TAP_BASE = '{NETDEV_BASE} -netdev tap,id={NETDEV}'.format(**globals())
TAP_BASE = '{_TAP_BASE},ifname={TAPIF}'.format(**globals())
TAP_HELPER_BRIDGE_UMODE= _TAP_BASE+',helper=/usr/lib/qemu/qemu-bridge-helper,br=virbr0'

_isScriptStr = lambda s: not fileRd(s) and s != 'no' and len(s) > 11 and \
                         ('ip' in s or any(whichExists(x) for x in s.split()))
TAP_OPTS_ALL = 'script=%s,downscript=%s,br=%s,helper=%s'

# tap "down" script
TAP_DOWN_CODE  = 'ip l set down {TAPIF};'
#TAP_DOWN_CODE += 'ip tuntap del {TAPIF}'    #You failed to specify a tunnel mode
TAP_DOWN_CODE += 'ip l del {TAPIF}'
TAP_DOWN_CODE = TAP_DOWN_CODE.format(**globals())

# tap "up" create wrapper script
TAP_CREATE_CODE_EXTRA = env.get("TAP_CREATE_CODE_EXTRA", " || true")
TAP_CREATE_CODE  = 'ip tuntap add {TAPIF} mode tap user {USER}'
TAP_CREATE_CODE += '{TAP_CREATE_CODE_EXTRA}; '
TAP_CREATE_CODE += 'ip l set dev {TAPIF} up;'
TAP_CREATE_CODE += 'ip a add 10.0.2.2/24 dev {TAPIF};'
TAP_CREATE_CODE = TAP_CREATE_CODE.format(**globals())

TAP_SCRIPT_UP,TAP_SCRIPT_DOWN = 'script', 'downscript'
TAP_SCRIPT_BR,TAP_SCRIPT_HELPER = 'br', 'helper'

TAP_SCRIPT_PATH = '{HOME}/tap_%s.sh'.format(**globals())
def getTapOpts(script='no', downscript='no', br = None, helper = None):
    out, opts = '',''
    def _wrScript(s, kind):
        if _isScriptStr(s.strip()):
            outPath = TAP_SCRIPT_PATH % kind
            with open(outPath, 'w') as f:
                f.write(BASH_SCRIPT_HEAD)
                f.write(s)
            system('chmod 0700 "%s"' % outPath)


            return outPath
        return s

    if script != None:      opts += ',script='     + _wrScript(script, TAP_SCRIPT_UP)
    if downscript != None:  opts += ',downscript=' + _wrScript(downscript, TAP_SCRIPT_DOWN)
    if br != None:          opts += ',br='         + _wrScript(br, TAP_SCRIPT_BR)
    if helper != None:      opts += ',helper=' + _wrScript(helper, TAP_SCRIPT_HELPER)

    if len(opts) > 0:   out += opts

    return out


getTap = lambda *opts: TAP_BASE + getTapOpts(*opts)

UNET = 'USER'
UNET_RESTRICT = envIsYes(env.get("UNET_RESTRICT", "False"))
UNET_SSH_CUSTOM_FW = 'tcp:2222:2222'
UNET_SSH_FW = 'tcp:2222:22'

UNET_BASE = "{NETDEV_BASE} -netdev user,id={NETDEV},restrict=%s".format(**globals())

UNET_PRT_FWD = "hostfwd=%s::%d-:%d"
def portFwdParse(s):
    """
    parse port forwarding string as (with flexibility of unet prtFwd)
    PROTO:HOSTPORT:GUESTPORT
    """
    fields = s.split(":")
    assert len(fields) >= 3

    proto = fields[0]
    hPort = toInt(fields[-2])
    gPort = toInt(fields[-1])

    #return proto, hPort, gPort

    return UNET_PRT_FWD % (proto, hPort, gPort)

unetPrtFwd = lambda portFwdStrL: ','.join((portFwdParse(ps) for ps in portFwdStrL))

getUnet = lambda restrict, opts: UNET_BASE % BOOL_QEMU[restrict] + ',%s' % opts

## CPU
CPU_BASE = '-smp %d -enable-kvm -cpu host'
CPU_BASE_OPTS = 'migratable=no' #,vmx=off'
getCpu = lambda ncpu,opts : CPU_BASE % (ncpu) + ',%s' % opts

## MEM
MEMID='ram0'
MEM_PROT_ADV=" -object memory-backend-ram,id={MEMID},size=%s,merge=off".format(**globals())
MEM_PROT_ADV+=" -device virtio-balloon-pci,id=balloon0 "
MEM_PROT_ADV+=SPACE_NEWL+(MEM_PROT_BASE:=" -machine type=q35,accel=kvm,mem-merge=off ")
#Uses the q35 chipset for better security and disables memory deduplication (mem-merge=off) to prevent side-channel attacks.
#MEM_PROT_ADV+="-overcommit mem-lock=on "

MEM_NO=""
MEM_OPTS = {"MEM_NO":MEM_NO, "MEM_PROT_BASE":MEM_PROT_BASE, "MEM_PROT_ADV":MEM_PROT_ADV}
MEM_BASE = '-m %s'
def getMem(mSize, opts):
    out = MEM_BASE % mSize
    if opts != None:
        if '%' in opts:
            opts = opts % mSize
        out += SPACE_NEWL + opts

    return out

## PRIV-DROP
PRIV_DROP_OPTS_BASE = 'async-teardown=on' #,chroot=dir
PRIV_DROP           = '-run-with user=$(whoami)'
getPrivDrop = lambda opts: PRIV_DROP + ',%s' % opts

## GRAPHIC
#_no_graphic="-vga none -nographic -display none -monitor none "
GRAPHIC_NO="-display none"
GRAPHIC_GTK="-display gtk"
GRAPHIC_SERIAL='-nographic -serial mon:stdio'
#GRAPHIC_QXL="-device qxl-vga -display spice-app "
#Designed for virtualized environments, reducing attack surface,
#Isolated from the host's display server.Requires SPICE configuration and client sw.

GRAPHIC_MODES = {'GTK':GRAPHIC_GTK, 'NO':GRAPHIC_NO, 'SERIAL':GRAPHIC_SERIAL}

## MONITOR
MONITOR_STDIO = '-monitor stdio'
MONITOR_UNIX  = '-monitor unix:qemu-monitor-socket,server,nowait'

## MISC
QEMU_BIN = env.get('QEMU_BIN', 'qemu-system-x86_64')
RND_VIRTIO = '-device virtio-rng-pci'
EXTRA_OPTS = "-chardev null,id=char0"

#EXTRA_OPTS+="-no-shutdown -no-reboot"
#Connects guest devices to /dev/null, avoiding data leakage through unused devices.

## PASSTHROUGH
#var+="-device amd-iommu "

## INSTALL
INSTALL_BASE = "-drive file='%s',media=cdrom -boot order=d,once=d "
getInstall   = lambda isoPath: INSTALL_BASE % isoPath
def _argParse():
    p = ArgumentParser(description = __doc__,formatter_class = RawTextHelpFormatter)
    # DISKs
    p.add_argument('osDisk', type = _parseDisk,
                   help = "disk file with guest vm OS, express as:\t"+DISKSPEC+_DISKSPEC)
    #additional disk
    p.add_argument('--addDisks', metavar = 'N', nargs = '+',
                   default = [], type = _parseDisk,
                   help = "additional disks' list (conf as osDisk)")
    ##TODO TODO: disk opts: make _parseDisk lazy so it's overridable how get opts
    ##TODO TODO: and override them with these opts...
    ##TODO TODO: or maybe it's enough to place the opt before... not nice anyway

    # CPU
    p.add_argument('--ncpu', type = int, default = cpu_count())
    p.add_argument('--cpuOpts', default=CPU_BASE_OPTS, help='dflt:{CPU_BASE_OPTS}'.format(**globals()))

    # MEM
    MEM_PROT_ADV

    # PRIV-DROP
    p.add_argument('--privDrop', action = 'store_true',
                   help = "bool if to drop privileges (if qemu run with sudo)")
    p.add_argument('--privDropOpts', default = PRIV_DROP_OPTS_BASE)

    # NET
    p.add_argument('--netMode', choices = [UNET, TAP],  default = UNET)
    ## UNET
    p.add_argument('--usernetRestrict', action = 'store_true',
                    default = UNET_RESTRICT, help = 'add restrict=on, '+\
                    'no guest IP packets will be routed over the host to outside'+\
                    'except for explicitly set forwarding rules')
    p.add_argument('--usernetFw', metavar = 'N', type = str,
                   default = [UNET_SSH_CUSTOM_FW], help = 'usernet hostfwd ports')
    ## TAP
    p.add_argument('--tapHelperBr', action = 'store_true',
                   help = 'use qemu helper bridge script\n(e.g. %s)' % \
                           TAP_HELPER_BRIDGE_UMODE)
    _tapHelp = """either
                   - omith
                   - give path of setup/down script
                   - give code to put in a script (at {TAP_SCRIPT_PATH})
                   """.format(**globals())
    p.add_argument('--tapScript', default = TAP_CREATE_CODE,
                    help=_tapHelp % TAP_SCRIPT_UP)
    p.add_argument('--tapScriptDown', default = TAP_DOWN_CODE,
                    help=_tapHelp % TAP_SCRIPT_DOWN)
    p.add_argument('--tapBridge',
                    help=_tapHelp % TAP_SCRIPT_BR)
    p.add_argument('--tapHelper',
                    help=_tapHelp % TAP_SCRIPT_HELPER)

    # MEM
    p.add_argument('--memSize', default = '8g')
    argParseDictOpts(p, '--memOpts', MEM_OPTS, dflt=MEM_NO)

    # UEFI
    p.add_argument('--uefi', action = 'store_true',
                   help = "add sys + (cp) user rw UEFI pflash .fd files for UEFI vm")
    # GRAPHIC
    argParseDictOpts(p, '--graphicMode', GRAPHIC_MODES, dflt=GRAPHIC_NO)
    # QEMU MONITOR
    p.add_argument('--monitor', default = MONITOR_STDIO)

    # INSTALL
    p.add_argument('--installIso', default = '', help = 'if set, add cdrom and boot opts')

    # MISC
    p.add_argument('--qemu', default = QEMU_BIN)
    p.add_argument('--sandbox', default = '-sandbox on')
    p.add_argument('--rnd', default = RND_VIRTIO)
    p.add_argument('--extra', default = EXTRA_OPTS)

    p.add_argument('--cmdOutPath', default = '/tmp/qemuCmd.sh')

    out = p.parse_args()

    out.cpuOpts += ' '+out.sandbox
    out.misc = ' '.join((out.extra, out.rnd))

    if 'stdio' in out.graphicMode:  out.monitor = MONITOR_UNIX

    return out

def main(pArgs):
    cmdParts = {}
    auxCmds  = {}

    if pArgs.netMode != UNET and not pArgs.privDrop:
        _warn("using netMode != UNET but not configured with " \
                    + "special permission with later drop.\nAdd permissions?\t[y]/N\t")
        if not "N" in input().strip():
            pArgs.privDrop = True


    cmdParts['CPU'] = cpu = ' '+getCpu(pArgs.ncpu, pArgs.cpuOpts)

    cmdParts['MEM'] = mem = ' '+getMem(pArgs.memSize, pArgs.memOpts)

    osDisk = ' '+getDisk(pArgs.osDisk)
    cmdParts['MAIN_DISK'] = osDisk

    othDisks =  [getDisk(disk) for disk in pArgs.addDisks]
    cmdParts['OTH_DISKS'] = ' '+' '.join(othDisks)

    if pArgs.uefi:
        cmdParts['MAIN_DISK'] += SPACE_NEWL+' '+UEFI_SYS % "$OVMF_SYS"
        cmdParts['MAIN_DISK'] += SPACE_NEWL+' '+UEFI_USR % "$OVMF_USR"

        auxCmds['MAIN_DISK']  =  'OVMF_SYS=%s' % UEFI_FD_PATH
        auxCmds['MAIN_DISK']  += '\n'+'cp -n %s/%s /tmp/%s' % \
                                 (_UEFI_FD_DIR, _UEFI_FD_NAME, _UEFI_FD_NAME)

        auxCmds['MAIN_DISK']  += '\n'+'OVMF_USR="/tmp/%s"' % _UEFI_FD_NAME

    install = ''
    if len(pArgs.installIso) > 0:
        install = ' '+getInstall(pArgs.installIso)

    if pArgs.netMode == UNET:
        net = ' '+getUnet(pArgs.usernetRestrict, unetPrtFwd(pArgs.usernetFw))
    else:
        net = ' '+getTap(pArgs.tapScript, pArgs.tapScriptDown,
                         pArgs.tapBridge, pArgs.tapHelper)
        if pArgs.tapHelperBr:
            net = ' '+TAP_HELPER_BRIDGE_UMODE
    cmdParts['NET'] = net

    cmdParts['GRAPHIC'] = graphic = ' '+pArgs.graphicMode

    cmdParts['INSTALL'] = install

    cmdParts['MONITOR'] = monitor = ' '+pArgs.monitor

    _cmdComps = ''
    for k,v in cmdParts.items():   _cmdComps+="%s\t->%s\n" % (k.ljust(8),v)
    LOG.info('\n\nCommandComponents:\n'+_cmdComps)

    cmd = '\n#AUX_CMDS:\n%s\n\n#MAIN_CMD\n' % '\n'.join(auxCmds.values())

    cmd += pArgs.qemu
    if pArgs.privDrop:
        cmd = "sudo " + pArgs.qemu
        cmd += ' ' + getPrivDrop(pArgs.privDropOpts)

    cmd += SPACE_NEWL.join(cmdParts.values())

    LOG.debug(cmd)

    return cmd

if __name__ == '__main__':
    pArgs = _argParse()

    cmd = main(pArgs)
    with open(pArgs.cmdOutPath, 'w') as f:
        f.write(BASH_SCRIPT_HEAD + cmd)
        LOG.info('written %s', f.name)
