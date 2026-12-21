"""F1.7: Kubo says dates, times, codes, file names and Hinglish like a person."""

from datetime import date

import pytest

from contextos.voice.normalise import (
    is_hinglish,
    normalise,
    number_words,
    ordinal_words,
    speakable_filename,
    split_sentences,
    to_devanagari,
    year_words,
)

TODAY = date(2026, 12, 1)


def say(text: str, **kw) -> str:
    return normalise(text, today=TODAY, **kw)


# -- the table in docs/prd/F1-voice.md ---------------------------------------------

@pytest.mark.parametrize("written, spoken", [
    ("Sat, Dec 5, 2026", "Saturday, the fifth of December"),
    ("due in 5 days, 23:59", "due in five days, by the end of the day"),
    ("BCS403, DBMS", "B C S four zero three, D B M S"),
    ("Module3_final(2).pdf", "Module three final"),
    ("2/3 done", "two of three done"),
])
def test_prd_table(written, spoken):
    assert say(written) == spoken


def test_vs_code_is_an_app_not_versus():
    assert say("Opening VS Code!") == "Opening V S Code!"
    assert say("India vs Australia") == "India versus Australia"


def test_hinglish_goes_to_devanagari_for_a_hindi_voice():
    assert say("Haan, ho gaya!") == "Haan, ho gaya!"  # a code-mixing voice reads it as is
    assert say("Haan, ho gaya!", hindi=True) == "हाँ, हो गया!"
    assert say("DBMS ke notes khol diye.", hindi=True) == "D B M S के notes खोल दिए."


# -- numbers ------------------------------------------------------------------------

@pytest.mark.parametrize("n, words", [
    (0, "zero"), (7, "seven"), (19, "nineteen"), (20, "twenty"), (45, "forty five"),
    (100, "one hundred"), (105, "one hundred and five"), (999, "nine hundred and ninety nine"),
    (1000, "one thousand"), (1005, "one thousand and five"),
    (1200, "one thousand two hundred"), (10000, "ten thousand"),
    (150000, "one lakh fifty thousand"), (2500000, "twenty five lakh"),
    (10000000, "one crore"),
])
def test_number_words(n, words):
    assert number_words(n) == words


@pytest.mark.parametrize("n, words", [
    (1, "first"), (2, "second"), (3, "third"), (5, "fifth"), (12, "twelfth"),
    (20, "twentieth"), (21, "twenty first"), (31, "thirty first"), (100, "one hundredth"),
])
def test_ordinals(n, words):
    assert ordinal_words(n) == words


@pytest.mark.parametrize("y, words", [
    (2026, "twenty twenty six"), (2005, "two thousand and five"), (2000, "two thousand"),
    (1999, "nineteen ninety nine"), (1905, "nineteen oh five"), (1900, "nineteen hundred"),
])
def test_years(y, words):
    assert year_words(y) == words


def test_numbers_in_text():
    assert say("You have 3 tasks and 12 files.") == "You have three tasks and twelve files."
    assert say("10,000 files") == "ten thousand files"
    assert say("Roll number 2101234567") == \
        "Roll number two one zero one two three four five six seven"
    assert say("Agent 007") == "Agent zero zero seven"
    assert say("Score: 3.5 out of 5") == "Score: three point five out of five"
    assert say("the 3rd question") == "the third question"
    assert say("80% done") == "eighty percent done"
    assert say("Fee: ₹1,500") == "Fee: one thousand five hundred rupees"
    assert say("Rs. 10.50 left") == "ten rupees and fifty paise left"
    assert say("Q3 and Q4") == "question three and question four"


# -- dates --------------------------------------------------------------------------------

@pytest.mark.parametrize("written, spoken", [
    ("Dec 5", "the fifth of December"),
    ("December 5th", "the fifth of December"),
    ("5 Dec 2026", "the fifth of December"),
    ("5th of December", "the fifth of December"),
    ("Saturday 5 December", "Saturday, the fifth of December"),
    ("2026-12-05", "the fifth of December"),
    ("05/12/2026", "the fifth of December"),
    ("due 5/12", "due the fifth of December"),
    ("Jan 10, 2027", "the tenth of January"),  # within the coming months: no year
    ("Mar 3, 2025", "the third of March twenty twenty five"),  # long ago: with the year
    ("Dec 5, 2028", "the fifth of December twenty twenty eight"),
])
def test_dates(written, spoken):
    assert say(written) == spoken


def test_month_first_dates_when_asked():
    assert say("12/05/2026", date_order="MDY") == "the fifth of December"


def test_things_that_only_look_like_dates():
    assert say("you may 5 times") == "you may five times"  # "may" the verb
    assert say("Feb 30") == "Feb thirty"  # no such day: read as written
    assert say("version 1.2.30") == "version one point two point three zero" or \
        "twenty thirty" not in say("version 1.2.30")


# -- times ----------------------------------------------------------------------------------

