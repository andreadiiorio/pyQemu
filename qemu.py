"""
QEMU command line generator
"""

from os import environ as env
from os import system, cpu_count
#from sys import argv, stderr

from argparse import ArgumentParser,RawTextHelpFormatter
YES = ('Y', 'S', '1',)
SPACE_NEWL = ' \\\n'

envIsYes = lambda s: any(s.strip().upper()[0] in k for k in YES)
toInt = lambda s: int("".join((c for c in s if c.isdigit())))
BOOL_QEMU = {True:'on', False:'off'}

DEBUG = envIsYes(env.get('DEBUG',"False"))

BASH_SCRIPT_HEAD = "#!/bin/bash\nset -ex\n".format(**globals())

##### CONFIGURATIONS
### DISK
#file="$DISK",format=$__diskFormat,
DISK_SAFE = "cache=none,aio=native"
DISK = "-drive file='%s',if=virtio,format=%s"

def fileRedable(fpath):
    return system('bash -c "test -r \'%s\'"' % fpath) == 0

def getDiskType(dPath):
    assert fileRedable(dPath)

    _ext = dPath.split('.')[-1]
    if 'qcow' in _ext.lower():
        return 'qcow2'
    else:
        return 'raw'

def getDisk(dPath, opts, ro = False):
    out = ''

    if ro:  out = '-snapshot '

    out += DISK % (dPath, getDiskType(dPath)) + ',%s' % opts

    return out

# NET
NETDEV = "net0"
NETDEV_BASE = "-device virtio-net-pci,netdev={NETDEV}".format(**globals())

TAP = 'TAP'
TAPIF = 'tap0'
TAP_BASE = '-netdev tap,id={NETDEV},ifname={TAPIF}'.format(**globals())

TAP_OPTS_ALL = 'script=%s,downscript=%s,br=%s,helper=%s'
def getTapOpts(script, downscript, br, helper):
    out, opts = '',''

    if script != None:      opts += 'script='+script
    if downscript != None:  opts += 'downscript='+downscript
    if br != None:          opts += 'br='+br
    if helper != None:      opts += 'helper='+helper

    if len(opts) > 0:   out = ','+opts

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
MEM_PROTECT_BASE=" -object memory-backend-ram,id={MEMID},size=%s,merge=off".format(**globals())
MEM_PROTECT_BASE+=" -device virtio-balloon-pci,id=balloon0 "
MEM_PROTECT_BASE+=SPACE_NEWL+" -machine type=q35,accel=kvm,mem-merge=off "
#Uses the q35 chipset for better security and disables memory deduplication (mem-merge=off) to prevent side-channel attacks.
#MEM_PROTECT_BASE+="-overcommit mem-lock=on "

MEM_BASE = '-m %s'
getMem = lambda mSize, opts: MEM_BASE % mSize + SPACE_NEWL + (opts % mSize)

## PRIV-DROP
PRIV_DROP_OPTS_BASE = 'async-teardown=on' #,chroot=dir
PRIV_DROP           = '-run-with user=$(whoami)'
getPrivDrop = lambda opts: PRIV_DROP + ',%s' % opts

## GRAPHIC
#_no_graphic="-vga none -nographic -display none -monitor none "
GRAPHIC_NO="-display none"
GRAPHIC_GTK="-display gtk"
#GRAPHIC_QXL="-device qxl-vga -display spice-app "
#Designed for virtualized environments, reducing attack surface,
#Isolated from the host's display server.Requires SPICE configuration and client sw.

GRAPHIC_MODES = (GRAPHIC_GTK, GRAPHIC_NO,)

