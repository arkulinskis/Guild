"""Public facts the study tools use without the server: ranks, the spelling alphabet, drill commands, the packing list, the
app's own tips. Every table names the official public page it was read from and the day it was read; nothing here comes from
anywhere else. The spoken forms (how it sounds) of ranks are this app's own rough spelling, and the pages say so.

No badge or crest is drawn or shown: the government keeps those for licensed use, so insignia are described in words."""
import random

READ = "27 December 2026"
RANKS_EN = "https://www.canada.ca/en/services/defence/caf/military-identity-system/rank-appointment-insignia.html"
RANKS_FR = "https://www.canada.ca/fr/services/defense/fac/systeme-identite-militaire/insignes-grade-fonction.html"
DRESS = "https://www.canada.ca/en/services/defence/caf/military-identity-system/dress-manual/chapter-3/section-2.html"
RIC_EN = "https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/node/816"
RIC_FR = "https://ised-isde.canada.ca/site/spectrum-management-telecommunications/fr/node/816"
DRILL_EN = "https://www.canada.ca/en/services/defence/caf/military-identity-system/drill-manual/chapter-2.html"
DRILL3_EN = "https://www.canada.ca/en/services/defence/caf/military-identity-system/drill-manual/chapter-3.html"
DRILL_FR = "https://www.canada.ca/fr/services/defense/fac/systeme-identite-militaire/manuel-exercice/chapitre-2.html"
DRILL3_FR = "https://www.canada.ca/fr/services/defense/fac/systeme-identite-militaire/manuel-exercice/chapitre-3.html"
JOINING = "https://www.canada.ca/en/department-national-defence/services/benefits-military/education-training/basic-training/recruit-school/cflrs-joining-instruction.html"

