"""Feature 04 through the turn graph (mock mode, SQLite, no network).

"Which Sharma?" with descriptors, alias memory and replacement, "Naya customer banayein?",
the add_customer intent, and isolation between shops.
"""

from __future__ import annotations

import logging
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from turn_helpers import Clock, Turns, World, all_entries, make_engine, make_world

from app import messages
from app.graph.engine import TurnEngine
from app.models import AliasSource, Customer, CustomerAlias, Language
from app.services import aliases, ledger
from app.services.ledger import LineItem
from app.tenancy import unscoped_session

MULTI = "Sharma ji 450, Verma ji ne 200 wapas diye, Gupta ji ke 80 ka doodh"
FOUR_FORMS = ["Sharma ji", "Sharmaji", "शर्मा जी", "Sharma uncle"]


@pytest.fixture
def world(db_factory: sessionmaker[Session]) -> World:
    return make_world(db_factory)


@pytest.fixture
def turn_engine() -> TurnEngine:
    return make_engine(Clock())


@pytest.fixture
def sharma(world: World, turn_engine: TurnEngine) -> Turns:
    return Turns(world, turn_engine, "sharma")  # Hinglish; two Sharmas


@pytest.fixture
def patil(world: World, turn_engine: TurnEngine) -> Turns:
    return Turns(world, turn_engine, "patil")  # Marathi; one Sharma


def alias_rows(turns: Turns) -> list[tuple[str, uuid.UUID, str, AliasSource]]:
    with turns.session() as db:
        rows = db.scalars(select(CustomerAlias).order_by(CustomerAlias.created_at))
        return [(a.alias_key, a.customer_id, a.alias_display, a.source) for a in rows]


def customers_named(turns: Turns, name: str) -> list[Customer]:
    with turns.session() as db:
        return list(db.scalars(select(Customer).where(Customer.name == name)))


# ------------------------------------------------------------------ acceptance 1


@pytest.mark.parametrize("form", FOUR_FORMS)
def test_every_form_saves_to_the_one_sharma_in_patil_kirana(
    patil: Turns, world: World, form: str
) -> None:
    reply = patil.say(f"{form} ke 100 udhaar")
    assert reply.status == "ok", reply.reply_text
    [row] = patil.entries()
    assert row.customer_id == world.customer("patil", "Amit Sharma")


@pytest.mark.parametrize("form", FOUR_FORMS)
def test_every_form_asks_which_of_the_two_sharmas(sharma: Turns, form: str) -> None:
    reply = sharma.say(f"{form} ke 100 udhaar")
    assert reply.status == "clarify"
    assert "Rakesh Sharma, Station Road" in reply.reply_text
    assert "Sunita Sharma, Gali No. 3" in reply.reply_text
    assert sharma.entries() == []


@pytest.mark.parametrize("text", ["शर्मा काकांचे 450 उधार, उद्या देतील", "શર્મા જીના 450 ઉધાર, કાલે આપશે"])
def test_marathi_and_gujarati_forms_resolve(patil: Turns, world: World, text: str) -> None:
    assert patil.say(text).status == "ok"
    [row] = patil.entries()
    assert row.customer_id == world.customer("patil", "Amit Sharma")


# ------------------------------------------------------------------ acceptance 2


def _history(turns: Turns, world: World) -> None:
    """Rakesh owes ₹450 for doodh; Sunita has paid everything."""
    with turns.session() as db:
        rakesh = world.customer("sharma", "Rakesh Sharma")
        sunita = world.customer("sharma", "Sunita Sharma")
        ledger.record_udhaar(db, rakesh, 45_000, items=[LineItem(name="doodh")])
        ledger.record_udhaar(db, sunita, 20_000)
        ledger.record_payment(db, sunita, 20_000)
        db.commit()


def test_section_5_3_asks_which_sharma_with_area_and_balance(sharma: Turns, world: World) -> None:
    _history(sharma, world)
    reply = sharma.say(MULTI)
    assert reply.status == "clarify"
    assert "1) Rakesh Sharma, Station Road, pichhli baar doodh, baaki ₹450" in reply.reply_text
    assert "2) Sunita Sharma, Gali No. 3, hisaab barabar" in reply.reply_text
    assert reply.reply_text.startswith("Kaun se Sharma ji?")


