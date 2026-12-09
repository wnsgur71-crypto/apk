[app]
title = 사계절한식뷔페
package.name = sagyejeolbuffet
package.domain = org.sagyejeol

source.dir = .
source.include_exts = py,ttf
source.include_patterns = fonts/*

version = 1.0.0
requirements = python3,kivy==2.3.0,sqlite3

# 플립6는 세로 화면 기준 (커버화면 + 펼친 화면 모두 세로)
orientation = portrait
fullscreen = 0

android.api = 33
android.minapi = 21
android.build_tools_version = 34.0.0
android.accept_sdk_license = True
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True

[buildozer]
log_level = 2
warn_on_root = 1
