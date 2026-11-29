"""The pure customer resolver (feature 04): normalisation, transliteration, matching order.

No DB and no network: the roster is built from the demo seed plan (app/seed/data.py).
"""

from __future__ import annotations

import pytest

from app.seed.data import PATIL_KIRANA, SHARMA_STORE, SeedShopPlan
from app.services.resolve import (
    CANDIDATE_MIN,
    MATCH_MARGIN,
    MATCH_MIN,
    UNSURE_CAP,
    AliasRow,
    RosterCustomer,
    display_name,
    name_key,
    normalize_name,
    phonetic_key,
    resolve,
    shares_name_word,
    transliterate,
    word_keys,
)


def roster_of(plan: SeedShopPlan) -> list[RosterCustomer]:
    return [RosterCustomer(id=c.seed_key, name=c.name, area=c.area) for c in plan.customers]


SHARMA = roster_of(SHARMA_STORE)  # two Sharmas, two Patels
PATIL = roster_of(PATIL_KIRANA)  # one Sharma
ROSTERS = {"sharma": SHARMA, "patil": PATIL}

# Every seeded name written in Devanagari and in Gujarati, as a shopkeeper would type it.
NATIVE: dict[str, tuple[str, str]] = {
    "Rakesh Sharma": ("राकेश शर्मा", "રાકેશ શર્મા"),
    "Sunita Sharma": ("सुनीता शर्मा", "સુનીતા શર્મા"),
    "Anil Verma": ("अनिल वर्मा", "અનિલ વર્મા"),
    "Mohan Gupta": ("मोहन गुप्ता", "મોહન ગુપ્તા"),
    "Hiren Patel": ("हिरेन पटेल", "હિરેન પટેલ"),
    "Kiran Patel": ("किरण पटेल", "કિરણ પટેલ"),
    "Vijay Kulkarni": ("विजय कुलकर्णी", "વિજય કુલકર્ણી"),
    "Harpreet Singh": ("हरप्रीत सिंह", "હરપ્રીત સિંહ"),
    "Pooja Agarwal": ("पूजा अग्रवाल", "પૂજા અગ્રવાલ"),
    "Deepak Yadav": ("दीपक यादव", "દીપક યાદવ"),
    "Meena Tiwari": ("मीना तिवारी", "મીના તિવારી"),
    "Rohit Mishra": ("रोहित मिश्रा", "રોહિત મિશ્રા"),
    "Sanjay Jain": ("संजय जैन", "સંજય જૈન"),
    "Kavita Chauhan": ("कविता चौहान", "કવિતા ચૌહાણ"),
    "Naveen Pandey": ("नवीन पांडे", "નવીન પાંડે"),
    "Amit Sharma": ("अमित शर्मा", "અમિત શર્મા"),
    "Sunil Verma": ("सुनील वर्मा", "સુનીલ વર્મા"),
    "Rajesh Gupta": ("राजेश गुप्ता", "રાજેશ ગુપ્તા"),
    "Shubhangi Kulkarni": ("शुभांगी कुलकर्णी", "શુભાંગી કુલકર્ણી"),
    "Prakash Deshmukh": ("प्रकाश देशमुख", "પ્રકાશ દેશમુખ"),
    "Mangesh Joshi": ("मंगेश जोशी", "મંગેશ જોશી"),
    "Sachin Pawar": ("सचिन पवार", "સચિન પવાર"),
    "Sunanda More": ("सुनंदा मोरे", "સુનંદા મોરે"),
    "Ganesh Jadhav": ("गणेश जाधव", "ગણેશ જાધવ"),
    "Vaishali Shinde": ("वैशाली शिंदे", "વૈશાલી શિંદે"),
    "Nitin Kale": ("नितीन काळे", "નિતિન કાળે"),
    "Rekha Bhosale": ("रेखा भोसले", "રેખા ભોસલે"),
    "Dinesh Mehta": ("दिनेश मेहता", "દિનેશ મહેતા"),
    "Anjali Gokhale": ("अंजली गोखले", "અંજલિ ગોખલે"),
    "Santosh Chavan": ("संतोष चव्हाण", "સંતોષ ચવ્હાણ"),
}


