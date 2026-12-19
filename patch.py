import os, shutil, math, wave, struct
from PIL import Image, ImageDraw

PKG = 'app.ilhah.tasks'
SRC = 'android/app/src/main'
RES = SRC + '/res'
JAVA = SRC + '/java/' + PKG.replace('.', '/')

# ---------- 1) المانيفست: صلاحيات + رابط الإتمام السريع + الويدجت ----------
mf = SRC + '/AndroidManifest.xml'
s = open(mf, encoding='utf8').read()
if 'USE_EXACT_ALARM' not in s:
    perms = ''.join('<uses-permission android:name="android.permission.%s"/>' % p for p in
        ['POST_NOTIFICATIONS', 'SCHEDULE_EXACT_ALARM', 'USE_EXACT_ALARM', 'VIBRATE', 'RECEIVE_BOOT_COMPLETED', 'WAKE_LOCK'])
    s = s.replace('</manifest>', perms + '</manifest>')
if 'scheme="ilhah"' not in s:
    flt = ('<intent-filter><action android:name="android.intent.action.VIEW"/>'
           '<category android:name="android.intent.category.DEFAULT"/>'
           '<category android:name="android.intent.category.BROWSABLE"/>'
           '<data android:scheme="ilhah"/></intent-filter>')
    s = s.replace('</activity>', flt + '</activity>', 1)
if 'IlhahWidget' not in s:
    rcv = ('<receiver android:name="%s.IlhahWidget" android:exported="true">'
           '<intent-filter><action android:name="android.appwidget.action.APPWIDGET_UPDATE"/></intent-filter>'
           '<meta-data android:name="android.appwidget.provider" android:resource="@xml/ilhah_widget_info"/>'
           '</receiver>') % PKG
    s = s.replace('</application>', rcv + '</application>', 1)
open(mf, 'w', encoding='utf8').write(s)

