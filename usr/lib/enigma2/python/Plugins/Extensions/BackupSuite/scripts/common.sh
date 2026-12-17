#!/bin/sh
###############################################################################
#  BackupSuite for Enigma2 - shared launcher logic                            #
#  Written by Lululla - 2026-11-21                                            #
#  License: GPLv3                                                             #
###############################################################################
#        BACKUP SUITE - SHARED LAUNCHER LOGIC (sourced by backup*.sh)         #
#  Every launcher (backupusb.sh, backuphdd.sh, backupmmc.sh, backupnet.sh and #
#  the *-dmm.sh variants) is a thin wrapper that sources this file and calls  #
#        launcher_main <KIND> <lang> <device_type> <media_path>               #
#  The plugin always passes the mount point chosen by the user: it is used    #
#  as-is and never replaced by an auto-detected device. The exit code of the  #
#  backup engine is propagated, so the plugin can tell success from failure.  #

LINE="------------------------------------------------------------"

if tty > /dev/null 2>&1 ; then    # Commandline
    RED='\e[00;31m'
    GREEN='\e[00;32m'
    YELLOW='\e[01;33m'
    BLUE='\e[01;34m'
    PURPLE='\e[01;31m'
    WHITE='\e[00;37m'
else                              # Enigma2 console
    RED='\c00??0000'
    GREEN='\c0000??00'
    YELLOW='\c00????00'
    BLUE='\c0000????'
    PURPLE='\c00?:55>7'
    WHITE='\c00??????'
fi
export RED GREEN YELLOW BLUE PURPLE WHITE LINE

if [ -d "/usr/lib64/enigma2/python/Plugins/Extensions/BackupSuite" ] ; then
    LIBDIR="/usr/lib64"
else
    LIBDIR="/usr/lib"
fi
PLUGINDIR="$LIBDIR/enigma2/python/Plugins/Extensions/BackupSuite"
SCRIPTDIR="$PLUGINDIR/scripts"
export LIBDIR PLUGINDIR SCRIPTDIR

detect_python()
{
    for py in python3 python2 python ; do
        if command -v "$py" > /dev/null 2>&1 ; then
            echo "$py"
            return 0
        fi
    done
    return 1
}

# Sets and exports SHOW for the given language. Falls back to plain echo of
# the message name if Python or message.py are missing, so the backup itself
# is never blocked by the translation layer.
setup_show()
{
    PYTHON="$(detect_python)"
    if [ -n "$PYTHON" ] && [ -f "$PLUGINDIR/message.py" ] ; then
        SHOW="$PYTHON $PLUGINDIR/message.py $1"
    else
        SHOW="echo"
    fi
    export PYTHON SHOW
}