def ids(plan: SeedShopPlan, *names: str) -> set[str]:
    by_name = {c.name: c.seed_key for c in plan.customers}
    return {by_name[n] for n in names}


def one(plan: SeedShopPlan, name: str) -> str:
    return next(c.seed_key for c in plan.customers if c.name == name)


# ------------------------------------------------------------------ acceptance 1

FOUR_FORMS = ["Sharma ji", "Sharmaji", "शर्मा जी", "Sharma uncle"]


def test_the_four_spoken_forms_share_one_key() -> None:
    keys = {name_key(form) for form in FOUR_FORMS}
    assert keys == {"sarma"}
    # And the section 5.2 Marathi and Gujarati forms reduce to the same key.
    assert name_key("शर्मा काकांचे") == name_key("શર્મા જીના") == "sarma"


@pytest.mark.parametrize("form", [*FOUR_FORMS, "शर्मा काकांचे", "શર્મા જીના"])
def test_in_patil_kirana_every_form_is_the_one_sharma(form: str) -> None:
    result = resolve(form, PATIL, [])
    assert result.kind == "match"
    assert result.customer_id == one(PATIL_KIRANA, "Amit Sharma")


@pytest.mark.parametrize("form", [*FOUR_FORMS, "शर्मा काकांचे", "શર્મા જીના"])
def test_in_sharma_store_every_form_gives_the_same_two_candidates(form: str) -> None:
    result = resolve(form, SHARMA, [])
    assert result.kind == "ambiguous"
    assert result.customer_id is None
    assert {c.customer_id for c in result.candidates} == ids(
        SHARMA_STORE, "Rakesh Sharma", "Sunita Sharma"
    )


# ------------------------------------------------------- acceptance 5: stripping


@pytest.mark.parametrize(
    ("spoken", "words"),
    [
        # Roman, separate words
        ("Sharma ji", ["sharma"]),
        ("Sharma jee", ["sharma"]),
        ("Sharma sahab", ["sharma"]),
        ("Sharma saheb", ["sharma"]),
        ("Gupta bhai", ["gupta"]),
        ("Patil bhau", ["patil"]),
        ("Sharma uncle", ["sharma"]),
        ("Verma aunty", ["verma"]),
        ("Kale kaka", ["kale"]),
        ("More kaki", ["more"]),
        ("Sunanda tai", ["sunanda"]),
        ("Pooja didi", ["pooja"]),
        ("Meena bhabhi", ["meena"]),
        ("Mehta seth", ["mehta"]),
        ("Kokila ben", ["kokila"]),
        ("Kavita behen", ["kavita"]),
        ("Rekha mausi", ["rekha"]),
        # Roman, glued
        ("Sharmaji", ["sharma"]),
        ("SHARMAJEE", ["sharma"]),
        ("Hirenbhai", ["hiren"]),
        ("Ganeshbhau", ["ganesh"]),
        ("Guptasahab", ["gupta"]),
        ("Sunandatai", ["sunanda"]),
        ("Kokilaben", ["kokila"]),
        ("Mehtaseth", ["mehta"]),
        ("Viji", ["viji"]),  # too short a stem: not a glued honorific
        # Hindi case words
        ("Sharma ji ke", ["sharma"]),
        ("Verma ji ko", ["verma"]),
        ("Gupta ji ne", ["gupta"]),
        ("Sharma ji ka", ["sharma"]),
        ("Sharma ji ki", ["sharma"]),
        ("Rakesh Sharma, ji.", ["rakesh", "sharma"]),
        # Devanagari, separate and glued
        ("शर्मा जी", ["शर्मा"]),
        ("शर्मा जी के", ["शर्मा"]),
        ("शर्माजी", ["शर्मा"]),
        ("गुप्ता साहब", ["गुप्ता"]),
        ("पाटील भाऊ", ["पाटील"]),
        ("काळे काका", ["काळे"]),
        ("मोरे काकी", ["मोरे"]),
        ("सुनंदा ताई", ["सुनंदा"]),
        ("पूजा दीदी", ["पूजा"]),
        ("शर्मा अंकल", ["शर्मा"]),
        ("वर्मा आंटी", ["वर्मा"]),
        ("मेहता शेठ", ["मेहता"]),
        ("हिरेन भाई", ["हिरेन"]),
        # Marathi case endings, on the honorific or the name
        ("शर्मा काकांचे", ["शर्मा"]),
        ("वर्मा काकांना", ["वर्मा"]),
        ("गुप्ता काकांनी", ["गुप्ता"]),
        ("शर्मा काकांची", ["शर्मा"]),
        ("शर्मा काकांच्या", ["शर्मा"]),
        ("शर्मा काकांना", ["शर्मा"]),
        ("शर्मा काकांला", ["शर्मा"]),
        ("शर्मा काकांकडे", ["शर्मा"]),
        ("शर्मांचे", ["शर्मा"]),
        ("शर्मांना", ["शर्मा"]),
        ("शर्मांनी", ["शर्मा"]),
        ("शर्माचे", ["शर्मा"]),
        ("शर्माकडे", ["शर्मा"]),
        ("सुनंदाताईंना", ["सुनंदा"]),
        ("Nitin Kale यांचे", ["nitin", "kale"]),
        # Gujarati, separate, glued and with case endings
        ("શર્મા જી", ["શર્મા"]),
        ("શર્મા જીના", ["શર્મા"]),
        ("વર્મા જીને", ["વર્મા"]),
        ("ગુપ્તા જીએ", ["ગુપ્તા"]),
        ("શર્મા જીનું", ["શર્મા"]),
        ("હિરેનભાઈ", ["હિરેન"]),
        ("કોકિલાબેન", ["કોકિલા"]),
        ("મહેતા શેઠ", ["મહેતા"]),
        ("શર્મા કાકા", ["શર્મા"]),
        ("ગુપ્તાએ", ["ગુપ્તા"]),
        ("ગુપ્તાનું", ["ગુપ્તા"]),
        ("ગુપ્તા ના", ["ગુપ્તા"]),
        # Names that only look like they end in a case suffix are left alone.
        ("मीना", ["मीना"]),
        ("कमला", ["कमला"]),
        ("रानी", ["रानी"]),
        ("મીના", ["મીના"]),
        ("રચના", ["રચના"]),
    ],
)
def test_honorifics_and_case_endings_are_stripped(spoken: str, words: list[str]) -> None:
    assert normalize_name(spoken) == words


