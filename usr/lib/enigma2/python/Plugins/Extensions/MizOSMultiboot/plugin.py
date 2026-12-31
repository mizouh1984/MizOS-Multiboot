# -*- coding: utf-8 -*-
from __future__ import print_function
import os
import traceback
from enigma import eTimer
from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.ChoiceBox import ChoiceBox
from Screens.Standby import TryQuitMainloop
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.Pixmap import Pixmap
from Components.ScrollLabel import ScrollLabel
from Components.config import config

try:
    from Tools.LoadPixmap import LoadPixmap
except Exception:
    LoadPixmap = None

from . import PLUGIN_VERSION
from .mizos_lang import _
from .multiboot_engine import MizOSMultibootEngine, discover_storage_devices
from .install_image import MizOSInstallScreen
from .boot_selector import MizOSBootSelector
from .settings_screen import MizOSSettingsScreen, init_mizos_config
from .updater import MizOSUpdaterScreen, check_update_in_background

init_mizos_config()
_AUTO_UPDATE_CHECKED = False


def _log_crash(tag):
    try:
        with open("/tmp/mizos_crash.log", "a") as handle:
            handle.write("\n=== %s ===\n%s\n" % (tag, traceback.format_exc()))
    except Exception:
        pass


def get_header_icon_path():
    base = os.path.dirname(os.path.abspath(__file__))
    candidates = ("icon.png", "icon_256.png", "plugin.png") if "both" in ("fhd", "both") else ("icon_hd.png", "icon.png", "plugin.png")
    for fname in candidates:
        path = os.path.join(base, fname)
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return path
    return ""


def _apply_icon_widget(widget, icon_path):
    if not icon_path or widget is None:
        return False
    inst = getattr(widget, "instance", None)
    if inst is None:
        return False
    if LoadPixmap is not None:
        for loader in (
            lambda p: LoadPixmap(cached=False, path=p),
            lambda p: LoadPixmap(path=p),
            lambda p: LoadPixmap(p),
        ):
            try:
                pm = loader(icon_path)
                if pm is not None:
                    inst.setPixmap(pm)
                    return True
            except Exception:
                pass
    try:
        inst.setPixmapFromFile(icon_path)
        return True
    except Exception:
        pass
    return False


def load_skin_xml():
    base = os.path.dirname(__file__)
    skin_file = "skin_fhd.xml" if "both" in ("fhd", "both") else "skin_hd.xml"
    full_path = os.path.join(base, skin_file)
    if os.path.isfile(full_path):
        with open(full_path, "r") as handle:
            return handle.read()
    return ""


class MizOSScanReportScreen(Screen):
    skin = """
    <screen name="MizOSScanReportScreen" position="center,center" size="1360,760" title="MizOS Scan Report" backgroundColor="#09121e">
      <eLabel position="0,0" size="1360,84" backgroundColor="#102033" zPosition="0" />
      <widget name="title" position="36,22" size="1288,42" font="Regular;28" halign="left" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
      <eLabel position="0,84" size="1360,2" backgroundColor="#24476b" zPosition="1" />
      <widget name="report" position="36,104" size="1288,566" font="Regular;20" foregroundColor="#f1f5f9" backgroundColor="#09121e" transparent="1" zPosition="2" />
      <eLabel position="0,686" size="1360,74" backgroundColor="#102033" zPosition="0" />
      <eLabel position="0,686" size="1360,2" backgroundColor="#24476b" zPosition="1" />
      <widget name="key_yellow" position="36,700" size="620,32" font="Regular;22" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
      <eLabel position="36,738" size="620,6" backgroundColor="#d97706" zPosition="2" />
      <widget name="key_red" position="704,700" size="620,32" font="Regular;22" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
      <eLabel position="704,738" size="620,6" backgroundColor="#dc2626" zPosition="2" />
    </screen>
    """

    def __init__(self, session, engine):
        Screen.__init__(self, session)
        self.engine = engine
        self["title"] = Label("%s  —  v%s" % (_("scan_report"), PLUGIN_VERSION))
        self["report"] = ScrollLabel("")
        self["key_yellow"] = Label(_("rescan_images"))
        self["key_red"] = Label("OK / Exit")
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions"],
            {
                "ok": self.close,
                "cancel": self.close,
                "red": self.close,
                "yellow": self.rescan,
                "up": self["report"].pageUp,
                "down": self["report"].pageDown,
                "left": self["report"].pageUp,
                "right": self["report"].pageDown,
            },
            -1,
        )
        self.onLayoutFinish.append(self.load_report)

    def load_report(self):
        self["report"].setText(self.engine.get_scan_report())

    def rescan(self):
        self.engine._size_cache.clear()
        self.engine.list_images()
        self.load_report()


