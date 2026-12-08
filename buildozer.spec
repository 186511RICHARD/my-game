[app]
title = MyGame
package.name = mygame
package.domain = org.test
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,ttf,mp3,wav
version = 0.1
requirements = python3,kivy==2.2.1,pygame,python-bidi,arabic-reshaper
orientation = landscape
fullscreen = 1

android.api = 33
android.minapi = 21
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.build_tools_version = 33.0.0
android.ndk = 25b
