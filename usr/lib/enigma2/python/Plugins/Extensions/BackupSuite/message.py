# -*- coding: utf-8 -*-
#
# BackupSuite for Enigma2 - console messages for the backup scripts
# Written by Lululla - 2026-11-21
# License: GPLv3
#
"""
Prints the translated BackupSuite console messages used by the shell scripts.

Usage:  python message.py <lang> <message_name>

Messages whose name is in NO_NEWLINE are printed without a trailing newline,
so the scripts can append values on the same line (sizes, paths, ...).
An unknown message name is printed as-is instead of raising a traceback,
so a missing entry never breaks a running backup.
"""
from __future__ import print_function

import gettext
import sys
from os import environ
from os.path import isdir

if isdir("/usr/lib64/enigma2/python/Plugins/Extensions/BackupSuite"):
    LOCALE_PATH = "/usr/lib64/enigma2/python/Plugins/Extensions/BackupSuite/locale"
else:
    LOCALE_PATH = "/usr/lib/enigma2/python/Plugins/Extensions/BackupSuite/locale"

DOMAIN = "BackupSuite"


def _(txt):
    return txt


# msgids are kept identical to the original BackupSuite so existing
# translations keep working.
MESSAGES = {
    "message01": _("No supported receiver found!"),
    "message02": _("BACK-UP TOOL, FOR MAKING A COMPLETE BACK-UP"),
    "message03": _("Please be patient, a backup will now be made, this will take about: "),
    "message04": _(" size to be backed up: "),
    "message05": _("not found, the backup process will be aborted!"),
    "message06": _("Some information about the task"),
    "message06a": _("Create: root.ubifs"),
    "message07": _("Create: kerneldump"),
    "message09": _("Additional backup -> "),
    "message10": _("USB Image created in: "),
    "message11": _("and there is made an extra copy in: "),
    "message14": _("Please check the manual of the receiver on how to restore the image."),
    "message15": _("Image creation FAILED!"),
    "message16": _("available "),
    "message17": _("There is a valid USB-flashdrive detected in one of the USB-ports, therefore an extra copy of the back-up image will now be copied to that USB-flashdrive."),
    "message19": _("Backup finished and copied to your USB-flashdrive."),
    "message20": _("Full back-up to the harddisk"),
    "message21": _("There is NO valid USB-stick found, so I've got nothing to do."),
    "message22": _("Full back-up direct to USB"),
    "message23": _("The content of the folder is:"),
    "message24": _("Time required for this process: "),
    "message25": _("minutes"),
    "message26": _("Backup done with: "),
    "message27": _("KB per second"),
    "message28": _("Most likely this back-up can't be restored because of it's size, it's simply too big to restore. This is a limitation of the bootloader not of the back-up or the BackupSuite."),
    "message29": _("There COULD be a problem with restoring this back-up because the size of the back-up comes close to the maximum size. This is a limitation of the bootloader not of the back-up or the BackupSuite."),
    "message30": _("* * * WARNING * * *"),
    "message31": _(" to make a back-up!"),
    "message32": _(" MB available space"),
    "message33": _(" MB needed space"),
    "message34": _("The program will abort, please try another medium with more free space to create your back-up."),
    "message35": _("is not executable..."),
    "message36": _("Using your own custom lookuptable.txt from the folder /etc"),
    "message37": _("Version unknown, probably not installed the right way."),
    "message38": _("not installed yet, now installing"),
    "message39": _("Probably you are trying to make the back-up in flash memory"),
    "message40": _("No additional USB-stick found to copy an extra backup"),
    "message41": _("Installed packages contained in this backup:"),
    "message42": _("NFI Image created in: "),
    "message42a": _("Directory does not exist!"),
    "message42b": _("Invalid backup destination!"),
    "message42c": _("Write permission denied!"),
    "message42d": _("Insufficient free space!"),
    "message42e": _("Failed to create backup directories!"),
    "message43": _("Full back-up to the MultiMediaCard"),
    "message44": _("Backup started..."),
    "message45": _("Phase 1/3: Preparing backup environment"),
    "message46": _("Phase 2/3: Creating backup image"),
    "message47": _("Phase 3/3: Finalizing backup"),
    "message48": _("Backup completed successfully!"),
    "message49a": _("Backup size:"),
    "message50a": _("Backup created in:"),
    "message51": _("Dumping kernel (25%)"),
    "message52": _("Creating root filesystem (50%)"),
    "message53": _("Assembling image (75%)"),
    "message54": _("Making extra copy (90%)"),
    "message55": _("Finalizing (95%)"),
    "message56": _("Backup complete (100%)"),
    "message57": _("Full back-up to the network share"),
    "message58": _("Refusing to delete an unsafe path:"),
    "message59": _("The destination is inside the running image, choose another device."),
    "message60": _("Another backup is already running."),
    "message61": _("Image created in: "),
}

NO_NEWLINE = (
    "message03", "message04", "message06a", "message09", "message10",
    "message11", "message16", "message20", "message22", "message24",
    "message26", "message42", "message43", "message49a", "message50a",
    "message57", "message58", "message61",
)


def main(argv):
    if len(argv) < 3:
        return 1
    lang, name = argv[1], argv[2]
    if lang:
        environ["LANGUAGE"] = lang
    gettext.bindtextdomain(DOMAIN, LOCALE_PATH)
    text = MESSAGES.get(name)
    if text is None:
        text = name
    else:
        text = gettext.dgettext(DOMAIN, text)
    if name in NO_NEWLINE:
        sys.stdout.write(text)
    else:
        print(text)
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
