PKG_NAME = enigma2-plugin-extensions-mizos-multiboot
VERSION = 1.4.6
PLUGIN_DIR = usr/lib/enigma2/python/Plugins/Extensions/MizOSMultiboot

.PHONY: all ipk check clean

all: ipk

check:
	python3 -m compileall -q $(PLUGIN_DIR)
	sh -n etc/init.d/mizos_boot.sh
	sh -n usr/bin/mizos-bootctl
	sh -n build_ipk.sh

ipk:
	chmod +x build_ipk.sh
	./build_ipk.sh

clean:
	rm -rf _ipk_build $(PKG_NAME)_*.ipk
	find . -name '__pycache__' -type d -exec rm -rf {} +