class MizOSBootDiagScreen(Screen):
    skin = """
    <screen name="MizOSBootDiagScreen" position="center,center" size="1360,760" title="MizOS Boot Diagnostics" backgroundColor="#09121e">
      <eLabel position="0,0" size="1360,84" backgroundColor="#102033" zPosition="0" />
      <widget name="title" position="36,22" size="1288,42" font="Regular;28" halign="left" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
      <eLabel position="0,84" size="1360,2" backgroundColor="#24476b" zPosition="1" />
      <widget name="report" position="36,104" size="1288,566" font="Regular;20" foregroundColor="#f1f5f9" backgroundColor="#09121e" transparent="1" zPosition="2" />
      <eLabel position="0,686" size="1360,74" backgroundColor="#102033" zPosition="0" />
      <eLabel position="0,686" size="1360,2" backgroundColor="#24476b" zPosition="1" />
      <widget name="key_yellow" position="36,700" size="620,32" font="Regular;22" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
      <eLabel position="36,738" size="620,6" backgroundColor="#d97706" zPosition="2" />
      <widget name="key_red" position="704,700" size="620,32" font="Regular;22" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
      <eLabel position="704,738" size="620,6" backgroundColor="#dc2626" zPosition="2" />
    </screen>
    """

    def __init__(self, session, engine):
        Screen.__init__(self, session)
        self.engine = engine
        self["title"] = Label("%s  —  v%s" % (_("boot_diag"), PLUGIN_VERSION))
        self["report"] = ScrollLabel("")
        self["key_yellow"] = Label(_("rescan_images"))
        self["key_red"] = Label("OK / Exit")
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions"],
            {
                "ok": self.close,
                "cancel": self.close,
                "red": self.close,
                "yellow": self.refresh,
                "up": self["report"].pageUp,
                "down": self["report"].pageDown,
                "left": self["report"].pageUp,
                "right": self["report"].pageDown,
            },
            -1,
        )
        self.onLayoutFinish.append(self.refresh)

    def refresh(self):
        self["report"].setText(self.engine.get_boot_diagnostics())


