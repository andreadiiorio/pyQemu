#!/usr/bin/python3
"""
QEMU command line generator
"""

from os import environ as env
from os import system, cpu_count
#from sys import argv, stderr

import logging
DBGLV = int(env.get("DBGLV", logging.INFO))
LOG = logging.getLogger(__name__)
logging.basicConfig(level=DBGLV)


from argparse import ArgumentParser,RawTextHelpFormatter
YES = ('Y', 'S', '1',)
SPACE_NEWL = ' \\\n'

envIsYes = lambda s: any(s.strip().upper()[0] in k for k in YES)
toInt = lambda s: int("".join((c for c in s if c.isdigit())))
BOOL_QEMU = {True:'on', False:'off'}


USER, HOME = env['USER'], env.get('HOME', '/tmp')
DEBUG = envIsYes(env.get('DEBUG',"False"))

BASH_SHBANG = "#!/bin/bash\n"
BASH_SCRIPT_HEAD = "{BASH_SHBANG}set -ex\n".format(**globals())

##### CONFIGURATIONS
### DISK
#file="$DISK",format=$__diskFormat,
DISK_SAFE = "cache=none,aio=native"
DISK = "-drive file='%s',if=virtio,format=%s,readonly=%s"

def fileRedable(fpath):
    return system('bash -c "test -r \'%s\'"' % fpath) == 0

def whichExists(fpath):
    return system("which '%s'" % fpath) == 0

def getDiskType(dPath):
    assert fileRedable(dPath)

    _ext = dPath.split('.')[-1]
    if 'qcow' in _ext.lower():
        return 'qcow2'
    else:
        return 'raw'

def getDisk(dPath, opts, ro = False):
    out = ''

    #if ro:  out = '-snapshot '

    out += DISK % (dPath, getDiskType(dPath),BOOL_QEMU[ro]) + ',%s' % opts

    return out

#TODO cache may be optimized ?
BDEV_PASSTH_RESTRICT = env.get("BDEV_PASSTH_RESTRICT",'cache=none,discard=ignore')
def getDiskBlockDev(devFilePath, opts, ro = False):
    out = DISK % (devFilePath, getDiskType(devFilePath), BOOL_QEMU[ro])
    out += ',%s' % opts

    #TODO alternatives that leads to file not found like error
    #-blockdev driver=raw,file=/dev/sda2,node-name=drive0,read-only=off,discard=ignore,
    #-device virtio-blk-pci,drive=drive0

    return out

### MISC - AUX
def mapKOf(v, d):
    """Returns key maping value @v of dict @d"""
    assert v in d.values()
    for _k, _v in d.items():
        if _v == v:     return _k

    assert False, "Shouldn't be here!"

def mapK(d, k):
    assert k in d, "K:%s not in %s" % (str(k), str(d.keys()))
    return d[k]

def argParseDictOpts(parser, name, d, dflt):
    parser.add_argument(name, default = mapKOf(dflt, d),
                        type = lambda k: mapK(d,k),
                        choices = d.values())


# NET
NETDEV = "net0"
NETDEV_BASE = "-device virtio-net-pci,netdev={NETDEV}".format(**globals())

TAP = 'TAP'
TAPIF = 'tap0'
_TAP_BASE = '{NETDEV_BASE} -netdev tap,id={NETDEV}'.format(**globals())
TAP_BASE = '{_TAP_BASE},ifname={TAPIF}'.format(**globals())
TAP_HELPER_BRIDGE_UMODE= _TAP_BASE+',helper=/usr/lib/qemu/qemu-bridge-helper,br=virbr0'

_isScriptStr = lambda s: not fileRedable(s) and s != 'no' and len(s) > 11 and \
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

