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
    TARGET=$(cat "$NEXTBOOT_FILE" 2>/dev/null)
    if [ -z "$TARGET" ] || [ "$TARGET" = "flash" ]; then
      echo "flash" > "$CURRENT_FILE"
      exit 0
    fi
    NEXTBOOT_PATH_FILE="${META_DIR}/nextboot_path"
    if [ -f "$NEXTBOOT_PATH_FILE" ]; then
      ROOT_PATH=$(cat "$NEXTBOOT_PATH_FILE" 2>/dev/null)
    else
      ROOT_PATH="${DATA_DIR}/${TARGET}"
    fi
    if [ -d "${ROOT_PATH}/etc" ] && [ -d "${ROOT_PATH}/usr" ]; then
      log "Boot target verified: ${TARGET} (${ROOT_PATH})"
      echo "${TARGET}" > "$CURRENT_FILE"
      mkdir -p "${ROOT_PATH}/media/flash"
    else
      log "Target ${TARGET} invalid — reverting to Flash."
      echo "flash" > "$NEXTBOOT_FILE"
      echo "flash" > "$CURRENT_FILE"
    fi
    ;;
  status)
    echo "Current: $(cat "$CURRENT_FILE" 2>/dev/null || echo flash)"
    echo "Next:    $(cat "$NEXTBOOT_FILE" 2>/dev/null || echo flash)"
    ;;
  *)
    echo "Usage: $0 {start|status}"
    exit 1
    ;;
esac
exit 0