is_dreambox()
{
    for f in /etc/modules-load.d/*dreambox-dvb-modules-dm*.conf ; do
        [ -e "$f" ] && return 0
    done
    return 1
}

# True if $1 is exactly a mount point listed in /proc/mounts
is_mountpoint()
{
    awk -v p="${1%/}" '$2 == p { found = 1 } END { exit !found }' /proc/mounts
}

# First mounted /media/* folder that contains a "backupstick" marker file
find_marked_stick()
{
    for candidate in $(awk '$2 ~ "^/media/" { print $2 }' /proc/mounts) ; do
        for marker in "$candidate"/*[Bb][Aa][Cc][Kk][Uu][Pp][Ss][Tt][Ii][Cc][Kk]* ; do
            if [ -e "$marker" ] ; then
                echo "$candidate"
                return 0
            fi
        done
    done
    return 1
}

free_kb()
{
    df -P -k "$1" 2>/dev/null | awk 'NR == 2 { print $4 }'
}

total_human()
{
    df -h "$1" 2>/dev/null | awk 'NR > 1 { size = $2; free = $4 } END { print size, free }'
}

# Rough upper bound of the space a backup needs, in KB: the used space of the
# root filesystem, doubled (work folder + final image + extra copy/zip of the
# compressed result).
needed_kb()
{
    used=$(df -P -k / 2>/dev/null | awk 'NR == 2 { print $3 }')
    [ -z "$used" ] && used=0
    echo $(( used * 2 ))
}

# True when "/" is on an external USB/SATA/NVMe disk (image started from a
# folder or a partition of that disk) instead of the internal eMMC/NAND.
root_is_external()
{
    dev="$(stat -c %d / 2>/dev/null)"
    [ -z "$dev" ] && return 1
    major=$(( (dev >> 8) & 4095 ))
    case "$major" in
        8|65|66|67|68|69|70|71|128|129|130|131|132|133|134|135|259) return 0 ;;
    esac
    return 1
}

# Only one backup at a time (manual, scheduled, USB trigger). The lock is a
# directory with the PID inside; a lock left by a killed run is taken over.
LOCKDIR="/tmp/.backupsuite.lock"

release_lock()
{
    if [ "$(cat "$LOCKDIR/pid" 2>/dev/null)" = "$$" ] ; then
        rm -f "$LOCKDIR/pid"
        rmdir "$LOCKDIR" 2>/dev/null
    fi
}

take_lock()
{
    if ! mkdir "$LOCKDIR" 2>/dev/null ; then
        oldpid="$(cat "$LOCKDIR/pid" 2>/dev/null)"
        if [ -n "$oldpid" ] && kill -0 "$oldpid" 2>/dev/null ; then
            echo -n "$RED"
            $SHOW "message60"         # Another backup is already running.
            echo "PID $oldpid"
            echo -n "$WHITE"
            exit 1
        fi
        rm -f "$LOCKDIR/pid"
        rmdir "$LOCKDIR" 2>/dev/null
        mkdir "$LOCKDIR" 2>/dev/null || { echo "Cannot create $LOCKDIR" ; exit 1 ; }
    fi
    echo "$$" > "$LOCKDIR/pid"
    trap 'release_lock' EXIT
    trap 'release_lock; exit 130' INT TERM HUP
}

fail()
{
    echo -n "$RED"
    if [ -n "$1" ] ; then
        $SHOW "$1" 2>&1
    fi
    [ -n "$2" ] && echo "$2"
    $SHOW "message15" 2>&1    # Image creation FAILED!
    echo -n "$WHITE"
    exit 1
}

launcher_main()
{
    KIND="$1"
    LANG_CODE="${2:-en}"
    DEVICE_TYPE="${3:-$KIND}"
    MEDIA="$4"
    [ "$MEDIA" = "None" ] && MEDIA=""

    setup_show "$LANG_CODE"
    take_lock

    echo -n "$YELLOW"
    echo "$LINE"
    echo -n "$PURPLE"
    echo "***      BACKUPSUITE FOR ENIGMA2 - FULL IMAGE BACKUP      ***"
    echo "***                by Lululla - 3.0-r14                   ***"
    echo -n "$WHITE"

    # ---- Destination: always the one chosen in the plugin ------------------
    if [ -z "$MEDIA" ] ; then
        # Only when started by hand without a path: USB looks for a stick
        # with a "backupstick" marker, HDD uses /media/hdd.
        case "$KIND" in
            USB) MEDIA="$(find_marked_stick)" ;;
            HDD) is_mountpoint /media/hdd && MEDIA="/media/hdd" ;;
        esac
        [ -z "$MEDIA" ] && fail "message21"
    fi
    MEDIA="${MEDIA%/}"

    case "$MEDIA" in
        ""|/|/media|/tmp|/tmp/*|/var/volatile*)
            fail "message42b" "-> $MEDIA" ;;
    esac
    [ -d "$MEDIA" ] || fail "message42a" "-> $MEDIA"

    # Refuse to write the backup into the running image:
    #  - the destination folder belongs to the "/" mount itself (a folder in
    #    the internal flash, or inside a NeoBoot/OMB image folder), or
    #  - it is on the same device as an internal (eMMC/NAND) root filesystem.
    # A separate mount of an external disk is fine, also when the running
    # image lives in a folder of that disk (NeoBoot, OpenMultiboot, ...).
    MEDIA_MNT="$(df -P "$MEDIA" 2>/dev/null | awk 'NR == 2 { print $NF }')"
    MEDIA_DEV="$(stat -c %d "$MEDIA" 2>/dev/null)"
    ROOT_DEV="$(stat -c %d / 2>/dev/null)"
    if [ "$MEDIA_MNT" = "/" ] ; then
        if root_is_external ; then
            fail "message59" "-> $MEDIA"
        else
            fail "message39" "-> $MEDIA"
        fi
    fi
    if [ -n "$MEDIA_DEV" ] && [ "$MEDIA_DEV" = "$ROOT_DEV" ] && ! root_is_external ; then
        fail "message39" "-> $MEDIA"
    fi

    TESTFILE="$MEDIA/.backupsuite_test_$$"
    if ! touch "$TESTFILE" 2>/dev/null ; then
        fail "message42c" "-> $MEDIA"
    fi
    rm -f "$TESTFILE"

    # ---- Header and free space ----------------------------------------------
    echo -n "$BLUE"
    case "$DEVICE_TYPE" in
        HDD) $SHOW "message20" ;;   # Full back-up to the harddisk
        MMC) $SHOW "message43" ;;   # Full back-up to the MultiMediaCard
        NET) $SHOW "message57" ;;   # Full back-up to the network share
        *)   $SHOW "message22" ;;   # Full back-up direct to USB
    esac
    set -- $(total_human "$MEDIA")
    echo -n " -> $MEDIA (${1:-?}, "
    $SHOW "message16"               # available
    echo "${2:-?})"

    FREE=$(free_kb "$MEDIA")
    NEED=$(needed_kb)
    if [ -n "$FREE" ] && [ "$FREE" -lt "$NEED" ] ; then
        echo -n "$RED"
        $SHOW "message30"           # * * * WARNING * * *
        $SHOW "message42d"          # Insufficient free space!
        printf '%6s' "$(( FREE / 1024 ))" ; $SHOW "message32"
        printf '%6s' "$(( NEED / 1024 ))" ; $SHOW "message33"
        $SHOW "message34"
        echo -n "$WHITE"
        exit 1
    fi

    # HDD and network shares keep dated backups, USB/MMC get the flashable
    # layout in the root of the medium.
    case "$DEVICE_TYPE" in
        HDD|NET) HARDDISK=1 ;;
        *)       HARDDISK=0 ;;
    esac
    export HARDDISK

    if is_dreambox ; then
        ENGINE="$SCRIPTDIR/backupdmm.sh"
    else
        ENGINE="$SCRIPTDIR/backupsuite.sh"
    fi
    if [ ! -f "$ENGINE" ] ; then
        echo -n "$RED"
        echo -n "$ENGINE "
        $SHOW "message05"
        echo -n "$WHITE"
        exit 1
    fi

    sh "$ENGINE" "$MEDIA" "$DEVICE_TYPE" "$LANG_CODE"
    ret=$?
    sync

    echo -n "$YELLOW"
    echo "$LINE"
    if [ "$ret" -eq 0 ] ; then
        echo -n "$GREEN"
        $SHOW "message48"           # Backup completed successfully!
    else
        echo -n "$RED"
        $SHOW "message15"           # Image creation FAILED!
    fi
    echo -n "$WHITE"
    exit "$ret"
}
