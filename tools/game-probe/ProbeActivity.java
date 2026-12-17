package org.sagit.qa.gameprobe;

import android.app.Activity;
import android.app.GameManager;
import android.graphics.Color;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.widget.TextView;

/** Foreground identity only. No access to files, accounts or other applications. */
public final class ProbeActivity extends Activity {
    private TextView label;
    private int previous = -1;
    private final Runnable sample = new Runnable() {
        @Override public void run() {
            int mode = getSystemService(GameManager.class).getGameMode();
            if (mode != previous) {
                previous = mode;
                String name;
                switch (mode) {
                    case GameManager.GAME_MODE_BATTERY: name = "省电"; break;
                    case GameManager.GAME_MODE_STANDARD: name = "均衡"; break;
                    case GameManager.GAME_MODE_PERFORMANCE: name = "性能"; break;
                    default: name = "其他 (" + mode + ")";
                }
                label.setText("游戏模式测试\n\n" + name + "\n\n按返回键退出");
                Log.i("SagitGameProbe", "foreground mode=" + mode);
            }
            label.postDelayed(this, 1000);
        }
    };

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        label = new TextView(this);
        label.setGravity(Gravity.CENTER);
        label.setBackgroundColor(Color.rgb(20, 30, 40));
        label.setTextColor(Color.WHITE);
        label.setTextSize(22);
        setContentView(label);
    }

    @Override protected void onResume() {
        super.onResume();
        previous = -1;
        label.post(sample);
    }

    @Override protected void onPause() {
        label.removeCallbacks(sample);
        Log.i("SagitGameProbe", "paused");
        super.onPause();
    }
}