@pytest.mark.parametrize(
    "spoken", ["ji", "जी", "काकांचे", "काकांना", "જીના", "જીએ", "ભાઈ", "sahab ke", ""]
)
def test_honorifics_alone_reduce_to_nothing(spoken: str) -> None:
    assert normalize_name(spoken) == []
    assert name_key(spoken) == ""
    assert resolve(spoken, SHARMA, []).kind == "unknown"


def test_normalisation_never_changes_its_input() -> None:
    spoken = "शर्मा काकांचे"
    copy = str(spoken)
    normalize_name(spoken)
    assert spoken == copy


def test_nukta_and_nfd_are_compared_away() -> None:
    import unicodedata

    nfd = unicodedata.normalize("NFD", "ज़ैन")
    assert name_key(nfd) == name_key("जैन") == name_key("Jain")


# ----------------------------------------------- acceptance 5: transliteration


@pytest.mark.parametrize(
    ("native", "roman"),
    [
        ("शर्मा", "sharmaa"),
        ("वर्मा", "varmaa"),
        ("ગુપ્તા", "guptaa"),
        ("राकेश", "raakesh"),
        ("मोहन", "mohan"),  # no double schwa deletion
        ("कमला", "kamlaa"),  # medial schwa
        ("कुलकर्णी", "kulkarnii"),
        ("सिंह", "singh"),
        ("संजय", "sanjay"),
        ("अंबानी", "ambaanii"),  # anusvara before a labial
        ("पटेल", "patel"),  # final schwa
        ("हिरेन", "hiren"),
        ("ભાઈ", "bhaaii"),
    ],
)
def test_transliteration_examples(native: str, roman: str) -> None:
    assert transliterate(native) == roman


