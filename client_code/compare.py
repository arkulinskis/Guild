"""Compares a typed answer with the card's answer, in the browser only: nothing typed is saved or sent anywhere.

    r = check(typed, answer) -> {"html": the answer with its key words marked, "hits": 3, "total": 5, "text": "You named 3 of 5 key words."}
It never decides whether the answer was right: it shows what was named, and the learner rates the card.
"""
import re

SMALL = set("""a an and are as at be been but by can did do does for from had has have he her his how in into is it its may more most
no nor not of on one or our out over she so some such than that the their them then there these they this to under up was we were what when
where which while who whom whose why will with would you your also any all both each other only own same very about after before between during
through they're it's canada's called used using use make made""".split())
ACCENTS = {"à": "a", "â": "a", "ä": "a", "á": "a", "ç": "c", "é": "e", "è": "e", "ê": "e", "ë": "e", "î": "i", "ï": "i", "í": "i",
           "ô": "o", "ö": "o", "ó": "o", "û": "u", "ù": "u", "ü": "u", "ú": "u", "’": "'"}
WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
SHOWN = re.compile(r"[A-Za-z0-9À-ÿ]+(?:['’][A-Za-z]+)?")


def escape(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def plain(text):
    return "".join(ACCENTS.get(ch, ch) for ch in str(text or "").lower())


def words(text):
    return WORD.findall(plain(text))


def stem(w):
    w = w.split("'")[0]
    for end in ("ing", "ies", "ed", "es", "s"):
        if w.endswith(end) and len(w) - len(end) >= 4:
            return w[:-len(end)]
    return w


def near(a, b):
    """One typing slip apart (a wrong, missing, extra or swapped letter), for words of five letters or more."""
    if len(a) < 5 or len(b) < 5 or abs(len(a) - len(b)) > 1 or a.isdigit() or b.isdigit():
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    x, y = a[i:], b[i:]
    return x[1:] == y[1:] or x == y[1:] or x[1:] == y or (x[:2] == y[:2][::-1] and x[2:] == y[2:])


def same(a, b):
    if a == b:
        return True
    if a.isdigit() or b.isdigit():
        return False
    sa, sb = stem(a), stem(b)
    return sa == sb or near(a, b) or (min(len(sa), len(sb)) >= 5 and (sa.startswith(sb) or sb.startswith(sa)))


def is_key(w):
    return w not in SMALL and (len(w) > 2 or w.isdigit())


def check(typed, answer):
    said = words(typed)
    keys: list = []
    for w in words(answer):
        if is_key(w) and w not in keys:
            keys.append(w)
    if not keys:  # an answer made of small words only ("No", "At 12"): compare every word
        keys = list(dict.fromkeys(words(answer)))
    named = {k for k in keys if any(same(k, s) for s in said)}
    out, at = [], 0
    for m in SHOWN.finditer(str(answer or "")):
        w = plain(m.group(0))
        out.append(escape(answer[at:m.start()]))
        if w in keys:
            out.append('<mark class="%s">%s</mark>' % ("hit" if w in named else "miss", escape(m.group(0))))
        else:
            out.append(escape(m.group(0)))
        at = m.end()
    out.append(escape(str(answer or "")[at:]))
    n, t = len(named), len(keys)
    if not said:
        text = "You left it empty. Read the answer, then rate yourself."
    elif n == t:
        text = "You named the key word." if t == 1 else "You named all %d key words." % t
    elif not n:
        text = "None of the key words matched. Your own wording can still be right: you decide."
    else:
        text = "You named %d of %d key words. Your own wording can still be right: you decide." % (n, t)
    return {"html": "".join(out), "hits": n, "total": t, "text": text}
