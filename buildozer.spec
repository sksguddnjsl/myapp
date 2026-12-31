[app]
title = 엑셀 백테스트
package.name = btapp
package.domain = org.quant
source.dir = .
source.include_exts = py,ttf
version = 1.6
requirements = python3,kivy==2.3.0,openpyxl,et_xmlfile
orientation = portrait
fullscreen = 0
# 포그라운드 서비스: 앱과 같은 프로세스에서 도는 자바 서비스(java/ 폴더)
android.add_src = java
p4a.extra_args = --native-service=org.quant.btapp.KeepAliveService
android.permissions = READ_EXTERNAL_STORAGE, MANAGE_EXTERNAL_STORAGE, WAKE_LOCK, FOREGROUND_SERVICE, FOREGROUND_SERVICE_DATA_SYNC, POST_NOTIFICATIONS
android.api = 33
android.minapi = 26
android.archs = arm64-v8a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