def test_sharma_verma_gupta_keys_agree_across_scripts() -> None:
    assert phonetic_key(transliterate("शर्मा")) == phonetic_key("Sharma") == "sarma"
    # वर्मा reads as both "varma" and "verma"; all spellings share one key.
    assert {name_key(n) for n in ("वर्मा", "Verma", "Varma", "વર્મા")} == {"varma"}
    assert name_key("ગુપ્તા") == name_key("Gupta") == name_key("गुप्ता") == "gupta"


@pytest.mark.parametrize(
    ("roman", "key"),
    [
        ("Sharma", "sarma"),
        ("Shrma", "srma"),
        ("Verma", "varma"),
        ("Aggarwal", "agarval"),
        ("Deepak", "dipak"),
        ("Pooja", "puja"),
        ("Phool", "ful"),
        ("Zakir", "jakir"),
        ("Pandey", "pande"),
        ("Khanna", "kana"),
        ("Laxmi", "laksmi"),
    ],
)
def test_phonetic_key_rules(roman: str, key: str) -> None:
    assert phonetic_key(roman.lower()) == key


def _all_seed_customers() -> list[tuple[SeedShopPlan, str]]:
    return [(plan, c.name) for plan in (SHARMA_STORE, PATIL_KIRANA) for c in plan.customers]


def test_every_seed_name_has_native_spellings_in_this_test() -> None:
    assert {name for _, name in _all_seed_customers()} == set(NATIVE)


@pytest.mark.parametrize(
    ("plan", "name"), _all_seed_customers(), ids=lambda v: getattr(v, "key", v)
)
@pytest.mark.parametrize("script", [0, 1], ids=["devanagari", "gujarati"])
def test_every_seed_name_in_devanagari_and_gujarati_resolves_to_its_customer(
    plan: SeedShopPlan, name: str, script: int
) -> None:
    native = NATIVE[name][script]
    result = resolve(native + (" जी" if script == 0 else " જી"), roster_of(plan), [])
    assert result.kind == "match", (native, result)
    assert result.customer_id == one(plan, name)


@pytest.mark.parametrize(
    ("plan", "name"), _all_seed_customers(), ids=lambda v: getattr(v, "key", v)
)
def test_every_seed_word_is_close_across_scripts(plan: SeedShopPlan, name: str) -> None:
    from app.services.resolve import fit

    for script in (0, 1):
        for roman, native in zip(word_keys(name), word_keys(NATIVE[name][script]), strict=True):
            assert fit(native, roman) >= MATCH_MIN, (name, script, roman, native)


def test_transliteration_is_deterministic() -> None:
    for devanagari, gujarati in NATIVE.values():
        assert transliterate(devanagari) == transliterate(devanagari)
        assert name_key(gujarati) == name_key(gujarati)


# ------------------------------------------------------------ matching order


def test_thresholds_are_ordered() -> None:
    from app.services.resolve import DIFFERENT_INITIAL_CAP

    assert DIFFERENT_INITIAL_CAP < CANDIDATE_MIN <= UNSURE_CAP < MATCH_MIN <= 1.0
    assert 0 < MATCH_MARGIN < 1 - MATCH_MIN + MATCH_MARGIN


def test_an_alias_wins_even_over_two_exact_names() -> None:
    rakesh = one(SHARMA_STORE, "Rakesh Sharma")
    aliases = [AliasRow(id="a1", customer_id=rakesh, alias_key="sarma")]
    for form in FOUR_FORMS:
        result = resolve(form, SHARMA, aliases)
        assert (result.kind, result.customer_id, result.rule) == ("match", rakesh, "alias")


def test_an_alias_of_a_customer_outside_the_roster_is_ignored() -> None:
    aliases = [AliasRow(id="a1", customer_id="another-shops-customer", alias_key="sarma")]
    assert resolve("Sharma ji", SHARMA, aliases).kind == "ambiguous"


@pytest.mark.parametrize(
    ("spoken", "name", "rule"),
    [
        ("Rakesh Sharma", "Rakesh Sharma", "exact_name"),
        ("Sharma Rakesh ji", "Rakesh Sharma", "exact_name"),
        ("Sunita", "Sunita Sharma", "exact_word"),
        ("Verma ji", "Anil Verma", "exact_word"),
        ("Varma ji", "Anil Verma", "exact_word"),
        ("Gupta ji", "Mohan Gupta", "exact_word"),
        ("Kulkrni ji", "Vijay Kulkarni", "fuzzy"),
    ],
)
def test_confident_matches(spoken: str, name: str, rule: str) -> None:
    result = resolve(spoken, SHARMA, [])
    assert result.kind == "match"
    assert result.customer_id == one(SHARMA_STORE, name)
    assert result.rule == rule