# From junior to senior. Each side: English, abbreviation, how it sounds, French, abbreviation, how it sounds.
_NAVY = """Sailor 3rd Class|S3|SAY-ler third class|matelot de 3e classe|mat 3|maht-LOH duh trwah-ZYEM klahss
Sailor 2nd Class|S2|SAY-ler SEK-und class|matelot de 2e classe|mat 2|maht-LOH duh duh-ZYEM klahss
Sailor 1st Class|S1|SAY-ler first class|matelot de 1re classe|mat 1|maht-LOH duh pruh-MYAIR klahss
Master Sailor|MS|MAS-ter SAY-ler|matelot-chef|matc|maht-LOH SHEF
Petty Officer 2nd Class|PO 2|PET-ee OFF-i-ser SEK-und class|maître de 2e classe|m 2|MET-ruh duh duh-ZYEM klahss
Petty Officer 1st Class|PO 1|PET-ee OFF-i-ser first class|maître de 1re classe|m 1|MET-ruh duh pruh-MYAIR klahss
Chief Petty Officer 2nd Class|CPO 2|cheef PET-ee OFF-i-ser SEK-und class|premier maître de 2e classe|pm 2|pruh-MYAY MET-ruh duh duh-ZYEM klahss
Chief Petty Officer 1st Class|CPO 1|cheef PET-ee OFF-i-ser first class|premier maître de 1re classe|pm 1|pruh-MYAY MET-ruh duh pruh-MYAIR klahss
Naval Cadet|NCdt|NAY-vul kuh-DET|aspirant de marine|aspm|ahs-pee-RAHN duh mah-REEN
Acting Sub-Lieutenant|A/SLt|AK-ting sub-lef-TEN-ant|enseigne de vaisseau de 2e classe|ens 2|ahn-SEN-yuh duh veh-SOH duh duh-ZYEM klahss
Sub-Lieutenant|SLt|sub-lef-TEN-ant|enseigne de vaisseau de 1re classe|ens 1|ahn-SEN-yuh duh veh-SOH duh pruh-MYAIR klahss
Lieutenant(N)|Lt(N)|lef-TEN-ant NAY-vee|lieutenant de vaisseau|ltv|lyut-NAHN duh veh-SOH
Lieutenant-Commander|LCdr|lef-TEN-ant kuh-MAN-der|capitaine de corvette|capc|kah-pee-TEN duh kor-VET
Commander|Cdr|kuh-MAN-der|capitaine de frégate|capf|kah-pee-TEN duh fray-GAHT
Captain(N)|Capt(N)|KAP-tin NAY-vee|capitaine de vaisseau|capv|kah-pee-TEN duh veh-SOH
Commodore|Cmdre|KOM-uh-dor|commodore|cmdre|ko-mo-DOR
Rear-Admiral|RAdm|reer AD-muh-rul|contre-amiral|cam|KOHN-trah-mee-RAHL
Vice-Admiral|VAdm|vice AD-muh-rul|vice-amiral|vam|VEE-sah-mee-RAHL
Admiral|Adm|AD-muh-rul|amiral|am|ah-mee-RAHL"""
_ARMY = """Private (Basic)|Pte (B)|PRY-vit, BAY-sik|soldat (confirmé)|sdt (c)|sohl-DAH kohn-feer-MAY
Private (Trained)|Pte (T)|PRY-vit, traynd|soldat (formé)|sdt (f)|sohl-DAH for-MAY
Corporal|Cpl|KOR-per-ul|caporal|cpl|kah-po-RAHL
Master Corporal|MCpl|MAS-ter KOR-per-ul|caporal-chef|cplc|kah-po-RAHL SHEF
Sergeant|Sgt|SAR-jent|sergent|sgt|sair-ZHAHN
Warrant Officer|WO|WOR-ent OFF-i-ser|adjudant|adj|ahd-zhoo-DAHN
Master Warrant Officer|MWO|MAS-ter WOR-ent OFF-i-ser|adjudant-maître|adjum|ahd-zhoo-DAHN MET-ruh
Chief Warrant Officer|CWO|cheef WOR-ent OFF-i-ser|adjudant-chef|adjuc|ahd-zhoo-DAHN SHEF
Officer Cadet|OCdt|OFF-i-ser kuh-DET|élève-officier|élof|ay-LEV oh-fee-SYAY
Second Lieutenant|2Lt|SEK-und lef-TEN-ant|sous-lieutenant|slt|soo-lyut-NAHN
Lieutenant|Lt|lef-TEN-ant|lieutenant|lt|lyut-NAHN
Captain|Capt|KAP-tin|capitaine|capt|kah-pee-TEN
Major|Maj|MAY-jer|major|maj|mah-ZHOR
Lieutenant-Colonel|LCol|lef-TEN-ant KUR-nul|lieutenant-colonel|lcol|lyut-NAHN ko-lo-NEL
Colonel|Col|KUR-nul|colonel|col|ko-lo-NEL
Brigadier-General|BGen|brig-uh-DEER JEN-er-ul|brigadier-général|bgén|bree-gah-DYAY zhay-nay-RAHL
Major-General|MGen|MAY-jer JEN-er-ul|major-général|mgén|mah-ZHOR zhay-nay-RAHL
Lieutenant-General|LGen|lef-TEN-ant JEN-er-ul|lieutenant-général|lgén|lyut-NAHN zhay-nay-RAHL
General|Gen|JEN-er-ul|général|gén|zhay-nay-RAHL"""
# The Army officer's shoulder badge in words (dress manual, chapter 3 section 2, dated 1 February 2024).
_INSIGNIA = {"Officer Cadet": "one star inside a white band", "Second Lieutenant": "one star", "Lieutenant": "two stars", "Captain": "three stars",
             "Major": "a crown and one star", "Lieutenant-Colonel": "a crown and two stars", "Colonel": "a crown and three stars",
             "Brigadier-General": "a crown, a scimitar and a baton, with one maple leaf", "Major-General": "a crown, a scimitar and a baton, with two maple leaves",
             "Lieutenant-General": "a crown, a scimitar and a baton, with three maple leaves", "General": "a crown, a scimitar and a baton, with four maple leaves"}


