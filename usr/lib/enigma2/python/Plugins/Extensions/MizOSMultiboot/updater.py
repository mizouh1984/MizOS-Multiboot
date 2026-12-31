# -*- coding: utf-8 -*-
from __future__ import print_function
import json
import os
import re
from enigma import eConsoleAppContainer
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

    def __init__(self, session):
        Screen.__init__(self, session)
        self.container = eConsoleAppContainer()
        self.container.dataAvail.append(self._on_data)
        self.container.appClosed.append(self._on_done)
        self.mode = "idle"
        self.buffer = []
        self.remote_version = ""
        self.ipk_url = ""
        self.ipk_name = ""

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

        self.onLayoutFinish.append(self.check_updates)
        self.onClose.append(self._cleanup)

    def _cleanup(self):
        try:
            self.container.kill()
        except Exception:
            pass

    def _on_data(self, raw):
        try:
            text = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else str(raw)
        except Exception:
            text = ""
        if self.mode == "check":
            self.buffer.append(text)
        elif text:
            self["log"].appendText(text)
            try:
                self["log"].lastPage()
            except Exception:
                pass

    def check_updates(self):
        if self.mode in ("download", "install"):
            return
        self.mode = "check"
        self.buffer = []
        self.ipk_url = ""
        self.ipk_name = ""
        self.remote_version = ""
        self["status"].setText(_("updater_checking"))
        self["log"].setText("GET %s\n" % GITHUB_API_URL)
        cmd = (
            'wget -qO- --no-check-certificate --timeout=15 '
            '--header="User-Agent: MizOS-Multiboot" "%s" 2>/dev/null '
            '|| curl -fsSL --max-time 15 -A "MizOS-Multiboot" "%s" 2>/dev/null'
        ) % (GITHUB_API_URL, GITHUB_API_URL)
        self.container.execute(cmd)

    def _parse_release_json(self, payload):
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

    def start_download_install(self):
        if self.mode in ("download", "install", "check"):
            return
        if not self.ipk_url:
            self.check_updates()
            return
        self.mode = "download"
        self["status"].setText(_("updater_downloading") % (self.ipk_name or "update.ipk"))
        self["log"].appendText("\n[MizOS] Downloading %s ...\n" % self.ipk_url)
        try:
            if os.path.isfile(UPDATE_IPK_PATH):
                os.remove(UPDATE_IPK_PATH)
        except Exception:
            pass
        cmd = (
            'wget -O "%s" --no-check-certificate --timeout=60 '
            '--header="User-Agent: MizOS-Multiboot" "%s" 2>&1 '
            '|| curl -fL --max-time 60 -A "MizOS-Multiboot" -o "%s" "%s" 2>&1'
        ) % (UPDATE_IPK_PATH, self.ipk_url, UPDATE_IPK_PATH, self.ipk_url)
        self.container.execute(cmd)

    def _is_valid_ipk(self, path):
        try:
            if not os.path.isfile(path) or os.path.getsize(path) < 1024:
                return False
            with open(path, "rb") as handle:
                return handle.read(7) == b"!<arch>"
        except Exception:
            return False

    def _on_done(self, retval):
        if self.mode == "check":
            self.mode = "idle"
            raw = "".join(self.buffer).strip()
            if retval != 0 or not raw:
                self["status"].setText(_("updater_failed"))
                self["log"].appendText("\n[MizOS] Network error or no GitHub Release published yet.\n")
                return
            try:
                tag, body, ipk_url, ipk_name = self._parse_release_json(raw)
                self.remote_version = tag
                self.ipk_url = ipk_url
                self.ipk_name = ipk_name
                self["log"].setText("Latest: v%s\nAsset: %s\n\n%s\n" % (tag or "?", ipk_name or "none", body[:800]))
                if tag and is_newer_version(tag, PLUGIN_VERSION) and ipk_url:
                    self["status"].setText(_("updater_available") % (tag, PLUGIN_VERSION))
                elif tag:
                    self["status"].setText(_("updater_uptodate") % PLUGIN_VERSION)
                else:
                    self["status"].setText(_("updater_failed"))
            except Exception as err:
                self["status"].setText(_("updater_failed"))
                self["log"].appendText("\n[MizOS] Parse error: %s\n" % str(err))
            return

        if self.mode == "download":
            if retval != 0 or not self._is_valid_ipk(UPDATE_IPK_PATH):
                self.mode = "idle"
                self["status"].setText(_("updater_failed"))
                self["log"].appendText("\n[MizOS] Downloaded file is missing or not a valid .ipk archive.\n")
                return
            self.mode = "install"
            self["status"].setText(_("updater_installing"))
            self["log"].appendText("\n[MizOS] Installing via opkg --force-overwrite ...\n")
            self.container.execute('opkg install --force-overwrite "%s" 2>&1' % UPDATE_IPK_PATH)
            return

        if self.mode == "install":
            self.mode = "idle"
            try:
                if os.path.isfile(UPDATE_IPK_PATH):
                    os.remove(UPDATE_IPK_PATH)
            except Exception:
                pass
            if retval == 0:
                self["status"].setText(_("updater_done_restart"))
                self.session.openWithCallback(
                    self._restart_gui,
                    MessageBox,
                    _("updater_done_restart"),
                    MessageBox.TYPE_YESNO,
                    default=True,
                )
            else:
                self["status"].setText(_("updater_failed"))
                self["log"].appendText("\n[MizOS] opkg exited with code %s\n" % str(retval))

    def _restart_gui(self, confirmed):
        if confirmed:
            try:
                self.session.open(TryQuitMainloop, 3)
            except Exception:
                os.system("init 4 && sleep 2 && init 3 &")

    def exit_screen(self):
        if self.mode in ("download", "install"):
            return
        self._cleanup()
        self.close()