def test_answering_saves_all_three_stores_the_alias_and_next_time_goes_straight(
    sharma: Turns, world: World
) -> None:
    rakesh = world.customer("sharma", "Rakesh Sharma")
    first = sharma.say(MULTI)
    assert first.status == "clarify"
    second = sharma.say("Station Road wale")
    assert second.status == "ok", second.reply_text
    assert second.turn_id == first.turn_id
    rows = sharma.entries()
    assert [r.seq_in_turn for r in rows] == [0, 1, 2]
    assert rows[0].customer_id == rakesh
    assert alias_rows(sharma) == [("sarma", rakesh, "Sharma ji", AliasSource.CLARIFICATION)]
    # Name and area on the Sharma card (two customers share "Sharma"); not on Verma's.
    cards = [c for c in second.cards if c.type == "entry_saved"]
    assert [getattr(c, "customer_area", None) for c in cards] == ["Station Road", None, None]
    assert "Rakesh Sharma (Station Road): ₹450 udhaar likh liya." in second.reply_text

    # From now on "Sharma ji" goes straight to Rakesh, with the area and the Undo button.
    third = sharma.say("Sharma ji 100")
    assert third.status == "ok", third.reply_text
    [card] = third.cards
    assert card.type == "entry_saved"
    assert card.customer_id == rakesh
    assert card.customer_area == "Station Road"
    assert card.undo.path == f"/api/entries/{card.entry_id}/reverse"
    assert third.reply_text.startswith("Rakesh Sharma (Station Road): ₹100")
    # Every spoken form with the same key goes there too.
    for form in ("Sharmaji ke 10 udhaar", "शर्मा जी के 10 उधार", "Sharma uncle ko 10 diye"):
        assert sharma.say(form).cards[0].customer_id == rakesh


@pytest.mark.parametrize(
    ("answer", "chosen"),
    [
        ("doodh wale", "Rakesh Sharma"),
        ("Station wale", "Rakesh Sharma"),
        ("Sunita", "Sunita Sharma"),
    ],
)
def test_a_descriptor_word_picks_the_customer(
    sharma: Turns, world: World, answer: str, chosen: str
) -> None:
    _history(sharma, world)
    assert sharma.say("Sharma ji ke 50 udhaar").status == "clarify"
    assert sharma.say(answer).status == "ok"
    rows = [r for r in sharma.entries() if r.raw_text == "Sharma ji ke 50 udhaar"]
    assert [r.customer_id for r in rows] == [world.customer("sharma", chosen)]


def test_a_later_confirmation_for_sunita_reassigns_the_alias(sharma: Turns, world: World) -> None:
    rakesh = world.customer("sharma", "Rakesh Sharma")
    sunita = world.customer("sharma", "Sunita Sharma")
    assert sharma.say("Sharma ji ke 50 udhaar").status == "clarify"
    # Meanwhile the key is remembered for Rakesh (a manual alias, or another device)...
    with sharma.session() as db:
        aliases.remember(db, rakesh, "Sharma ji", AliasSource.MANUAL)
        db.commit()
    # ...and the pending question is answered with Sunita: the latest confirmation wins.
    assert sharma.say("Gali No. 3 wali").status == "ok"
    assert alias_rows(sharma) == [("sarma", sunita, "Sharma ji", AliasSource.CLARIFICATION)]
    assert sharma.say("Sharma ji 70").cards[0].customer_id == sunita


def test_removing_the_alias_brings_the_question_back(sharma: Turns, world: World) -> None:
    sharma.say("Sharma ji ke 50 udhaar")
    sharma.say("1")
    with sharma.session() as db:
        [alias] = aliases.for_customer(db, world.customer("sharma", "Rakesh Sharma"))
        aliases.forget(db, alias.customer_id, alias.id)
        db.commit()
    assert sharma.say("Sharma ji 100").status == "clarify"


