# Module 39, "First week basics": an admin adds it with one button on Profile (add_starter_module).
# Every fact below was read on the page named as the part's source on 2026-12-26. Nothing here comes from memory.
import anvil.server

from . import QuizService as Q

RIC = "https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/node/816"
ETHOS = ("https://www.canada.ca/en/department-national-defence/corporate/reports-publications/"
         "canadian-armed-forces-ethos-trusted-to-serve/part-2-what-is-the-canadian-armed-forces-ethos-and-how-do-i-use-it.html")
ORG = "https://www.canada.ca/en/department-national-defence/corporate/organizational-structure.html"
JOIN = ("https://www.canada.ca/en/department-national-defence/services/benefits-military/education-training/"
        "basic-training/recruit-school/cflrs-joining-instruction.html")

LETTERS = """A Alfa AL FAH|B Bravo BRAH VOH|C Charlie CHAR LEE or SHAR LEE|D Delta DELL TAH|E Echo ECK OH|F Foxtrot FOKS TROT|G Golf GOLF
H Hotel HOH TELL|I India IN DEE AH|J Juliett JEW LEE ETT|K Kilo KEY LOH|L Lima LEE MAH|M Mike MIKE|N November NO VEM BER|O Oscar OSS CAH
P Papa PAH PAH|Q Quebec KEH BECK|R Romeo ROW ME OH|S Sierra SEE AIR RAH|T Tango TANG GO|U Uniform YOU NEE FORM or OO NEE FORM
V Victor VIK TAH|W Whiskey WISS KEY|X X-ray ECKS RAY|Y Yankee YANG KEY|Z Zulu ZOO LOO"""


def _letters():
    out = []
    for item in LETTERS.replace("\n", "|").split("|"):
        letter, word, say = item.split(" ", 2)
        out.append({"question": "In the phonetic alphabet, which word stands for the letter %s?" % letter, "answer": word,
                    "explanation": "Said: %s." % say, "concept": "Phonetic alphabet"})
    return out


def _cards(concept, rows):
    return [{"question": r[0], "answer": r[1], "explanation": r[2] if len(r) > 2 else "", "concept": concept} for r in rows]