## MONITOR
MONITOR_STDIO = '-monitor stdio'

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
    p = ArgumentParser(description = __doc__,
                       formatter_class = RawTextHelpFormatter)
    # DISKs
    p.add_argument('osDisk', help = "disk file with guest vm OS")
    p.add_argument('--osDiskOpts', default = DISK_SAFE)
    p.add_argument('--disksRo', action='store_true',
                   help = "open disk image files in ReadOnly mode " + \
                          "(use commit all in monitor to stil lsave")

    #additional disk
    p.add_argument('--addDisksOpts', default = DISK_SAFE,
                   help = "Opts for additional disks")

    p.add_argument('--addDisks', metavar = 'N', type = str, nargs = '+', default = [],
                   help = "additional disks' list to configure with --addDisksOpts")

    # CPU
    p.add_argument('--ncpu', type = int, default = cpu_count())
    p.add_argument('--cpuOpts', default = CPU_BASE_OPTS)

    # MEM
    MEM_PROTECT_BASE

    # PRIV-DROP
    p.add_argument('--privDrop', action = 'store_true',
                   help = "bool if to drop privileges (if qemu run with sudo)")
    p.add_argument('--privDropOpts', default = PRIV_DROP_OPTS_BASE)

    # NET
    p.add_argument('--netMode', choices = [UNET, TAP],  default = UNET)
    ## UNET
    p.add_argument('--usernetRestrict', action = 'store_true', default = UNET_RESTRICT)
    p.add_argument('--usernetFw', metavar = 'N', type = str,
                   default = [UNET_SSH_CUSTOM_FW], help = 'usernet hostfwd ports')
    ## TAP
    p.add_argument('--tapScript')
    p.add_argument('--tapScriptDown')
    p.add_argument('--tapBridge')
    p.add_argument('--tapHelper')

    # MEM
    p.add_argument('--memSize', default = '8g')
    p.add_argument('--memOpts', default = MEM_PROTECT_BASE)

    # GRAPHIC
    p.add_argument('--graphicMode', default = GRAPHIC_NO, choices = GRAPHIC_MODES)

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

    return out

def main(pArgs):
    cmdComponents = {}
    cmd = pArgs.qemu

    #if pArgs.netMode != UNET or pArgs.privDrop:
    if pArgs.privDrop:
        cmd = "sudo " + pArgs.qemu
        cmd += ' ' + getPrivDrop(pArgs.privDropOpts)


    cmdComponents['CPU'] = cpu = ' '+getCpu(pArgs.ncpu, pArgs.cpuOpts)

    cmdComponents['MEM'] = mem = ' '+getMem(pArgs.memSize, pArgs.memOpts)

    osDisk = ' '+getDisk(pArgs.osDisk, pArgs.osDiskOpts, pArgs.disksRo)
    cmdComponents['MAIN_DISK'] = osDisk

    othDisks = [getDisk(dpath, pArgs.addDisksOpts) \
                for dpath in pArgs.addDisks]
    cmdComponents['OTH_DISKS'] = ' '+' '.join(othDisks)

    install = ''
    if len(pArgs.installIso) > 0:
        install = ' '+getInstall(pArgs.installIso)

    if pArgs.netMode == UNET:
        net = ' '+getUnet(pArgs.usernetRestrict, unetPrtFwd(pArgs.usernetFw))
    else:
        net = ' '+getTap(pArgs.tapScript, pArgs.tapScriptDown,
                         pArgs.tapBridge, pArgs.tapHelper)
    cmdComponents['NET'] = net

    cmdComponents['GRAPHIC'] = graphic = ' '+pArgs.graphicMode

    cmdComponents['INSTALL'] = install

    cmdComponents['MONITOR'] = monitor = ' '+pArgs.monitor

    for k,v in cmdComponents.items():   print(k.ljust(15), v, sep='\t->')
    cmd += SPACE_NEWL.join(cmdComponents.values())

    print('\n\n', cmd, sep='')

    return cmd

if __name__ == '__main__':
    pArgs = _argParse()

    cmd = main(pArgs)
    with open(pArgs.cmdOutPath, 'w') as f:
        f.write(BASH_SCRIPT_HEAD + cmd)
        print('written', f.name)