@pytest.mark.parametrize(
    ("spoken", "shop", "expected"),
    [
        # Typos find the right candidate: a match, or a question that lists it.
        ("Shrma ji", "patil", {"Amit Sharma"}),
        ("Shrma ji", "sharma", {"Rakesh Sharma", "Sunita Sharma"}),
        ("Varma ji", "sharma", {"Anil Verma"}),
        ("Varma ji", "patil", {"Sunil Verma"}),
        ("Gupt ji", "sharma", {"Mohan Gupta"}),
        ("Agrawal ji", "sharma", {"Pooja Agarwal"}),
        ("Bhosle kaki", "patil", {"Rekha Bhosale"}),
        ("Chavhan ji", "patil", {"Santosh Chavan"}),
    ],
)
def test_typos_find_the_right_candidate(spoken: str, shop: str, expected: set[str]) -> None:
    plan = SHARMA_STORE if shop == "sharma" else PATIL_KIRANA
    result = resolve(spoken, ROSTERS[shop], [])
    assert result.kind in ("match", "ambiguous")
    assert {c.customer_id for c in result.candidates} == ids(plan, *expected)


@pytest.mark.parametrize(
    "spoken",
    ["Sunil Verma", "Zubair ji", "Xyz", "Bhosle ji", "Mehta ji", "Shinde ji", "Ganesh ji"],
)
def test_names_that_are_not_in_the_shop_are_unknown(spoken: str) -> None:
    result = resolve(spoken, SHARMA, [])
    assert result.kind == "unknown"
    assert result.candidates == ()
    assert result.customer_id is None


@pytest.mark.parametrize(
    ("spoken", "shop"),
    [
        ("Rakesh ji", "patil"),  # one letter from Rajesh
        ("Rajesh ji", "sharma"),  # one letter from Rakesh
        ("Amita ji", "patil"),  # Amit plus an ending
        ("Ramesh ji", "sharma"),  # one letter from Rakesh
    ],
)
def test_near_names_are_asked_never_matched(spoken: str, shop: str) -> None:
    result = resolve(spoken, ROSTERS[shop], [])
    assert result.kind == "ambiguous"
    assert all(c.score <= UNSURE_CAP for c in result.candidates)


@pytest.mark.parametrize(
    ("spoken", "shop"),
    [
        ("Prakash ji", "sharma"),  # 0.91 to "Rakesh" by ratio, but another person
        ("Jadhav ji", "sharma"),  # 0.8 to "Yadav"
        ("Yadav ji", "patil"),  # 0.8 to "Jadhav"
    ],
)
def test_a_different_first_letter_is_another_person(spoken: str, shop: str) -> None:
    assert resolve(spoken, ROSTERS[shop], []).kind == "unknown"
    # "Sharma ji" in a shop with a Verma and no Sharma: a new customer, never "Verma?".
    roster = [RosterCustomer("v", "Anil Verma")]
    assert resolve("Sharma ji", roster, []).kind == "unknown"


def test_a_near_tie_is_ambiguous_and_lists_both() -> None:
    roster = [
        RosterCustomer("a", "Kamal Rao"),
        RosterCustomer("b", "Komal Rao"),
        RosterCustomer("c", "Suresh Pal"),
    ]
    result = resolve("Kmal ji", roster, [])  # 0.89 to both: above MATCH_MIN, but tied
    assert result.kind == "ambiguous"
    assert {c.customer_id for c in result.candidates} == {"a", "b"}
    assert resolve("Mhesh ji", [RosterCustomer("m", "Mahesh Rao")], []).kind == "match"


def test_ambiguity_lists_at_most_three() -> None:
    roster = [RosterCustomer(str(n), f"Person{n} Sharma") for n in range(5)]
    result = resolve("Sharma ji", roster, [])
    assert result.kind == "ambiguous"
    assert len(result.candidates) == 3


