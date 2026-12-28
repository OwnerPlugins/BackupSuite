#!/bin/sh
###############################################################################
#  BackupSuite for Enigma2 - multiboot, safe mounts, progress                 #
#  Written by Lululla - 2026-11-21                                            #
#  License: GPLv3                                                             #
###############################################################################
#   BACKUP SUITE - MULTIBOOT HELPERS (sourced by backupsuite.sh/backupdmm.sh) #
#  Finds the kernel of the image that is RUNNING, the same way the openATV    #
#  image backup and ofgwrite do, so a backup made from slot 2/3/4 does not    #
#  get the kernel of slot 1:                                                  #
#   1. kernel=/dev/...  on the kernel command line (rootsubdir multiboot,     #
#      e.g. h7/sf8008/hisilicon, eMMC or NAND /dev/mtdN)                      #
#   2. kernel=/linuxrootfsN/zImage + kexec=1 (Vu+ 4K multiboot): the file is  #
#      /zImage inside the running slot                                        #
#   3. devicetree chosen/kerneldev = emmcflash0.kernelN (Broadcom eMMC        #
#      multiboot, e.g. hd51): resolved through the GPT partition names        #
#   4. nothing found: the caller keeps its fixed per-model partition          #

MB_CMDLINE_FILE="${MB_CMDLINE_FILE:-/proc/cmdline}"
MB_KERNELDEV_FILE="${MB_KERNELDEV_FILE:-/sys/firmware/devicetree/base/chosen/kerneldev}"
MB_ROOTDIR="${MB_ROOTDIR:-}"          # prefix for tests only

# Value of NAME=... on the kernel command line (last occurrence wins)
mb_param()
{
    value=""
    for token in $(cat "$MB_CMDLINE_FILE" 2>/dev/null) ; do
        case "$token" in
            "$1"=*) value="${token#*=}" ;;
        esac
    done
    printf '%s' "$value"
}