def _side(text):
    out = []
    for line in text.split("\n"):
        en, ab, say, fr, fab, fsay = line.split("|")
        out.append({"en": en, "en_ab": ab, "en_say": say, "fr": fr, "fr_ab": fab, "fr_say": fsay})
    return out


NAVY, ARMY = _side(_NAVY), _side(_ARMY)
OFFICER = 8          # the first officer rank in both lists; the ones before it are non-commissioned
SIDES = {"army": ("Army, Air Force and special forces", ARMY), "navy": ("Navy", NAVY)}

LETTERS = [x.split("|") for x in """A|Alfa|AL FAH|AL FAH
B|Bravo|BRAH VOH|BRA VO
C|Charlie|CHAR LEE or SHAR LEE|TCHARH LI ou CHAR LI
D|Delta|DELL TAH|DEL TAH
E|Echo|ECK OH|ÈK O
F|Foxtrot|FOKS TROT|FOX TROTT
G|Golf|GOLF|GOLF
H|Hotel|HOH TELL|HO TÈLL
I|India|IN DEE AH|IN DI AH
J|Juliett|JEW LEE ETT|DJOU LI ÈTT
K|Kilo|KEY LOH|KI LO
L|Lima|LEE MAH|LI MAH
M|Mike|MIKE|MA ïK
N|November|NO VEM BER|NO VÈMM BER
O|Oscar|OSS CAH|OSS KAR
P|Papa|PAH PAH|PAH PAH
Q|Quebec|KEH BECK|KÉ BÈK
R|Romeo|ROW ME OH|RO MIO
S|Sierra|SEE AIR RAH|SI ÈR RAH
T|Tango|TANG GO|TANG GO
U|Uniform|YOU NEE FORM or OO NEE FORM|YOU NI FORM ou OU NI FORM
V|Victor|VIK TAH|VIK TAR
W|Whiskey|WISS KEY|OUISS KI
X|X-ray|ECKS RAY|ÈKSS RÉ
Y|Yankee|YANG KEY|YANG KI
Z|Zulu|ZOO LOO|ZOU LOU""".split("\n")]

# English and French as the two official versions of the public drill manual print them. ~ = one word split in two parts.
COMMANDS = [x.split("|") for x in """ATTEN~TION|GARDE-À - VOUS
STAND AT - EASE|EN PLACE, RE~POS
STAND - EASY|RE~POS
RIGHT - TURN|À DROITE, TOUR~NEZ
LEFT - TURN|À GAUCHE, TOUR~NEZ
ABOUT - TURN|DEMI-TOUR, TOUR~NEZ
FALL - IN|RASSEMBLEMENT - MARCHE
RIGHT - DRESS|PAR LA DROITE, ALI~GNEZ
EYES - FRONT|FIXE
OPEN ORDER - MARCH|OUVREZ LES RANGS - MARCHE
CLOSE ORDER - MARCH|FERMEZ LES RANGS - MARCHE
QUICK - MARCH|PAS CADENCÉ - MARCHE
SQUAD - HALT|ESCOUADE - HALTE
MARK - TIME|MARQUEZ LE - PAS
FOR~WARD|VERS L'A~VANT
SLOW - MARCH|PAS RALENTI - MARCHE
DOUBLE - MARCH|PAS DE GYMNASTIQUE - MARCHE
CHANGE - STEP|CHANGEZ LE - PAS
EYES - RIGHT|TÊTE À - DROITE
SQUAD - NUMBER|ESCOUADE, NUMÉRO~TEZ
AS YOU WERE|AU TEMPS
FALL - OUT|ROMPEZ LES - RANGS
DIS~MISS|ROM~PEZ""".split("\n")]


def shown(command):
    return command.replace("~", " - ").replace(" - ", " \u2013 ")


def spoken(command):
    """What the voice reads: whole words, in small letters so no voice spells them out."""
    return command.replace("~", "").replace(" - ", ", ").lower()


# ---------------------------------------------------------------- quick-fire questions
KINDS = [("abbr", "Abbreviations"), ("next", "Next rank up"), ("pair", "Navy and Army"), ("badge", "Shoulder badges"), ("fr", "English to French")]