class MizOSMultibootScreen(Screen):
    def __init__(self, session):
        self.skin = load_skin_xml()
        Screen.__init__(self, session)
        self.engine = MizOSMultibootEngine(
            mount_point=config.plugins.mizos.mount_point.value,
            engine_mode=config.plugins.mizos.engine.value,
        )
        self.images = []

        self["icon"] = Pixmap()
        self["title"] = Label("%s  v%s" % (_("title"), PLUGIN_VERSION))
        self["subtitle"] = Label(_("subtitle"))
        self["deviceInfo"] = Label("")
        self["updateHint"] = Label(_("update_hint"))
        self["imageDetails"] = Label("")
        self["key_red"] = Label(_("btn_delete"))
        self["key_green"] = Label(_("btn_boot"))
        self["key_yellow"] = Label(_("btn_install"))
        self["key_blue"] = Label(_("btn_tools"))
        self["list"] = MenuList([])

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions", "InfobarEPGActions", "HelpActions"],
            {
                "ok": self.ask_boot_image,
                "green": self.ask_boot_image,
                "red": self.ask_delete_image,
                "yellow": self.open_installer,
                "blue": self.open_tools_menu,
                "menu": self.open_settings,
                "showEventInfo": self.open_updater,
                "displayHelp": self.open_scan_report,
                "up": self.move_up,
                "down": self.move_down,
                "cancel": self._on_cancel,
            },
            -1,
        )
        self._closed = False
        self.onClose.append(self._mark_closed)
        self.onLayoutFinish.append(self._on_layout_ready)

    def _mark_closed(self):
        self._closed = True

    def _on_cancel(self):
        self._closed = True
        self.close()

    def _on_layout_ready(self):
        icon_path = get_header_icon_path()
        _apply_icon_widget(self["icon"], icon_path)
        self.refresh_list()
        self._maybe_check_updates()

    def _maybe_check_updates(self):
        global _AUTO_UPDATE_CHECKED
        if _AUTO_UPDATE_CHECKED:
            return
        _AUTO_UPDATE_CHECKED = True
        try:
            check_update_in_background(self.session, self._on_update_found)
        except Exception:
            pass

    def _on_update_found(self, info):
        if self._closed or not info:
            return
        tag, _body, _ipk_url, _ipk_name = info
        try:
            self.session.openWithCallback(
                lambda accepted: self._open_accepted_update(accepted, info),
                MessageBox,
                _("updater_ask_install") % (tag, PLUGIN_VERSION),
                MessageBox.TYPE_YESNO,
                default=True,
            )
        except Exception:
            _log_crash("auto_update_prompt")

    def _open_accepted_update(self, accepted, info):
        if not accepted or self._closed:
            return
        try:
            self.session.open(MizOSUpdaterScreen, auto_update_info=info)
        except Exception:
            _log_crash("open_accepted_update")

    def refresh_list(self):
        devices = discover_storage_devices()
        if devices:
            dev = next((d for d in devices if d["mount"] == self.engine.mount_point), devices[0])
            self["deviceInfo"].setText(
                "%s (%s) · %d GB free · %s"
                % (dev["mount"], dev["fs"], dev["free_mb"] // 1024, self.engine.resolve_engine())
            )
        else:
            self["deviceInfo"].setText(_("no_device"))

        self.images = self.engine.list_images()
        rows = []
        for img in self.images:
            tags = []
            if img["is_current"]:
                tags.append(_("current_tag"))
            if img["is_next"]:
                tags.append(_("next_tag"))
            src = img.get("source", "")
            src_tag = ("  (%s)" % src) if (src and not img["is_flash"]) else ""
            size_tag = ("  ·  %d MB" % img["size_mb"]) if img.get("size_mb", 0) > 0 else ""
            suffix = ("  —  " + " / ".join(tags)) if tags else ""
            rows.append(("%s%s%s%s" % (img["name"], src_tag, size_tag, suffix), img["id"]))
        self["list"].setList(rows)
        self.update_details()

    def update_details(self):
        sel = self["list"].getCurrent()
        if not sel:
            self["imageDetails"].setText("")
            return
        img = next((x for x in self.images if x["id"] == sel[1]), None)
        if not img:
            return
        self["imageDetails"].setText(
            "Distro: %s  |  Kernel: %s  |  Size: %d MB  |  Path: %s"
            % (img["distro"], img["kernel"], img["size_mb"], img["path"])
        )

    def move_up(self):
        self["list"].up()
        self.update_details()

    def move_down(self):
        self["list"].down()
        self.update_details()

    def ask_boot_image(self):
        sel = self["list"].getCurrent()
        if not sel:
            return
        image_id = sel[1]
        img = next((x for x in self.images if x["id"] == image_id), None)
        prompt = _("confirm_boot") % sel[0]
        if img and not img.get("is_flash") and hasattr(self.engine, "check_box_model_mismatch"):
            mm = self.engine.check_box_model_mismatch(img.get("name", ""))
            if mm:
                prompt = (_("box_mismatch_warn") % (mm[0], mm[1])) + "\n\n" + prompt
        self.session.openWithCallback(
            lambda confirmed: self._do_boot(confirmed, image_id),
            MessageBox,
            prompt,
            MessageBox.TYPE_YESNO,
        )

    def _do_boot(self, confirmed, image_id):
        if not confirmed:
            return
        try:
            self.engine.set_next_boot(image_id)
            handoffs = self.engine.get_last_boot_handoff() if hasattr(self.engine, "get_last_boot_handoff") else []
            if image_id != "flash" and not handoffs:
                self.session.open(MessageBox, _("boot_no_handoff"), MessageBox.TYPE_WARNING)
                return
            try:
                self.session.open(TryQuitMainloop, 2)
            except Exception:
                self.engine.reboot_receiver()
        except Exception as err:
            self.session.open(MessageBox, str(err), MessageBox.TYPE_ERROR)

    def ask_delete_image(self):
        sel = self["list"].getCurrent()
        if not sel:
            return
        image_id = sel[1]
        if image_id == "flash":
            self.session.open(MessageBox, _("cannot_delete_flash"), MessageBox.TYPE_WARNING)
            return
        if image_id == self.engine.get_current_image():
            self.session.open(MessageBox, _("cannot_delete_current"), MessageBox.TYPE_WARNING)
            return
        self.session.openWithCallback(
            lambda confirmed: self._do_delete(confirmed, image_id),
            MessageBox,
            _("confirm_delete") % sel[0],
            MessageBox.TYPE_YESNO,
        )

    def _do_delete(self, confirmed, image_id):
        if not confirmed:
            return
        try:
            self.engine.delete_image(image_id)
            self.refresh_list()
        except Exception as err:
            self.session.open(MessageBox, str(err), MessageBox.TYPE_ERROR)

    def open_installer(self):
        self.session.openWithCallback(lambda _res: self.refresh_list(), MizOSInstallScreen, self.engine)

    def open_scan_report(self):
        self.session.openWithCallback(lambda _res: self.refresh_list(), MizOSScanReportScreen, self.engine)

    def open_updater(self):
        self.session.open(MizOSUpdaterScreen)

    def open_settings(self):
        self.session.openWithCallback(lambda _res: self.refresh_list(), MizOSSettingsScreen)

    def open_tools_menu(self):
        options = [
            (_("btn_update"), "auto_update"),
            (_("boot_diag"), "boot_diag"),
            (_("move_to_egami"), "move_to_egami"),
            (_("startup_hub_title"), "startup_hub"),
            (_("startup_opt_egami"), "open_egami"),
            (_("egami_hide_menu"), "egami_hide_menu"),
            (_("egami_show_menu"), "egami_show_menu"),
            (_("egami_status"), "egami_status"),
            (_("scan_report"), "scan_report"),
            (_("rescan_images"), "rescan"),
            (_("clone_flash"), "clone"),
            (_("copy_settings"), "copy_settings"),
            (_("copy_softcam"), "copy_softcam"),
            (_("copy_picons"), "copy_picons"),
            (_("boot_menu_title"), "boot_menu"),
            (_("settings_title"), "settings"),
        ]
        self.session.openWithCallback(self._handle_tool, ChoiceBox, title=_("btn_tools"), list=options)

    def _do_move_to_egami(self, confirmed, image_id, label):
        if not confirmed:
            return
        try:
            self.engine.move_image_to_egami(image_id)
            self.refresh_list()
            self.session.open(MessageBox, _("move_to_egami_ok") % label, MessageBox.TYPE_INFO)
        except Exception as err:
            self.session.open(MessageBox, str(err), MessageBox.TYPE_ERROR)

    def _handle_tool(self, choice):
        if not choice:
            return
        action = choice[1]
        sel = self["list"].getCurrent()
        target_id = sel[1] if sel else None
        target_label = sel[0] if sel else ""

        if action == "auto_update":
            self.open_updater()
        elif action == "boot_diag":
            self.session.open(MizOSBootDiagScreen, self.engine)
        elif action == "move_to_egami":
            if not target_id or target_id == "flash":
                self.session.open(MessageBox, _("cannot_delete_flash"), MessageBox.TYPE_WARNING)
                return
            self.session.openWithCallback(
                lambda ok: self._do_move_to_egami(ok, target_id, target_label),
                MessageBox,
                _("move_to_egami_confirm") % target_label,
                MessageBox.TYPE_YESNO,
            )
        elif action == "startup_hub":
            self.session.openWithCallback(
                lambda res: _dispatch_after_hub(self.session, self.engine, self.images, res),
                MizOSStartupHub,
                self.engine,
                self.images,
            )
        elif action == "open_egami":
            launch_egami_boot(self.session)
        elif action == "egami_hide_menu":
            _toggle_egami_popup(self.session, self.engine, False)
        elif action == "egami_show_menu":
            _toggle_egami_popup(self.session, self.engine, True)
        elif action == "egami_status":
            self.session.open(MessageBox, self.engine.get_egami_boot_report(), MessageBox.TYPE_INFO)
        elif action == "scan_report":
            self.open_scan_report()
        elif action == "rescan":
            self.engine._size_cache.clear()
            self.refresh_list()
            self.session.open(MessageBox, "Rescan completed: %d images found." % len(self.images), MessageBox.TYPE_INFO, timeout=2)
        elif action == "settings":
            self.open_settings()
        elif action == "boot_menu":
            self.session.open(MizOSBootSelector, self.engine, self.images)
        elif action == "clone":
            os.system(self.engine.clone_flash_command("flash-clone") + " &")
            self.session.open(MessageBox, "Cloning Flash image in background...", MessageBox.TYPE_INFO, timeout=3)
        elif target_id and target_id != "flash":
            self.engine.copy_user_assets(
                target_id,
                copy_settings=(action == "copy_settings"),
                copy_softcam=(action == "copy_softcam"),
                copy_picons=(action == "copy_picons"),
            )
            self.session.open(MessageBox, "Operation completed.", MessageBox.TYPE_INFO, timeout=2)


def launch_egami_boot(session):
    """Safely open EGAMI Boot plugin screen if installed on the receiver."""
    for mod_name in (
        "Plugins.Extensions.EGAMIBoot.plugin",
        "Plugins.Extensions.EgamiBoot.plugin",
        "Plugins.Extensions.egamiboot.plugin",
    ):
        try:
            mod = __import__(mod_name, fromlist=["main"])
            entry = getattr(mod, "main", None)
            if callable(entry):
                entry(session)
                return True
        except Exception:
            continue
    try:
        session.open(MessageBox, _("egami_not_found"), MessageBox.TYPE_WARNING, timeout=4)
    except Exception:
        pass
    return False


class MizOSStartupHub(Screen):
    """Startup chooser letting user pick MizOS Multiboot, EGAMI Boot, or continue current image."""
    skin = """
    <screen name="MizOSStartupHub" position="center,center" size="1060,540" title="MizOS Multiboot" backgroundColor="#09121e">
        <eLabel position="0,0" size="1060,104" backgroundColor="#102033" zPosition="0" />
        <widget name="icon" position="36,18" size="68,68" alphatest="blend" zPosition="2" />
        <widget name="title" position="122,18" size="900,40" font="Regular;30" halign="left" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <widget name="subtitle" position="122,60" size="900,26" font="Regular;19" halign="left" foregroundColor="#94a3b8" transparent="1" zPosition="2" />
        <eLabel position="0,104" size="1060,2" backgroundColor="#24476b" zPosition="1" />
        <widget name="list" position="48,136" size="964,252" font="Regular;25" itemHeight="68"
                backgroundColor="#09121e" foregroundColor="#f1f5f9"
                backgroundColorSelected="#163a5f" foregroundColorSelected="#f1f5f9"
                scrollbarMode="showOnDemand" enableWrapAround="1" zPosition="2" />
        <widget name="countdown" position="48,408" size="964,36" font="Regular;21" halign="center" foregroundColor="#38bdf8" transparent="1" zPosition="2" />
        <eLabel position="0,468" size="1060,72" backgroundColor="#102033" zPosition="0" />
        <eLabel position="0,468" size="1060,2" backgroundColor="#24476b" zPosition="1" />
        <widget name="key_red" position="48,484" size="304,30" font="Regular;21" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="48,520" size="304,6" backgroundColor="#dc2626" zPosition="2" />
        <widget name="key_green" position="378,484" size="304,30" font="Regular;21" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="378,520" size="304,6" backgroundColor="#16a34a" zPosition="2" />
        <widget name="key_blue" position="708,484" size="304,30" font="Regular;21" halign="center" valign="center" foregroundColor="#f1f5f9" transparent="1" zPosition="2" />
        <eLabel position="708,520" size="304,6" backgroundColor="#2563eb" zPosition="2" />
    </screen>
    """

    def __init__(self, session, engine=None, images=None):
        Screen.__init__(self, session)
        self.engine = engine or MizOSMultibootEngine(
            mount_point=config.plugins.mizos.mount_point.value,
            engine_mode=config.plugins.mizos.engine.value,
        )
        self.images = images
        self._closed = False
        self._timer_conn = None
        try:
            self.remaining = max(0, int(config.plugins.mizos.boot_timeout.value))
        except Exception:
            self.remaining = 10

        self.egami_info = self.engine.detect_egami_boot()
        options = [
            (_("startup_opt_mizos"), "mizos"),
            (_("startup_opt_egami") + ("  [OK]" if self.egami_info.get("installed") else ""), "egami"),
            (_("startup_opt_continue"), "continue"),
        ]

        self["icon"] = Pixmap()
        self["title"] = Label(_("startup_hub_title"))
        self["subtitle"] = Label(_("startup_hub_sub"))
        self["list"] = MenuList(options)
        self["countdown"] = Label((_("startup_auto_continue") % self.remaining) if self.remaining > 0 else "")
        self["key_red"] = Label(_("startup_opt_continue"))
        self["key_green"] = Label("MizOS Multiboot")
        self["key_blue"] = Label("EGAMI Boot")

        self.timer = eTimer()
        try:
            self._timer_conn = self.timer.timeout.connect(self.on_tick)
        except Exception:
            try:
                self.timer.callback.append(self.on_tick)
            except Exception:
                pass

        self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
            "ok": self.select_current,
            "green": self.open_mizos_selector,
            "blue": self.open_egami,
            "red": self.continue_boot,
            "cancel": self.continue_boot,
            "up": self.pause_and_up,
            "down": self.pause_and_down,
        }, -1)

        self.onLayoutFinish.append(self._on_ready)
        self.onClose.append(self._cleanup_timer)

    def _on_ready(self):
        icon_path = get_header_icon_path()
        _apply_icon_widget(self["icon"], icon_path)
        if self.remaining > 0:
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

    def _finish(self, result):
        if self._closed:
            return
        self._cleanup_timer()
        self.close(result)

    def on_tick(self):
        if self._closed:
            return
        self.remaining -= 1
        if self.remaining <= 0:
            self.continue_boot()
        else:
            try:
                self["countdown"].setText(_("startup_auto_continue") % self.remaining)
            except Exception:
                pass

    def pause_and_up(self):
        try:
            self.timer.stop()
        except Exception:
            pass
        try:
            self["list"].up()
        except Exception:
            pass

    def pause_and_down(self):
        try:
            self.timer.stop()
        except Exception:
            pass
        try:
            self["list"].down()
        except Exception:
            pass

    def select_current(self):
        cur = self["list"].getCurrent()
        if not cur:
            self.continue_boot()
            return
        choice = cur[1]
        if choice == "mizos":
            self.open_mizos_selector()
        elif choice == "egami":
            self.open_egami()
        else:
            self.continue_boot()

    def open_mizos_selector(self):
        self._finish("mizos")

    def open_egami(self):
        self._finish("egami")

    def continue_boot(self):
        self._finish("continue")