@pytest.mark.parametrize("written, spoken", [
    ("at 10:30", "at ten thirty"),
    ("at 9:00", "at nine o'clock"),
    ("at 14:00", "at two p m"),
    ("at 09:30", "at nine thirty a m"),
    ("at 9 PM", "at nine p m"),
    ("by 9pm", "by nine p m"),
    ("at 10.30 am", "at ten thirty a m"),
    ("at 11:59 PM", "by the end of the day"),
    ("submit by 23:59", "submit by the end of the day"),
    ("at 00:00", "at midnight"),
    ("at 12:00", "at noon"),
    ("at 7:05", "at seven oh five"),
])
def test_times(written, spoken):
    assert say(written) == spoken


# -- codes and acronyms -----------------------------------------------------------------------

@pytest.mark.parametrize("written, spoken", [
    ("BCS403", "B C S four zero three"),
    ("21CS42", "two one C S four two"),
    ("CS101A", "C S one zero one ay"),
    ("DAA", "D ay ay"),
    ("OS and CN", "O S and C N"),
    ("PDFs", "P D F's"),
    ("DBMS's", "D B M S's"),
    ("GATE exam", "gate exam"),
    ("OK, done", "okay, done"),
    ("NOTE: this is URGENT", "note: this is urgent"),
    ("UNESCO", "Unesco"),
    ("HTTPS", "H T T P S"),
    ("Unit5 notes", "Unit five notes"),
    ("MP3 file", "M P three file"),
])
def test_codes_and_acronyms(written, spoken):
    assert say(written) == spoken


# -- file names ------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, spoken", [
    ("Module3_final(2)", "Module 3 final"),
    ("Copy of Lab_Manual", "Lab Manual"),
    ("DBMSNotes-Unit2", "DBMS Notes Unit 2"),
    ("assignment_v2", "assignment version 2"),
    ("BCS403_Assignment-1", "BCS403 Assignment 1"),
    ("OS & CN syllabus", "OS and CN syllabus"),
])
def test_speakable_filename(name, spoken):
    assert speakable_filename(name) == spoken


def test_files_in_a_sentence():
    assert say("Opened Module3_final(2).pdf for you.") == "Opened Module three final for you."
    assert say("BCS403_Assignment-1.docx is due") == \
        "B C S four zero three Assignment one is due"


# -- clean-up, abbreviations, pronunciations ------------------------------------------------------

def test_markdown_links_and_emoji_are_not_read():
    assert say("**Done!** See https://example.com 🎉") == "Done! See"
    assert say("- first\n- second") == "first. second"


def test_abbreviations():
    assert say("Dr. Sharma, e.g. on Mon") == "Doctor Sharma, for example on Mon"
    assert say("5 mins") == "five minutes"
    assert say("1 hr") == "one hour"
    assert say("Semester 3/DBMS/Notes") == "Semester three, D B M S, Notes"
    assert say("lab & theory") == "lab and theory"


def test_the_students_pronunciations_win():
    words = {"Kubo": "Koobo", "Dr. Iyer": "Doctor Eye-er"}
    assert say("Kubo asked Dr. Iyer", pronunciations=words) == "Koobo asked Doctor Eye-er"


# -- Hinglish -------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, hinglish", [
    ("Haan, ho gaya!", True),
    ("DBMS ke notes kholo", True),
    ("BCS403 ka assignment kab due hai", True),
    ("Main notes kholo", True),
    ("Thank you, yaar!", True),
    ("open spotify", False),
    ("is it due today?", False),
    ("the band is here", False),
    ("Jo said hi", False),
    ("a mile away", False),
])
def test_is_hinglish(text, hinglish):
    assert is_hinglish(text) is hinglish


def test_hi_in_the_middle_is_hindi():
    """"Tumhara hi wait tha": "only", not a hello."""
    assert to_devanagari("Bas, tumhara hi wait tha.") == "बस, तुम्हारा ही wait था."
    assert to_devanagari("Hi! Kya haal hai?") == "Hi! क्या हाल है?"


def test_kubo_says_its_own_name_koo_bo():
    """English voices read "Kubo" as "Kyoo-bo"."""
    assert say("I'm Kubo!") == "I'm Koobo!"
    assert to_devanagari("Main Kubo hoon") == "मैं कूबो हूँ"


def test_to_devanagari_leaves_english_alone():
    assert to_devanagari("YouTube pe lofi chalao") == "YouTube पे lofi चलाओ"
    assert to_devanagari("Arre, file nahi mili") == "अरे, file नहीं मिली"


# -- sentences ------------------------------------------------------------------------------------

def test_split_sentences():
    assert split_sentences("Done. Opened it! Anything else?") == [
        "Done.", "Opened it!", "Anything else?"]


def test_a_long_first_sentence_is_cut_so_kubo_starts_sooner():
    text = ("You have three assignments due this week, the first one is Database Management "
            "Systems on Saturday. That is all.")
    first, *rest = split_sentences(text)
    assert first == "You have three assignments due this week,"
    assert rest[0].startswith("the first one")
    assert rest[-1] == "That is all."