def quick(side, kinds):
    """Every question for the chosen service and kinds, shuffled: {id, ask, small, answer}. Always open: you say the answer."""
    rows, out = SIDES[side][1], []
    other = NAVY if side == "army" else ARMY
    there = "Navy" if side == "army" else "Army"
    for i, r in enumerate(rows):
        key = "%s%d" % (side, i)
        if "abbr" in kinds:
            out.append({"id": key + "a", "ask": r["en_ab"], "small": "What rank is this?", "answer": r["en"]})
            out.append({"id": key + "b", "ask": r["en"], "small": "How is it written short?", "answer": r["en_ab"]})
        if "next" in kinds and i + 1 < len(rows) and i + 1 != OFFICER:
            out.append({"id": key + "n", "ask": r["en"], "small": "Which rank comes next, one up?", "answer": rows[i + 1]["en"]})
        if "pair" in kinds:
            out.append({"id": key + "p", "ask": r["en"], "small": "What is the same rank in the %s?" % there, "answer": other[i]["en"]})
        if "badge" in kinds and side == "army" and r["en"] in _INSIGNIA:
            out.append({"id": key + "i", "ask": _INSIGNIA[r["en"]][:1].upper() + _INSIGNIA[r["en"]][1:],
                        "small": "Which Army officer wears this on the shoulder?", "answer": r["en"]})
        if "fr" in kinds:
            out.append({"id": key + "f", "ask": r["en"], "small": "What is it in French?", "answer": "%s (%s)" % (r["fr"], r["fr_ab"])})
    random.shuffle(out)
    return out


