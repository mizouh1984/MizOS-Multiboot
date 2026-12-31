# MizOS Multiboot

![Enigma2](https://img.shields.io/badge/Platform-Enigma2-0f172a)
![Version](https://img.shields.io/badge/Version-1.4.2-2563eb)
![License](https://img.shields.io/badge/License-GPL--3.0-16a34a)

مدير إقلاع متعدد (**Multiboot**) لأجهزة **Enigma2** (مثل OpenMultiboot وNeoBoot وEGAMI MultiBoot) لتثبيت عدة صور والتنقل بينها بسهولة مع دعم أوضاع `hybrid` و`pivot_root` و`kexec` و`STARTUP`.

**MizOS Multiboot** is an Enigma2 Multiboot plugin supporting image extraction, Flash cloning, bouquets/softcam migration, a countdown boot menu, and safe Flash emergency recovery.

---

## التثبيت المباشر على الرسيفر / Quick Install

### الطريقة 1: عبر ملف IPK (موصى به)
ارفع ملف `enigma2-plugin-extensions-mizos-multiboot_1.4.2_all.ipk` من قسم **Releases** أو مجلد `releases/` إلى `/tmp` ثم نفّذ:

```sh
opkg install --force-overwrite /tmp/enigma2-plugin-extensions-mizos-multiboot_1.4.2_all.ipk
init 4 && sleep 2 && init 3
```

### الطريقة 2: التثبيت السريع بسطر واحد من GitHub
```sh
wget -qO- https://raw.githubusercontent.com/mizos-multiboot/enigma2-mizos/main/install.sh | sh
```

---

## المزايا الأساسية / Features
- دعم معماريات `ARM` و`AArch64` و`MIPS` بوضع **hybrid**.
- تخزين صور المالتي بوت على `/media/hdd/mizos-multiboot` (أنظمة `ext3 / ext4 / btrfs`).
- تثبيت صور بصيغ `.zip`, `.tar.gz`, `.tar.bz2`, `.tar`.
- نسخ تلقائي لقوائم القنوات والباقات (`lamedb`, `bouquets`) وملفات الإيمو (`usr/keys`) وربط البيكونات.
- نسخ صورة الفلاش الداخلية إلى المالتي بوت (Clone Flash).
- قائمة اختيار صورة الإقلاع بالعد التنازلي (`10s`).
- خطة طوارئ فورية للعودة إلى الفلاش: `mizos-bootctl force-flash && reboot` أو إنشاء ملف `force_flash`.

---

## هيكل المستودع / Repository Structure
```text
.
├── .github/workflows/build-ipk.yml   # بناء تلقائي لملف .ipk وإصدارات GitHub
├── CONTROL/                          # بيانات opkg (control, preinst, postinst, prerm)
├── etc/init.d/mizos_boot.sh          # سكربت التحقق المبكر من الإقلاع والطوارئ
├── usr/bin/mizos-bootctl             # أداة سطر الأوامر للتثبيت والنسخ والطوارئ
├── usr/lib/enigma2/python/Plugins/Extensions/MizOSMultiboot/
├── releases/                         # الحزمة المبنية enigma2-plugin-extensions-mizos-multiboot_1.4.2_all.ipk
├── build_ipk.sh                      # سكربت تجميع حزمة .ipk
├── install.sh                        # مثبّت Telnet/SSH ذاتي الاستخراج
├── Makefile
└── README_AR.md
```

## بناء حزمة IPK محلياً / Build IPK Locally
```sh
make check
make ipk
```

## رفع التحديثات وإطلاق إصدار تلقائي على GitHub
```sh
git init
git add .
git commit -m "Initial release MizOS Multiboot v1.4.2"
git branch -M main
git remote add origin https://github.com/mizos-multiboot/enigma2-mizos.git
git push -u origin main
git tag v1.4.2
git push origin v1.4.2
```
