[app]
title = 엑셀 백테스트
package.name = btapp
package.domain = org.quant
source.dir = .
source.include_exts = py,ttf
version = 1.4
requirements = python3,kivy==2.3.0,openpyxl,et_xmlfile
orientation = portrait
fullscreen = 0
# 진단용: 실행 직후 닫힘이 서비스 때문인지 확인하려고 잠시 끈다. 원인 확인 후 다시 살린다.
# services = Calc:calc_service.py:foreground
android.permissions = READ_EXTERNAL_STORAGE, MANAGE_EXTERNAL_STORAGE, WAKE_LOCK, FOREGROUND_SERVICE, FOREGROUND_SERVICE_DATA_SYNC, POST_NOTIFICATIONS
android.api = 33
android.minapi = 26
android.archs = arm64-v8a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