def test_a_cancelled_question_remembers_nothing(sharma: Turns) -> None:
    sharma.say(MULTI)
    assert sharma.say("nahi").status == "ok"
    assert alias_rows(sharma) == []


def test_a_new_entry_naming_an_option_is_never_taken_as_the_answer(
    sharma: Turns, world: World
) -> None:
    """Regression: "which one?" listing Anil Verma, then "Verma ji ke 100 udhaar" must be
    a new message, not a pick that would attach the first entry to Verma."""
    with sharma.session() as db:
        db.add(Customer(name="Anil Varma", area="Model Town"))  # a second Verma
        db.commit()
    assert sharma.say("Verma ji ke 450 udhaar").status == "clarify"
    reply = sharma.say("Anil Verma ji ke 100 udhaar")
    dropped = messages.message(messages.QUESTION_DROPPED, Language.HINGLISH)
    assert reply.reply_text.startswith(dropped)
    assert [r.amount_paise for r in sharma.entries()] == []  # still ambiguous: asked again


# ------------------------------------------------------- acceptance 3 and 4


@pytest.mark.parametrize("text", ["Zubair ji ke 100 udhaar", "Mahesh ji ko 100 diye"])
def test_an_unknown_name_never_attaches(sharma: Turns, text: str) -> None:
    reply = sharma.say(text)
    assert reply.status == "clarify"
    assert "Naya customer banayein?" in reply.reply_text
    assert sharma.entries() == []


def test_a_near_name_is_asked_about_never_attached(patil: Turns, world: World) -> None:
    reply = patil.say("Ramesh ji ke 100 udhaar")  # one letter from Rajesh
    assert reply.status == "clarify"
    assert "Rajesh Gupta" in reply.reply_text
    assert patil.entries() == []
    # "nahi": nobody listed is meant, so it offers a new customer (it asked "which" first).
    offer = patil.say("nahi")
    assert offer.status == "clarify"
    assert offer.reply_text == messages.message(
        messages.ASK_NEW_CUSTOMER, Language.MARATHI, name="Ramesh"
    )
    assert patil.say("हो").status == "ok"
    [row] = patil.entries()
    assert row.customer_id != world.customer("patil", "Rajesh Gupta")
    [created] = customers_named(patil, "Ramesh")
    assert row.customer_id == created.id


def test_a_name_that_exists_only_in_the_other_shop_is_unknown(
    sharma: Turns, patil: Turns, world: World
) -> None:
    reply = sharma.say("Sunil Verma ke 100 udhaar")  # Sunil Verma is Patil Kirana's
    assert reply.status == "clarify"
    assert reply.reply_text == messages.message(
        messages.ASK_NEW_CUSTOMER, Language.HINGLISH, name="Sunil Verma"
    )
    assert all_entries(world.factory) == []


def test_aliases_are_invisible_across_shops(sharma: Turns, patil: Turns, world: World) -> None:
    with sharma.session() as db:
        aliases.remember(
            db, world.customer("sharma", "Rakesh Sharma"), "Pappu ji", AliasSource.MANUAL
        )
        db.commit()
    assert sharma.say("Pappu ji ke 100 udhaar").cards[0].customer_id == world.customer(
        "sharma", "Rakesh Sharma"
    )
    reply = patil.say("Pappu ji ke 100 udhaar")
    assert reply.status == "clarify"  # unknown in Patil Kirana: "Naya customer banayein?"
    assert patil.entries() == []
    with patil.session() as db:
        assert aliases.alias_rows(db) == []


# ------------------------------------------------------------ new customer