# ---------------------------------------------------------------- packing and papers (the recruit school's own page)
PACKING_DATED = "24 June 2026"
PACKING = [
    ("papers", "Papers to have in your hand", "The school asks for these on arrival, to start your file and your pay.", [
        ("birth", "Birth certificate, or proof of citizenship or permanent residence", "Whichever fits you: certificate of Canadian citizenship, permanent residency card, certificate of naturalization."),
        ("tbs", "Completed security clearance form TBS 330-60", "You get it from your recruiting centre."),
        ("cf100", "CF 100, leave request authorization", "From your recruiting centre."),
        ("cf742", "CF 742 emergency contact and DND 2587 next of kin", "From your recruiting centre."),
        ("sin", "Social insurance card or paperwork", ""),
        ("cheque", "Void cheque or direct deposit details", "Your pay account is made in week 1."),
        ("lease", "Lease with proof of payment, or proof of mortgage", "If you have one.")]),
    ("ifyou", "Papers only if they apply to you", "", [
        ("name", "Proof of name change", "Certified true copy."),
        ("rx", "All medical prescriptions", "Medication needs its prescription with it, or it can be taken away."),
        ("glassrx", "Eyeglass prescription", "From the last year, with the pupillary distance (PD)."),
        ("vacc", "Vaccination booklet on paper", "Paper, not a photo: the hospital has to enter it."),
        ("family", "Birth certificates of your spouse and children", "Certified true copies."),
        ("marriage", "Marriage certificate, common-law affidavit or divorce certificate", "The affidavit has to be the original, the others certified true copies."),
        ("medical", "Proof of a change in medical status", ""),
        ("move", "DND 1654, moving expenses", "")]),
    ("wear", "Clothes and gear for the first week", "Modest and respectful clothes. You wear them until you get your uniforms, and on weekend leave.", [
        ("backpack", "Backpack", "Carries your papers in week 1 and becomes your isolation bag after that."),
        ("duffle", "Duffle bag", "Optional, if the backpack is too small."),
        ("watch", "Water resistant sport watch with an alarm", "Solar or battery. Watches with a cellular connection are prohibited during garrison training."),
        ("bottle", "Water bottle with a secure lid", ""),
        ("jacket", "Seasonal jacket", ""),
        ("pants", "Casual pants or clean jeans, at least 2", ""),
        ("shirts", "Collared shirts, polos or t-shirts, at least 3", ""),
        ("sweater", "Casual sweater", ""),
        ("underwear", "Underwear, at least 5", ""),
        ("socks", "Sports socks, at least 4", ""),
        ("bras", "Bras as required, at least 6", "Sports bras are highly recommended."),
        ("tshirts", "Athletic t-shirts, 2", "For the fitness test."),
        ("shorts", "Athletic shorts, 2", "For the fitness test."),
        ("walking", "Comfortable walking shoes, 1 pair", ""),
        ("running", "Running shoes, 1 pair", "Good for short runs and squats, not a thick-soled long-distance shoe."),
        ("period", "Menstrual products and pH balanced wipes, as required", ""),
        ("birthctl", "Birth control, as required", "Enough for the course and one more month, with the prescription."),
        ("glasses", "Glasses, 2 pairs", "If you wear them.")]),
    ("inspect", "Items for inspection", "Bring them, or buy them at the CANEX in week 1. The school gives a cash advance for that.", [
        ("sandals", "Shower sandals, 1 pair", ""),
        ("tooth", "Toothbrush, toothpaste and dental floss", ""),
        ("soap", "Soap and deodorant", ""),
        ("shampoo", "Shampoo, 750 ml at most", ""),
        ("toiletry", "Toiletry bag, 38 x 28 x 23 cm at most", ""),
        ("towel", "Shower towel in one colour, about 80 x 130 cm", "Quick-drying microfibre is strongly suggested."),
        ("cloth", "Washcloth that matches the towel", ""),
        ("lint", "Lint brush", ""),
        ("softener", "Fabric softener sheets, 1 small box", ""),
        ("pods", "Laundry detergent pods, at least 30", ""),
        ("shoes", "Shoeshine kit", "Black polish, soft cloth, applicator and boot brush."),
        ("hangers", "Sturdy white plastic hangers, 15 the same", ""),
        ("shave", "Shaving cream and razors", "For anyone with facial or neck hair."),
        ("hair", "Hairnets, elastics or hairpins", "As needed to secure hair."),
        ("keylock", "Keyed padlocks, 2 with the same key", "The page names the Abus 55/50 (50 mm)."),
        ("combo", "Combination padlocks, 4 with the same combination", "")]),
]
LEAVE = ["Knives with a blade longer than 4 inches, and firearms", "Energy drinks, pre-workout, caffeine pills and other stimulants",
         "Items with sexual connotations", "Large electronics: game consoles, televisions, desktop computers, heaters",
         "Sports and camping equipment: golf bags, skis, tents", "Alcohol and cannabis: possession is prohibited on arrival",
         "Opened medicine: it has to be new and sealed, or come with its prescription"]

# ---------------------------------------------------------------- tips written by the app (never presented as a veteran's words)
TIPS = [
    ("study", "Say the answer out loud before you look. A half-remembered answer feels complete in your head and falls apart in your mouth.", None),
    ("study", "Ten cards every day beat seventy on Sunday. The gaps between reviews are what makes a card stick.", None),
    ("study", "Learn ranks in pairs: the Army rank and the Navy rank that match it. Two hooks hold better than one.", None),
    ("pack", "Pack from your own joining instructions first. Where a list in this app says something else, yours wins.", None),
    ("pack", "Put every paper the school asks for in one folder, and keep that folder in the bag you carry, not in the one you check in.", None),
    ("pack", "Walk in your new shoes for two weeks before you leave. Your feet find the bad seam at home, where it costs nothing.", None),
    ("fit", "The recruit school lists a walk of 1.6 km in 15 minutes or less as the first task of the week-one fitness test. Time yourself on it at home.", JOINING),
    ("fit", "Build up slowly and rest when something hurts. Someone who arrives a little less fit is better off than someone who arrives injured.", None),
    ("head", "Tell the people close to you that you will be hard to reach for a while, and agree on a day when you will call.", None),
    ("head", "When a day goes wrong, make the next task the only task. Shine the boots, then think about tomorrow.", None),
]