# ---------- 2) كود الويدجت (Java) ----------
os.makedirs(JAVA, exist_ok=True)
open(JAVA + '/MainActivity.java', 'w', encoding='utf8').write('''package %s;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(WidgetPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
''' % PKG)
open(JAVA + '/WidgetPlugin.java', 'w', encoding='utf8').write('''package %s;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.provider.Settings;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "Widget")
public class WidgetPlugin extends Plugin {
    @PluginMethod
    public void update(PluginCall call) {
        String json = call.getString("json", "{}");
        Context c = getContext();
        c.getSharedPreferences("ilhah_widget", Context.MODE_PRIVATE).edit().putString("data", json).apply();
        IlhahWidget.refreshAll(c);
        call.resolve();
    }

    @PluginMethod
    public void channelInfo(PluginCall call) {
        JSObject r = new JSObject();
        Context c = getContext();
        NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
        r.put("enabled", nm.areNotificationsEnabled());
        r.put("exists", false);
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = nm.getNotificationChannel(call.getString("id", ""));
            if (ch != null) {
                r.put("exists", true);
                r.put("importance", ch.getImportance());
                r.put("sound", ch.getSound() != null ? ch.getSound().toString() : "");
            }
        }
        call.resolve(r);
    }

    @PluginMethod
    public void openSettings(PluginCall call) {
        if (Build.VERSION.SDK_INT < 26) {
            call.resolve();
            return;
        }
        Context c = getContext();
        String id = call.getString("id", "");
        Intent i;
        if (id != null && !id.isEmpty()) {
            i = new Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS);
            i.putExtra(Settings.EXTRA_CHANNEL_ID, id);
        } else {
            i = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
        }
        i.putExtra(Settings.EXTRA_APP_PACKAGE, c.getPackageName());
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        c.startActivity(i);
        call.resolve();
    }
}
''' % PKG)
open(JAVA + '/IlhahWidget.java', 'w', encoding='utf8').write('''package %s;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.view.View;
import android.widget.RemoteViews;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;

public class IlhahWidget extends AppWidgetProvider {
    static final int[] ROWS = {R.id.r0, R.id.r1, R.id.r2, R.id.r3, R.id.r4};

    public static void refreshAll(Context c) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        int[] ids = m.getAppWidgetIds(new ComponentName(c, IlhahWidget.class));
        for (int id : ids) update(c, m, id);
    }

    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        for (int id : ids) update(c, m, id);
    }

    static void update(Context c, AppWidgetManager m, int id) {
        RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.widget_ilhah);
        String json = c.getSharedPreferences("ilhah_widget", Context.MODE_PRIVATE).getString("data", "{}");
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE;
        try {
            JSONObject o = new JSONObject(json);
            String todayStr = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date());
            boolean fresh = todayStr.equals(o.optString("date", ""));
            JSONArray a = o.optJSONArray("items");
            int n = (a == null || !fresh) ? 0 : a.length();
            v.setTextViewText(R.id.wtitle, fresh ? o.optString("title", "عزم") : "🦉 عزم");
            for (int i = 0; i < ROWS.length; i++) {
                if (i < n) {
                    JSONObject it = a.getJSONObject(i);
                    boolean done = it.optInt("done", 0) == 1;
                    v.setViewVisibility(ROWS[i], View.VISIBLE);
                    v.setTextViewText(ROWS[i], (done ? "✅  " : "⬜  ") + it.optString("t"));
                    Intent in = new Intent(Intent.ACTION_VIEW, Uri.parse("ilhah://done/" + it.optString("id")), c, MainActivity.class);
                    in.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    v.setOnClickPendingIntent(ROWS[i], PendingIntent.getActivity(c, 100 + i, in, flags));
                } else {
                    v.setViewVisibility(ROWS[i], View.GONE);
                }
            }
            v.setTextViewText(R.id.wfoot, fresh ? o.optString("foot", "") : "افتح التطبيق لتحديث مهام اليوم");
        } catch (Exception e) {
            v.setTextViewText(R.id.wfoot, "افتح التطبيق");
        }
        Intent open = new Intent(c, MainActivity.class);
        v.setOnClickPendingIntent(R.id.wtitle, PendingIntent.getActivity(c, 1, open, flags));
        m.updateAppWidget(id, v);
    }
}
''' % PKG)

# ---------- 3) تصميم الويدجت ----------
for d in ('layout', 'drawable', 'xml', 'raw'):
    os.makedirs('%s/%s' % (RES, d), exist_ok=True)
rows = ''.join('''    <TextView android:id="@+id/r%d" android:layout_width="match_parent" android:layout_height="wrap_content"
        android:padding="8dp" android:textColor="#FFFFFF" android:textSize="15sp" android:maxLines="1"
        android:ellipsize="end" android:textAlignment="viewStart" android:visibility="gone"/>
''' % i for i in range(5))
open(RES + '/layout/widget_ilhah.xml', 'w', encoding='utf8').write('''<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="match_parent" android:layout_height="match_parent"
    android:orientation="vertical" android:padding="12dp" android:layoutDirection="rtl"
    android:background="@drawable/widget_bg">
    <TextView android:id="@+id/wtitle" android:layout_width="match_parent" android:layout_height="wrap_content"
        android:text="عزم" android:textColor="#2EE59D" android:textSize="17sp" android:textStyle="bold"
        android:padding="4dp" android:textAlignment="viewStart"/>
%s    <TextView android:id="@+id/wfoot" android:layout_width="match_parent" android:layout_height="wrap_content"
        android:padding="4dp" android:textColor="#9FB0B8" android:textSize="12sp" android:textAlignment="viewStart"/>
</LinearLayout>
''' % rows)
open(RES + '/drawable/widget_bg.xml', 'w', encoding='utf8').write('''<?xml version="1.0" encoding="utf-8"?>
<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle">
    <solid android:color="#F00B1A1F"/>
    <corners android:radius="22dp"/>
    <stroke android:width="2dp" android:color="#2A4A45"/>
</shape>
''')
open(RES + '/xml/ilhah_widget_info.xml', 'w', encoding='utf8').write('''<?xml version="1.0" encoding="utf-8"?>
<appwidget-provider xmlns:android="http://schemas.android.com/apk/res/android"
    android:minWidth="250dp" android:minHeight="200dp"
    android:updatePeriodMillis="1800000"
    android:initialLayout="@layout/widget_ilhah"
    android:resizeMode="horizontal|vertical"
    android:widgetCategory="home_screen"/>
''')

