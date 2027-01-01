# -*- coding: utf-8 -*-
from __future__ import print_function
import os
import re
import json
import shutil
import platform
import subprocess
import time

DEFAULT_MOUNT = "/media/hdd"
DATA_DIR_NAME = "mizos-multiboot"
BOOT_ENGINE = "hybrid"
RECOVERY_MARKER = "force_flash"
ALLOWED_FS = ("ext3", "ext4", "btrfs")
SHARED_DIRS = ("proc", "sys", "dev", "tmp", "media", "run")

# Known multiboot root folders across Enigma2 ecosystems (matched case-insensitively)
KNOWN_IMAGE_ROOTS = (
    (DATA_DIR_NAME, "MizOS"),
    ("open-multiboot", "OpenMultiboot"),
    ("omb", "OpenMultiboot"),
    ("ImageBoot", "NeoBoot"),
    ("ImageBootI", "NeoBoot"),
    ("EgamiBoot/EgamiBootI", "EGAMI"),
    ("egamiboot/EgamiBootI", "EGAMI"),
    ("egamiboot", "EGAMI"),
    ("NFR4XBoot/NFR4XBootI", "OpenNFR"),
    ("meoboot/MbootM", "MeoBoot"),
    ("MbootM", "MeoBoot"),
    ("I", "Multiboot"),
    ("ba", "BarryAllen"),
    ("multiboot", "Multiboot"),
    ("Universe", "Universe"),
    ("Kexec", "KEXEC"),
    ("slots", "Slots"),
    ("images", "Images"),
)

KNOWN_ROOT_LABELS = dict((k.lower(), v) for k, v in KNOWN_IMAGE_ROOTS)

# Known upload folders where users drop .zip / .tar.gz image archives
KNOWN_UPLOAD_ROOTS = (
    DATA_DIR_NAME + "/uploads",
    "open-multiboot-upload",
    "ImageUpload",
    "EgamiBoot/EgamiBootUpload",
    "egamiboot/EgamiBootUpload",
    "NFR4XBoot/NFR4XBootUpload",
    "meoboot/MbootUpload",
    "images",
    "backup",
    "backups",
)

IGNORED_DIRS = (
    "uploads",
    "backups",
    "backup",
    "shared",
    "lost+found",
    "movie",
    "movies",
    "timeshift",
    "picon",
    "picons",
    "epg",
    "music",
    "pictures",
    "photo",
    "photos",
    "records",
    "recordings",
    "downloads",
    "series",
    "videos",
    "cache",
    "logs",
    "tmp",
    "control",
    "mizos_src",
    "backup_suite",
    "open-multiboot-upload",
    "egamibootupload",
    "imageupload",
    "nfr4xbootupload",
    "mbootupload",
    "mbootm",
    "egamibooti",
    "imagebooti",
    "nfr4xbooti",
)