def test_haan_creates_the_customer_and_saves_under_the_original_turn(
    sharma: Turns, world: World
) -> None:
    first = sharma.say("Zubair ji ke 100 udhaar, kal denge")
    assert first.status == "clarify"
    assert first.reply_text == messages.message(
        messages.ASK_NEW_CUSTOMER, Language.HINGLISH, name="Zubair"
    )
    second = sharma.say("haan")
    assert second.status == "ok", second.reply_text
    assert second.turn_id == first.turn_id
    [customer] = customers_named(sharma, "Zubair")
    assert customer.whatsapp_number is None  # "number can be added later"
    assert customer.area is None
    [row] = sharma.entries()
    assert (row.customer_id, row.amount_paise, row.turn_id) == (customer.id, 10_000, first.turn_id)
    assert row.raw_text == "Zubair ji ke 100 udhaar, kal denge"
    assert [c.type for c in second.cards] == ["customer_created", "entry_saved"]
    assert second.cards[0].customer_id == customer.id
    assert second.reply_text.startswith("Zubair: naya customer bana diya.")
    assert alias_rows(sharma) == [("jubair", customer.id, "Zubair ji", AliasSource.CLARIFICATION)]
    # Next time the name is simply known.
    assert sharma.say("Zubair ji ne 50 wapas diye").status == "ok"


def test_nahi_saves_nothing_and_creates_nobody(sharma: Turns) -> None:
    assert sharma.say("Zubair ji ke 100 udhaar").status == "clarify"
    reply = sharma.say("nahi")
    assert reply.reply_text == messages.message(messages.CANCELLED, Language.HINGLISH)
    assert sharma.entries() == []
    assert customers_named(sharma, "Zubair") == []
    assert alias_rows(sharma) == []


def test_a_new_name_keeps_its_script(patil: Turns) -> None:
    assert patil.say("महेश काकांचे 100 उधार").status == "clarify"
    assert patil.say("हो").status == "ok"
    [customer] = customers_named(patil, "महेश")
    assert customer.whatsapp_number is None
    # The Roman spelling of the same name now finds the Devanagari customer.
    assert patil.say("Mahesh ji ke 50 udhaar").cards[0].customer_id == customer.id


def test_the_same_new_name_twice_in_a_turn_is_asked_once(sharma: Turns) -> None:
    assert sharma.say("Zubair ji 100, Zubair ji ne 50 wapas diye").status == "clarify"
    assert sharma.say("haan").status == "ok"
    [customer] = customers_named(sharma, "Zubair")
    assert {r.customer_id for r in sharma.entries()} == {customer.id}
    assert len(sharma.entries()) == 2


def test_which_one_is_asked_before_any_new_customer(sharma: Turns, world: World) -> None:
    first = sharma.say("Zubair ji 100, Sharma ji 50")
    assert "Kaun se Sharma ji?" in first.reply_text  # ambiguity first
    second = sharma.say("Sunita")
    assert "Naya customer banayein?" in second.reply_text  # then the new name
    assert sharma.say("haan").status == "ok"
    rows = sharma.entries()
    assert rows[1].customer_id == world.customer("sharma", "Sunita Sharma")


def test_a_failure_while_saving_creates_no_customer(
    sharma: Turns, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_args: object, **_kwargs: object) -> None:
        raise ledger.InvalidEntryError("boom")

    sharma.say("Zubair ji ke 100 udhaar")
    monkeypatch.setattr(ledger, "record_udhaar", boom)
    assert sharma.say("haan").status == "error"
    assert customers_named(sharma, "Zubair") == []
    assert alias_rows(sharma) == []


# ------------------------------------------------------------- add_customer


@pytest.mark.parametrize(
    ("shop", "text", "name", "area", "number"),
    [
        ("sharma", "naya customer Ramesh jodo", "Ramesh", None, None),
        (
            "sharma",
            "Naya customer Ramesh Yadav, Station Road, number 98765 43210",
            "Ramesh Yadav",
            "Station Road",
            "+919876543210",
        ),
        (
            "patil",
            "नवीन ग्राहक रमेश यादव, स्टेशन रोड, नंबर 9876543210",
            "रमेश यादव",
            "स्टेशन रोड",
            "+919876543210",
        ),
        (
            "sharma",
            "નવો ગ્રાહક રમેશ યાદવ, સ્ટેશન રોડ, નંબર +91 98765 43210",
            "રમેશ યાદવ",
            "સ્ટેશન રોડ",
            "+919876543210",
        ),
    ],
)
def test_add_customer_creates_it(
    world: World,
    turn_engine: TurnEngine,
    shop: str,
    text: str,
    name: str,
    area: str | None,
    number: str | None,
) -> None:
    turns = Turns(world, turn_engine, shop)
    reply = turns.say(text)
    assert reply.status == "ok", reply.reply_text
    [customer] = customers_named(turns, name)
    assert (customer.area, customer.whatsapp_number) == (area, number)
    [card] = reply.cards
    assert card.type == "customer_created"
    assert card.customer_id == customer.id
    assert card.has_whatsapp is (number is not None)
    assert turns.entries() == []  # creating a customer writes no ledger row
    if number:
        assert "*******3210" in reply.reply_text  # the reply shows the number masked
        assert number not in reply.reply_text


