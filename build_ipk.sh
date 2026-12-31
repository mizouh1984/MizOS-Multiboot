#!/bin/sh
# Build opkg .ipk package for MizOS Multiboot v1.4.3
set -e
PKG="enigma2-plugin-extensions-mizos-multiboot"
VER="1.4.3"
OUT="${PKG}_${VER}_all.ipk"
BUILD_DIR="./_ipk_build"

rm -rf "$BUILD_DIR" "$OUT"
mkdir -p "$BUILD_DIR/control" "$BUILD_DIR/data"

cp -a CONTROL/* "$BUILD_DIR/control/"
chmod 755 "$BUILD_DIR/control/preinst" "$BUILD_DIR/control/postinst" "$BUILD_DIR/control/prerm"

for d in usr etc; do
  [ -d "$d" ] && cp -a "$d" "$BUILD_DIR/data/"
done

echo "2.0" > "$BUILD_DIR/debian-binary"
(cd "$BUILD_DIR/control" && tar --owner=0 --group=0 -czf ../control.tar.gz .)
(cd "$BUILD_DIR/data" && tar --owner=0 --group=0 -czf ../data.tar.gz .)

if command -v ar >/dev/null 2>&1; then
  (cd "$BUILD_DIR" && ar rcs "../$OUT" debian-binary control.tar.gz data.tar.gz)
else
  (cd "$BUILD_DIR" && tar -czf "../$OUT" debian-binary control.tar.gz data.tar.gz)
fi

rm -rf "$BUILD_DIR"
echo "Built package: $OUT"