def test_candidates_are_ranked_by_score() -> None:
    result = resolve("Chavhan ji", SHARMA + PATIL, [])
    scores = [c.score for c in result.candidates]
    assert scores == sorted(scores, reverse=True)


# --------------------------------------------- acceptance 3: never a wrong match


def _typos(word: str) -> list[str]:
    """Deterministic one-letter typos: every deletion, doubling and adjacent swap."""
    out: set[str] = set()
    for i in range(len(word)):
        out.add(word[:i] + word[i + 1 :])
        out.add(word[:i] + word[i] + word[i:])
        if i + 1 < len(word):
            out.add(word[:i] + word[i + 1] + word[i] + word[i + 2 :])
    return sorted(t for t in out if len(t) >= 2 and t.lower() != word.lower())


def _spoken_forms(name: str) -> list[str]:
    first, last = name.split()
    forms = [name, first, last, f"{last} ji", f"{first} ji", *NATIVE[name]]
    forms += [f"{t} ji" for t in _typos(first) + _typos(last)]
    return forms


@pytest.mark.parametrize("plan", [SHARMA_STORE, PATIL_KIRANA], ids=lambda p: p.key)
def test_no_spoken_form_of_a_customer_ever_matches_someone_else(plan: SeedShopPlan) -> None:
    roster = roster_of(plan)
    all_keys = {k: c.id for c in roster for k in word_keys(c.name)}
    checked = 0
    for customer in roster:
        for form in _spoken_forms(customer.name):
            spoken_keys = word_keys(form)
            # A "typo" that spells another customer's name is that customer's name.
            if any(all_keys.get(k) not in (None, customer.id) for k in spoken_keys) and not set(
                spoken_keys
            ) <= set(word_keys(customer.name)):
                continue
            result = resolve(form, roster, [])
            checked += 1
            if result.kind == "match":
                assert result.customer_id == customer.id, (form, customer.name, result)
            if result.kind == "ambiguous":
                assert customer.id in {c.customer_id for c in result.candidates} or all(
                    c.score <= UNSURE_CAP for c in result.candidates
                ), (form, result)
    assert checked > 500


@pytest.mark.parametrize(
    ("here", "there"),
    [(SHARMA_STORE, PATIL_KIRANA), (PATIL_KIRANA, SHARMA_STORE)],
    ids=["sharma", "patil"],
)
def test_the_other_shops_names_never_fuzzy_match(here: SeedShopPlan, there: SeedShopPlan) -> None:
    roster = roster_of(here)
    own_keys = {k for c in roster for k in word_keys(c.name)}
    for customer in there.customers:
        for word in (*customer.name.split(), customer.name):
            result = resolve(f"{word} ji", roster, [])
            if set(word_keys(word)) <= own_keys:
                continue  # the same name exists here ("Sharma", "Gupta", "Kulkarni")
            assert result.kind != "match", (word, result)


# --------------------------------------------------------------- helpers


@pytest.mark.parametrize(
    ("spoken", "name"),
    [
        ("ramesh ji", "Ramesh"),
        ("RAMESH YADAV ji ke", "Ramesh Yadav"),
        ("शर्मा काकांचे", "शर्मा"),
        ("શર્મા જીના", "શર્મા"),
        ("हिरेनभाई", "हिरेन"),
        ("Hirenbhai", "Hiren"),
    ],
)
def test_display_name_for_a_new_customer(spoken: str, name: str) -> None:
    assert display_name(spoken) == name


def test_area_is_shown_only_when_a_name_word_is_shared() -> None:
    assert shares_name_word(one(SHARMA_STORE, "Rakesh Sharma"), SHARMA)
    assert shares_name_word(one(SHARMA_STORE, "Kiran Patel"), SHARMA)
    assert not shares_name_word(one(SHARMA_STORE, "Anil Verma"), SHARMA)
    assert not shares_name_word(one(PATIL_KIRANA, "Amit Sharma"), PATIL)
    assert not shares_name_word("missing", SHARMA)
    # Across scripts: a Devanagari "शर्मा" shares a word with "Rakesh Sharma".
    mixed = [RosterCustomer("x", "Rakesh Sharma"), RosterCustomer("y", "शर्मा")]
    assert shares_name_word("x", mixed)