IGNORED_DIRS_LOWER = set(d.lower() for d in IGNORED_DIRS)
SCAN_LOG_PATH = "/tmp/mizos_scan.log"
ARCHIVE_EXTS = (".zip", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar")
MOUNT_PRIORITY = ("/media/hdd", "/media/usb", "/media/mmc", "/media/nvme", "/media/cf")


def detect_architecture():
    machine = platform.machine().lower()
    if "aarch64" in machine or "arm64" in machine:
        return "aarch64"
    if "arm" in machine:
        return "arm"
    if "mips" in machine:
        return "mipsel"
    return "arm"


def _is_plugin_or_junk_name(name):
    low = (name or "").lower()
    if not low or low.startswith("."):
        return True
    if low.startswith("enigma2-plugin-") or low.startswith("python-") or low.startswith("kernel-module-"):
        return True
    if low.endswith("_build") or low.endswith("_src") or low.endswith(".ipk") or low.endswith(".zip"):
        return True
    if low in ("control", "debian", "mizos_src", "__pycache__", "lost+found"):
        return True
    return False


def _dir_inode_key(path):
    try:
        st = os.stat(path)
        return (st.st_dev, st.st_ino)
    except OSError:
        return os.path.realpath(path)


def _mount_sort_key(mountpoint):
    low = mountpoint.rstrip("/").lower()
    for idx, pref in enumerate(MOUNT_PRIORITY):
        if low == pref:
            return (idx, mountpoint)
    return (len(MOUNT_PRIORITY), mountpoint)


def _discover_storage_with_skipped():
    """Return (unique_devices, skipped_duplicate_notes) deduplicated by block device and st_dev."""
    raw = []
    skipped = []
    mounts_file = "/proc/mounts"
    if os.path.exists(mounts_file):
        try:
            with open(mounts_file, "r") as handle:
                for line in handle:
                    parts = line.split()
                    if len(parts) < 3:
                        continue
                    dev, mountpoint, fstype = parts[0], parts[1], parts[2]
                    if not dev.startswith("/dev/"):
                        continue
                    if fstype not in ALLOWED_FS:
                        continue
                    if not mountpoint.startswith("/media/"):
                        continue
                    raw.append((dev, mountpoint, fstype))
        except IOError:
            pass

    raw.sort(key=lambda item: _mount_sort_key(item[1]))
    devices = []
    seen_mounts = set()
    seen_devs = set()
    seen_st_devs = set()

    for dev, mountpoint, fstype in raw:
        real_mount = os.path.realpath(mountpoint)
        if mountpoint in seen_mounts or real_mount in seen_mounts:
            skipped.append("%s (%s) — duplicate path" % (mountpoint, dev))
            continue
        try:
            st = os.stat(mountpoint)
            if dev in seen_devs or st.st_dev in seen_st_devs:
                skipped.append("%s (%s, st_dev=%s) — alias of mounted device" % (mountpoint, dev, st.st_dev))
                continue
            stat = os.statvfs(mountpoint)
            total_mb = (stat.f_blocks * stat.f_frsize) // (1024 * 1024)
            free_mb = (stat.f_bavail * stat.f_frsize) // (1024 * 1024)
            if total_mb < 512:
                continue
            seen_mounts.add(mountpoint)
            seen_mounts.add(real_mount)
            seen_devs.add(dev)
            seen_st_devs.add(st.st_dev)
            devices.append({
                "device": dev,
                "mount": mountpoint,
                "fs": fstype,
                "st_dev": st.st_dev,
                "total_mb": total_mb,
                "free_mb": free_mb,
            })
        except OSError:
            continue
    return devices, skipped


def discover_storage_devices():
    """Return mounted Linux-compatible devices suitable for multiboot rootfs."""
    devices, _skipped = _discover_storage_with_skipped()
    return devices


def looks_like_rootfs(path):
    """Strictly return True only if directory is a real Enigma2 image rootfs."""
    if not os.path.isdir(path):
        return False
    base = os.path.basename(path.rstrip("/"))
    if _is_plugin_or_junk_name(base):
        return False
    # Never accept active root or symlink back to /
    try:
        if os.path.realpath(path) == "/":
            return False
    except OSError:
        return False
    # Reject unpacked IPK / plugin build folders
    for ctrl in (("CONTROL", "control"), ("control", "control")):
        if os.path.isfile(os.path.join(path, ctrl[0], ctrl[1])):
            return False

    # Require authentic Enigma2 / Linux rootfs markers
    checks = (
        os.path.isfile(os.path.join(path, "usr", "bin", "enigma2")),
        os.path.isfile(os.path.join(path, "usr", "bin", "enigma2.sh")),
        os.path.isfile(os.path.join(path, "etc", "image-version")) and (
            os.path.isdir(os.path.join(path, "usr", "lib"))
            or os.path.isdir(os.path.join(path, "usr", "share"))
        ),
        os.path.isdir(os.path.join(path, "etc", "enigma2")) and os.path.isdir(os.path.join(path, "usr", "lib")),
        os.path.exists(os.path.join(path, "sbin", "init")) and (
            os.path.isdir(os.path.join(path, "lib"))
            or os.path.isdir(os.path.join(path, "bin"))
            or os.path.isdir(os.path.join(path, "var"))
        ),
        os.path.isfile(os.path.join(path, "etc", "issue"))
        and os.path.isdir(os.path.join(path, "lib"))
        and os.path.isdir(os.path.join(path, "usr", "share")),
    )
    return any(checks)


def _infer_source_label(path, mount_root, default_label="HDD"):
    try:
        rel = os.path.relpath(os.path.dirname(path), mount_root)
    except Exception:
        return default_label
    if rel in (".", ""):
        return default_label
    rel_low = rel.replace("\\", "/").lower()
    if rel_low in KNOWN_ROOT_LABELS:
        return KNOWN_ROOT_LABELS[rel_low]
    parts = [p for p in rel_low.split("/") if p]
    for p in parts:
        if p in KNOWN_ROOT_LABELS:
            return KNOWN_ROOT_LABELS[p]
    base_name = os.path.basename(path).lower()
    if base_name.startswith("linuxrootfs"):
        return "KEXEC"
    if "open-multiboot" in rel_low or "/omb" in rel_low:
        return "OpenMultiboot"
    if "imageboot" in rel_low or "neoboot" in rel_low:
        return "NeoBoot"
    if "egami" in rel_low:
        return "EGAMI"
    if "nfr4x" in rel_low:
        return "OpenNFR"
    if "meoboot" in rel_low or "mbootm" in rel_low:
        return "MeoBoot"
    if "kexec" in rel_low or "linuxrootfs" in rel_low:
        return "KEXEC"
    return default_label


def _find_case_insensitive_subdir(parent, rel_path):
    """Resolve rel_path segments case-insensitively inside parent."""
    current = parent
    for seg in rel_path.replace("\\", "/").split("/"):
        if not seg:
            continue
        exact = os.path.join(current, seg)
        if os.path.isdir(exact):
            current = exact
            continue
        matched = None
        seg_low = seg.lower()
        try:
            for item in os.listdir(current):
                if item.lower() == seg_low:
                    cand = os.path.join(current, item)
                    if os.path.isdir(cand):
                        matched = cand
                        break
        except OSError:
            return None
        if not matched:
            return None
        current = matched
    return current


class MizOSMultibootEngine(object):
    def __init__(self, mount_point=DEFAULT_MOUNT, engine_mode=BOOT_ENGINE):
        self.mount_point = mount_point
        self.engine_mode = engine_mode
        self.root_dir = os.path.join(self.mount_point, DATA_DIR_NAME)
        self.meta_dir = os.path.join(self.root_dir, ".mizos")
        self.upload_dir = os.path.join(self.root_dir, "uploads")
        self.backup_dir = os.path.join(self.root_dir, "backups")
        self.nextboot_file = os.path.join(self.meta_dir, "nextboot")
        self.nextboot_path_file = os.path.join(self.meta_dir, "nextboot_path")
        self.current_file = os.path.join(self.meta_dir, "current")
        self.registry_file = os.path.join(self.meta_dir, "images.json")
        self._size_cache = {}
        self.ensure_layout()

    def ensure_layout(self):
        if not os.path.isdir(self.mount_point):
            return False
        for path in (self.root_dir, self.meta_dir, self.upload_dir, self.backup_dir):
            if not os.path.isdir(path):
                try:
                    os.makedirs(path)
                except OSError:
                    pass
        if not os.path.isfile(self.nextboot_file):
            self._write_text(self.nextboot_file, "flash")
        if not os.path.isfile(self.current_file):
            self._write_text(self.current_file, "flash")
        return True

    def _write_text(self, path, value):
        try:
            with open(path, "w") as handle:
                handle.write(str(value).strip() + "\n")
                handle.flush()
                try:
                    os.fsync(handle.fileno())
                except Exception:
                    pass
        except IOError:
            pass

    def _read_text(self, path, default="flash"):
        if not os.path.isfile(path):
            return default
        try:
            with open(path, "r") as handle:
                return handle.read().strip() or default
        except IOError:
            return default

    def _resolve_slot_name_from_root(self, candidate):
        cand = (candidate or "").strip().strip("/").split("/")[-1]
        if not cand or cand.lower() in ("flash", "internal", "none"):
            return "flash"
        return cand

    def detect_box_model(self):
        for fp in ("/proc/stb/info/boxtype", "/proc/stb/info/vumodel", "/proc/stb/info/model"):
            if os.path.isfile(fp):
                val = self._read_text(fp, "").strip().lower()
                if val:
                    if fp.endswith("vumodel") and not val.startswith("vu"):
                        val = "vu" + val
                    return val
        return ""

    def check_box_model_mismatch(self, image_name):
        box = self.detect_box_model()
        if not box or not image_name:
            return None
        low = image_name.lower()
        known_vu = (
            "vuduo4kse", "vuduo4k", "vuuno4kse", "vuuno4k",
            "vusolo4k", "vuultimo4k", "vuzero4k", "vusolo2", "vuduo2", "vuzero",
        )
        # Match longest tokens first with non-alphanumeric boundaries so vuduo4kse isn't confused with vuduo4k
        matched = []
        for token in known_vu:
            if re.search(r"(?<![a-z0-9])" + re.escape(token) + r"(?![a-z0-9])", low):
                matched.append(token)
        if not matched:
            return None
        if box in matched:
            return None
        return (matched[0], box)

    def get_current_image(self):
        # 1. Explicit runtime slot markers inside the currently running rootfs "/"
        for marker in ("/etc/.mizos_slot", "/.egamiboot_image", "/etc/egamiboot_image", "/.omb_image"):
            if os.path.isfile(marker):
                val = self._read_text(marker, "").strip()
                if val and val.lower() not in ("flash", "internal"):
                    return val

        # 2. Check /proc/cmdline for rootsubdir= pointing to a multiboot slot
        if os.path.isfile("/proc/cmdline"):
            cmdline = self._read_text("/proc/cmdline", "")
            m = re.search(r"rootsubdir=([^\s]+)", cmdline)
            if m:
                sub = m.group(1).strip("/")
                if sub and sub.lower() not in ("flash", "linuxrootfs0"):
                    return self._resolve_slot_name_from_root(sub)

        # 3. Check /proc/mounts for active "/" mounted from a multiboot directory
        if os.path.isfile("/proc/mounts"):
            try:
                with open("/proc/mounts", "r") as handle:
                    for line in handle:
                        parts = line.split()
                        if len(parts) >= 2 and parts[1] == "/":
                            src = parts[0]
                            for marker_dir in ("mizos-multiboot/", "EgamiBootI/", "egamibooti/", "open-multiboot/", "ImageBoot/"):
                                idx = src.lower().find(marker_dir.lower())
                                if idx >= 0:
                                    tail = src[idx + len(marker_dir):].strip("/")
                                    slot = tail.split("/")[0]
                                    if slot and slot.lower() != "flash":
                                        return slot
            except IOError:
                pass

        # 4. Never blindly trust stale .mizos/current — default honestly to "flash"
        return "flash"

    def get_next_boot(self):
        marker = os.path.join(self.root_dir, RECOVERY_MARKER)
        if os.path.isfile(marker):
            return "flash"
        return self._read_text(self.nextboot_file, "flash")

    def load_registry(self):
        if not os.path.isfile(self.registry_file):
            return {}
        try:
            with open(self.registry_file, "r") as handle:
                return json.load(handle)
        except Exception:
            return {}

    def save_registry(self, data):
        try:
            with open(self.registry_file, "w") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
        except IOError:
            pass

    def get_directory_size_mb(self, path, cached=True):
        if cached and path in self._size_cache:
            return self._size_cache[path]
        size_mb = 0
        try:
            # du -smx avoids crossing bind mounts into /proc /sys /media
            out = subprocess.check_output(["du", "-smx", path], stderr=subprocess.DEVNULL)
            size_mb = int(out.decode("utf-8", "ignore").split()[0])
        except Exception:
            try:
                out = subprocess.check_output(["du", "-sm", path], stderr=subprocess.DEVNULL)
                size_mb = int(out.decode("utf-8", "ignore").split()[0])
            except Exception:
                size_mb = 0
        self._size_cache[path] = size_mb
        return size_mb

    def _candidate_mounts(self):
        """Return unique mountpoints deduplicated by st_dev (so /media/hdd & /media/sda1 aren't scanned twice)."""
        candidates = []
        if os.path.isdir(self.mount_point):
            candidates.append(self.mount_point)
        devices, _skipped = _discover_storage_with_skipped()
        for dev in devices:
            candidates.append(dev["mount"])
        for fallback in MOUNT_PRIORITY:
            if os.path.isdir(fallback):
                candidates.append(fallback)

        candidates.sort(key=_mount_sort_key)
        mounts = []
        seen_st_devs = set()
        seen_real = set()
        for mp in candidates:
            real_mp = os.path.realpath(mp)
            if real_mp in seen_real:
                continue
            try:
                st = os.stat(mp)
                if st.st_dev in seen_st_devs:
                    continue
                seen_st_devs.add(st.st_dev)
            except OSError:
                pass
            seen_real.add(real_mp)
            mounts.append(mp)
        return mounts

    def _register_found_image(self, full_path, source_label, seen_keys, found, current, nextboot, registry):
        key = _dir_inode_key(full_path)
        if key in seen_keys:
            return False
        seen_keys.add(key)

        entry = os.path.basename(full_path.rstrip("/"))
        # Build unique ID safe for registry/nextboot lookup
        if source_label == "MizOS" and os.path.dirname(full_path) == self.root_dir:
            slot_id = entry
        else:
            slot_id = "%s:%s" % (source_label.lower(), entry)

        meta = registry.get(slot_id, registry.get(entry, {}))
        size_mb = meta.get("size_mb", 0)
        if not size_mb or size_mb <= 0:
            size_mb = self.get_directory_size_mb(full_path)
            if size_mb > 0:
                meta["size_mb"] = size_mb
                meta["path"] = full_path
                meta["source"] = source_label
                registry[slot_id] = meta

        cur_low = (current or "").lower()
        nxt_low = (nextboot or "").lower()
        slot_low = slot_id.lower()
        entry_low = entry.lower()
        is_current = cur_low in (slot_low, entry_low)
        if not is_current and cur_low not in ("", "flash"):
            try:
                if _dir_inode_key(full_path) == _dir_inode_key("/"):
                    is_current = True
            except Exception:
                pass
        found.append({
            "id": slot_id,
            "name": meta.get("name", entry),
            "distro": self.detect_distro(full_path),
            "kernel": meta.get("kernel", platform.release()),
            "arch": meta.get("arch", detect_architecture()),
            "source": source_label,
            "is_flash": False,
            "is_current": is_current,
            "is_next": nxt_low in (slot_low, entry_low),
            "size_mb": size_mb,
            "installed_at": meta.get("installed_at", source_label),
            "path": full_path,
        })
        return True

    def _scan_dir_for_images(self, base_dir, source_label, seen_keys, found, current, nextboot, registry, rejected_log):
        if not os.path.isdir(base_dir):
            return
        try:
            entries = sorted(os.listdir(base_dir))
        except OSError:
            return

        for entry in entries:
            if entry.startswith("."):
                continue
            low = entry.lower()
            full_path = os.path.join(base_dir, entry)
            if not os.path.isdir(full_path):
                continue
            if _is_plugin_or_junk_name(entry):
                rejected_log.append("%s (ignored plugin/junk)" % full_path)
                continue
            if low in IGNORED_DIRS_LOWER and not low.startswith("linuxrootfs"):
                continue
            key = _dir_inode_key(full_path)
            if key in seen_keys:
                continue
            if not looks_like_rootfs(full_path):
                continue
            self._register_found_image(full_path, source_label, seen_keys, found, current, nextboot, registry)

    def _deep_scan_dir(self, base_dir, mount_root, depth, max_depth, seen_keys, seen_walked, found, archives, current, nextboot, registry, rejected_log):
        if depth > max_depth or not os.path.isdir(base_dir):
            return
        walk_key = _dir_inode_key(base_dir)
        if walk_key in seen_walked:
            return
        seen_walked.add(walk_key)

        try:
            entries = sorted(os.listdir(base_dir))
        except OSError:
            return

        for entry in entries:
            if entry.startswith("."):
                continue
            full_path = os.path.join(base_dir, entry)
            low = entry.lower()
            if os.path.isfile(full_path):
                if depth <= 2 and low.endswith(ARCHIVE_EXTS) and len(archives) < 40:
                    try:
                        mb = os.path.getsize(full_path) // (1024 * 1024)
                    except OSError:
                        mb = 0
                    if mb >= 10:
                        archives.append("%s (%d MB)" % (full_path, mb))
                continue
            if not os.path.isdir(full_path):
                continue
            if _is_plugin_or_junk_name(entry):
                if depth <= 1:
                    rejected_log.append("%s (ignored plugin/junk)" % full_path)
                continue
            # Do not descend into heavy media/upload folders, except allow checking linuxrootfs*
            if low in IGNORED_DIRS_LOWER and not low.startswith("linuxrootfs"):
                # Still inspect archives inside upload/backup dirs at depth 1
                if depth == 0 and any(k in low for k in ("upload", "backup", "image")):
                    try:
                        for sub in sorted(os.listdir(full_path)):
                            sub_p = os.path.join(full_path, sub)
                            if os.path.isfile(sub_p) and sub.lower().endswith(ARCHIVE_EXTS) and len(archives) < 40:
                                try:
                                    mb = os.path.getsize(sub_p) // (1024 * 1024)
                                except OSError:
                                    mb = 0
                                if mb >= 10:
                                    archives.append("%s (%d MB)" % (sub_p, mb))
                    except OSError:
                        pass
                continue

            key = _dir_inode_key(full_path)
            if key in seen_keys:
                continue
            if looks_like_rootfs(full_path):
                src = _infer_source_label(full_path, mount_root, "HDD")
                self._register_found_image(full_path, src, seen_keys, found, current, nextboot, registry)
                # Stop recursing once inside a matched Enigma2 rootfs
                continue

            # Never descend into known non-image OS subdirs if depth > 0
            if depth >= 1 and low in ("etc", "usr", "var", "lib", "bin", "sbin", "proc", "sys", "dev", "boot"):
                continue

            self._deep_scan_dir(
                full_path,
                mount_root,
                depth + 1,
                max_depth,
                seen_keys,
                seen_walked,
                found,
                archives,
                current,
                nextboot,
                registry,
                rejected_log,
            )

    def _inspect_boot_slots(self, seen_keys, found, current, nextboot, registry, startup_notes):
        """Inspect Vu+ 4K KEXEC / HiSilicon /boot/STARTUP* and /boot/linuxrootfs* slots."""
        boot_dir = "/boot"
        if not os.path.isdir(boot_dir):
            return
        try:
            entries = sorted(os.listdir(boot_dir))
        except OSError:
            return

        for entry in entries:
            full = os.path.join(boot_dir, entry)
            if entry.upper().startswith("STARTUP") and os.path.isfile(full):
                try:
                    with open(full, "r") as handle:
                        txt = " ".join(handle.read().strip().split())
                    startup_notes.append("%s: %s" % (entry, txt[:140]))
                except IOError:
                    pass
            elif entry.lower().startswith("linuxrootfs") and os.path.isdir(full):
                if looks_like_rootfs(full):
                    self._register_found_image(full, "KEXEC", seen_keys, found, current, nextboot, registry)

    def _write_scan_report(self, devices, skipped_mounts, found, rejected_log, startup_notes, archives):
        lines = [
            "=== MizOS Multiboot Scan Report ===",
            "Time: %s" % time.strftime("%Y-%m-%d %H:%M:%S"),
            "Kernel: %s | Arch: %s | Engine: %s" % (platform.release(), detect_architecture(), self.resolve_engine()),
            "",
            "[Storage Mounts (%d unique)]" % len(devices),
        ]
        if devices:
            for d in devices:
                lines.append("  + %s -> %s (%s, %d GB free, st_dev=%s)" % (d["device"], d["mount"], d["fs"], d["free_mb"] // 1024, d.get("st_dev", "?")))
        else:
            lines.append("  (none detected)")
        if skipped_mounts:
            lines.append("[Skipped Duplicate Mounts (%d)]" % len(skipped_mounts))
            for s in skipped_mounts:
                lines.append("  - %s" % s)

        lines.append("")
        lines.append("[Found Images (%d external)]" % len(found))
        if found:
            for img in found:
                lines.append("  * %s [%s] | %s | %d MB | %s" % (img["name"], img["source"], img["distro"], img["size_mb"], img["path"]))
        else:
            lines.append("  (no external Enigma2 rootfs detected)")

        if startup_notes:
            lines.append("")
            lines.append("[/boot/STARTUP* (%d)]" % len(startup_notes))
            for note in startup_notes[:12]:
                lines.append("  > %s" % note)

        if archives:
            lines.append("")
            lines.append("[Unextracted Image Archives (%d)]" % len(archives))
            for arc in archives[:20]:
                lines.append("  ~ %s" % arc)

        if rejected_log:
            lines.append("")
            lines.append("[Filtered Non-Image Folders (%d)]" % len(rejected_log))
            for r in rejected_log[:15]:
                lines.append("  x %s" % r)

        lines.append("")
        lines.append("Log file: %s" % SCAN_LOG_PATH)
        self._write_text(SCAN_LOG_PATH, "\n".join(lines))

    def get_boot_diagnostics(self):
        real_cur = self.get_current_image()
        stored_cur = self._read_text(self.current_file, "flash")
        nextboot = self.get_next_boot()
        box = self.detect_box_model() or "unknown"
        init_target = "-"
        try:
            if os.path.islink("/sbin/init"):
                init_target = os.readlink("/sbin/init")
            elif os.path.isfile("/sbin/init"):
                init_target = "/sbin/init (file)"
        except Exception:
            pass
        cmdline = self._read_text("/proc/cmdline", "-") if os.path.isfile("/proc/cmdline") else "-"
        root_mount = "-"
        if os.path.isfile("/proc/mounts"):
            try:
                with open("/proc/mounts", "r") as handle:
                    for line in handle:
                        parts = line.split()
                        if len(parts) >= 2 and parts[1] == "/":
                            root_mount = line.strip()
                            break
            except IOError:
                pass
        lines = [
            "=== MizOS Boot Diagnostics ===",
            "Box Model: %s | Arch: %s | Kernel: %s" % (box, detect_architecture(), platform.release()),
            "Active Bootloader: %s" % self.detect_active_bootloader(),
            "Preferred Install Dir: %s" % os.path.dirname(self.get_preferred_install_dir("_slot_")),
            "Active Root Distro (/): %s" % self.detect_distro("/"),
            "Real Active Slot: %s (stored .mizos/current: %s)" % (real_cur, stored_cur),
            "Next Boot Marker: %s" % nextboot,
            "Next Boot Path: %s" % self._read_text(self.nextboot_path_file, "-"),
            "/sbin/init: %s" % init_target,
            "/ mount: %s" % root_mount,
            "/proc/cmdline: %s" % cmdline[:220],
        ]
        if stored_cur != real_cur:
            lines.append("!! MISMATCH: .mizos/current said '%s', but real running root is '%s'!" % (stored_cur, real_cur))
        # Inspect EGAMI BootI entries (flag symlinks vs native dirs)
        egami_info = self.detect_egami_boot()
        lines.append("")
        lines.append("[EGAMI Boot]")
        lines.append("  Installed: %s | Owns /sbin/init: %s | Data: %s" % (
            "YES" if egami_info["installed"] else "NO",
            "YES" if egami_info["owns_init"] else "NO",
            egami_info["data_dir"] or "-",
        ))
        if egami_info["data_dir"]:
            egi = _find_case_insensitive_subdir(egami_info["data_dir"], "EgamiBootI")
            if egi:
                for marker_name in (".selected", "nextboot", ".nextboot"):
                    mp = os.path.join(egi, marker_name)
                    if os.path.isfile(mp):
                        lines.append("  %s = %s" % (marker_name, self._read_text(mp, "")))
                try:
                    for item in sorted(os.listdir(egi)):
                        if item.startswith("."):
                            continue
                        fp = os.path.join(egi, item)
                        kind = "symlink -> " + os.readlink(fp) if os.path.islink(fp) else ("dir" if os.path.isdir(fp) else "file")
                        lines.append("  EgamiBootI/%s [%s]" % (item, kind))
                except OSError:
                    pass
        # Check model mismatches on installed images
        lines.append("")
        lines.append("[Box Model Check]")
        for img in self.list_images():
            if img.get("is_flash"):
                continue
            mm = self.check_box_model_mismatch(img.get("name", ""))
            if mm:
                lines.append("  !! %s -> image=%s vs receiver=%s" % (img["name"], mm[0], mm[1]))
            else:
                lines.append("  OK %s" % img["name"])
        # Tail /tmp/mizos_boot.log
        if os.path.isfile("/tmp/mizos_boot.log"):
            try:
                with open("/tmp/mizos_boot.log", "r") as handle:
                    tail = handle.read().strip().splitlines()[-10:]
                if tail:
                    lines.append("")
                    lines.append("[/tmp/mizos_boot.log (last 10)]")
                    for tline in tail:
                        lines.append("  " + tline)
            except IOError:
                pass
        return "\n".join(lines)

    def get_scan_report(self):
        if not os.path.isfile(SCAN_LOG_PATH):
            self.list_images()
        return self._read_text(SCAN_LOG_PATH, "No scan report available yet. Press Rescan.") + "\n\n" + self.get_boot_diagnostics()

    def list_images(self):
        current = self.get_current_image()
        nextboot = self.get_next_boot()
        registry = self.load_registry()

        items = [{
            "id": "flash",
            "name": "Flash (Internal)",
            "distro": self.detect_distro("/"),
            "kernel": platform.release(),
            "arch": detect_architecture(),
            "source": "Flash",
            "is_flash": True,
            "is_current": current == "flash",
            "is_next": nextboot == "flash",
            "size_mb": self.get_directory_size_mb("/usr"),
            "installed_at": "Flash",
            "path": "/media/flash",
        }]

        seen_keys = set()
        seen_walked = set()
        found = []
        rejected_log = []
        startup_notes = []
        archives = []

        # Record "/" inode so no bind-mount or symlink to active root is ever listed as external
        try:
            seen_keys.add(_dir_inode_key("/"))
        except Exception:
            pass

        devices, skipped_mounts = _discover_storage_with_skipped()
        candidate_mounts = self._candidate_mounts()

        # 1. Scan all known multiboot roots (case-insensitive) across unique mounted disks
        for mount in candidate_mounts:
            for rel_dir, source_label in KNOWN_IMAGE_ROOTS:
                resolved = _find_case_insensitive_subdir(mount, rel_dir)
                if resolved:
                    self._scan_dir_for_images(
                        resolved,
                        source_label,
                        seen_keys,
                        found,
                        current,
                        nextboot,
                        registry,
                        rejected_log,
                    )

        # 2. Bounded depth-3 recursive scan across every unique mount to catch custom folders (OpenATV, HDSatelit, linuxrootfs*)
        for mount in candidate_mounts:
            self._deep_scan_dir(
                mount,
                mount,
                0,
                3,
                seen_keys,
                seen_walked,
                found,
                archives,
                current,
                nextboot,
                registry,
                rejected_log,
            )

        # 3. Inspect Vu+ 4K KEXEC / HiSilicon /boot/STARTUP* and /boot/linuxrootfs* slots
        self._inspect_boot_slots(seen_keys, found, current, nextboot, registry, startup_notes)

        self.save_registry(registry)
        self._write_scan_report(devices, skipped_mounts, found, rejected_log, startup_notes, archives)
        items.extend(found)
        return items

    def find_image_by_id(self, image_id):
        if not image_id:
            return None
        needle = str(image_id).strip().lower()
        images = self.list_images()
        for img in images:
            if img["id"] == image_id:
                return img
        for img in images:
            if img["id"].lower() == needle:
                return img
        for img in images:
            base = os.path.basename(str(img.get("path", "")).rstrip("/")).lower()
            if base == needle or str(img.get("name", "")).lower() == needle:
                return img
        return None

    def detect_distro(self, root_path):
        # 1. Check /etc/image-version (OpenATV / OpenBH / OpenPLi / PurE2 / EGAMI / HDSatelit)
        img_ver = os.path.join(root_path, "etc", "image-version")
        if os.path.isfile(img_ver):
            try:
                meta = {}
                with open(img_ver, "r") as handle:
                    for line in handle:
                        if "=" in line:
                            k, v = line.strip().split("=", 1)
                            meta[k.strip().lower()] = v.strip().strip('"')
                distro = meta.get("distro") or meta.get("image") or meta.get("box_type") or ""
                ver = meta.get("version") or meta.get("image_version") or ""
                if distro:
                    return ("%s %s" % (distro, ver)).strip()[:28]
            except IOError:
                pass

        # 2. Check /etc/os-release
        os_rel = os.path.join(root_path, "etc", "os-release")
        if os.path.isfile(os_rel):
            try:
                meta = {}
                with open(os_rel, "r") as handle:
                    for line in handle:
                        if "=" in line:
                            k, v = line.strip().split("=", 1)
                            meta[k.strip().lower()] = v.strip().strip('"')
                pretty = meta.get("pretty_name") or meta.get("name") or ""
                if pretty:
                    return pretty[:28]
            except IOError:
                pass

        # 3. Fallback to /etc/issue
        issue_path = os.path.join(root_path, "etc", "issue")
        if os.path.isfile(issue_path):
            try:
                with open(issue_path, "r") as handle:
                    first = handle.readline().strip().replace("\\n", "").replace("\\l", "")
                    if first and not first.lower().startswith("welcome to"):
                        return first[:28]
                    second = handle.readline().strip().replace("\\n", "").replace("\\l", "")
                    if second:
                        return second[:28]
            except IOError:
                pass

        # 4. Hint from folder name
        name_low = os.path.basename(root_path.rstrip("/")).lower()
        for hint in ("openatv", "hdsatelit", "openbh", "blackhole", "openpli", "egami", "pure2", "vti", "openvix", "opennfr", "openspa"):
            if hint in name_low:
                return os.path.basename(root_path.rstrip("/"))[:28]
        return "Enigma2"

    def resolve_engine(self):
        if self.engine_mode != "hybrid":
            return self.engine_mode
        if os.path.isfile("/boot/STARTUP") or os.path.isfile("/boot/STARTUP_1"):
            return "startup"
        if os.path.isfile("/usr/sbin/kexec") and detect_architecture() in ("arm", "aarch64"):
            return "kexec"
        return "pivot_root"

    def _handoff_links_file(self):
        return os.path.join(self.meta_dir, "handoff_links.json")

    def _record_handoff_link(self, image_id, link_path):
        try:
            data = {}
            fp = self._handoff_links_file()
            if os.path.isfile(fp):
                with open(fp, "r") as handle:
                    data = json.load(handle)
            lst = data.get(image_id, [])
            if link_path not in lst:
                lst.append(link_path)
            data[image_id] = lst
            with open(fp, "w") as handle:
                json.dump(data, handle, indent=2)
        except Exception:
            pass

    def _cleanup_handoff_links(self, image_id):
        try:
            fp = self._handoff_links_file()
            if not os.path.isfile(fp):
                return
            with open(fp, "r") as handle:
                data = json.load(handle)
            for lp in data.pop(image_id, []):
                if os.path.islink(lp):
                    try:
                        os.unlink(lp)
                    except Exception:
                        pass
            with open(fp, "w") as handle:
                json.dump(data, handle, indent=2)
        except Exception:
            pass

    def detect_active_bootloader(self):
        """Detect the real multiboot loader managing this receiver (works from Flash OR external images)."""
        try:
            if os.path.islink("/sbin/init"):
                tgt = os.readlink("/sbin/init").lower()
                if "egami" in tgt:
                    return "egami"
                if "open-multiboot" in tgt or "omb" in tgt:
                    return "openmultiboot"
                if "neoboot" in tgt:
                    return "neoboot"
        except Exception:
            pass
        for mount in self._candidate_mounts():
            for rel in ("EgamiBoot/EgamiBootI", "egamiboot/EgamiBootI"):
                if _find_case_insensitive_subdir(mount, rel):
                    return "egami"
        for mount in self._candidate_mounts():
            for omb_name in ("open-multiboot", "omb"):
                d = _find_case_insensitive_subdir(mount, omb_name)
                if d and os.path.isdir(os.path.join(d, ".omb")):
                    return "openmultiboot"
        for mount in self._candidate_mounts():
            if _find_case_insensitive_subdir(mount, "NeoBoot/ImageBoot"):
                return "neoboot"
        if os.path.isfile("/boot/STARTUP") or os.path.isfile("/boot/STARTUP_1"):
            return "startup"
        return "mizos"

    def get_preferred_install_dir(self, slot_id):
        """Return native slot folder inside the active bootloader so no cross-folder symlink is needed."""
        loader = self.detect_active_bootloader()
        mounts = self._candidate_mounts()
        # Prefer self.mount_point first if it contains the bootloader folder
        ordered = [self.mount_point] + [m for m in mounts if m != self.mount_point]
        if loader == "egami":
            for mount in ordered:
                for rel in ("EgamiBoot/EgamiBootI", "egamiboot/EgamiBootI"):
                    egi = _find_case_insensitive_subdir(mount, rel)
                    if egi:
                        return os.path.join(egi, slot_id)
        elif loader == "openmultiboot":
            for mount in ordered:
                for omb_name in ("open-multiboot", "omb"):
                    d = _find_case_insensitive_subdir(mount, omb_name)
                    if d and os.path.isdir(os.path.join(d, ".omb")):
                        return os.path.join(d, slot_id)
        elif loader == "neoboot":
            for mount in ordered:
                neo = _find_case_insensitive_subdir(mount, "NeoBoot/ImageBoot")
                if neo:
                    return os.path.join(neo, slot_id)
        return os.path.join(self.root_dir, slot_id)

    def _ensure_loader_slot_link(self, loader_dir, slot_name, target_path, image_id):
        """Ensure loader_dir/slot_name points to target_path using a relative symlink when on same disk."""
        cand = os.path.join(loader_dir, slot_name)
        try:
            if os.path.realpath(target_path) == os.path.realpath(cand):
                return slot_name
            link_target = target_path
            try:
                if os.stat(loader_dir).st_dev == os.stat(target_path).st_dev:
                    link_target = os.path.relpath(os.path.realpath(target_path), os.path.realpath(loader_dir))
            except Exception:
                pass
            if os.path.islink(cand):
                if os.path.realpath(cand) != os.path.realpath(target_path):
                    os.unlink(cand)
                    os.symlink(link_target, cand)
                self._record_handoff_link(image_id, cand)
                return slot_name
            if not os.path.exists(cand):
                os.symlink(link_target, cand)
                self._record_handoff_link(image_id, cand)
                return slot_name
        except Exception:
            return None
        return None

    def get_last_boot_handoff(self):
        return list(getattr(self, "last_boot_handoff", []))

    def set_next_boot(self, image_id):
        target_path = "/media/flash"
        if image_id != "flash":
            img = self.find_image_by_id(image_id)
            if img:
                target_path = img["path"]
            else:
                target_path = os.path.join(self.root_dir, image_id)
            if not os.path.isdir(target_path):
                raise RuntimeError("Image directory not found: %s" % target_path)
            if not (os.path.isdir(os.path.join(target_path, "etc")) and os.path.isdir(os.path.join(target_path, "usr"))):
                raise RuntimeError("Invalid rootfs (missing /etc or /usr): %s" % target_path)

        self._write_text(self.nextboot_file, image_id)
        self._write_text(self.nextboot_path_file, target_path)
        handoffs = []

        # 1. Sync EGAMI Boot (supports both EgamiBootI images AND cross-folder MizOS images via safe symlink!)
        if self._sync_egami_nextboot(target_path, image_id):
            handoffs.append("egami")

        # 2. Sync OpenMultiboot (supports cross-folder MizOS images via safe symlink!)
        if self._sync_omb_nextboot(target_path, image_id):
            handoffs.append("openmultiboot")

        # 3. Sync NeoBoot (supports cross-folder MizOS images via safe symlink!)
        if self._sync_neoboot_nextboot(target_path, image_id):
            handoffs.append("neoboot")

        active_engine = self.resolve_engine()
        if active_engine == "startup":
            if self._update_startup_file(target_path, image_id):
                handoffs.append("startup")
        elif active_engine == "kexec":
            self._prepare_kexec_config(target_path, image_id)
            handoffs.append("kexec")

        self.last_boot_handoff = handoffs
        try:
            with open("/tmp/mizos_boot.log", "a") as handle:
                handle.write("%s id=%s path=%s engine=%s handoffs=%s\n" % (
                    time.strftime("%Y-%m-%d %H:%M:%S"), image_id, target_path, active_engine, ",".join(handoffs) or "NONE"
                ))
        except Exception:
            pass
        try:
            os.system("sync")
        except Exception:
            pass
        return active_engine

    def detect_egami_boot(self):
        """Return dict describing EGAMI Boot installation, /sbin/init ownership, and bootmenu state."""
        ext_root = "/usr/lib/enigma2/python/Plugins/Extensions"
        plugin_dir = ""
        for name in ("EGAMIBoot", "EgamiBoot", "egamiboot"):
            cand = os.path.join(ext_root, name)
            if os.path.isdir(cand):
                plugin_dir = cand
                break
        data_dir = ""
        bootmenu_files = []
        for mount in self._candidate_mounts():
            for rel in ("EgamiBoot", "egamiboot"):
                resolved = _find_case_insensitive_subdir(mount, rel)
                if resolved:
                    if not data_dir:
                        data_dir = resolved
                    for sub in (".egamiboot/bootmenu", "EgamiBootI/.egamiboot_bootmenu", "EgamiBootI/.bootmenu", "bootmenu"):
                        mf = os.path.join(resolved, sub)
                        if os.path.isfile(mf):
                            bootmenu_files.append(mf)
        init_target = ""
        owns_init = False
        try:
            if os.path.islink("/sbin/init"):
                init_target = os.readlink("/sbin/init")
                owns_init = "egami" in init_target.lower()
            elif os.path.isfile("/sbin/init"):
                init_target = "/sbin/init"
        except Exception:
            pass
        hidden_flag = os.path.join(self.meta_dir, "egami_menu_hidden")
        bootmenu_disabled = os.path.isfile(hidden_flag)
        if not bootmenu_disabled:
            for mf in bootmenu_files:
                val = self._read_text(mf, "").strip().lower()
                if val in ("0", "false", "off", "no"):
                    bootmenu_disabled = True
                    break
        return {
            "installed": bool(plugin_dir or data_dir or owns_init),
            "plugin_dir": plugin_dir,
            "data_dir": data_dir,
            "init_target": init_target,
            "owns_init": owns_init,
            "bootmenu_files": bootmenu_files,
            "bootmenu_disabled": bootmenu_disabled,
        }

    def set_egami_bootmenu_enabled(self, enabled):
        """Safely toggle EGAMI Boot's own startup popup marker without touching /sbin/init."""
        info = self.detect_egami_boot()
        backup_dir = os.path.join(self.meta_dir, "egami_backup")
        os.makedirs(backup_dir, exist_ok=True)
        changed = []
        target_val = "1" if enabled else "0"
        for mf in info.get("bootmenu_files", []):
            try:
                bak_name = mf.strip("/").replace("/", "_") + ".bak"
                bak_path = os.path.join(backup_dir, bak_name)
                if not os.path.isfile(bak_path) and os.path.isfile(mf):
                    shutil.copy2(mf, bak_path)
                self._write_text(mf, target_val)
                changed.append(mf)
            except Exception:
                continue
        if info.get("data_dir"):
            meta_bm = os.path.join(info["data_dir"], ".egamiboot", "bootmenu")
            try:
                if os.path.isdir(os.path.dirname(meta_bm)) and meta_bm not in changed:
                    self._write_text(meta_bm, target_val)
                    changed.append(meta_bm)
            except Exception:
                pass
        hidden_flag = os.path.join(self.meta_dir, "egami_menu_hidden")
        try:
            if enabled:
                if os.path.isfile(hidden_flag):
                    os.remove(hidden_flag)
            else:
                self._write_text(hidden_flag, "1")
        except Exception:
            pass
        return changed

    def get_egami_boot_report(self):
        info = self.detect_egami_boot()
        lines = [
            "EGAMI Boot Installed: %s" % ("YES" if info["installed"] else "NO"),
            "Plugin Dir: %s" % (info["plugin_dir"] or "-"),
            "Data Dir: %s" % (info["data_dir"] or "-"),
            "/sbin/init Target: %s" % (info["init_target"] or "-"),
            "EGAMI Owns /sbin/init: %s" % ("YES" if info["owns_init"] else "NO"),
            "EGAMI Bootmenu Files: %d" % len(info["bootmenu_files"]),
            "EGAMI Popup Silenced: %s" % ("YES" if info["bootmenu_disabled"] else "NO"),
            "",
            "Note: /sbin/init runs BEFORE Enigma2 starts.",
            "MizOS never overwrites /sbin/init automatically to avoid boot failure.",
            "To avoid seeing EGAMI Boot before MizOS, disable EGAMI's own",
            "startup popup (Tools menu or EGAMI Boot settings).",
        ]
        return "\n".join(lines)

    def move_image_to_egami(self, image_id):
        """Move a MizOS image folder into EgamiBootI via same-filesystem rename for native EGAMI Boot support."""
        if not image_id or image_id == "flash":
            raise RuntimeError("Cannot move internal Flash image.")
        img = self.find_image_by_id(image_id)
        if not img:
            raise RuntimeError("Image not found: %s" % image_id)
        src_path = img["path"]
        slot_name = os.path.basename(src_path.rstrip("/"))
        egami_info = self.detect_egami_boot()
        if not egami_info.get("data_dir"):
            raise RuntimeError("EgamiBoot data directory not found on mounted disks.")
        egi = _find_case_insensitive_subdir(egami_info["data_dir"], "EgamiBootI")
        if not egi:
            egi = os.path.join(egami_info["data_dir"], "EgamiBootI")
            os.makedirs(egi, exist_ok=True)
        dst_path = os.path.join(egi, slot_name)
        if os.path.islink(dst_path):
            os.unlink(dst_path)
        if os.path.exists(dst_path):
            if os.path.realpath(dst_path) == os.path.realpath(src_path):
                self._sync_egami_nextboot(dst_path, slot_name)
                return dst_path
            raise RuntimeError("Target already exists in EgamiBootI: %s" % dst_path)
        # Try zero-copy atomic rename (same filesystem)
        try:
            os.rename(src_path, dst_path)
        except OSError:
            shutil.move(src_path, dst_path)
        self._cleanup_handoff_links(image_id)
        registry = self.load_registry()
        meta = registry.pop(image_id, {})
        meta["path"] = dst_path
        meta["source"] = "EGAMI"
        registry["egami:%s" % slot_name] = meta
        self.save_registry(registry)
        self._write_text(self.nextboot_file, "egami:%s" % slot_name)
        self._write_text(self.nextboot_path_file, dst_path)
        self._sync_egami_nextboot(dst_path, "egami:%s" % slot_name)
        try:
            os.system("sync")
        except Exception:
            pass
        return dst_path

    def _sync_egami_nextboot(self, target_path, image_id):
        """Hand off next boot to EGAMI Boot across all standard marker files."""
        synced = False
        slot_name = "Flash" if image_id == "flash" else os.path.basename(target_path.rstrip("/"))
        for mount in self._candidate_mounts():
            for rel in ("EgamiBoot/EgamiBootI", "egamiboot/EgamiBootI"):
                egi = _find_case_insensitive_subdir(mount, rel)
                if not egi:
                    continue
                if image_id == "flash":
                    chosen = "Flash"
                else:
                    chosen = self._ensure_loader_slot_link(egi, slot_name, target_path, image_id)
                    if not chosen:
                        continue
                for marker_name in (".selected", "nextboot", ".nextboot", ".egamiboot_selected", ".egamiboot_nextboot"):
                    marker_path = os.path.join(egi, marker_name)
                    if os.path.isfile(marker_path) or marker_name in (".selected", "nextboot", ".nextboot"):
                        self._write_text(marker_path, chosen)
                        synced = True
            for rel in ("EgamiBoot/.egamiboot", "egamiboot/.egamiboot"):
                emeta = _find_case_insensitive_subdir(mount, rel)
                if emeta:
                    val = "flash" if image_id == "flash" else slot_name
                    for mname in ("nextboot", ".selected"):
                        mpath = os.path.join(emeta, mname)
                        if os.path.isfile(mpath) or mname == "nextboot":
                            self._write_text(mpath, val)
                            synced = True
        return synced

    def _sync_omb_nextboot(self, target_path, image_id):
        """Hand off next boot to OpenMultiboot if installed."""
        synced = False
        slot_name = os.path.basename(target_path.rstrip("/"))
        for mount in self._candidate_mounts():
            for omb_name in ("open-multiboot", "omb"):
                omb_dir = _find_case_insensitive_subdir(mount, omb_name)
                if not omb_dir:
                    continue
                omb_meta = os.path.join(omb_dir, ".omb")
                if not os.path.isdir(omb_meta):
                    continue
                if image_id == "flash":
                    chosen = "flash"
                else:
                    chosen = self._ensure_loader_slot_link(omb_dir, slot_name, target_path, image_id)
                    if not chosen:
                        continue
                for mname in ("nextboot", "selected"):
                    mpath = os.path.join(omb_meta, mname)
                    if os.path.isfile(mpath) or mname == "nextboot":
                        self._write_text(mpath, chosen)
                        synced = True
                top_sel = os.path.join(omb_dir, ".selected")
                if os.path.isfile(top_sel):
                    self._write_text(top_sel, chosen)
        return synced

    def _sync_neoboot_nextboot(self, target_path, image_id):
        """Hand off next boot to NeoBoot if installed."""
        synced = False
        slot_name = os.path.basename(target_path.rstrip("/"))
        for mount in self._candidate_mounts():
            neo_imgs = _find_case_insensitive_subdir(mount, "NeoBoot/ImageBoot")
            if not neo_imgs:
                continue
            if image_id == "flash":
                chosen = "Flash"
            else:
                chosen = self._ensure_loader_slot_link(neo_imgs, slot_name, target_path, image_id)
                if not chosen:
                    continue
            self._write_text(os.path.join(neo_imgs, ".neonextboot"), chosen)
            synced = True
            for opt_marker in (".selected", "nextboot"):
                mp = os.path.join(neo_imgs, opt_marker)
                if os.path.isfile(mp):
                    self._write_text(mp, chosen)
            neo_root = os.path.dirname(neo_imgs)
            parent_marker = os.path.join(neo_root, ".neonextboot")
            if os.path.isfile(parent_marker):
                self._write_text(parent_marker, chosen)
        return synced

    def _update_startup_file(self, target_path, image_id):
        startup_path = "/boot/STARTUP"
        if not os.path.isfile(startup_path):
            return False
        backup = os.path.join(self.meta_dir, "STARTUP.flash.bak")
        if not os.path.isfile(backup):
            shutil.copy2(startup_path, backup)
        if image_id == "flash":
            shutil.copy2(backup, startup_path)
            return True
        slot_startup = os.path.join(target_path, "boot", "STARTUP")
        if os.path.isfile(slot_startup):
            shutil.copy2(slot_startup, startup_path)
            return True
        slot_base = os.path.basename(target_path.rstrip("/")).lower()
        for fname in sorted(os.listdir("/boot")) if os.path.isdir("/boot") else []:
            if fname.startswith("STARTUP_") and slot_base in fname.lower():
                shutil.copy2(os.path.join("/boot", fname), startup_path)
                return True
        return False

    def _prepare_kexec_config(self, target_path, image_id):
        cfg_path = os.path.join(self.meta_dir, "kexec.env")
        content = "TARGET_ID=%s\nTARGET_ROOT=%s\nENGINE=kexec\n" % (image_id, target_path)
        self._write_text(cfg_path, content)

    def list_upload_archives(self):
        """Scan all known upload/image/backup folders across all mounted disks."""
        exts = (".zip", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar")
        found = []
        seen = set()
        for mount in self._candidate_mounts():
            for rel in KNOWN_UPLOAD_ROOTS:
                folder = os.path.join(mount, rel)
                if not os.path.isdir(folder):
                    continue
                try:
                    for name in sorted(os.listdir(folder)):
                        if not name.lower().endswith(exts):
                            continue
                        full = os.path.join(folder, name)
                        if full in seen or not os.path.isfile(full):
                            continue
                        seen.add(full)
                        found.append(full)
                except OSError:
                    continue
        return found

    def build_install_command(self, archive_path, target_id, copy_settings=True, copy_softcam=True, copy_picons=False):
        if not os.path.isabs(archive_path):
            archive_path = os.path.join(self.upload_dir, archive_path)
        target_dir = self.get_preferred_install_dir(target_id)
        flags = []
        if copy_settings:
            flags.append("--copy-settings")
        if copy_softcam:
            flags.append("--copy-softcam")
        if copy_picons:
            flags.append("--copy-picons")
        return "mizos-bootctl install \"%s\" \"%s\" \"%s\" %s" % (
            archive_path, target_dir, target_id, " ".join(flags)
        )

    def delete_image(self, image_id):
        if image_id == "flash":
            raise RuntimeError("Cannot delete Flash image")
        if image_id == self.get_current_image():
            raise RuntimeError("Cannot delete running image")
        img = self.find_image_by_id(image_id)
        target = img["path"] if img else os.path.join(self.root_dir, image_id)
        if os.path.isdir(target):
            shutil.rmtree(target)
        self._cleanup_handoff_links(image_id)
        registry = self.load_registry()
        if image_id in registry:
            del registry[image_id]
            self.save_registry(registry)
        if self.get_next_boot() == image_id:
            self.set_next_boot("flash")

    def copy_user_assets(self, image_id, copy_settings=True, copy_softcam=True, copy_picons=False):
        img = self.find_image_by_id(image_id)
        target_dir = img["path"] if img else os.path.join(self.root_dir, image_id)
        if not os.path.isdir(target_dir):
            return
        if copy_settings:
            for rel in ("etc/enigma2/lamedb", "etc/enigma2/lamedb5", "etc/tuxbox/satellites.xml"):
                src = os.path.join("/", rel)
                dst = os.path.join(target_dir, rel)
                if os.path.isfile(src):
                    if not os.path.isdir(os.path.dirname(dst)):
                        os.makedirs(os.path.dirname(dst))
                    shutil.copy2(src, dst)
            for fname in os.listdir("/etc/enigma2"):
                if fname.startswith(("bouquets.", "userbouquet.")):
                    src = os.path.join("/etc/enigma2", fname)
                    dst = os.path.join(target_dir, "etc/enigma2", fname)
                    shutil.copy2(src, dst)
        if copy_softcam:
            for rel_dir in ("usr/keys", "etc/tuxbox/config"):
                src = os.path.join("/", rel_dir)
                dst = os.path.join(target_dir, rel_dir)
                if os.path.isdir(src):
                    subprocess.call(["cp", "-af", src, os.path.dirname(dst)])
        if copy_picons:
            shared_picons = os.path.join(self.mount_point, "picon")
            dst_picons = os.path.join(target_dir, "usr/share/enigma2/picon")
            if os.path.isdir(shared_picons) and not os.path.exists(dst_picons):
                os.symlink(shared_picons, dst_picons)
        registry = self.load_registry()
        meta = registry.get(image_id, {"name": image_id})
        meta["updated_at"] = time.strftime("%Y-%m-%d")
        registry[image_id] = meta
        self.save_registry(registry)

    def clone_flash_command(self, target_id):
        target_dir = os.path.join(self.root_dir, target_id)
        return "mizos-bootctl clone \"%s\" \"%s\"" % (target_dir, target_id)

    def reboot_receiver(self):
        os.system("sync && sleep 1 && reboot")