def test_add_customer_with_an_invalid_number_asks_for_it(sharma: Turns) -> None:
    first = sharma.say("Naya customer Ramesh, number 12345")
    assert first.status == "clarify"
    assert first.reply_text == messages.message(messages.ASK_CUSTOMER_NUMBER, Language.HINGLISH)
    assert customers_named(sharma, "Ramesh") == []
    again = sharma.say("555")  # still not valid: asked again
    assert again.status == "clarify"
    assert sharma.say("98765 43210").status == "ok"
    [customer] = customers_named(sharma, "Ramesh")
    assert customer.whatsapp_number == "+919876543210"


def test_add_customer_bina_number_creates_it_without_one(sharma: Turns) -> None:
    sharma.say("Naya customer Ramesh, number 12345")
    assert sharma.say("bina number").status == "ok"
    [customer] = customers_named(sharma, "Ramesh")
    assert customer.whatsapp_number is None


def test_add_customer_guards_an_existing_name(sharma: Turns) -> None:
    first = sharma.say("naya customer Anil Verma")
    assert first.status == "clarify"
    assert first.reply_text == messages.message(
        messages.ASK_DUPLICATE_CUSTOMER,
        Language.HINGLISH,
        existing="Anil Verma (Subhash Nagar)",
        name="Anil Verma",
    )
    assert sharma.say("nahi").status == "ok"
    assert len(customers_named(sharma, "Anil Verma")) == 1
    sharma.say("naya customer Anil Verma")
    assert sharma.say("haan").status == "ok"
    assert len(customers_named(sharma, "Anil Verma")) == 2


def test_add_customer_refuses_a_number_already_used(sharma: Turns) -> None:
    sharma.say("Naya customer Ramesh, number 9876543210")
    reply = sharma.say("Naya customer Suresh, number 98765 43210")
    assert reply.reply_text == messages.message(
        messages.NUMBER_TAKEN, Language.HINGLISH, name="Ramesh"
    )
    assert customers_named(sharma, "Suresh") == []


def test_add_customer_without_a_name_says_so(sharma: Turns) -> None:
    reply = sharma.say("naya customer jodo")
    assert reply.reply_text == messages.message(messages.ADD_CUSTOMER_NO_NAME, Language.HINGLISH)


def test_add_customer_logs_are_masked(sharma: Turns, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        assert sharma.say(
            "Naya customer Ramesh Yadav, Station Road, number 98765 43210"
        ).status == ("ok")
    assert "9876543210" not in caplog.text
    assert "98765" not in caplog.text
    assert "*******3210" in caplog.text
    assert "Ramesh" not in caplog.text
    assert "Yadav" not in caplog.text


def test_resolution_logs_carry_no_names(sharma: Turns, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        sharma.say("Verma ji ke 100 udhaar")
    assert "resolved: kind=match rule=exact_word" in caplog.text
    assert "Verma" not in caplog.text


def test_add_customer_is_scoped_to_the_shop(
    sharma: Turns, patil: Turns, db_factory: sessionmaker[Session]
) -> None:
    sharma.say("naya customer Ramesh jodo")
    with unscoped_session(db_factory) as db:
        [customer] = db.scalars(select(Customer).where(Customer.name == "Ramesh")).all()
        shop = customer.shop_id
    assert shop == sharma.world.shops["sharma"]
    assert patil.say("Ramesh ji ke 100 udhaar").status == "clarify"  # not visible there
