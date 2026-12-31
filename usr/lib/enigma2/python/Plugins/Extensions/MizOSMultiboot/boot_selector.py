# -*- coding: utf-8 -*-
from __future__ import print_function
import traceback
from enigma import eTimer
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.Standby import TryQuitMainloop
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.config import config

from .mizos_lang import _


def _safe_str(val):
    try:
        if isinstance(val, bytes):
            return val.decode("utf-8", "ignore")
        return str(val)
    except Exception:
        return ""


def _log_boot_error(tag):
    try:
        with open("/tmp/mizos_crash.log", "a") as handle:
            handle.write("\n=== %s ===\n%s\n" % (tag, traceback.format_exc()))
    except Exception:
        pass


class MizOSBootSelector(Screen):
    skin = """
    <screen name="MizOSBootSelector" position="center,center" size="1040,620" title="MizOS Multiboot" backgroundColor="#09121e">
        <eLabel position="0,0" size="1040,84" backgroundColor="#102033" zPosition="0" />
        <widget name="title" position="40,20" size="960,44" font="Regular;30" halign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="0,84" size="1040,2" backgroundColor="#24476b" zPosition="1" />
        <widget name="list" position="48,108" size="944,344" font="Regular;22" itemHeight="48"
                backgroundColor="#09121e" foregroundColor="#f1f5f9"
                backgroundColorSelected="#163a5f" foregroundColorSelected="#f1f5f9"
                scrollbarMode="showOnDemand" enableWrapAround="1" zPosition="2" />
        <widget name="countdown" position="40,468" size="960,38" font="Regular;22" halign="center" foregroundColor="#38bdf8" transparent="1" zPosition="2" />
        <widget name="hint" position="40,510" size="960,30" font="Regular;17" halign="center" foregroundColor="#94a3b8" transparent="1" zPosition="2" />
        <eLabel position="0,552" size="1040,68" backgroundColor="#102033" zPosition="0" />
        <eLabel position="0,552" size="1040,2" backgroundColor="#24476b" zPosition="1" />
        <widget name="key_red" position="48,566" size="456,30" font="Regular;21" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="48,602" size="456,6" backgroundColor="#dc2626" zPosition="2" />
        <widget name="key_green" position="536,566" size="456,30" font="Regular;21" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="536,602" size="456,6" backgroundColor="#16a34a" zPosition="2" />
    </screen>
    """

    def __init__(self, session, engine, images=None):
        Screen.__init__(self, session)
        self.engine = engine
        self._initial_images = list(images) if images else None
        self._closed = False
        self._timer_conn = None
        try:
            self.remaining = max(0, int(config.plugins.mizos.boot_timeout.value))
        except Exception:
            self.remaining = 10

        self.timer = eTimer()
        try:
            self._timer_conn = self.timer.timeout.connect(self.on_tick)
        except Exception:
            try:
                self.timer.callback.append(self.on_tick)
            except Exception:
                pass

        self.menu_entries = []
        self.default_idx = 0

        self["title"] = Label(_("boot_menu_title"))
        self["list"] = MenuList([])
        self["countdown"] = Label((_("booting_in") % self.remaining) if self.remaining > 0 else "")
        self["hint"] = Label(_("recovery_tip"))
        self["key_red"] = Label(_("install_btn_exit"))
        self["key_green"] = Label(_("btn_boot"))

        self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
            "ok": self.confirm_boot,
            "green": self.confirm_boot,
            "up": self.pause_and_move_up,
            "down": self.pause_and_move_down,
            "cancel": self.cancel_selector,
            "red": self.cancel_selector,
        }, -1)

        self.onLayoutFinish.append(self._on_ready)
        self.onClose.append(self._cleanup_timer)

    def _build_entries(self, loaded_images):
        entries = []
        default_idx = 0
        for idx, img in enumerate(loaded_images):
            try:
                name = _safe_str(img.get("name", "Image"))
                distro = _safe_str(img.get("distro", "Enigma2"))
                img_id = _safe_str(img.get("id", "flash"))
                tag = (" [%s]" % _safe_str(_("next_tag"))) if img.get("is_next") else ""
                label = "%s  (%s)%s" % (name, distro, tag)
                entries.append((label, img_id))
                if img.get("is_next"):
                    default_idx = idx
            except Exception:
                _log_boot_error("boot_selector_entry")
                continue
        if not entries:
            entries.append(("Flash (Internal)  (Flash)", "flash"))
            default_idx = 0
        return entries, default_idx

    def _on_ready(self):
        if self._closed:
            return
        try:
            loaded_images = self._initial_images if self._initial_images else self.engine.list_images()
        except Exception:
            _log_boot_error("boot_selector_list_images")
            loaded_images = []
        self.menu_entries, self.default_idx = self._build_entries(loaded_images)
        try:
            self["list"].setList(self.menu_entries)
        except Exception:
            _log_boot_error("boot_selector_setList")
        try:
            if self.menu_entries and 0 <= self.default_idx < len(self.menu_entries):
                self["list"].moveToIndex(self.default_idx)
        except Exception:
            pass
        if self.remaining > 0 and self.menu_entries:
            try:
                self.timer.start(1000, False)
            except Exception:
                pass

    def _cleanup_timer(self):
        self._closed = True
        try:
            if self.timer is not None:
                self.timer.stop()
        except Exception:
            pass
        self._timer_conn = None

    def on_tick(self):
        if self._closed:
            return
        self.remaining -= 1
        if self.remaining <= 0:
            self._cleanup_timer()
            self.confirm_boot()
        else:
            try:
                self["countdown"].setText(_("booting_in") % self.remaining)
            except Exception:
                pass

    def pause_and_move_up(self):
        try:
            self.timer.stop()
        except Exception:
            pass
        try:
            self["list"].up()
        except Exception:
            pass

    def pause_and_move_down(self):
        try:
            self.timer.stop()
        except Exception:
            pass
        try:
            self["list"].down()
        except Exception:
            pass

    def confirm_boot(self):
        self._cleanup_timer()
        try:
            current = self["list"].getCurrent()
        except Exception:
            current = None
        if not current:
            self.close()
            return
        image_id = current[1]
        img_name = _safe_str(current[0])
        if image_id != "flash" and hasattr(self.engine, "check_box_model_mismatch"):
            try:
                mm = self.engine.check_box_model_mismatch(img_name)
                if mm:
                    self.session.openWithCallback(
                        lambda ok: self._execute_boot(image_id) if ok else None,
                        MessageBox,
                        (_("box_mismatch_warn") % (mm[0], mm[1])) + "\n\n" + (_("confirm_boot") % img_name),
                        MessageBox.TYPE_YESNO,
                    )
                    return
            except Exception:
                pass
        self._execute_boot(image_id)

    def _execute_boot(self, image_id):
        try:
            self.engine.set_next_boot(image_id)
            handoffs = self.engine.get_last_boot_handoff() if hasattr(self.engine, "get_last_boot_handoff") else []
            if image_id != "flash" and not handoffs:
                try:
                    self.session.open(MessageBox, _("boot_no_handoff"), MessageBox.TYPE_WARNING)
                except Exception:
                    pass
                return
            try:
                self.session.open(TryQuitMainloop, 2)
            except Exception:
                self.engine.reboot_receiver()
        except Exception as err:
            try:
                self.session.open(MessageBox, _safe_str(err), MessageBox.TYPE_ERROR)
            except Exception:
                self.close()

    def cancel_selector(self):
        self._cleanup_timer()
        self.close()
