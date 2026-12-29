[app]
title = Memorias
package.name = memorias
package.domain = org.coconut7373
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json,ttf,ogg,wav
source.exclude_dirs = .git,.github,.buildozer,bin,__pycache__,tools
version = 0.4.0

requirements = python3,kivy==2.3.0

orientation = landscape
fullscreen = 1

android.permissions = VIBRATE
android.api = 34
android.minapi = 26
android.ndk = 25b
android.ndk_api = 26
android.numeric_version = 12
android.archs = arm64-v8a
android.enable_androidx = True
android.accept_sdk_license = True
android.allow_backup = True
android.wakelock = True
android.logcat_filters = *:S python:D

p4a.branch = v2024.01.21
p4a.bootstrap = sdl2

[buildozer]
log_level = 2
warn_on_root = 0
