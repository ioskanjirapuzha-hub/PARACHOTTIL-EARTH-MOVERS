[app]

# App name shown on the phone
title = Parachottil Earth Movers

# Package name: org.parachottil.earthmovers
package.name = earthmovers
package.domain = org.parachottil

# Source code folder (main.py is in this folder)
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,txt

version = 1.0

# Python libraries needed
# fpdf2 = invoice PDF, segno = QR code, pyjnius = Android share intent
requirements = python3,kivy,fpdf2,segno,pyjnius

orientation = portrait
fullscreen = 0

# Android settings
android.permissions = INTERNET
android.api = 34
android.minapi = 21
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.build_tools_version = 34.0.0
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
