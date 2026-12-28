[app]
title = Memorias
package.name = memorias
package.domain = org.memoriasgame
source.dir = .
source.include_exts = py,json,txt
source.exclude_dirs = tests,bin,.github
version = 1.0

requirements = python3==3.10.12,hostpython3==3.10.12,pygame

orientation = landscape
fullscreen = 1

android.minapi = 21
android.api = 33
android.permissions = WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
