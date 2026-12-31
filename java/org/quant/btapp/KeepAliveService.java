package org.quant.btapp;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;

/** 계산 중 앱 프로세스를 포그라운드로 유지하는 서비스. 매니페스트에 process 지정이 없어 계산과 같은 프로세스에서 돈다. */
public class KeepAliveService extends Service {
    private static final String CHANNEL = "backtest_calc";

    private void show() {
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            nm.createNotificationChannel(
                    new NotificationChannel(CHANNEL, "백테스트 계산", NotificationManager.IMPORTANCE_LOW));
            b = new Notification.Builder(this, CHANNEL);
        } else {
            b = new Notification.Builder(this);
        }
        startForeground(1, b.setContentTitle("백테스트 계산 중")
                .setContentText("다른 앱을 써도 계속 계산합니다")
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setOngoing(true)
                .build());
    }

    @Override
    public void onCreate() {
        super.onCreate();
        show();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        show();
        return START_NOT_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
