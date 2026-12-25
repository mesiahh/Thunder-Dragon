"""Keyword table and realm order for Thunder Dragon (Appendix A of the specification)."""

REALMS = ["foundation", "qi_gathering", "bone_tempering", "profound_heaven", "nine_heavens"]
REALM_TITLES = {
    "foundation": "Foundation Establishment (筑基)",
    "qi_gathering": "Qi Gathering (聚气)",
    "bone_tempering": "Bone Tempering (锻骨)",
    "profound_heaven": "Profound Heaven (天玄)",
    "nine_heavens": "Nine Heavens (九天)",
}
IMPLEMENTED = {"foundation", "qi_gathering", "bone_tempering", "profound_heaven"}

# keyword: (realm, conventional equivalent, meaning)
KEYWORDS = {
    "realm": ("foundation", "language level", "Declares which realm (feature level) this file uses."),
    "awaken": ("foundation", "main", "The program entry point: execution starts in the awaken block."),
    "dao": ("foundation", "compile-time constant", "The Dao: an eternal law fixed before the program runs."),
    "seal": ("foundation", "const / val", "A sealed value: set once, never reassigned."),
    "flow": ("foundation", "var", "A flowing value: may be reassigned, like qi moving through the meridians."),
    "art": ("foundation", "function", "A named technique (function) with typed parameters."),
    "bestow": ("foundation", "return", "Bestows a result on the caller and leaves the art."),
    "sense": ("foundation", "if", "Senses a condition and runs the block when it is yang (true)."),
    "otherwise": ("foundation", "else / fallback", "The alternative branch of sense; also gives a default after refine."),
    "cultivate": ("foundation", "while", "Repeats the block while the condition is yang."),
    "circulate": ("foundation", "for each", "Circulates a variable through a range or list, one cycle per item."),
    "through": ("foundation", "in", "Introduces what circulate iterates over."),
    "to": ("foundation", "inclusive range", "1 to 5 gives 1, 2, 3, 4, 5."),
    "until": ("foundation", "exclusive range", "0 until 5 gives 0, 1, 2, 3, 4."),
    "by": ("foundation", "range step", "0 to 10 by 2 gives 0, 2, 4, 6, 8, 10."),
    "breakthrough": ("foundation", "break", "Breaks out of the innermost loop."),
    "persist": ("foundation", "continue", "Skips to the next cycle of the loop."),
    "and": ("foundation", "&&", "Logical and (short-circuit)."),
    "or": ("foundation", "||", "Logical or (short-circuit)."),
    "not": ("foundation", "!", "Logical not."),
    "yang": ("foundation", "true", "The active, bright half of yin-yang: true."),
    "yin": ("foundation", "false", "The passive, dark half of yin-yang: false."),
    "refine": ("foundation", "checked parse / conversion", "Refines raw text into a number. In the foundation realm it needs 'otherwise <default>'."),
    "into": ("foundation", "target type", "Names the type that refine produces."),
    # qi_gathering
    "domain": ("qi_gathering", "module", "Declares the domain (module) a file belongs to."),
    "absorb": ("qi_gathering", "import", "Absorbs declarations from another domain."),
    "as": ("qi_gathering", "import alias", "Gives an absorbed domain a short name."),
    "divine": ("qi_gathering", "switch / match", "Divines which pattern a value matches."),
    "grade": ("qi_gathering", "enum", "Declares a set of named grades (enumeration)."),
    "seize": ("qi_gathering", "Rust ?", "Seizes a Boon's value or passes the Bane to the caller."),
    "deviate": ("qi_gathering", "panic / abort", "Qi deviation: stops the program with a message."),
    "seclude": ("qi_gathering", "try-with-resources", "Uses a resource and releases it when the block ends."),
    "wu": ("qi_gathering", "null / None", "無, nothingness: the absence of a value (only for optional types)."),
    # bone_tempering
    "clan": ("bone_tempering", "class", "A clan: a blueprint of fields and arts shared by its members."),
    "origin": ("bone_tempering", "constructor", "The origin of a new clan member."),
    "forge": ("bone_tempering", "new", "Forges a new object from a clan."),
    "self": ("bone_tempering", "this", "The current object."),
    "ancestor": ("bone_tempering", "super", "Calls the ancestor clan's version."),
    "descends": ("bone_tempering", "extends", "This clan descends from (inherits) another clan."),
    "surpass": ("bone_tempering", "override", "Surpasses (overrides) an inherited art."),
    "formless": ("bone_tempering", "abstract", "Has no form (body) until a descendant gives it one."),
    "scripture": ("bone_tempering", "interface", "A list of arts a clan must master."),
    "comprehends": ("bone_tempering", "implements", "The clan comprehends (implements) a scripture."),
    "outer": ("bone_tempering", "public", "Visible to everyone (outer disciples)."),
    "inner": ("bone_tempering", "protected", "Visible to the clan and its descendants (inner disciples)."),
    "secret": ("bone_tempering", "private", "Visible only inside the clan (a secret technique)."),
    "ancestral": ("bone_tempering", "static", "Belongs to the clan's ancestral hall, not to one member."),
    # profound_heaven
    "pill": ("profound_heaven", "refined type", "A type refined to a guaranteed purity (predicate)."),
    "where": ("profound_heaven", "refinement predicate", "Introduces the rule a pill must satisfy."),
    "it": ("profound_heaven", "candidate value", "The value being tested inside a pill's where rule."),
    "oath": ("profound_heaven", "precondition", "An oath the caller must keep before the art runs."),
    "vow": ("profound_heaven", "postcondition", "A vow the art keeps when it returns."),
    "outcome": ("profound_heaven", "result value", "The value being returned, inside a vow."),
    "former": ("profound_heaven", "old value", "The value an expression had when the art began."),
    "heart": ("profound_heaven", "class invariant", "The heart demon: a promise that must always hold."),
    "tribulation": ("profound_heaven", "test block", "Lightning strikes: a test with generated inputs."),
    "withstand": ("profound_heaven", "assert", "The code must withstand this condition."),
    "for": ("profound_heaven", "test inputs", "Introduces generated inputs of a tribulation."),
}

HIGHER_TYPES = {
    "Array": "qi_gathering", "Ledger": "qi_gathering", "Set": "qi_gathering",
    "Fate": "qi_gathering", "Flaw": "qi_gathering", "Boon": "qi_gathering", "Bane": "qi_gathering",
}

FOUNDATION_KEYWORDS = {k for k, v in KEYWORDS.items() if v[0] == "foundation"}


def realm_of(word):
    if word in KEYWORDS:
        return KEYWORDS[word][0]
    return HIGHER_TYPES.get(word)


def realm_error_text(feature, realm, file_realm="foundation"):
    title = REALM_TITLES.get(realm, realm)
    return (f"'{feature}' belongs to the {title} realm.",
            f"this file declares 'realm {file_realm}'. Remove '{feature}', or raise the realm line to "
            f"'realm {realm}'. Run  td keywords  to see which realm each keyword belongs to.")