_BOOT_TIMER = None
_BOOT_TIMER_CONN = None
_POST_HUB_TIMER = None
_POST_HUB_TIMER_CONN = None
BOOT_MENU_GUARD_FILE = "/tmp/mizos_bootmenu_shown"


def _dispatch_after_hub(session, engine, images, result):
    """Open the next screen strictly after MizOSStartupHub has finished closing cleanly."""
    global _POST_HUB_TIMER, _POST_HUB_TIMER_CONN
    if not result or result == "continue":
        return

    def _open_next():
        try:
            if result == "mizos":
                try:
                    session.open(MizOSBootSelector, engine, images)
                except Exception:
                    _log_crash("open_boot_selector_from_hub")
                    session.open(MizOSMultibootScreen)
            elif result == "egami":
                launch_egami_boot(session)
        except Exception:
            _log_crash("dispatch_after_hub")

    try:
        if _POST_HUB_TIMER is not None:
            _POST_HUB_TIMER.stop()
    except Exception:
        pass
    try:
        _POST_HUB_TIMER = eTimer()
        try:
            _POST_HUB_TIMER_CONN = _POST_HUB_TIMER.timeout.connect(_open_next)
        except Exception:
            _POST_HUB_TIMER.callback.append(_open_next)
        # Small delay ensures Enigma2 finishes doClose() before opening next modal dialog
        _POST_HUB_TIMER.start(200, True)
    except Exception:
        _log_crash("schedule_post_hub_timer")
        _open_next()


