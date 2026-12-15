# -*- coding: utf-8 -*-
#
# BackupSuite for Enigma2 - settings screen
# Written by Lululla - 2026-11-21
# License: GPLv3
#
"""BackupSuite settings: destination, schedule, cleanup, USB trigger."""
from __future__ import print_function

from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.config import ConfigSelection, NoSave, configfile, getConfigListEntry
from Components.Sources.StaticText import StaticText
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

from . import _
from .scheduler import (
    WEEKDAYS, backup_target, cfg, cleanup_plan, describe_time, free_mb,
    last_status, next_run_time, run_cleanup, settings_changed
)


def _scale(value):
    try:
        from enigma import getDesktop
        return int(value * getDesktop(0).size().width() / 1280.0)
    except Exception:
        return value


def _setup_skin(name, height, with_status=True):
    w, h = _scale(900), _scale(height)
    list_h = h - _scale(170 if with_status else 70)
    status = (
        '<widget source="status" render="Label" position="{0},{1}" size="{2},{3}" font="Regular;{4}" />'.format(
            _scale(15),
            list_h +
            _scale(20),
            w -
            _scale(30),
            _scale(95),
            _scale(19)) if with_status else "")
    keys = ""
    for i, color in enumerate(("red", "green", "yellow", "blue")):
        x = _scale(15) + i * (w - _scale(30)) // 4
        keys += ('<eLabel position="{0},{1}" size="{2},{3}" backgroundColor="{4}" />'
                 '<widget source="key_{5}" render="Label" position="{6},{7}" size="{8},{9}" '
                 'font="Regular;{10}" valign="center" transparent="1" />').format(x,
                                                                                  h - _scale(45),
                                                                                  _scale(6),
                                                                                  _scale(36),
                                                                                  {"red": "#00e61700",
                                                                                      "green": "#0061e500",
                                                                                      "yellow": "#00e5b243",
                                                                                      "blue": "#000064c7"}[color],
                                                                                  color,
                                                                                  x + _scale(14),
                                                                                  h - _scale(45),
                                                                                  (w - _scale(30)) // 4 - _scale(20),
                                                                                  _scale(36),
                                                                                  _scale(20))
    return (
        '<screen name="{0}" position="center,center" size="{1},{2}" title="BackupSuite">'
        '<widget name="config" position="{3},{3}" size="{4},{5}" scrollbarMode="showOnDemand" />'
        '{6}{7}</screen>').format(name, w, h, _scale(15), w - _scale(30), list_h, status, keys)


class BackupSuiteDays(ConfigListScreen, Screen):
    def __init__(self, session):
        self.skin = _setup_skin("BackupSuiteDays", 400, with_status=False)
        Screen.__init__(self, session)
        self.skinName = "BackupSuiteDays"
        ConfigListScreen.__init__(
            self, [
                getConfigListEntry(
                    WEEKDAYS[i], cfg.days[i]) for i in range(7)])
        self["key_red"] = StaticText(_("Cancel"))
        self["key_green"] = StaticText(_("Save"))
        self["key_yellow"] = StaticText("")
        self["key_blue"] = StaticText("")
        self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
            "red": self.cancel, "cancel": self.cancel,
            "green": self.save, "ok": self.save, "save": self.save,
        }, -2)
        self.onLayoutFinish.append(
            lambda: self.setTitle(
                _("Days for the automatic backup")))

    def save(self):
        if not any(cfg.days[i].value for i in range(7)):
            self.session.open(
                MessageBox,
                _("Choose at least one day!"),
                MessageBox.TYPE_ERROR,
                timeout=6)
            return
        for i in range(7):
            cfg.days[i].save()
        self.close(True)

    def cancel(self):
        for i in range(7):
            cfg.days[i].cancel()
        self.close(False)


