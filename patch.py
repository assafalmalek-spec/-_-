import os, shutil
from PIL import Image, ImageDraw

# 1) صلاحيات الإشعارات والمنبهات الدقيقة
mf = 'android/app/src/main/AndroidManifest.xml'
s = open(mf, encoding='utf8').read()
perms = ''.join(f'<uses-permission android:name="android.permission.{p}"/>' for p in
    ['POST_NOTIFICATIONS', 'SCHEDULE_EXACT_ALARM', 'USE_EXACT_ALARM', 'VIBRATE', 'RECEIVE_BOOT_COMPLETED', 'WAKE_LOCK'])
if 'USE_EXACT_ALARM' not in s:
    s = s.replace('</manifest>', perms + '</manifest>')
open(mf, 'w', encoding='utf8').write(s)

# 2) أيقونة التطبيق
def icon(size):
    im = Image.new('RGB', (size, size), (19, 31, 36))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([size*.1, size*.1, size*.9, size*.9], radius=size*.22, fill=(88, 204, 2))
    d.line([(size*.3, size*.52), (size*.45, size*.67), (size*.72, size*.36)],
           fill='white', width=max(2, int(size*.08)), joint='curve')
    return im

res = 'android/app/src/main/res'
shutil.rmtree(f'{res}/mipmap-anydpi-v26', ignore_errors=True)
for d, px in {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144, 'xxxhdpi': 192}.items():
    p = f'{res}/mipmap-{d}'
    os.makedirs(p, exist_ok=True)
    for n in ['ic_launcher.png', 'ic_launcher_round.png', 'ic_launcher_foreground.png']:
        icon(px).save(f'{p}/{n}')
print('patched')