def parts():
    az = _letters()
    spell = _cards("Spelling out loud", [
        ("Spell CAF with the phonetic alphabet.", "Charlie, Alfa, Foxtrot"),
        ("Spell BMQ with the phonetic alphabet.", "Bravo, Mike, Quebec"),
        ("Why is a phonetic alphabet used on the radio?", "So letters stay clear when they are said on their own or when it is hard to hear")])
    numbers = _cards("Numbers on the radio", [
        ("How are numbers sent by voice on the radio, except whole thousands?", "Each digit is said separately", "75 becomes seven five."),
        ("How do you say 5,800 on the radio?", "Five eight zero zero"),
        ("How do you say 11,000 on the radio?", "One one thousand"),
        ("Which word marks the decimal point on the radio?", "Decimal", "121.5 becomes one two one decimal five."),
        ("How is the digit 3 pronounced on the radio?", "TREE"),
        ("How is the digit 5 pronounced on the radio?", "FIFE"),
        ("How is the digit 9 pronounced on the radio?", "NIN-er")])
    clock = _cards("24-hour clock", [
        ("In a four-figure time, what do the first two and the last two figures show?", "The hour past midnight, then the minutes past the hour"),
        ("Write 1:30 a.m. on the 24-hour clock.", "0130"), ("Write 1:45 p.m. on the 24-hour clock.", "1345"),
        ("Write 4:30 p.m. on the 24-hour clock.", "1630"), ("Write 12:45 a.m. on the 24-hour clock.", "0045"),
        ("Write 11:45 p.m. on the 24-hour clock.", "2345"), ("What is noon on the 24-hour clock?", "1200"),
        ("Which two ways can midnight be written on the 24-hour clock?", "2400 or 0000"),
        ("How do you turn an afternoon hour into the 24-hour clock?", "Add 12 to the hour", "1 p.m. becomes 13, so 1:45 p.m. is 1345.")])
    ethos = _cards("Ethical principles", [
        ("Name the three ethical principles of the CAF Ethos, in order.", "Respect the dignity of all persons; serve Canada before self; obey and support lawful authority"),
        ("Which ethical principle of the CAF Ethos comes first?", "Respect the dignity of all persons"),
        ("Which ethical principle puts country, military and teammates ahead of yourself?", "Serve Canada before self")]) + _cards("Military values", [
        ("Name the six military values of the CAF Ethos.", "Loyalty, integrity, courage, excellence, inclusion and accountability"),
        ("Which military value is a personal allegiance to Canada, its parliamentary democracy and the Profession of Arms?", "Loyalty"),
        ("Which military value is the uncompromising adherence to strong ethical principles?", "Integrity"),
        ("Which military value creates a sense of belonging and cohesion?", "Inclusion")]) + _cards("Professional expectations", [
        ("Name the eight professional expectations of the CAF Ethos.", "Duty, accepting unlimited liability, fighting spirit, leadership, discipline, teamwork, readiness and stewardship"),
        ("What does unlimited liability mean in the CAF Ethos?", "Members may be ordered, or may have to order others, into harm's way"),
        ("Which professional expectation is about using entrusted resources effectively and efficiently?", "Stewardship"),
        ("Common mix-up: is loyalty a military value or a professional expectation in the CAF Ethos?", "A military value", "Duty is the professional expectation.")])
    leaders = _cards("Who leads", [
        ("Who is the Commander-in-Chief of Canada?", "The Governor General"),
        ("Who heads the Canadian Armed Forces?", "The Chief of the Defence Staff (CDS), Canada's senior serving officer"),
        ("Who heads the Department of National Defence?", "The Minister of National Defence, a federal Cabinet Minister"),
        ("Who is the department's senior civil servant?", "The Deputy Minister of National Defence"),
        ("What is the Chief of the Defence Staff responsible for?", "Command, control and administration of the CAF"),
        ("Who appoints the Chief of the Defence Staff, and on whose recommendation?", "The Governor General, on the Prime Minister's recommendation"),
        ("Common mix-up: does the Minister or the Chief of the Defence Staff head the CAF?", "The Chief of the Defence Staff", "The Minister heads the department (DND).")])
    before = _cards("Before you go", [
        ("Which CAF document are recruits asked to read before arriving at the recruit school?", "Canadian Armed Forces Ethos: Trusted to Serve"),
        ("In which week do BMQ recruits graduate?", "Week 9", "Officer candidates (BMOQ) graduate in week 12."),
        ("For how many weeks do BMQ and BMOQ follow the same plan?", "The first eight weeks")])
    note = " Read on 2026-12-26."
    rows = [("The alphabet, A to M", "The phonetic alphabet from the Government of Canada's radio operator guide RIC-21." + note, RIC, az[:13]),
            ("The alphabet, N to Z", "The second half, then spelling whole words." + note, RIC, az[13:] + spell),
            ("Numbers and the 24-hour clock", "Saying numbers on the radio and writing times, from RIC-21." + note, RIC, numbers + clock),
            ("The CAF Ethos", "Three principles, six values and eight expectations, from Trusted to Serve." + note, ETHOS, ethos),
            ("Who leads the CAF", "The offices at the top, from the DND/CAF organizational structure page (dated 2026-10-09)." + note, ORG, leaders),
            ("Before you go", "From the recruit school's joining instructions (dated 2026-06-24)." + note, JOIN, before)]
    return [{"collection": "First week basics", "collection_position": 39, "kind": "Module 39", "color": "#c8102e",
             "collection_description": "The phonetic alphabet, the 24-hour clock, the CAF Ethos and who leads the CAF: a short start for people about to join (read on 26 December 2026).",
             "title": "Part %d · %s" % (i + 1, t), "description": d, "position": i + 1, "source": s, "questions": qs}
            for i, (t, d, s, qs) in enumerate(rows)]


@anvil.server.callable(require_user=True)
def add_starter_module():
    """Admins: add (or refresh) module 39. Refreshing keeps everyone's progress on unchanged cards."""
    Q._require_admin()
    return {"ok": True, "message": Q._import_items(parts())}
