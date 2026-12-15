# -*- coding: utf-8 -*-
#
# BackupSuite for Enigma2 - settings, scheduled backups, cleanup, USB trigger
# Written by Lululla - 2026-11-21
# License: GPLv3
#
"""
BackupSuite - settings, scheduled backups, cleanup of old backups and the
USB trigger file (*.fbackup).

Design notes:
- a scheduled backup never starts during a recording (it is postponed),
- only one backup runs at a time (lock in scripts/common.sh),
- the cleanup only removes the dated folders BackupSuite itself creates
  (fullbackup_<model>/YYYYMMDD_HHMM) and its own zip files, never the
  newest backup, and never anything that has a filesystem mounted inside.
"""
from __future__ import print_function

import re
import time
from datetime import date, datetime, timedelta
from mimetypes import add_type
from os import listdir, remove, statvfs
from os.path import basename, dirname, getmtime, isdir, isfile, islink, join, realpath
from shutil import rmtree

from Components.config import (
    config, ConfigClock, ConfigSelection, ConfigSubDict, ConfigSubsection,
    ConfigText, ConfigYesNo
)

from . import _

FBACKUP_MIME = "application/x-backupsuite"
add_type(FBACKUP_MIME, ".fbackup")

DATED_FOLDER = re.compile(r"^\d{8}_\d{4}$")
BACKUP_ZIP = re.compile(r"^backup-.+\.zip$")
POSTPONE_MINUTES = 30
MAX_POSTPONES = 6               # 3 hours, then the run is skipped

WEEKDAYS = (_("Monday"), _("Tuesday"), _("Wednesday"), _("Thursday"),
            _("Friday"), _("Saturday"), _("Sunday"))

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
config.plugins.backupsuite = ConfigSubsection()
cfg = config.plugins.backupsuite
cfg.destination = ConfigText(default="", fixed_size=False)
cfg.schedule = ConfigYesNo(default=False)
cfg.time = ConfigClock(default=((3 * 60) + 0) * 60)            # 03:00
cfg.days = ConfigSubDict()
for _i in range(7):
    cfg.days[_i] = ConfigYesNo(default=True)
cfg.deepstandby = ConfigSelection(default="no", choices=[
    ("no", _("No")),
    ("wakeup", _("Wake up for the backup")),
    ("shutdown", _("Wake up, then back to deep standby")),
])
cfg.cleanup = ConfigSelection(default="off", choices=[
    ("off", _("No")),
    ("keep", _("Keep only the newest backups")),
    ("days", _("Delete backups older than")),
])
cfg.cleanup_keep = ConfigSelection(
    default="3", choices=[
        str(i) for i in range(
            1, 11)])
cfg.cleanup_days = ConfigSelection(default="30", choices=[
    ("7", _("1 week")), ("14", _("2 weeks")), ("30", _("1 month")),
    ("60", _("2 months")), ("90", _("3 months")), ("180", _("6 months")),
])
cfg.usb_trigger = ConfigYesNo(default=False)
cfg.notify = ConfigYesNo(default=True)
cfg.last_run = ConfigText(default="", fixed_size=False)
cfg.last_result = ConfigText(default="", fixed_size=False)


def _plugin():
    # plugin.py imports this module: import it lazily to avoid a cycle
    from . import plugin
    return plugin


# --------------------------------------------------------------------------
# Schedule
# --------------------------------------------------------------------------

def next_run_time(now=None):
    """Next scheduled start (epoch seconds) after now, or -1."""
    if not cfg.schedule.value or not cfg.destination.value:
        return -1
    now = int(time.time() if now is None else now)
    hour, minute = cfg.time.value[0], cfg.time.value[1]
    today = date.fromtimestamp(now)
    for add in range(0, 8):
        day = today + timedelta(days=add)
        if not cfg.days[day.weekday()].value:
            continue
        start = int(
            time.mktime(
                datetime(
                    day.year,
                    day.month,
                    day.day,
                    hour,
                    minute).timetuple()))
        if start > now + 30:
            return start
    return -1


def describe_time(epoch):
    if epoch <= 0:
        return _("never")
    t = time.localtime(epoch)
    return "{0} {1}".format(
        WEEKDAYS[t.tm_wday], time.strftime("%d.%m.%Y %H:%M", t))


