# MizOS Multiboot v1.4.6

بلوجن متعدد الإقلاع (**Multiboot**) لأجهزة **Enigma2** لتثبيت عدة صور والتنقل بينها مثل OpenMultiboot وNeoBoot وEGAMI MultiBoot.

## المواصفات المُعدة في هذه النسخة
- **اسم الحزمة:** `enigma2-plugin-extensions-mizos-multiboot`
- **محرك الإقلاع:** `hybrid`
- **مسار التخزين الافتراضي:** `/media/hdd/mizos-multiboot`
- **اللغة الافتراضية:** `ar`
- **توافق بايثون:** `Python 2.7 + Python 3.x`
- **مهلة قائمة الإقلاع:** `10s`

## التثبيت السريع عبر Telnet / SSH
1. ارفع ملف `install_mizos_multiboot.sh` إلى المسار `/tmp` عبر FTP.
2. نفّذ الأمر التالي:
```sh
chmod +x /tmp/install_mizos_multiboot.sh && sh /tmp/install_mizos_multiboot.sh
```
3. أعد تشغيل واجهة Enigma2:
```sh
init 4 && sleep 2 && init 3
```

## تثبيت صور جديدة
ارفع أي صورة بصيغة `.zip` أو `.tar.gz` أو `.tar.bz2` إلى:
```
/media/hdd/mizos-multiboot/uploads/
```
ثم افتح **MizOS Multiboot** من قائمة البلوجنز واضغط **الأصفر (تثبيت)**.

## خطة الطوارئ والعودة إلى صورة الفلاش
إذا تعثرت إحدى صور المالتي بوت عند الإقلاع، ادخل عبر SSH/Telnet ونفّذ:
```sh
mizos-bootctl force-flash && reboot
```
أو أنشئ ملفاً فارغاً باسم `force_flash` داخل `/media/hdd/mizos-multiboot/` عبر FTP ثم أعد تشغيل الرسيفر.
