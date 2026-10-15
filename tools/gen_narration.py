#!/usr/bin/env python3
"""يولّد سرد القصص بصوت شاكر المصري (edge-tts) ملفًا لكل مقطع منطوق.

لماذا ملفات مولّدة لا speechSynthesis:
الأصوات العربية المتاحة لمحرك المتصفح على الأجهزة هي أصوات SAPI محلية آلية
(Naayf وHoda) — قيست فعليًا: خمسة أصوات في المتصفح، صفر منها طبيعي. وشاكر
غير موجود فيها أصلًا. فالصوت الطبيعي لا يأتي إلا من ملفات مولّدة مسبقًا.

الإنجليزية تبقى على صوت الجهاز بطلب صاحب المشروع، فلا تُولَّد هنا.

    python tools/gen_narration.py                 # ما ينقص فقط
    python tools/gen_narration.py --force         # إعادة توليد الكل
    python tools/gen_narration.py --page nuh      # صفحة واحدة
"""
import argparse, asyncio, hashlib, io, json, os, re, sys

import edge_tts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "audio", "ar")
MANIFEST = os.path.join(OUT, "manifest.json")

VOICE = "ar-EG-ShakirNeural"      # شاكر المصري
RATE = "-8%"                       # أبطأ قليلًا ليتابع المستمع السرد
CONCURRENCY = 2                    # رفقًا بالخدمة المجانية

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿←-⇿]", re.UNICODE)


def inner_text(html, block_after=()):
    """ينزع الوسوم ويطوي المسافات كما يفعل innerText في المتصفح.
    التطابق الحرفي مع ما يُنطق شرطٌ لا تحسين: لو اختلف حرف لتولّد صوتٌ
    لنصّ غير المعروض. تحقَّق من التطابق على ٢٤٦ مقطعًا قبل الاعتماد."""
    for tag in block_after:
        html = re.sub(tag, "\n", html)
    html = re.sub(r"<[^>]+>", "", html)
    html = (html.replace("&nbsp;", " ").replace("&amp;", "&")
                .replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"'))
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in html.split("\n")]
    return "\n".join(ln for ln in lines if ln != "")


def clean(t):
    return EMOJI.sub("", t).strip()


def collect():
    """[{id, page, text, sha1}] لكل نص منطوق في كل صفحة قصة.

    الأنماط تحتمل أي ترتيب للسمات: بعد إضافة الترجمة صار الوسم يحمل
    data-en قبل data-audio، فنمطٌ يفترض ترتيبًا بعينه لا يجد شيئًا
    ويبدو كأن كل الملفات يتيمة."""
    items = []
    for p in sorted(os.listdir(ROOT)):
        if not p.endswith(".html") or p in ("index.html", "intro.html"):
            continue
        s = io.open(os.path.join(ROOT, p), encoding="utf-8").read()
        for m in re.finditer(
                r'<div class="stage" id="stage-\d+".*?(?=<div class="stage" id="stage-|\n</main>)',
                s, re.S):
            b = m.group(0)
            for em in re.finditer(r'<p class="narrative"[^>]*?data-audio="([^"]+)"[^>]*?>(.*?)</p>', b, re.S):
                items.append({"id": em.group(1), "page": p[:-5],
                              "text": clean(inner_text(em.group(2)))})
            for em in re.finditer(r'<div class="line [a-z]+"[^>]*?data-audio="([^"]+)"[^>]*?>(.*?)</div>', b, re.S):
                items.append({"id": em.group(1), "page": p[:-5],
                              "text": clean(inner_text(em.group(2), (r"</span>",)))})
            for em in re.finditer(r'<div class="lesson-box">.*?<p[^>]*?data-audio="([^"]+)"[^>]*?>(.*?)</p>', b, re.S):
                items.append({"id": em.group(1), "page": p[:-5],
                              "text": clean("الدَّرْسُ الْمُسْتَفَادُ: " + inner_text(em.group(2)))})
    for it in items:
        it["sha1"] = hashlib.sha1(it["text"].encode("utf-8")).hexdigest()
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids)), "معرّفات data-audio مكررة"
    return items


def load_manifest():
    if os.path.exists(MANIFEST):
        with io.open(MANIFEST, encoding="utf-8") as f:
            return json.load(f)
    return {}


async def synth(sem, it, force, man):
    path = os.path.join(OUT, it["id"] + ".mp3")
    fresh = (os.path.exists(path) and os.path.getsize(path) > 0
             and man.get(it["id"], {}).get("sha1") == it["sha1"])
    if fresh and not force:
        return "skip"
    # الخدمة المجانية تقطع الاتصال تحت الضغط، فنعيد المحاولة بتباعد متزايد
    # بدل أن ينهار التوليد كله على مقطع واحد.
    last = None
    for attempt in range(5):
        try:
            async with sem:
                comm = edge_tts.Communicate(it["text"], VOICE, rate=RATE)
                audio = bytearray()
                async for ch in comm.stream():
                    if ch["type"] == "audio":
                        audio += ch["data"]
            if audio:
                break
            last = "EMPTY"
        except Exception as e:                      # noqa: BLE001
            last = f"{type(e).__name__}"
            audio = bytearray()
        await asyncio.sleep(2 * (attempt + 1))
    if not audio:
        return last or "EMPTY"
    os.makedirs(OUT, exist_ok=True)
    with open(path, "wb") as f:
        f.write(audio)
    return "ok"


async def main_async(args):
    items = collect()
    if args.page:
        items = [i for i in items if i["page"] in args.page]
    man = load_manifest()
    sem = asyncio.Semaphore(CONCURRENCY)
    results = await asyncio.gather(*[synth(sem, i, args.force, man) for i in items])

    made = sum(1 for r in results if r == "ok")
    skipped = sum(1 for r in results if r == "skip")
    bad = [(i["id"], r) for i, r in zip(items, results) if r not in ("ok", "skip")]

    full = collect()
    man = {i["id"]: {"sha1": i["sha1"], "page": i["page"], "chars": len(i["text"])}
           for i in full
           if os.path.exists(os.path.join(OUT, i["id"] + ".mp3"))}
    os.makedirs(OUT, exist_ok=True)
    with io.open(MANIFEST, "w", encoding="utf-8", newline="\n") as f:
        json.dump(man, f, ensure_ascii=False, indent=1, sort_keys=True)

    print(f"  مولّد: {made}  |  موجود سلفًا: {skipped}  |  فاشل: {len(bad)}")
    for i, r in bad:
        print(f"    ❌ {i}: {r}")
    print(f"  الفهرس: {len(man)} مدخلًا")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description="توليد السرد بصوت شاكر المصري")
    ap.add_argument("--page", action="append", help="صفحة بعينها (بلا .html)")
    ap.add_argument("--force", action="store_true", help="أعد توليد الموجود")
    return asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