# Prints "<type> <source>" for the running kernel, type = mtd | blk | file.
# Prints nothing when the running kernel cannot be determined.
# $1 = command that creates /dev/kernel from the devicetree (optional)
mb_running_kernel()
{
    k="$(mb_param kernel)"
    subdir="$(mb_param rootsubdir)"
    case "$k" in
        /dev/mtd*)
            [ -e "$MB_ROOTDIR$k" ] && { echo "mtd $k" ; return 0 ; } ;;
        /dev/*)
            [ -e "$MB_ROOTDIR$k" ] && { echo "blk $k" ; return 0 ; } ;;
        /?*)
            # kexec multiboot: /linuxrootfs1/zImage is /zImage inside the slot
            f="$k"
            [ -n "$subdir" ] && f="${k#/$subdir}"
            [ -f "$MB_ROOTDIR$f" ] && { echo "file $f" ; return 0 ; }
            [ -f "$MB_ROOTDIR$k" ] && { echo "file $k" ; return 0 ; } ;;
    esac
    if [ -f "$MB_KERNELDEV_FILE" ] && grep -q "emmcflash0\." "$MB_KERNELDEV_FILE" 2>/dev/null ; then
        [ -n "$1" ] && $1 > /dev/null 2>&1
        dev="$(readlink "$MB_ROOTDIR/dev/kernel" 2>/dev/null)"
        [ -n "$dev" ] && [ -e "$MB_ROOTDIR$dev" ] && { echo "blk $dev" ; return 0 ; }
    fi
    return 1
}

# Copies the running kernel to $1. Returns 1 if it could not be determined.
# $2 = optional devicetree helper command (see mb_running_kernel)
mb_dump_running_kernel()
{
    set -- "$1" "$2" $(mb_running_kernel "$2")
    [ -z "$3" ] && return 1
    case "$3" in
        mtd)  ${NANDDUMP:-/usr/sbin/nanddump} "$MB_ROOTDIR$4" -qf "$1" ;;
        blk)  dd if="$MB_ROOTDIR$4" of="$1" > /dev/null 2>&1 ;;
        file) cp "$MB_ROOTDIR$4" "$1" ;;
    esac
    [ -s "$1" ] || return 1
    MB_KERNEL_SOURCE="$4"
    return 0
}

# Kernel device of the running slot from the STARTUP file of the boot
# partition ($1), for boxes that do not pass kernel= on the command line.
# STARTUP is the slot of the NEXT boot: it is used only if its root and
# rootsubdir are the ones that are running now.
mb_startup_kernel()
{
    st="" ; mnt=""
    for f in "$MB_ROOTDIR/boot/STARTUP" "$MB_ROOTDIR/boot/start/STARTUP" ; do
        [ -s "$f" ] && { st="$(cat "$f")" ; break ; }
    done
    if [ -z "$st" ] && [ -b "$1" ] ; then
        mnt="/tmp/.backupsuite_boot_$$"
        mkdir -p "$mnt"
        if mount -o ro "$1" "$mnt" 2>/dev/null ; then
            st="$(cat "$mnt/STARTUP" 2>/dev/null)"
            umount "$mnt"
        fi
        rmdir "$mnt" 2>/dev/null
    fi
    s_kernel="" ; s_root="" ; s_sub=""
    for token in $(echo "$st" | tr -d "'\"\r") ; do
        case "$token" in
            kernel=*)     s_kernel="${token#*=}" ;;
            root=*)       s_root="${token#*=}" ;;
            rootsubdir=*) s_sub="${token#*=}" ;;
        esac
    done
    case "$s_kernel" in
        /dev/*) ;;
        *) return 1 ;;
    esac
    [ "$s_root" = "$(mb_param root)" ] || return 1
    [ "$s_sub" = "$(mb_param rootsubdir)" ] || return 1
    [ -e "$MB_ROOTDIR$s_kernel" ] || return 1
    echo "$s_kernel"
}

# Image started by a "folder" multiboot (NeoBoot, OpenMultiboot, Barry Allen
# and similar): prints a short description, nothing for the flash image.
mb_folder_multiboot()
{
    if [ -f "$MB_ROOTDIR/.multinfo" ] ; then
        echo "NeoBoot: $(head -n 1 "$MB_ROOTDIR/.multinfo")"
        return 0
    fi
    for sel in "$MB_ROOTDIR"/omb/open-multiboot/.selected "$MB_ROOTDIR"/omb/open-multiboot/.*-selected ; do
        [ -f "$sel" ] || continue
        name="$(head -n 1 "$sel")"
        case "$name" in
            ""|flash|*-flash) ;;
            *) echo "OpenMultiboot: $name" ; return 0 ;;
        esac
    done
    return 1
}

# Lines describing the running slot, for the log and the imageversion file
mb_describe()
{
    sub="$(mb_param rootsubdir)"
    kd="$(cat "$MB_KERNELDEV_FILE" 2>/dev/null | tr -d '\000')"
    [ -n "$(mb_param root)" ] && echo "Root    = $(mb_param root)${sub:+ ($sub)}"
    [ -n "$(mb_param kernel)" ] && echo "Kernel  = $(mb_param kernel)"
    [ -n "$kd" ] && echo "Bootdev = $kd"
    [ "$(mb_param kexec)" = "1" ] && echo "Multiboot = Vu+ kexec"
    folder="$(mb_folder_multiboot)" && echo "Multiboot = $folder"
    [ -n "$MB_KERNEL_SOURCE" ] && echo "Kernel from = $MB_KERNEL_SOURCE"
    return 0
}

###############################################################################
#  SAFE TEMPORARY MOUNTS                                                      #
#  The whole root is bind-mounted to read it for the backup. That mount is    #
#  made READ-ONLY, so an "rm -rf /tmp/*" by any tool (or a crash that leaves  #
#  it behind) can never delete the running system through it.                 #
###############################################################################

# true if exactly $1 is a mount point
mb_is_mounted()
{
    awk -v p="${1%/}" '$2 == p { f = 1 } END { exit !f }' /proc/mounts
}

# true if $1 or anything below it is a mount point
mb_has_mounts_below()
{
    awk -v p="${1%/}" '$2 == p || index($2, p "/") == 1 { f = 1 } END { exit !f }' /proc/mounts
}

# unmount every stacked layer at $1; fails if something is still mounted
mb_unmount_all()
{
    n=0
    while mb_is_mounted "$1" && [ $n -lt 10 ] ; do
        umount "$1" 2>/dev/null || umount -l "$1" 2>/dev/null
        n=$((n + 1))
    done
    ! mb_is_mounted "$1"
}

# true if the mount at $1 is read-only
mb_is_readonly()
{
    awk -v p="${1%/}" '$2 == p { o = $4 } END { exit !(o == "ro" || o ~ /^ro,/ || o ~ /,ro,/ || o ~ /,ro$/) }' /proc/mounts
}

# remount the bind at $1 read-only; busybox builds differ, so try mount
# first and then the mount() system call through Python
mb_remount_ro()
{
    mount -o remount,ro,bind "$1" 2>/dev/null && mb_is_readonly "$1" && return 0
    mount -o remount,bind,ro "$1" 2>/dev/null && mb_is_readonly "$1" && return 0
    for py in python3 python2 python ; do
        command -v $py > /dev/null 2>&1 || continue
        $py -c '
import ctypes, sys
libc = ctypes.CDLL(None, use_errno=True)
# MS_RDONLY | MS_REMOUNT | MS_BIND
sys.exit(0 if libc.mount(None, sys.argv[1].encode(), None, 1 | 32 | 4096, None) == 0 else 1)
' "$1" 2>/dev/null && mb_is_readonly "$1" && return 0
        break
    done
    return 1
}

# read-only bind mount of / at $1 (stale layers from aborted runs removed)
mb_bind_root()
{
    mb_unmount_all "$1" || return 1
    mkdir -p "$1" || return 1
    mount --bind / "$1" || return 1
    if ! mb_remount_ro "$1" ; then
        echo "Warning: could not make $1 read-only"
    fi
    return 0
}

# rm -rf $1 only if no mount point is inside it (else it would delete the
# content of the mounted filesystem, e.g. the running root)
mb_safe_rmtree()
{
    [ -z "$1" ] && return 1
    [ -e "$1" ] || return 0
    if mb_has_mounts_below "$1" ; then
        echo "Refusing to remove $1: a filesystem is still mounted inside it"
        return 1
    fi
    rm -rf "$1"
}

###############################################################################
#  IMAGE NAME (for the zip file and the imageversion file)                    #
###############################################################################

# "openATV 7.6" style label of the running image
mb_image_label()
{
    label=""
    if [ -f /etc/image-version ] ; then
        d="$(grep -m1 '^distro=' /etc/image-version | cut -d= -f2-)"
        v="$(grep -m1 '^imageversion=' /etc/image-version | cut -d= -f2-)"
        [ -z "$v" ] && v="$(grep -m1 '^version=' /etc/image-version | cut -d= -f2-)"
        label="$(echo "$d $v" | sed 's/^ *//;s/ *$//')"
    fi
    if [ -z "$label" ] && [ -f /etc/issue ] ; then
        # first meaningful line, without the getty escapes (\n \l %h ...)
        label="$(grep -v '^[[:space:]]*$' /etc/issue | head -n 1 | sed 's/\\[a-zA-Z]//g; s/%[a-zA-Z]//g; s/^ *//; s/ *$//')"
    fi
    [ -z "$label" ] && label="image"
    printf '%s' "$label"
}

