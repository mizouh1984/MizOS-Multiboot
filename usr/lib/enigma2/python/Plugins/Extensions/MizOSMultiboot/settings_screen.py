# -*- coding: utf-8 -*-
from __future__ import print_function
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Components.ConfigList import ConfigListScreen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.config import (
    config,
    ConfigSubsection,
    ConfigSelection,
    ConfigYesNo,
    ConfigInteger,
    getConfigListEntry,
)

from .mizos_lang import _


def init_mizos_config():
    config.plugins.mizos = ConfigSubsection()
    config.plugins.mizos.language = ConfigSelection(
        default="ar",
        choices=[("ar", "العربية"), ("en", "English"), ("fr", "Français")],
    )
    config.plugins.mizos.mount_point = ConfigSelection(
        default="/media/hdd",
        choices=[
            ("/media/hdd", "/media/hdd"),
            ("/media/usb", "/media/usb"),
            ("/media/mmc", "/media/mmc"),
            ("/media/nvme", "/media/nvme"),
        ],
    )
    config.plugins.mizos.engine = ConfigSelection(
        default="hybrid",
        choices=[
            ("hybrid", "Hybrid Auto"),
            ("pivot_root", "pivot_root / chroot"),
            ("kexec", "kexec Dual-Kernel"),
            ("startup", "HiSilicon STARTUP"),
        ],
    )
    config.plugins.mizos.boot_provider = ConfigSelection(
        default="ask",
        choices=[
            ("ask", "Ask at boot: MizOS / EGAMI"),
            ("mizos", "Open MizOS Multiboot at boot"),
            ("egami", "Open EGAMI Boot at boot"),
            ("off", "Disabled"),
        ],
    )
    config.plugins.mizos.enable_boot_menu = ConfigYesNo(default=True)
    config.plugins.mizos.boot_timeout = ConfigInteger(default=10, limits=(0, 60))
    config.plugins.mizos.copy_settings = ConfigYesNo(default=True)
    config.plugins.mizos.copy_softcam = ConfigYesNo(default=True)
    config.plugins.mizos.copy_picons = ConfigYesNo(default=False)
    config.plugins.mizos.show_in_menu = ConfigYesNo(default=True)


class MizOSSettingsScreen(Screen, ConfigListScreen):
    skin = """
    <screen name="MizOSSettingsScreen" position="center,center" size="980,620" title="MizOS Multiboot" backgroundColor="#09121e">
        <widget name="header" position="36,24" size="908,42" font="Regular;28" halign="center" foregroundColor="#f1f5f9" transparent="1" />
        <widget name="config" position="36,92" size="908,430" itemHeight="44" scrollbarMode="showOnDemand" />
        <widget name="footer" position="36,552" size="908,36" font="Regular;20" halign="center" foregroundColor="#94a3b8" transparent="1" />
    </screen>
    """

    def __init__(self, session):
        Screen.__init__(self, session)
        self["header"] = Label(_("settings_title"))
        self["footer"] = Label("OK / Green: Save   ·   Exit / Red: Cancel")
        items = [
            getConfigListEntry("Language / اللغة", config.plugins.mizos.language),
            getConfigListEntry("Storage Mount", config.plugins.mizos.mount_point),
            getConfigListEntry("Boot Engine", config.plugins.mizos.engine),
            getConfigListEntry("Startup Boot Choice", config.plugins.mizos.boot_provider),
            getConfigListEntry("Enable Boot Menu", config.plugins.mizos.enable_boot_menu),
            getConfigListEntry("Boot Menu Timeout (s)", config.plugins.mizos.boot_timeout),
            getConfigListEntry("Auto-copy Channel Lists", config.plugins.mizos.copy_settings),
            getConfigListEntry("Auto-copy Softcam / Keys", config.plugins.mizos.copy_softcam),
            getConfigListEntry("Symlink Shared Picons", config.plugins.mizos.copy_picons),
            getConfigListEntry("Show in Main Menu", config.plugins.mizos.show_in_menu),
        ]
        ConfigListScreen.__init__(self, items, session=session)
        self["actions"] = ActionMap(["SetupActions", "ColorActions"], {
            "save": self.save_settings,
            "green": self.save_settings,
            "cancel": self.cancel_settings,
            "red": self.cancel_settings,
        }, -1)

    def save_settings(self):
        for entry in self["config"].list:
            entry[1].save()
        config.plugins.mizos.save()
        self.session.open(MessageBox, "Settings saved.", MessageBox.TYPE_INFO, timeout=2)
        self.close(True)

    def cancel_settings(self):
        for entry in self["config"].list:
            entry[1].cancel()
        self.close(False)
