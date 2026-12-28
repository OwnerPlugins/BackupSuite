# -*- coding: utf-8 -*-
#
# BackupSuite for Enigma2
# Modified by Lululla - 2026-11-21: version 3.0-r12, translation fallback
# Modified by Lululla - 2026-12-15: version 3.0-r13, missing modules added
# Modified by Lululla - 2026-12-17: version 3.0-r14, architecture independent package
# Modified by Lululla - 2026-12-28: version 3.0-r15, Vu+ Duo 4K Lite
#

from __future__ import print_function
from Components.Language import language
from Tools.Directories import resolveFilename, SCOPE_PLUGINS
import gettext
import os

PluginLanguageDomain = "BackupSuite"
PluginLanguagePath = "Extensions/BackupSuite/locale"
__version__ = "3.0-r15"
LOGFILE = "/tmp/BackupSuite.log"
VERSIONFILE = "imageversion"
ENIGMA2VERSIONFILE = "/tmp/enigma2version"
OFGWRITE_BIN = "/usr/bin/ofgwrite"


def localeInit():
    lang = language.getLanguage()[:2]
    os.environ["LANGUAGE"] = lang
    gettext.bindtextdomain(
        PluginLanguageDomain,
        resolveFilename(
            SCOPE_PLUGINS,
            PluginLanguagePath))


def _(txt):
    translated = gettext.dgettext(PluginLanguageDomain, txt)
    if translated == txt:
        # not translated by the plugin: try the enigma2 catalog
        translated = gettext.gettext(txt)
    return translated


localeInit()
language.addCallback(localeInit)