# the same, safe for a file name: openATV_7.6
mb_image_tag()
{
    mb_image_label | tr -c 'A-Za-z0-9._-' '_' | tr -s '_' | sed 's/^_//; s/_$//' | cut -c1-32
}

###############################################################################
#  PROGRESS (percent, elapsed and remaining time while a long step runs)      #
###############################################################################

MB_BG_PID=""

# stop the running background step (used by the INT/TERM trap: background
# jobs of a script ignore SIGINT, so they must be terminated explicitly)
mb_stop_bg()
{
    if [ -n "$MB_BG_PID" ] ; then
        kill "$MB_BG_PID" 2>/dev/null
        wait "$MB_BG_PID" 2>/dev/null
        MB_BG_PID=""
    fi
}

mb_fmt_time()
{
    printf '%d:%02d' $(( $1 / 60 )) $(( $1 % 60 ))
}

# mb_progress PID TOTAL_KB MODE [FILE]
#   MODE size  : progress = size of FILE
#   MODE fdpos : progress = read position of the process on its stdin
# Prints a line every 5% (or every minute): percent, MB, elapsed, left.
mb_progress()
{
    pid="$1" ; total="$2" ; mode="$3" ; file="$4"
    start=$(date +%s) ; last_pct=-5 ; last_t=0
    while kill -0 "$pid" 2>/dev/null ; do
        sleep 3
        case "$mode" in
            size)  cur=$(stat -c %s "$file" 2>/dev/null) ;;
            fdpos) cur=$(awk '/^pos:/ { print $2 }' "/proc/$pid/fdinfo/0" 2>/dev/null) ;;
        esac
        cur=$(( ${cur:-0} / 1024 ))
        el=$(( $(date +%s) - start ))
        pct=0
        [ "$total" -gt 0 ] && pct=$(( cur * 100 / total ))
        [ $pct -gt 99 ] && pct=99
        if [ $pct -ge $(( last_pct + 5 )) ] || [ $(( el - last_t )) -ge 60 ] ; then
            left=""
            [ $pct -gt 0 ] && left=", ~$(mb_fmt_time $(( el * (100 - pct) / pct ))) left"
            printf '  [%3d%%] %5d / %d MB  %s elapsed%s\n' "$pct" $(( cur / 1024 )) $(( total / 1024 )) "$(mb_fmt_time $el)" "$left"
            last_pct=$pct ; last_t=$el
        fi
    done
}

