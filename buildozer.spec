[app]
title = Memorias
package.name = memorias
package.domain = org.memoriasgame
source.dir = .
source.include_exts = py,json,txt
source.exclude_exts = pyc,pyo
source.exclude_dirs = tests,bin,.github,__pycache__
version = 1.0

requirements = python3==3.10.12,hostpython3==3.10.12,pygame

orientation = landscape
fullscreen = 1

android.minapi = 26
android.api = 34
android.numeric_version = 2
android.archs = arm64-v8a
android.enable_androidx = True
android.allow_backup = True
android.accept_sdk_license = True
android.skip_update = False

[buildozer]
log_level = 2
warn_on_root = 1
