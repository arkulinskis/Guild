"""The rules for a tip from a member, shared by the browser and the server: no Anvil imports here.

    problems(text) -> a list of plain sentences, empty when nothing looks wrong.

A tip is about getting ready and studying, never about people, places, units, dates or how things are done on duty. The
word list only stops the obvious slips: every tip is also read by the app's owner before anyone sees it."""
import re

MIN, MAX = 40, 280
CATEGORIES = [("study", "Studying"), ("pack", "Packing"), ("fit", "Getting fit"), ("head", "Keeping your head")]

PLACES = """borden|petawawa|gagetown|valcartier|shilo|wainwright|suffield|esquimalt|trenton|bagotville|cold lake|kingston|meaford|
greenwood|comox|goose bay|moose jaw|north bay|gander|saint-jean|st-jean|st\\.? jean|farnham|dundurn|chilliwack|aldershot|halifax|
edmonton|montr[eé]al|ottawa|winnipeg|qu[eé]bec city|latvia|ukraine|poland|kuwait|iraq|afghanistan|cyprus|germany|norway|alert|iqaluit|
cfb|cflrs|asu|cfs|fob|garrison|barracks"""
UNITS = """rcr|ppcli|r22er|royal 22|rcd|ldsh|rcha|rcmp|regiment|battalion|squadron|platoon|brigade|division|company|cansofcom|jtf|
hmcs|ncsm|task force|bataillon|peloton|escadron|r[eé]giment"""
DUTY = """password|passcode|pass code|radio|frequency|callsign|call sign|patrol|sentry|guard duty|convoy|deploy\\w*|operation|exercise|
classified|secret|restricted|protected|opsec|weapon\\w*|rifle|ammo|ammunition|grenade|magazine|gate|access card|security clearance|
floor plan|range day|schedule|timetable|procedure|drill sergeant|route"""
MONTHS = "january|february|april|june|july|august|september|october|november|december|\\d{1,2} (?:march|may)|(?:march|may) \\d{1,2}"  # not the verbs
RANKS = "private|corporal|master corporal|sergeant|warrant|lieutenant|captain|major|colonel|general|sgt|cpl|mcpl|lt|capt|maj|wo|mwo|cwo|instructor"


def _rx(words):
    return re.compile(r"(?<![\w-])(?:%s)(?![\w])" % words.replace("\n", ""), re.I)


RULES = [
    (_rx(PLACES), "Leave out places, bases and schools (\"%s\")."),
    (_rx(UNITS), "Leave out units and formations (\"%s\")."),
    (_rx(DUTY), "Leave out anything about duty, equipment or procedures (\"%s\")."),
    (_rx(MONTHS), "Leave out dates (\"%s\")."),
    (re.compile(r"\b(?:19|20)\d\d\b|\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b|\b\d{1,2}\.\d{1,2}\.\d{2,4}\b|\b\d{1,2}(?::|h)\d{2}\b|\b\d{4} ?h(?:ours|rs)?\b", re.I),
     "Leave out dates and times (\"%s\")."),
    (re.compile(r"\S+@\S+|https?://\S+|www\.\S+|\b[\w-]+\.(?:com|ca|org|net|me|gg)\b|(?<!\w)@\w+", re.I), "Leave out links, emails and accounts (\"%s\")."),
    (re.compile(r"\d[\d\s().-]{6,}\d"), "Leave out long numbers (\"%s\")."),
    (re.compile(r"\b(?:%s)\.? [A-Z][a-zé'-]+" % "|".join(w.title() for w in RANKS.split("|"))), "Leave out names of people (\"%s\")."),
]


def problems(text):
    text = " ".join(str(text or "")[:MAX * 4].split())
    out = []
    if len(text) < MIN:
        out.append("Say a little more: at least %d characters." % MIN)
    if len(text) > MAX:
        out.append("Keep it to %d characters." % MAX)
    for rx, say in RULES:
        m = rx.search(text)
        if m:
            out.append(say % m.group(0).strip())
    return out
