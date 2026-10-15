#!/usr/bin/env python3
"""بوابة السرد: تمنع أن يُنطق صوتٌ قديم على نصّ جديد.

ملف الصوت يحمل معرّفًا ثابتًا (data-audio) لا بصمة النص، فلو عُدّل النص
ولم يُعَد توليد صوته لبقي الملف القديم يُنطق على النص الجديد والمستخدم
لا يدري. فيُحفظ في الفهرس بصمة النص وقت التوليد، وتقارنها هذه البوابة
ببصمة النص الحالي.

    python tools/check_audio.py        # خروج ٠ نظيف، ١ فيه مشكلة
"""
import io, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_narration import collect, MANIFEST, OUT  # noqa: E402

problems = []


def main():
    items = collect()
    man = {}
    if os.path.exists(MANIFEST):
        with io.open(MANIFEST, encoding="utf-8") as f:
            man = json.load(f)

    seen = set()
    for it in items:
        seen.add(it["id"])
        path = os.path.join(OUT, it["id"] + ".mp3")
        if not os.path.exists(path):
            problems.append(f"MISSING  {it['id']} — لا ملف صوت؛ شغّل gen_narration.py")
            continue
        if os.path.getsize(path) == 0:
            problems.append(f"EMPTY    {it['id']} — ملف صفري الحجم")
            continue
        rec = man.get(it["id"])
        if not rec:
            problems.append(f"UNLISTED {it['id']} — ملف موجود لكن لا مدخل له في الفهرس")
        elif rec.get("sha1") != it["sha1"]:
            problems.append(
                f"STALE    {it['id']} — النص تغيّر بعد توليد الصوت؛ "
                f"أعد التوليد: python tools/gen_narration.py --page {it['page']} --force")

    for extra in sorted(set(man) - seen):
        problems.append(f"ORPHAN   {extra} — في الفهرس ولا نص له؛ احذف الملف والمدخل")

    if os.path.isdir(OUT):
        for f in sorted(os.listdir(OUT)):
            if f.endswith(".mp3") and f[:-4] not in seen:
                problems.append(f"ORPHAN   {f} — ملف صوت لا يقابله نص")

    # كل نص منطوق يجب أن يحمل معرّفًا
    for p in sorted(os.listdir(ROOT)):
        if not p.endswith(".html") or p in ("index.html", "intro.html"):
            continue
        s = io.open(os.path.join(ROOT, p), encoding="utf-8").read()
        for pat, what in ((r'<p class="narrative">', "سرد"),
                          (r'<div class="line [a-z]+">', "حوار")):
            if re.search(pat, s):
                problems.append(f"NOID     {p} — {what} بلا data-audio")
        if re.search(r'<div class="lesson-box">\s*<div class="label">[^<]*</div>\s*<p>', s):
            problems.append(f"NOID     {p} — درس بلا data-audio")
        if "speakText(item.text, item.audioId)" not in s:
            problems.append(f"WIRING   {p} — playFrom لا تمرّر audioId إلى speakText")
        if "playNarrationFile" not in s:
            problems.append(f"WIRING   {p} — speakText لا يجرّب ملف السرد")

    if problems:
        print(f"\n{len(problems)} مشكلة:\n")
        for x in problems:
            print("  " + x)
        return 1
    print(f"check_audio: نظيف — {len(items)} مقطعًا، كلها مولّدة ومطابقة")
    return 0


if __name__ == "__main__":
    sys.exit(main())