###############################################################################
#  TOOLS: use the binaries of the image (packages bzip2, mtd-utils, zip...)   #
#  wherever they are installed, instead of fixed paths                        #
###############################################################################

# true if $1 can really be started on this receiver: a binary for another
# CPU (e.g. a MIPS nanddump left on an ARM box by an old package) gives
# "exec format error" (126) or a missing loader/library (127)
mb_runs()
{
    [ -x "$1" ] || return 1
    "$1" --help > /dev/null 2>&1 < /dev/null
    case $? in
        126|127) return 1 ;;
    esac
    return 0
}

# mb_tool NAME : full path of the first working NAME, or /usr/sbin/NAME
mb_tool()
{
    for d in $(echo "$PATH" | tr ':' ' ') /usr/sbin /usr/bin /sbin /bin ; do
        case "$d" in
            /*) mb_runs "$d/$1" && { echo "$d/$1" ; return 0 ; } ;;
        esac
    done
    echo "/usr/sbin/$1"
    return 1
}

# mb_need_tool NAME PACKAGE : path of NAME, installing PACKAGE if missing
mb_need_tool()
{
    mb_tool "$1" > /dev/null && { mb_tool "$1" ; return 0 ; }
    opkg update > /dev/null 2>&1
    opkg install "$2" > /dev/null 2>&1
    # still missing although the package is "installed" (its files were
    # removed or overwritten, e.g. by an old BackupSuite ipk): reinstall it
    mb_tool "$1" > /dev/null || opkg install --force-reinstall "$2" > /dev/null 2>&1
    mb_tool "$1"
}