# --------------------------------------------------------------------------
# Destination
# --------------------------------------------------------------------------

def mount_info(path):
    """(device, mountpoint, fstype) of the filesystem that holds path."""
    path = realpath(path)
    best = ("", "/", "")
    try:
        with open("/proc/mounts") as f:
            for line in f:
                parts = line.split()
                if len(parts) < 3:
                    continue
                mnt = parts[1].replace("\\040", " ")
                if (path == mnt or path.startswith(mnt.rstrip(
                        "/") + "/")) and len(mnt) >= len(best[1]):
                    best = (parts[0], mnt, parts[2])
    except (IOError, OSError):
        pass
    return best


def backup_target(path):
    """(device_type, media_path, script) for a destination, or None."""
    if not path or not isdir(path):
        return None
    p = _plugin()
    device, mountpoint, fstype = mount_info(path)
    if mountpoint == "/":
        return None                         # would write into the running image
    if fstype.lower() in p.NETWORK_FS:
        media = path if basename(path.rstrip(
            "/")) == "backup" else join(path, "backup")
        return (
            "NET",
            media,
            join(
                p.SCRIPTS_DIR,
                p.DEVICE_PROFILES["NET"]["script"]))
    dtype = p.get_device_type(device, "", mountpoint)
    return (
        dtype,
        path,
        join(
            p.SCRIPTS_DIR,
            p.DEVICE_PROFILES[dtype]["script"]))