class BackupSuiteSetup(ConfigListScreen, Screen):
    def __init__(self, session):
        self.skin = _setup_skin("BackupSuiteSetup", 620)
        Screen.__init__(self, session)
        self.skinName = "BackupSuiteSetup"
        self.destination = NoSave(
            ConfigSelection(
                choices=self.destinationChoices(),
                default=cfg.destination.value))
        self.days_entry = NoSave(
            ConfigSelection(
                choices=[
                    ("days", _("Press OK"))], default="days"))
        self["key_red"] = StaticText(_("Cancel"))
        self["key_green"] = StaticText(_("Save"))
        self["key_yellow"] = StaticText(_("Clean now"))
        self["key_blue"] = StaticText("")
        self["status"] = StaticText("")
        ConfigListScreen.__init__(
            self, [], session=session, on_change=self.changed)
        self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
            "red": self.cancel, "cancel": self.cancel,
            "green": self.save, "save": self.save,
            "yellow": self.cleanNow, "ok": self.ok,
        }, -2)
        self.buildList()
        self.onLayoutFinish.append(self.layoutFinished)

    def layoutFinished(self):
        self.setTitle(_("BackupSuite settings"))
        self.updateStatus()

    # ---- list ----------------------------------------------------------
    def destinationChoices(self):
        from .plugin import get_available_backup_devices, get_mounted_network_shares
        choices = [("", _("Not set"))]
        for dev in get_available_backup_devices():
            choices.append(
                (dev["path"], "{0} ({1})".format(
                    dev["desc"], dev["path"])))
        for share in get_mounted_network_shares():
            choices.append((share["mountpoint"], "{0} {1} ({2})".format(
                _("Network Storage"), share["server"], share["mountpoint"])))
        current = cfg.destination.value
        if current and current not in [c[0] for c in choices]:
            choices.append(
                (current, "{0} ({1})".format(
                    current, _("not mounted"))))
        return choices

    def buildList(self):
        entries = [
            getConfigListEntry(_("Backup destination"), self.destination),
            getConfigListEntry(_("Automatic backup"), cfg.schedule),
        ]
        if cfg.schedule.value:
            entries += [
                getConfigListEntry(
                    "    " +
                    _("Start time"),
                    cfg.time),
                getConfigListEntry(
                    "    " +
                    _("Days"),
                    self.days_entry),
                getConfigListEntry(
                    "    " +
                    _("When the receiver is in deep standby"),
                    cfg.deepstandby),
            ]
        entries.append(
            getConfigListEntry(
                _("Delete old backups automatically"),
                cfg.cleanup))
        if cfg.cleanup.value == "keep":
            entries.append(
                getConfigListEntry(
                    "    " +
                    _("Number of backups to keep"),
                    cfg.cleanup_keep))
        elif cfg.cleanup.value == "days":
            entries.append(
                getConfigListEntry(
                    "    " + _("Older than"),
                    cfg.cleanup_days))
        entries += [
            getConfigListEntry(
                _("Start a backup with a *.fbackup file on a USB stick"),
                cfg.usb_trigger),
            getConfigListEntry(
                _("Show a message when the automatic backup ends"),
                cfg.notify),
        ]
        self["config"].list = entries
        self["config"].l.setList(entries)

    def changed(self):
        cur = self["config"].getCurrent()
        if cur and cur[1] in (cfg.schedule, cfg.cleanup):
            self.buildList()
        self.updateStatus()

    def updateStatus(self):
        lines = []
        dest = self.destination.value
        if dest:
            target = backup_target(dest)
            if target is None:
                lines.append(_("Destination not available: {0}").format(dest))
            else:
                lines.append(
                    _("Destination: {0} ({1} MB free)").format(
                        target[1], free_mb(dest)))
        if cfg.schedule.value:
            saved = cfg.destination.value
            cfg.destination.value = dest            # preview with the selection
            lines.append(
                _("Next automatic backup: {0}").format(
                    describe_time(
                        next_run_time())))
            cfg.destination.value = saved
        lines.append(last_status())
        self["status"].setText("\n".join(lines))

    # ---- keys ----------------------------------------------------------
    def ok(self):
        cur = self["config"].getCurrent()
        if cur and cur[1] is self.days_entry:
            self.session.openWithCallback(
                lambda *a: self.updateStatus(), BackupSuiteDays)
        elif hasattr(ConfigListScreen, "keyOK"):
            ConfigListScreen.keyOK(self)

    def cleanNow(self):
        dest = self.destination.value
        mode = cfg.cleanup.value if cfg.cleanup.value != "off" else "keep"
        plan = cleanup_plan(dest, mode=mode)
        if not dest:
            self.session.open(
                MessageBox,
                _("Choose a backup destination first."),
                MessageBox.TYPE_INFO)
            return
        if not plan:
            self.session.open(
                MessageBox,
                _("There are no old backups to delete."),
                MessageBox.TYPE_INFO,
                timeout=8)
            return
        names = "\n".join(p.replace(dest, "").lstrip("/") for p in plan[:12])
        if len(plan) > 12:
            names += "\n..."
        self.session.openWithCallback(
            lambda answer: answer and self.doClean(
                dest, mode), MessageBox, _("Delete these {0} old backups?").format(
                len(plan)) + "\n\n" + names, MessageBox.TYPE_YESNO, default=False)

    def doClean(self, dest, mode):
        removed = run_cleanup(dest, mode=mode)
        self.session.open(
            MessageBox,
            _("{0} old backups removed.").format(removed),
            MessageBox.TYPE_INFO,
            timeout=8)
        self.updateStatus()

    def save(self):
        if cfg.schedule.value and not self.destination.value:
            self.session.open(
                MessageBox,
                _("Choose a backup destination for the automatic backup."),
                MessageBox.TYPE_ERROR)
            return
        cfg.destination.value = self.destination.value
        for entry in self["config"].list:
            entry[1].save()
        cfg.destination.save()
        configfile.save()
        settings_changed()
        self.close(True)

    def cancel(self):
        for item in (
                cfg.schedule,
                cfg.time,
                cfg.deepstandby,
                cfg.cleanup,
                cfg.cleanup_keep,
                cfg.cleanup_days,
                cfg.usb_trigger,
                cfg.notify):
            item.cancel()
        self.close(False)