def _toggle_egami_popup(session, engine, enabled):
    """Safely silence or re-enable EGAMI Boot's own startup popup without modifying /sbin/init."""
    try:
        engine.set_egami_bootmenu_enabled(enabled)
        # Also update EGAMI Boot Enigma2 config value directly if loaded in this image
        for sec_name in ("egamiboot", "EGAMIBoot"):
            sec = getattr(config.plugins, sec_name, None)
            if sec is None:
                continue
            for key in ("bootmenu", "enable_bootmenu", "show_bootmenu"):
                opt = getattr(sec, key, None)
                if opt is not None and hasattr(opt, "value"):
                    try:
                        opt.value = bool(enabled)
                        opt.save()
                    except Exception:
                        pass
        msg = _("egami_menu_shown_ok") if enabled else _("egami_menu_hidden_ok")
        session.open(MessageBox, msg, MessageBox.TYPE_INFO, timeout=5)
    except Exception:
        _log_crash("toggle_egami_popup")


def _open_startup_choice(session, retried=False):
    global _BOOT_TIMER, _BOOT_TIMER_CONN
    try:
        if _BOOT_TIMER is not None:
            _BOOT_TIMER.stop()
    except Exception:
        pass
    try:
        provider = config.plugins.mizos.boot_provider.value
    except Exception:
        provider = "ask"
    if provider == "off":
        return
    try:
        engine = MizOSMultibootEngine(
            mount_point=config.plugins.mizos.mount_point.value,
            engine_mode=config.plugins.mizos.engine.value,
        )
        if provider == "mizos":
            session.open(MizOSBootSelector, engine)
        elif provider == "egami":
            if not launch_egami_boot(session):
                session.openWithCallback(
                    lambda res: _dispatch_after_hub(session, engine, None, res),
                    MizOSStartupHub,
                    engine,
                )
        else:
            session.openWithCallback(
                lambda res: _dispatch_after_hub(session, engine, None, res),
                MizOSStartupHub,
                engine,
            )
        try:
            with open(BOOT_MENU_GUARD_FILE, "w") as handle:
                handle.write("1\n")
        except Exception:
            pass
    except Exception:
        _log_crash("open_startup_choice")
        # If Enigma2 dialog stack wasn't ready at 100ms, retry once cleanly at 600ms
        if not retried:
            try:
                _BOOT_TIMER = eTimer()
                def _retry():
                    _open_startup_choice(session, retried=True)
                try:
                    _BOOT_TIMER_CONN = _BOOT_TIMER.timeout.connect(_retry)
                except Exception:
                    _BOOT_TIMER.callback.append(_retry)
                _BOOT_TIMER.start(600, True)
            except Exception:
                _log_crash("retry_startup_choice")


