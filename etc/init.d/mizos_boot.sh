#!/bin/sh
### BEGIN INIT INFO
# Provides:          mizos_boot
# Required-Start:    $local_fs
# Required-Stop:
# Default-Start:     S
# Default-Stop:      0 6
# Short-Description: MizOS Multiboot early rootfs selector
### END INIT INFO

MOUNT_POINT="/media/hdd"
DATA_DIR="${MOUNT_POINT}/mizos-multiboot"
META_DIR="${DATA_DIR}/.mizos"
NEXTBOOT_FILE="${META_DIR}/nextboot"
CURRENT_FILE="${META_DIR}/current"
RECOVERY_FILE="${DATA_DIR}/force_flash"

log() {
  echo "[MizOS] $1"
}

detect_real_current() {
  for marker in /etc/.mizos_slot /.egamiboot_image /etc/egamiboot_image /.omb_image; do
    if [ -f "$marker" ]; then
      VAL=$(cat "$marker" 2>/dev/null | tr -d '\r\n')
      if [ -n "$VAL" ] && [ "$VAL" != "flash" ]; then
        echo "$VAL"
        return 0
      fi
    fi
  done
  if [ -f /proc/cmdline ]; then
    SUB=$(sed -n 's/.*rootsubdir=\([^ ]*\).*/\1/p' /proc/cmdline | head -n 1)
    if [ -n "$SUB" ] && [ "$SUB" != "/" ] && [ "$SUB" != "flash" ] && [ "$SUB" != "linuxrootfs0" ]; then
      basename "$SUB"
      return 0
    fi
  fi
  echo "flash"
}

case "$1" in
  start)
    if [ ! -d "$META_DIR" ]; then
      exit 0
    fi
    if [ -f "$RECOVERY_FILE" ]; then
      log "Emergency recovery marker detected — booting Flash."
      echo "flash" > "$NEXTBOOT_FILE"
      echo "flash" > "$CURRENT_FILE"
      rm -f "$RECOVERY_FILE"
      exit 0
    fi
    REAL_CURRENT=$(detect_real_current)
    echo "$REAL_CURRENT" > "$CURRENT_FILE"
    TARGET=$(cat "$NEXTBOOT_FILE" 2>/dev/null)
    if [ -n "$TARGET" ] && [ "$TARGET" != "flash" ]; then
      NEXTBOOT_PATH_FILE="${META_DIR}/nextboot_path"
      if [ -f "$NEXTBOOT_PATH_FILE" ]; then
        ROOT_PATH=$(cat "$NEXTBOOT_PATH_FILE" 2>/dev/null)
      else
        ROOT_PATH="${DATA_DIR}/${TARGET}"
      fi
      if [ "$REAL_CURRENT" = "flash" ]; then
        log "WARNING: nextboot was '${TARGET}' (${ROOT_PATH}) but receiver actually booted '${REAL_CURRENT}'."
        echo "$(date '+%Y-%m-%d %H:%M:%S') MISMATCH requested=${TARGET} actual=${REAL_CURRENT} path=${ROOT_PATH}" >> /tmp/mizos_boot.log 2>/dev/null
      elif [ ! -d "${ROOT_PATH}/etc" ] || [ ! -d "${ROOT_PATH}/usr" ]; then
        log "Target ${TARGET} invalid — reverting nextboot to Flash."
        echo "flash" > "$NEXTBOOT_FILE"
      fi
    fi
    ;;
  status)
    echo "Current (real): $(detect_real_current)"
    echo "Stored:         $(cat "$CURRENT_FILE" 2>/dev/null || echo flash)"
    echo "Next:           $(cat "$NEXTBOOT_FILE" 2>/dev/null || echo flash)"
    ;;
  *)
    echo "Usage: $0 {start|status}"
    exit 1
    ;;
esac
exit 0