def free_mb(path):
    try:
        st = statvfs(path)
        return int(st.f_bavail * st.f_frsize // (1024 * 1024))
    except OSError:
        return -1


# --------------------------------------------------------------------------
# Cleanup of old backups
# --------------------------------------------------------------------------

def _dated_backups(root):
    """[(timestamp, path)] of BackupSuite dated folders under root."""
    found = []
    try:
        entries = listdir(root)
    except OSError:
        return found
    for entry in entries:
        top = join(root, entry)
        if not entry.startswith(
                "fullbackup_") or not isdir(top) or islink(top):
            continue
        try:
            subs = listdir(top)
        except OSError:
            continue
        for sub in subs:
            path = join(top, sub)
            if not DATED_FOLDER.match(sub) or islink(path) or not isdir(path):
                continue
            if not isfile(join(path, "imageversion")):
                continue                    # not made by BackupSuite
            try:
                stamp = int(time.mktime(time.strptime(sub, "%Y%m%d_%H%M")))
            except ValueError:
                continue
            found.append((stamp, path))
    return found


def _backup_zips(root):
    folder = join(root, "imagebackups")
    found = []
    try:
        entries = listdir(folder)
    except OSError:
        return found
    for entry in entries:
        path = join(folder, entry)
        if BACKUP_ZIP.match(entry) and isfile(path) and not islink(path):
            try:
                found.append((int(getmtime(path)), path))
            except OSError:
                pass
    return found


def _select_old(items, mode, keep, days, now):
    """Items to delete. The newest item is always kept."""
    items = sorted(items, reverse=True)
    if len(items) <= 1:
        return []
    if mode == "keep":
        return [path for _stamp, path in items[max(1, keep):]]
    if mode == "days":
        limit = now - days * 86400
        return [path for stamp, path in items[1:] if stamp < limit]
    return []


def cleanup_plan(destination, mode=None, keep=None, days=None, now=None):
    """Paths that a cleanup would delete for this destination."""
    mode = mode or cfg.cleanup.value
    if mode == "off" or not destination or not isdir(destination):
        return []
    keep = int(keep if keep is not None else cfg.cleanup_keep.value)
    days = int(days if days is not None else cfg.cleanup_days.value)
    now = int(time.time() if now is None else now)
    roots = [destination]
    if isdir(join(destination, "backup")):
        roots.append(join(destination, "backup"))      # network shares
    plan = []
    for root in roots:
        plan += _select_old(_dated_backups(root), mode, keep, days, now)
        plan += _select_old(_backup_zips(root), mode, keep, days, now)
    return plan


def _safe_to_delete(path, destination):
    p = _plugin()
    real = realpath(path)
    base = realpath(destination).rstrip("/") + "/"
    if not real.startswith(base) or real == base.rstrip("/"):
        return False
    if isdir(real):
        from os.path import ismount
        return not ismount(real) and not p.has_mounts_below(real)
    return isfile(real)


def run_cleanup(destination, **kwargs):
    """Delete old backups; returns the number of removed items."""
    removed = 0
    for path in cleanup_plan(destination, **kwargs):
        if not _safe_to_delete(path, destination):
            print("[BackupSuite] cleanup: refusing {0}".format(path))
            continue
        try:
            if isdir(path):
                rmtree(path)
            else:
                remove(path)
            removed += 1
            print("[BackupSuite] cleanup: removed {0}".format(path))
        except OSError as e:
            print("[BackupSuite] cleanup: {0}: {1}".format(path, e))
    # drop fullbackup_<model> folders left empty
    for root in (destination, join(destination, "backup")):
        try:
            for entry in listdir(root):
                top = join(root, entry)
                if entry.startswith("fullbackup_") and isdir(
                        top) and not islink(top) and not listdir(top):
                    from os import rmdir
                    rmdir(top)
        except OSError:
            pass
    return removed


# --------------------------------------------------------------------------
# Background backup (no console: scheduled runs)
# --------------------------------------------------------------------------

class BackgroundBackup(object):
    def __init__(self, target, callback):
        from enigma import eConsoleAppContainer
        self.callback = callback
        self.container = eConsoleAppContainer()
        self.container.appClosed.append(self.finished)
        self.container.dataAvail.append(self.data)
        dtype, media, script = target
        p = _plugin()
        p.write_enigma2_version()
        cmd = p.backup_command(script, dtype, media)
        print("[BackupSuite] background backup: {0}".format(cmd))
        if self.container.execute(cmd):
            self.finished(-1)

    def data(self, data):
        pass

    def finished(self, retval):
        cb, self.callback = self.callback, None
        if cb:
            cb(retval)


# --------------------------------------------------------------------------
# Scheduler
# --------------------------------------------------------------------------

def _was_timer_wakeup():
    for module in ("Tools.StbHardware", "Tools.DreamboxHardware"):
        try:
            mod = __import__(module, fromlist=["getFPWasTimerWakeup"])
            return bool(mod.getFPWasTimerWakeup())
        except Exception:
            continue
    return False


def recording_soon(session, minutes=10):
    """True if a recording is running or starts within minutes."""
    try:
        if session.nav.getRecordings():
            return True
    except Exception:
        pass
    try:
        nxt = session.nav.RecordTimer.getNextRecordingTime()
        if nxt > 0 and nxt - time.time() < minutes * 60:
            return True
    except Exception:
        pass
    return False


class BackupScheduler(object):
    def __init__(self, session):
        from enigma import eTimer
        self.session = session
        self.timer = eTimer()
        self.timer.callback.append(self.onTimer)
        self.backup = None
        self.postponed = 0
        self.woke_for_backup = self.checkWakeup()
        if self.woke_for_backup:
            print("[BackupSuite] woke up from deep standby for the scheduled backup")
            self.goToStandby()
            self.timer.startLongTimer(60)       # let the system settle first
        else:
            self.update()

    # ---- timing ------------------------------------------------------
    def checkWakeup(self, now=None):
        if cfg.deepstandby.value == "no" or not _was_timer_wakeup():
            return False
        now = int(time.time() if now is None else now)
        start = next_run_time(now - 600)
        return start > 0 and abs(start - now) <= 600

    def update(self):
        self.timer.stop()
        start = next_run_time()
        if start > 0:
            self.timer.startLongTimer(max(1, start - int(time.time())))
            print(
                "[BackupSuite] next scheduled backup: {0}".format(
                    describe_time(start)))
        return start

    def goToStandby(self):
        try:
            from Screens import Standby
            from Tools import Notifications
            if Standby.inStandby is None:
                Notifications.AddNotification(Standby.Standby)
        except Exception:
            pass

    # ---- run ---------------------------------------------------------
    def onTimer(self):
        self.timer.stop()
        if self.backup is not None:
            return
        target = backup_target(cfg.destination.value)
        if target is None:
            self.done(
                _("Skipped: backup destination not available ({0})").format(
                    cfg.destination.value), False)
            return
        if recording_soon(self.session) or _plugin().backup_running():
            if self.postponed < MAX_POSTPONES:
                self.postponed += 1
                print(
                    "[BackupSuite] scheduled backup postponed ({0})".format(
                        self.postponed))
                self.timer.startLongTimer(POSTPONE_MINUTES * 60)
                return
            self.done(_("Skipped: recording or another backup running"), False)
            return
        self.postponed = 0
        self.backup = BackgroundBackup(target, self.finished)

    def finished(self, retval):
        self.backup = None
        if retval == 0:
            removed = run_cleanup(
                cfg.destination.value) if cfg.cleanup.value != "off" else 0
            text = _("Backup completed successfully!")
            if removed:
                text += " " + _("{0} old backups removed.").format(removed)
            self.done(text, True)
        else:
            self.done(_plugin().failure_message(), False)

    def done(self, text, success):
        cfg.last_run.value = str(int(time.time()))
        cfg.last_result.value = text.split("\n")[0][:200]
        cfg.last_run.save()
        cfg.last_result.save()
        try:
            from Components.config import configfile
            configfile.save()
        except Exception:
            pass
        print("[BackupSuite] scheduled backup: {0}".format(text))
        self.notify(text, success)
        woke, self.woke_for_backup = self.woke_for_backup, False
        self.update()
        if woke and cfg.deepstandby.value == "shutdown":
            self.backToDeepStandby()

    def notify(self, text, success):
        if not cfg.notify.value:
            return
        try:
            from Screens import Standby
            if Standby.inStandby is not None:
                return
            from Screens.MessageBox import MessageBox
            from Tools.Notifications import AddPopup
            AddPopup(
                "BackupSuite\n" + text,
                MessageBox.TYPE_INFO if success else MessageBox.TYPE_ERROR,
                timeout=20,
                id="BackupSuiteScheduled")
        except Exception:
            pass

    def backToDeepStandby(self):
        try:
            from Screens import Standby
            if Standby.inStandby is None or Standby.inTryQuitMainloop:
                return                      # the user is watching: stay on
            if recording_soon(self.session, 15):
                return
            self.session.open(Standby.TryQuitMainloop, 1)
        except Exception as e:
            print("[BackupSuite] deep standby: {0}".format(e))


scheduler = None


def autostart(reason, session=None, **kwargs):
    global scheduler
    if reason == 0 and session is not None and scheduler is None:
        scheduler = BackupScheduler(session)


def get_next_wakeup():
    if scheduler is None or cfg.deepstandby.value == "no":
        return -1
    return next_run_time()


def settings_changed():
    if scheduler is not None:
        scheduler.update()


# --------------------------------------------------------------------------
# USB trigger: a file *.fbackup on a stick starts a backup to that stick
# --------------------------------------------------------------------------

def filescan_open(list, session, **kwargs):
    try:
        path = list[0].path
    except Exception:
        return
    folder = dirname(path)
    mountpoint = mount_info(folder)[1]
    target = backup_target(mountpoint) if mountpoint.startswith(
        "/media/") else None
    from Screens.MessageBox import MessageBox
    if target is None:
        session.open(
            MessageBox,
            _("No valid backup destination: {0}").format(folder),
            MessageBox.TYPE_ERROR)
        return

    def answer(result):
        if result:
            _plugin().start_console_backup(
                session, target[0], target[1], target[2])

    session.openWithCallback(
        answer, MessageBox,
        _("Do you want to make a backup to {0}?\n\nThis may take several minutes.").format(mountpoint),
        MessageBox.TYPE_YESNO)


def start_filescan(**kwargs):
    if not cfg.usb_trigger.value:
        return []
    try:
        from Components.Scanner import Scanner, ScanPath
    except ImportError:
        return []
    return [Scanner(
        mimetypes=[FBACKUP_MIME],
        paths_to_scan=[ScanPath(path="", with_subdirs=False)],
        name="BackupSuite",
        description=_("Create a full backup"),
        openfnc=filescan_open)]


def last_status():
    """One line about the last scheduled run."""
    try:
        when = int(cfg.last_run.value or 0)
    except ValueError:
        when = 0
    if not when:
        return _("No scheduled backup made yet")
    return "{0}: {1}".format(describe_time(when), cfg.last_result.value)
