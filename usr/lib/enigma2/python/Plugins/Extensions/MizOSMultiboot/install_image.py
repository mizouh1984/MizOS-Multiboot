# -*- coding: utf-8 -*-
from __future__ import print_function
import os
import re
from enigma import eConsoleAppContainer
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.Standby import TryQuitMainloop
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.ScrollLabel import ScrollLabel
from Components.config import config

from .mizos_lang import _


def sanitize_slot_id(archive_name):
    base = os.path.basename(archive_name)
    stem = re.sub(r"\.(zip|tar\.gz|tgz|tar\.bz2|tbz2|tar)$", "", base, flags=re.I)
    stem = re.sub(r"[_-]?(usb|release|multiboot|recovery_emmc)$", "", stem, flags=re.I)
    clean = re.sub(r"[^a-zA-Z0-9._-]+", "-", stem).strip("-.").lower()
    return clean[:44] or "mizos-image"


def _safe_str(val):
    try:
        if isinstance(val, bytes):
            return val.decode("utf-8", "ignore")
        return str(val)
    except Exception:
        return ""


class MizOSInstallScreen(Screen):
    skin = """
    <screen name="MizOSInstallScreen" position="center,center" size="1180,740" title="MizOS Multiboot" backgroundColor="#09121e">
        <eLabel position="0,0" size="1180,86" backgroundColor="#102033" zPosition="0" />
        <widget name="header" position="36,16" size="1108,36" font="Regular;28" halign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <widget name="hint" position="36,54" size="1108,24" font="Regular;18" halign="center" foregroundColor="#94a3b8" transparent="1" zPosition="2" />
        <eLabel position="0,86" size="1180,2" backgroundColor="#24476b" zPosition="1" />
        <widget name="archiveList" position="36,104" size="1108,220" font="Regular;21" itemHeight="44"
                backgroundColor="#09121e" foregroundColor="#f1f5f9"
                backgroundColorSelected="#163a5f" foregroundColorSelected="#f1f5f9"
                scrollbarMode="showOnDemand" enableWrapAround="1" zPosition="2" />
        <widget name="log" position="36,340" size="1108,256" font="Console;18" foregroundColor="#f1f5f9" backgroundColor="#070a10" zPosition="2" />
        <widget name="status" position="36,608" size="1108,34" font="Regular;21" halign="center" foregroundColor="#38bdf8" transparent="1" zPosition="2" />
        <eLabel position="0,656" size="1180,84" backgroundColor="#102033" zPosition="0" />
        <eLabel position="0,656" size="1180,2" backgroundColor="#24476b" zPosition="1" />
        <widget name="key_red" position="36,672" size="344,36" font="Regular;22" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="36,716" size="344,7" backgroundColor="#dc2626" zPosition="2" />
        <widget name="key_green" position="418,672" size="344,36" font="Regular;22" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="418,716" size="344,7" backgroundColor="#16a34a" zPosition="2" />
        <widget name="key_yellow" position="800,672" size="344,36" font="Regular;22" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="800,716" size="344,7" backgroundColor="#d97706" zPosition="2" />
    </screen>
    """

    def __init__(self, session, engine):
        Screen.__init__(self, session)
        self.engine = engine
        self.container = eConsoleAppContainer()
        self._bind_container()
        self.installing = False
        self.installed_slot_id = None
        self.pending_slot_id = None

        self["header"] = Label(_("install_title"))
        self["hint"] = Label("Uploads scanned: %s & OpenMultiboot / NeoBoot / images" % self.engine.upload_dir)
        self["log"] = ScrollLabel("")
        self["status"] = Label("")
        self["key_red"] = Label(_("install_btn_exit"))
        self["key_green"] = Label(_("install_btn_install"))
        self["key_yellow"] = Label(_("install_btn_refresh"))

        self["archiveList"] = MenuList([])
        self.refresh_archives()

        self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
            "ok": self.on_ok_or_green,
            "green": self.on_ok_or_green,
            "yellow": self.refresh_archives,
            "cancel": self.exit_screen,
            "red": self.exit_screen,
            "up": self.move_up,
            "down": self.move_down,
        }, -1)

    def _bind_container(self):
        try:
            self.container.dataAvail.append(self.on_data)
            self.container.appClosed.append(self.on_finished)
        except Exception:
            try:
                self._data_conn = self.container.dataAvail.connect(self.on_data)
                self._close_conn = self.container.appClosed.connect(self.on_finished)
            except Exception:
                pass

    def refresh_archives(self):
        if self.installing:
            return
        self.installed_slot_id = None
        self["key_green"].setText(_("install_btn_install"))
        archives = self.engine.list_upload_archives()
        self.entries = [("%s   [%s]" % (os.path.basename(path), os.path.dirname(path)), path) for path in archives]
        self["archiveList"].setList(self.entries)

    def move_up(self):
        if not self.installing:
            self.installed_slot_id = None
            self["key_green"].setText(_("install_btn_install"))
            self["archiveList"].up()

    def move_down(self):
        if not self.installing:
            self.installed_slot_id = None
            self["key_green"].setText(_("install_btn_install"))
            self["archiveList"].down()

    def on_ok_or_green(self):
        if self.installing:
            return
        if self.installed_slot_id:
            self._confirm_boot_installed(True)
            return
        self.start_install()

    def start_install(self):
        if self.installing:
            return
        selected = self["archiveList"].getCurrent()
        if not selected:
            self.session.open(MessageBox, "No archive found in %s" % self.engine.upload_dir, MessageBox.TYPE_INFO)
            return
        archive_path = selected[1]
        slot_id = sanitize_slot_id(archive_path)
        self.pending_slot_id = slot_id
        self.pending_target_dir = self.engine.get_preferred_install_dir(slot_id)
        self.installed_slot_id = None
        cmd = self.engine.build_install_command(
            archive_path,
            slot_id,
            copy_settings=config.plugins.mizos.copy_settings.value,
            copy_softcam=config.plugins.mizos.copy_softcam.value,
            copy_picons=config.plugins.mizos.copy_picons.value,
        )
        self.installing = True
        loader_name = self.engine.detect_active_bootloader() if hasattr(self.engine, "detect_active_bootloader") else "mizos"
        self._log_text = "[MizOS] Bootloader: %s\n[MizOS] Target: %s\n$ %s\n" % (loader_name, self.pending_target_dir, cmd)
        self["status"].setText(_("install_started"))
        self["log"].setText(self._log_text)
        self.container.execute(cmd)

    def on_data(self, data):
        chunk = _safe_str(data)
        if not chunk:
            return
        self._log_text = (getattr(self, "_log_text", "") + chunk)[-14000:]
        try:
            self["log"].setText(self._log_text)
            if hasattr(self["log"], "lastPage"):
                self["log"].lastPage()
        except Exception:
            pass

    def on_finished(self, retval):
        self.installing = False
        if retval == 0 and self.pending_slot_id:
            self.installed_slot_id = self.pending_slot_id
            self.engine._size_cache.clear()
            self["status"].setText(_("install_done"))
            self["key_green"].setText(_("install_btn_boot"))
            msg = _("install_done_ask") % self.installed_slot_id
            if hasattr(self.engine, "check_box_model_mismatch"):
                try:
                    mm = self.engine.check_box_model_mismatch(self.installed_slot_id)
                    if mm:
                        msg = (_("box_mismatch_warn") % (mm[0], mm[1])) + "\n\n" + msg
                except Exception:
                    pass
            self.session.openWithCallback(
                self._confirm_boot_installed,
                MessageBox,
                msg,
                MessageBox.TYPE_YESNO,
                default=True,
            )
        else:
            self["status"].setText(_("install_failed"))
            self.session.open(MessageBox, _("install_failed"), MessageBox.TYPE_ERROR)

    def _confirm_boot_installed(self, confirmed):
        if not confirmed or not self.installed_slot_id:
            return
        slot_id = self.installed_slot_id
        try:
            self.engine.set_next_boot(slot_id)
            handoffs = self.engine.get_last_boot_handoff() if hasattr(self.engine, "get_last_boot_handoff") else []
            if not handoffs:
                self.session.open(MessageBox, _("boot_no_handoff"), MessageBox.TYPE_WARNING)
                return
            try:
                self.session.open(TryQuitMainloop, 2)
            except Exception:
                self.engine.reboot_receiver()
        except Exception as err:
            self.session.open(MessageBox, _safe_str(err), MessageBox.TYPE_ERROR)

    def exit_screen(self):
        if not self.installing:
            self.close(True)