def main(session, **kwargs):
    session.open(MizOSMultibootScreen)


def menu_hook(menuid, **kwargs):
    if menuid == "mainmenu" and config.plugins.mizos.show_in_menu.value:
        return [(_("title"), main, "mizos_multiboot", 46)]
    return []


def autostart_hook(reason, **kwargs):
    global _BOOT_TIMER, _BOOT_TIMER_CONN
    if reason != 0 or "session" not in kwargs:
        return
    try:
        enabled = config.plugins.mizos.enable_boot_menu.value
        provider = config.plugins.mizos.boot_provider.value
    except Exception:
        return
    if not enabled or provider == "off":
        return
    # Show once per receiver boot (guard file lives in volatile /tmp)
    if os.path.isfile(BOOT_MENU_GUARD_FILE):
        return
    session = kwargs["session"]
    try:
        _BOOT_TIMER = eTimer()
        def _fire():
            _open_startup_choice(session)
        try:
            _BOOT_TIMER_CONN = _BOOT_TIMER.timeout.connect(_fire)
        except Exception:
            _BOOT_TIMER.callback.append(_fire)
        # Open immediately (100ms) as Enigma2 session starts — before TV playback settles
        _BOOT_TIMER.start(100, True)
    except Exception:
        pass


def Plugins(**kwargs):
    descriptors = [
        PluginDescriptor(
            name="MizOS Multiboot",
            description="Multiboot manager by mizou1984",
            where=[PluginDescriptor.WHERE_PLUGINMENU, PluginDescriptor.WHERE_EXTENSIONSMENU],
            icon="plugin.png",
            fnc=main,
        ),
        PluginDescriptor(
            where=PluginDescriptor.WHERE_SESSIONSTART,
            fnc=autostart_hook,
        ),
    ]
    if config.plugins.mizos.show_in_menu.value:
        descriptors.append(
            PluginDescriptor(
                name="MizOS Multiboot",
                description="Multiboot manager",
                where=PluginDescriptor.WHERE_MENU,
                fnc=menu_hook,
            )
        )
    return descriptors
