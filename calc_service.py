# -*- coding: utf-8 -*-
"""서비스 진입점. 알림과 startForeground 는 AndroidService 가 처리한다.
buildozer.spec 의 services = Calc:calc_service.py:foreground 가 있어야 서비스 클래스가 생성된다."""
import time

while True:
    time.sleep(30)
