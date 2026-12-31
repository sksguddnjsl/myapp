# -*- coding: utf-8 -*-
"""포그라운드 서비스 본체. 계산 중에만 시작되고, 앱이 stop 하면 끝난다.
시작 알림이 있어야 시스템이 백그라운드에서도 계산 프로세스의 CPU 몫을 줄이지 않는다.
p4a 서비스로 실행되므로 PythonService.mService 로 Service 객체를 얻는다."""
import time

from jnius import autoclass

PythonService = autoclass("org.kivy.android.PythonService")
svc = PythonService.mService
Context = autoclass("android.content.Context")
NotificationChannel = autoclass("android.app.NotificationChannel")
Builder = autoclass("android.app.Notification$Builder")
drawable = autoclass("android.R$drawable")

CHANNEL = "backtest_calc"
nm = svc.getSystemService(Context.NOTIFICATION_SERVICE)
nm.createNotificationChannel(NotificationChannel(CHANNEL, "백테스트 계산", 2))   # 2 = IMPORTANCE_LOW (소리 없음)
note = (Builder(svc, CHANNEL)
        .setContentTitle("백테스트 계산 중")
        .setContentText("다른 앱을 써도 계속 계산합니다")
        .setSmallIcon(drawable.ic_dialog_info)
        .setOngoing(True)
        .build())
svc.startForeground(1, note)

while True:            # 앱이 서비스를 멈출 때까지 대기
    time.sleep(30)