TAP_SCRIPT_PATH = '{HOME}/tap_%s.sh'.format(**globals())
def getTapOpts(script='no', downscript='no', br = None, helper = None):
    out, opts = '',''
    def _wrInScriptIfCode(s, kind):
        if _isScriptStr(s.strip()):
            outPath = TAP_SCRIPT_PATH % kind
            with open(outPath, 'w') as f:
                f.write(BASH_SCRIPT_HEAD)
                f.write(s)
            system('chmod 0700 "%s"' % outPath)


            return outPath
        return s

    if script != None:      opts += ',script='     + _wrInScriptIfCode(script, 'scr')
    if downscript != None:  opts += ',downscript=' + _wrInScriptIfCode(downscript, 'dscr')
    if br != None:          opts += ',br='         + _wrInScriptIfCode(br, 'br')
    if helper != None:      opts += ',helper=' + _wrInScriptIfCode(helper, 'helper')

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

MEM_OPTS = {(MEM_NO:=""):"", "MEM_PROT_BASE":MEM_PROT_BASE,"MEM_PROT_ADV":MEM_PROT_ADV}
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
    p.add_argument('--disksRo','-ro', action='store_true',
                   help = "open disk image files in ReadOnly mode " + \
                          "(use commit all in monitor to stil lsave")

    #additional disk
    p.add_argument('--addDisksOpts', default = DISK_SAFE,
                   help = "Opts for additional disks")

    p.add_argument('--addDisks', metavar = 'N', type = str, nargs = '+', default = [],
                   help = "additional disks' list to configure with --addDisksOpts")

    p.add_argument('--addDisksBlockDev', metavar = 'N', type = str, nargs = '+', default = [],
                   help = "additional block device disks' list to configure with --addDisksBlockDevOpts")

    p.add_argument('--addDisksBlockDevOpts', default = BDEV_PASSTH_RESTRICT,
                   help = "opts additional block device disks' ")

    # CPU
    p.add_argument('--ncpu', type = int, default = cpu_count())
    p.add_argument('--cpuOpts', default = CPU_BASE_OPTS)

    # MEM
    MEM_PROT_ADV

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
    p.add_argument('--tapHelperBr', action = 'store_true',
                   help = 'use qemu helper bridge script\n(e.g. %s)' % \
                           TAP_HELPER_BRIDGE_UMODE)
    _H_CODE_PATH = """
                   either give
                   - no
                   - path of setup/down script
                   - code to put in a script (at {TAP_SCRIPT_PATH})
                   """.format(**globals())

    p.add_argument('--tapScript', default = TAP_CREATE_CODE, help=_H_CODE_PATH)
    p.add_argument('--tapScriptDown', default = TAP_DOWN_CODE, help=_H_CODE_PATH)
    p.add_argument('--tapBridge', help=_H_CODE_PATH)
    p.add_argument('--tapHelper', help=_H_CODE_PATH)

    # MEM
    p.add_argument('--memSize', default = '8g')
    #p.add_argument('--memOpts', choices=("",MEM_PROT_ADV, MEM_PROT_BASE))
    argParseDictOpts(p, '--memOpts', MEM_OPTS, dflt=MEM_NO)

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

    if 'stdio' in out.graphicMode:  out.monitor = ''

    return out

def main(pArgs):
    cmdComponents = {}
    cmd = pArgs.qemu

    if pArgs.netMode != UNET and not pArgs.privDrop:
        LOG.warning("using netMode != UNET but not configured with " \
                    + "special permission withlater drop.\nAdd permissions?\t[y]/N\t")
        if not "N" in input().strip():
            pArgs.privDrop = True

    if pArgs.privDrop:
        cmd = "sudo " + pArgs.qemu
        cmd += ' ' + getPrivDrop(pArgs.privDropOpts)


    cmdComponents['CPU'] = cpu = ' '+getCpu(pArgs.ncpu, pArgs.cpuOpts)

    cmdComponents['MEM'] = mem = ' '+getMem(pArgs.memSize, pArgs.memOpts)

    osDisk = ' '+getDisk(pArgs.osDisk, pArgs.osDiskOpts, pArgs.disksRo)
    cmdComponents['MAIN_DISK'] = osDisk

    othDisks = [getDisk(dpath, pArgs.addDisksOpts) for dpath in pArgs.addDisks]
    othDisks += [getDisk(dpath, pArgs.addDisksBlockDevOpts) \
                 for dpath in pArgs.addDisksBlockDev]

    cmdComponents['OTH_DISKS'] = ' '+' '.join(othDisks)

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