# ---------- 4) الأصوات المدمجة + صوتك الخاص ----------
SR = 22050
def synth(path, notes):
    total = max(n[1] + n[2] for n in notes) + 0.05
    N = int(total * SR); buf = [0.0] * N
    for n in notes:
        f, st, d, vol = n[:4]; sq = len(n) > 4
        for i in range(int(d * SR)):
            t = i / SR; x = st * SR + i
            if x >= N: break
            if sq:
                e = min(1, t / .01, (d - t) / .01); v = 1 if math.sin(2 * math.pi * f * t) >= 0 else -1; v *= .5
            else:
                e = min(1, t / .005) * math.exp(-3 * t / d); v = math.sin(2 * math.pi * f * t)
            buf[int(x)] += vol * e * v
    with wave.open(path, 'w') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b''.join(struct.pack('<h', int(max(-1, min(1, v)) * 32000)) for v in buf))
SOUNDS = {
    'ding': [(880, 0, 1.2, .6), (1320, .02, 1.0, .35)],
    'chime': [(523, 0, .6, .5), (659, .3, .6, .5), (784, .6, .6, .5), (1047, .9, 1.0, .5)],
    'alarm': [(880, i * .3, .2, .6, 'sq') for i in range(7)],
    'soft': [(440, 0, 1.8, .4), (554, 0, 1.8, .3), (659, 0, 1.8, .3)],
    'urgent': [(1000, i * .18, .1, .7, 'sq') for i in range(9)],
}
os.makedirs('www/sounds', exist_ok=True)
for name, notes in SOUNDS.items():
    synth('www/sounds/%s.wav' % name, notes)
    shutil.copy('www/sounds/%s.wav' % name, '%s/raw/%s.wav' % (RES, name))
for c in ('custom1.mp3', 'custom2.mp3'):
    if os.path.exists(c):
        shutil.copy(c, 'www/sounds/' + c); shutil.copy(c, '%s/raw/%s' % (RES, c))
        print('custom sound added:', c)

# ---------- 5) أيقونة التطبيق ----------
def icon(size):
    im = Image.new('RGB', (size, size), (10, 26, 30)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([size*.1, size*.1, size*.9, size*.9], radius=size*.22, fill=(16, 185, 129))
    d.line([(size*.3, size*.52), (size*.45, size*.67), (size*.72, size*.36)], fill=(245, 194, 107), width=max(2, int(size*.08)), joint='curve')
    return im
shutil.rmtree(RES + '/mipmap-anydpi-v26', ignore_errors=True)
for d, px in {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144, 'xxxhdpi': 192}.items():
    p = '%s/mipmap-%s' % (RES, d); os.makedirs(p, exist_ok=True)
    for n in ('ic_launcher.png', 'ic_launcher_round.png', 'ic_launcher_foreground.png'):
        icon(px).save('%s/%s' % (p, n))

# ---------- مكتبة قراءة PDF ----------
os.makedirs('www/lib', exist_ok=True)
for f in ('pdf.min.js', 'pdf.worker.min.js'):
    src = 'node_modules/pdfjs-dist/build/' + f
    if os.path.exists(src):
        shutil.copy(src, 'www/lib/' + f)
    else:
        print('MISSING', src)

print('patched')
