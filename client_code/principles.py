"""Words around the first principles (Pages/Principles, Components/PrincipleStrip, Items/PrincipleRow), in the course's languages."""

WORDS: dict = {
    "en": {"behind": "The principle behind this lesson", "all": "All principles of this course", "order": "Learn it in this order",
           "principles": "Principles", "systems": "Systems", "methods": "Methods", "tools": "Tools",
           "when_principles": "First", "when_systems": "From the first week", "when_methods": "When a case asks for one",
           "when_tools": "Last", "tell": "Value, rule or principle?", "list": "The principles", "sort": "Can you tell them apart?",
           "sort_lead": "People say these things in this field. Which ones hold every time?",
           "why": "Why it holds", "rule": "The rule people sell instead", "instead": "What the principle does there", "train": "How to train it",
           "ask": "Ask yourself", "lessons": "Lessons that train it", "value": "Value", "kind_rule": "Rule", "kind_principle": "Principle",
           "right": "Right. ", "wrong": "Not quite: it's a %s. ", "k_value": "value", "k_rule": "rule", "k_principle": "principle",
           "next": "Next one", "end": "You got %d of %d right.", "again": "Start again", "count": "%d of %d", "see": "See the result"},
    "fr": {"behind": "Le principe derrière cette leçon", "all": "Tous les principes du cours", "order": "Apprenez dans cet ordre",
           "principles": "Principes", "systems": "Systèmes", "methods": "Méthodes", "tools": "Outils",
           "when_principles": "En premier", "when_systems": "Dès la première semaine", "when_methods": "Quand un cas le demande",
           "when_tools": "En dernier", "tell": "Valeur, règle ou principe?", "list": "Les principes", "sort": "Savez-vous les distinguer?",
           "sort_lead": "Voici ce qu'on entend dans ce métier. Qu'est-ce qui tient à tout coup?",
           "why": "Pourquoi il tient", "rule": "La règle qu'on vous vend à sa place", "instead": "Ce que le principe fait dans ce cas",
           "train": "Comment l'exercer", "ask": "Demandez-vous", "lessons": "Les leçons qui l'exercent", "value": "Valeur", "kind_rule": "Règle",
           "kind_principle": "Principe", "right": "Exact. ", "wrong": "Pas tout à fait : c'est %s. ", "k_value": "une valeur",
           "k_rule": "une règle", "k_principle": "un principe", "next": "Suivant", "end": "Vous en avez %d sur %d.", "again": "Recommencer",
           "count": "%d sur %d", "see": "Voir le résultat"},
}


def words(lang):
    return WORDS["fr" if lang == "fr" else "en"]
