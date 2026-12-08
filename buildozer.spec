[app]
title = Blade of Aralan
package.name = aralan
package.domain = org.aralan
source.dir = .
source.include_exts = py,png,jpg,ttf,json
version = 2.0

# python-bidi must be the pure-python 0.4.x (newer versions need Rust and fail on Android)
requirements = python3,pygame,arabic-reshaper==3.0.0,python-bidi==0.4.2,six

orientation = landscape
fullscreen = 1
android.api = 33
android.build_tools_version = 33.0.0
android.accept_sdk_license = True
android.minapi = 21
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
p4a.bootstrap = sdl2

[buildozer]
log_level = 2
warn_on_root = 1
