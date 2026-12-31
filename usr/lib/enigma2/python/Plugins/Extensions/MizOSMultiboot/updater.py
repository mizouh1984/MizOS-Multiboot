# -*- coding: utf-8 -*-
from __future__ import print_function
import json
import os
import re
from enigma import eConsoleAppContainer, eTimer
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.Standby import TryQuitMainloop
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.ScrollLabel import ScrollLabel

from . import PLUGIN_VERSION
from .mizos_lang import _

GITHUB_REPO = "mizouh1984/MizOS-Multiboot"
GITHUB_API_URL = "https://api.github.com/repos/%s/releases/latest" % GITHUB_REPO
UPDATE_IPK_PATH = "/tmp/mizos_update.ipk"
UPDATE_LOG_PATH = "/tmp/mizos_update.log"
PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))

_BG_CHECK_STATE = {"container": None, "timer": None, "timer_conn": None, "buffer": [], "done": False}


def parse_version(ver_text):
    nums = re.findall(r"\d+", str(ver_text or "0"))
    return tuple(int(n) for n in nums[:4]) or (0,)


def is_newer_version(remote_ver, local_ver):
    r = parse_version(remote_ver)
    l = parse_version(local_ver)
    max_len = max(len(r), len(l))
    r = r + (0,) * (max_len - len(r))
    l = l + (0,) * (max_len - len(l))
    return r > l


def parse_release_json(payload):
    data = json.loads(payload)
    tag = str(data.get("tag_name") or data.get("name") or "").strip().lstrip("vV")
    body = str(data.get("body") or "").strip()
    assets = data.get("assets") or []
    ipk_url = ""
    ipk_name = ""
    for item in assets:
        name = str(item.get("name") or "")
        url = str(item.get("browser_download_url") or "")
        if name.lower().endswith(".ipk") and url:
            ipk_url = url
            ipk_name = name
            break
    return tag, body, ipk_url, ipk_name


def _build_api_fetch_cmd():
    return (
        'if command -v curl >/dev/null 2>&1; then '
        'curl -fsSL --connect-timeout 10 --max-time 20 -A "MizOS-Multiboot" "%s" 2>/dev/null; '
        'else '
        'wget -qO- --no-check-certificate "%s" 2>/dev/null; '
        'fi'
    ) % (GITHUB_API_URL, GITHUB_API_URL)


def _build_download_cmd(url, out_path):
    return (
        'if command -v curl >/dev/null 2>&1; then '
        'curl -fL --connect-timeout 15 --max-time 90 -A "MizOS-Multiboot" -o "%s" "%s" 2>&1; '
        'else '
        'wget -O "%s" --no-check-certificate "%s" 2>&1; '
        'fi'
    ) % (out_path, url, out_path, url)


def _cleanup_bg_check():
    try:
        if _BG_CHECK_STATE["timer"] is not None:
            _BG_CHECK_STATE["timer"].stop()
    except Exception:
        pass
    try:
        if _BG_CHECK_STATE["container"] is not None:
            _BG_CHECK_STATE["container"].kill()
    except Exception:
        pass
    _BG_CHECK_STATE["container"] = None
    _BG_CHECK_STATE["timer"] = None
    _BG_CHECK_STATE["timer_conn"] = None


def check_update_in_background(session, on_available):
    """Silent non-blocking GitHub release check; invokes on_available((tag, body, url, name)) if newer."""
    if not callable(on_available):
        return
    _cleanup_bg_check()
    _BG_CHECK_STATE["buffer"] = []
    _BG_CHECK_STATE["done"] = False

    def _on_data(raw):
        try:
            text = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else str(raw)
        except Exception:
            text = ""
        if text:
            _BG_CHECK_STATE["buffer"].append(text)

    def _on_done(retval):
        if _BG_CHECK_STATE["done"]:
            return
        _BG_CHECK_STATE["done"] = True
        raw = "".join(_BG_CHECK_STATE["buffer"]).strip()
        _cleanup_bg_check()
        if retval != 0 or not raw:
            return
        try:
            tag, body, ipk_url, ipk_name = parse_release_json(raw)
            if tag and ipk_url and is_newer_version(tag, PLUGIN_VERSION):
                on_available((tag, body, ipk_url, ipk_name))
        except Exception:
            pass

    def _on_timeout():
        if _BG_CHECK_STATE["done"]:
            return
        _BG_CHECK_STATE["done"] = True
        _cleanup_bg_check()

    try:
        container = eConsoleAppContainer()
        container.dataAvail.append(_on_data)
        container.appClosed.append(_on_done)
        _BG_CHECK_STATE["container"] = container

        timer = eTimer()
        try:
            _BG_CHECK_STATE["timer_conn"] = timer.timeout.connect(_on_timeout)
        except Exception:
            timer.callback.append(_on_timeout)
        _BG_CHECK_STATE["timer"] = timer
        timer.start(25000, True)

        container.execute(_build_api_fetch_cmd())
    except Exception:
        _cleanup_bg_check()


class MizOSUpdaterScreen(Screen):
    skin = """
    <screen name="MizOSUpdaterScreen" position="center,center" size="1140,660" title="MizOS Multiboot Updater" backgroundColor="#09121e">
        <eLabel position="0,0" size="1140,94" backgroundColor="#102033" zPosition="0" />
        <widget name="title" position="40,18" size="1060,38" font="Regular;30" halign="left" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <widget name="repo" position="40,58" size="1060,26" font="Regular;18" halign="left" foregroundColor="#38bdf8" transparent="1" zPosition="2" />
        <eLabel position="0,94" size="1140,2" backgroundColor="#24476b" zPosition="1" />
        <widget name="status" position="40,114" size="1060,40" font="Regular;22" halign="left" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <widget name="log" position="40,166" size="1060,402" font="Regular;19" foregroundColor="#f1f5f9" backgroundColor="#102033" transparent="0" zPosition="2" />
        <eLabel position="0,588" size="1140,72" backgroundColor="#102033" zPosition="0" />
        <eLabel position="0,588" size="1140,2" backgroundColor="#24476b" zPosition="1" />
        <widget name="key_red" position="40,602" size="330,30" font="Regular;21" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="40,638" size="330,6" backgroundColor="#dc2626" zPosition="2" />
        <widget name="key_green" position="405,602" size="330,30" font="Regular;21" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="405,638" size="330,6" backgroundColor="#16a34a" zPosition="2" />
        <widget name="key_yellow" position="770,602" size="330,30" font="Regular;21" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="770,638" size="330,6" backgroundColor="#d97706" zPosition="2" />
    </screen>
    """

    def __init__(self, session, auto_update_info=None):
        Screen.__init__(self, session)
        self.container = None
        self.watchdog_timer = None
        self.watchdog_conn = None
        self.step_timer = None
        self.step_conn = None
        self.mode = "idle"
        self._closed = False
        self.buffer = []
        self.log_text = ""
        self.remote_version = ""
        self.ipk_url = ""
        self.ipk_name = ""
        self.auto_update_info = auto_update_info

        self["title"] = Label("%s  (v%s)" % (_("updater_title"), PLUGIN_VERSION))
        self["repo"] = Label("GitHub: %s" % GITHUB_REPO)
        self["status"] = Label(_("updater_checking"))
        self["log"] = ScrollLabel("")
        self["key_red"] = Label(_("install_btn_exit"))
        self["key_green"] = Label(_("updater_btn_install"))
        self["key_yellow"] = Label(_("updater_btn_check"))

        self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
            "cancel": self.exit_screen,
            "red": self.exit_screen,
            "green": self.start_download_install,
            "ok": self.start_download_install,
            "yellow": self.check_updates,
            "up": self["log"].pageUp,
            "down": self["log"].pageDown,
        }, -1)

        self.onLayoutFinish.append(self._on_ready)
        self.onClose.append(self._cleanup)

    def _on_ready(self):
        if self.auto_update_info:
            tag, body, ipk_url, ipk_name = self.auto_update_info
            self.remote_version = tag
            self.ipk_url = ipk_url
            self.ipk_name = ipk_name
            self._set_log("Latest: v%s\nAsset: %s\n\n%s\n" % (tag or "?", ipk_name or "none", (body or "")[:800]))
            self._schedule_step(self.start_download_install, 200)
        else:
            self.check_updates()

    def _write_debug_log(self, msg):
        try:
            with open(UPDATE_LOG_PATH, "a") as handle:
                handle.write(str(msg) + "\n")
        except Exception:
            pass

    def _set_log(self, text):
        self.log_text = str(text or "")[-14000:]
        try:
            self["log"].setText(self.log_text)
        except Exception:
            pass

    def _append_log(self, text):
        chunk = str(text or "")
        if not chunk:
            return
        self.log_text = (self.log_text + chunk)[-14000:]
        try:
            self["log"].setText(self.log_text)
            if hasattr(self["log"], "lastPage"):
                self["log"].lastPage()
        except Exception:
            pass

    def _kill_container(self):
        try:
            if self.watchdog_timer is not None:
                self.watchdog_timer.stop()
        except Exception:
            pass
        self.watchdog_timer = None
        self.watchdog_conn = None
        cont = self.container
        self.container = None
        if cont is not None:
            try:
                if hasattr(cont, "dataAvail") and self._on_data in cont.dataAvail:
                    cont.dataAvail.remove(self._on_data)
            except Exception:
                pass
            try:
                if hasattr(cont, "appClosed") and self._on_done in cont.appClosed:
                    cont.appClosed.remove(self._on_done)
            except Exception:
                pass
            try:
                cont.kill()
            except Exception:
                pass

    def _stop_step_timer(self):
        try:
            if self.step_timer is not None:
                self.step_timer.stop()
        except Exception:
            pass
        self.step_timer = None
        self.step_conn = None

    def _cleanup(self):
        self._closed = True
        self._stop_step_timer()
        self._kill_container()

    def _schedule_step(self, func, delay_ms=200):
        """Defer next command outside appClosed so Enigma2 C++ container cleans up cleanly."""
        self._stop_step_timer()
        if self._closed:
            return
        try:
            t = eTimer()
            def _run():
                self._stop_step_timer()
                if not self._closed:
                    func()
            try:
                self.step_conn = t.timeout.connect(_run)
            except Exception:
                t.callback.append(_run)
            self.step_timer = t
            t.start(delay_ms, True)
        except Exception:
            if not self._closed:
                func()

    def _start_cmd(self, cmd, mode, timeout_sec=60):
        self._kill_container()
        self.mode = mode
        try:
            cont = eConsoleAppContainer()
            cont.dataAvail.append(self._on_data)
            cont.appClosed.append(self._on_done)
            self.container = cont

            wt = eTimer()
            def _on_timeout():
                if self._closed or self.mode != mode:
                    return
                self._kill_container()
                self.mode = "idle"
                self["status"].setText(_("updater_timeout"))
                self._append_log("\n[MizOS] ERROR: Operation timed out after %ds.\n" % timeout_sec)
            try:
                self.watchdog_conn = wt.timeout.connect(_on_timeout)
            except Exception:
                wt.callback.append(_on_timeout)
            self.watchdog_timer = wt
            wt.start(timeout_sec * 1000, True)

            self._write_debug_log("[%s] %s" % (mode, cmd))
            ret = cont.execute(cmd)
            if ret not in (0, None):
                self._kill_container()
                self.mode = "idle"
                self["status"].setText(_("updater_failed"))
                self._append_log("\n[MizOS] Failed to spawn command (rc=%s).\n" % str(ret))
        except Exception as err:
            self._kill_container()
            self.mode = "idle"
            self["status"].setText(_("updater_failed"))
            self._append_log("\n[MizOS] Spawn error: %s\n" % str(err))

    def _on_data(self, raw):
        if self._closed:
            return
        try:
            text = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else str(raw)
        except Exception:
            text = ""
        if self.mode == "check":
            self.buffer.append(text)
        elif text:
            self._append_log(text)

    def check_updates(self):
        if self.mode in ("download", "install"):
            return
        self.buffer = []
        self.ipk_url = ""
        self.ipk_name = ""
        self.remote_version = ""
        self["status"].setText(_("updater_checking"))
        self._set_log("GET %s\n" % GITHUB_API_URL)
        self._start_cmd(_build_api_fetch_cmd(), "check", timeout_sec=30)

    def _ask_confirm_update(self, tag):
        if self._closed:
            return
        try:
            self.session.openWithCallback(
                lambda accepted: self.start_download_install() if accepted else None,
                MessageBox,
                _("updater_ask_install") % (tag, PLUGIN_VERSION),
                MessageBox.TYPE_YESNO,
                default=True,
            )
        except Exception:
            pass

    def start_download_install(self):
        if self.mode in ("download", "install", "check") or self._closed:
            return
        if not self.ipk_url:
            self.check_updates()
            return
        self["status"].setText(_("updater_downloading") % (self.ipk_name or "update.ipk"))
        self._append_log("\n[MizOS] Downloading %s ...\n" % self.ipk_url)
        try:
            if os.path.isfile(UPDATE_IPK_PATH):
                os.remove(UPDATE_IPK_PATH)
        except Exception:
            pass
        cmd = _build_download_cmd(self.ipk_url, UPDATE_IPK_PATH)
        self._start_cmd(cmd, "download", timeout_sec=120)

    def _run_opkg_install(self):
        if self._closed:
            return
        self["status"].setText(_("updater_installing"))
        self._append_log("\n[MizOS] Installing via opkg install --force-overwrite ...\n")
        cmd = (
            'opkg install --force-overwrite "%s" 2>&1; '
            'RC=$?; '
            'rm -rf "%s/__pycache__" "%s"/*.pyc "%s"/*.pyo 2>/dev/null; '
            'rm -f "%s" 2>/dev/null; '
            'sync; '
            'exit $RC'
        ) % (UPDATE_IPK_PATH, PLUGIN_DIR, PLUGIN_DIR, PLUGIN_DIR, UPDATE_IPK_PATH)
        self._start_cmd(cmd, "install", timeout_sec=120)

    def _is_valid_ipk(self, path):
        try:
            if not os.path.isfile(path) or os.path.getsize(path) < 1024:
                return False
            with open(path, "rb") as handle:
                return handle.read(7) == b"!<arch>"
        except Exception:
            return False

    def _on_done(self, retval):
        if self._closed:
            return
        finished_mode = self.mode
        self._kill_container()
        self.mode = "idle"
        self._write_debug_log("[%s] exited with rc=%s" % (finished_mode, str(retval)))

        if finished_mode == "check":
            raw = "".join(self.buffer).strip()
            if retval != 0 or not raw:
                self["status"].setText(_("updater_failed"))
                self._append_log("\n[MizOS] Network error or no GitHub Release published yet.\n")
                return
            try:
                tag, body, ipk_url, ipk_name = parse_release_json(raw)
                self.remote_version = tag
                self.ipk_url = ipk_url
                self.ipk_name = ipk_name
                self._set_log("Latest: v%s\nAsset: %s\n\n%s\n" % (tag or "?", ipk_name or "none", body[:800]))
                if tag and is_newer_version(tag, PLUGIN_VERSION) and ipk_url:
                    self["status"].setText(_("updater_available") % (tag, PLUGIN_VERSION))
                    self._schedule_step(lambda: self._ask_confirm_update(tag), 150)
                elif tag:
                    self["status"].setText(_("updater_uptodate") % PLUGIN_VERSION)
                else:
                    self["status"].setText(_("updater_failed"))
            except Exception as err:
                self["status"].setText(_("updater_failed"))
                self._append_log("\n[MizOS] Parse error: %s\n" % str(err))
            return

        if finished_mode == "download":
            if retval != 0 or not self._is_valid_ipk(UPDATE_IPK_PATH):
                self["status"].setText(_("updater_failed"))
                self._append_log("\n[MizOS] Downloaded file is missing or not a valid .ipk archive (rc=%s).\n" % str(retval))
                return
            try:
                sz = os.path.getsize(UPDATE_IPK_PATH)
                self._append_log("\n[MizOS] Download OK (%d bytes). Starting opkg...\n" % sz)
            except Exception:
                pass
            # Defer opkg into a fresh container outside appClosed callback!
            self._schedule_step(self._run_opkg_install, 250)
            return

        if finished_mode == "install":
            if retval == 0:
                ver_label = self.remote_version or "latest"
                msg = _("updater_done_restart") % ver_label
                self["status"].setText(msg)
                self._append_log("\n[MizOS] %s\n" % msg)
                try:
                    self.session.openWithCallback(
                        lambda _res: self._restart_now(),
                        MessageBox,
                        msg,
                        MessageBox.TYPE_INFO,
                        timeout=2,
                    )
                except Exception:
                    self._restart_now()
            else:
                self["status"].setText(_("updater_failed"))
                self._append_log("\n[MizOS] opkg exited with code %s. Check %s\n" % (str(retval), UPDATE_LOG_PATH))

    def _restart_now(self):
        if self._closed:
            return
        try:
            self.session.open(TryQuitMainloop, 3)
        except Exception:
            try:
                os.system("init 4 && sleep 2 && init 3 &")
            except Exception:
                pass

    def exit_screen(self):
        was_busy = self.mode in ("download", "install", "check")
        self._stop_step_timer()
        self._kill_container()
        self.mode = "idle"
        if was_busy:
            self._write_debug_log("[cancelled by user]")
            try:
                if os.path.isfile(UPDATE_IPK_PATH):
                    os.remove(UPDATE_IPK_PATH)
            except Exception:
                pass
        self.close()
