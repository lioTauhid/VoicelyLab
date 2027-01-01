"""Free and Pro: what each opens, and that nothing on the computer is lost in between."""

import json

import pytest
import soundfile as sf
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QLabel

from kontholab import audio, catalog, downloads, paths, voices
from kontholab.plan import ABOUT_PRO, FREE, GUEST, PRO, PRO_PACKAGES, UPGRADE, plan_of
from kontholab.ui import offer as offer_screen

NATIVE_VM = "6ae863d87b0edbe5a14574d7"
VOICELY_LAB = "6b375711c4f491fb114a78c2"
AI_COMBO_PACK = "69fcd6b12ff70aa2070b10c5"


@pytest.fixture
def open_window(app, stand_ins):
    """Gives a function that opens the main window on a plan."""
    from kontholab.ui.window import Window

    opened = []

    def open_window(plan):
        opened.append(Window(plan))
        opened[-1].show()
        return opened[-1]

    yield open_window
    for window in opened:
        window.close()


@pytest.fixture
def save_voices(speech):
    """Voices from earlier, the first one the oldest."""
    reference = audio.prepare_reference(speech(6), audio.RATE)
    return lambda *names: [voices.create(name, "words", reference) for name in names]


@pytest.fixture
def clip(tmp_path, speech):
    path = tmp_path / "clip.wav"
    sf.write(path, speech(6), audio.RATE)
    return path


def record(window, until, clip, name="Mine"):
    """Add a voice the way a user does, up to the last click. Returns whether the window let it."""
    window.go("new")
    if window._stack.currentWidget() is not window.new_voice:
        return False
    window.new_voice.add_file(clip)
    until(lambda: window.library.draft.transcript)
    window.new_voice.name.setText(name)
    window.new_voice.allowed.click()
    window.new_voice.save.click()
    return window.library.draft is None


def own(window):
    return [voice.name for voice in window.library.voices]


def locked(window):
    return {voice.name for voice in window.library.voices if window.library.is_locked(voice)}


# ----- which plan it is -----


def test_only_these_packages_have_pro():
    assert PRO_PACKAGES == (VOICELY_LAB, AI_COMBO_PACK)


@pytest.mark.parametrize("pro", [VOICELY_LAB, AI_COMBO_PACK])
def test_an_account_with_either_package_is_on_pro(pro):
    other = {"id": NATIVE_VM, "name": "Native VM"}
    for package in ({"id": pro}, {"_id": pro, "name": "A package"}, pro):
        for answer in ([package], [other, package], {"packages": [package]}, {"data": [other, package]}):
            assert plan_of(answer) == PRO, answer


@pytest.mark.parametrize(
    "answer",
    [[], [{"id": NATIVE_VM}], [NATIVE_VM], {}, {"packages": None}, {"message": VOICELY_LAB}, None, 5]
    + [VOICELY_LAB, AI_COMBO_PACK]
    + [[None, 5, [VOICELY_LAB], {"name": AI_COMBO_PACK}, {"id": None}, {"id": VOICELY_LAB.upper()}]],
)
def test_anything_else_is_free(answer):
    assert plan_of(answer) == FREE


def test_what_the_plans_open():
    every = [model.id for model in catalog.MODELS]
    assert (
        [name for name in every if FREE.opens(name)] == ["omnivoice"] == [name for name in every if GUEST.opens(name)]
    )
    assert all(map(PRO.opens, every)) and PRO.voices is None and FREE.voices == GUEST.voices == 1


# ----- the models -----


@pytest.mark.parametrize("plan", [FREE, GUEST])
def test_free_speaks_with_omnivoice_as_often_as_wanted(open_window, save_voices, until, plan):
    save_voices("Mine")
    window = open_window(plan)
    clone = window.clone
    for text in ("আজ সকালে বৃষ্টি হচ্ছিল।", "It was raining this morning."):
        clone.text.setPlainText(text)
        assert [model.id for model in clone.plan()[0]] == ["omnivoice"]
    for count in range(1, 5):
        clone.generate.click()
        until(lambda: not clone.runner.busy)
        assert len(clone.samples.cards) == count and list(clone.samples.cards[0].rows) == ["omnivoice"]
        assert clone.samples.cards[0].run.results


def test_every_model_speaks_on_pro(open_window, save_voices):
    save_voices("Mine")
    window = open_window(PRO)
    window.clone.text.setPlainText("It was raining this morning.")
    assert len(window.clone.plan()[0]) == len([model for model in catalog.offered() if model.speaks("en")]) > 5
    assert not any(row.download.isVisibleTo(row) for row in window.clone.models.rows.values())


def test_a_locked_model_offers_pro_and_downloads_nothing(open_window, save_voices, monkeypatch, until):
    fetched = []
    monkeypatch.setattr(downloads, "missing", lambda files, root: list(files))
    monkeypatch.setattr(downloads, "left", lambda files, root: sum(file.size for file in files))
    monkeypatch.setattr(downloads, "download", lambda files, *_: fetched.append({file.folder for file in files}))
    save_voices("Mine")
    window = open_window(FREE)
    rows, lines = window.clone.models.rows, window.models.lines
    for button in (rows["chatterbox-bn"].download, lines["chatterbox-bn"].download, lines["pocket"].download):
        assert "needs Pro" in button.accessibleName() and "Pro" in button.text() and button.icon_name == "lock"
        button.click()
        assert window.offer.isVisible() and "needs Pro" in window.offer.title.text()
        window.offer.reject()
    assert not any(package.state for package in window._store.packages.values()) and fetched == []
    assert "GB" in rows["omnivoice"].download.text()
    rows["omnivoice"].download.click()
    until(lambda: fetched)
    assert "omnivoice" in fetched[0]


def test_a_locked_model_that_is_here_can_still_be_deleted(open_window, save_voices):
    save_voices("Mine")
    window = open_window(FREE)
    row, line = window.clone.models.rows["chatterbox-bn"], window.models.lines["chatterbox-bn"]
    assert not row.tick.isVisibleTo(row) and not row.usable
    assert line.delete.isVisibleTo(line) and line.download.isVisibleTo(line)
    window.set_plan(PRO)
    assert row.tick.isVisibleTo(row) and row.tick.isChecked() and not line.download.isVisibleTo(line)


def test_a_sample_is_not_tried_again_with_what_got_locked(open_window, save_voices, until):
    save_voices("First", "Second")
    window = open_window(PRO)
    clone = window.clone
    clone.generate.click()
    until(lambda: not clone.runner.busy)
    card = clone.samples.cards[0]
    window.set_plan(FREE)
    card.rows["chatterbox-bn"].again.click()
    assert window.offer.isVisible() and "Chatterbox Bangla" in window.offer.title.text() and not clone.runner.busy
    window.offer.reject()
    card.rows["omnivoice"].again.click()  # made with the second voice
    assert window.offer.isVisible() and "Second" in window.offer.title.text() and not clone.runner.busy


# ----- the voices -----


def test_free_keeps_one_voice_of_the_users_own(open_window, until, clip):
    window = open_window(FREE)
    assert record(window, until, clip) and own(window) == ["Mine"] and not window.offer.isVisible()
    new = next(action for action in window.actions() if action.shortcut() == QKeySequence("Ctrl+N"))
    ways = (
        window.sidebar.screens["new"].click,
        window.clone.stage.new.emit,
        window.voices.new.emit,
        new.trigger,
    )
    for ask in ways:
        ask()
        assert window.offer.isVisible() and window.offer.title.text() == "More voices need Pro"
        assert window._stack.currentWidget() is window.clone
        window.offer.reject()
    assert window.sidebar.screens["new"].note == "Pro"
    window.library.delete(window.library.voice)
    assert window.sidebar.screens["new"].note == ""
    assert record(window, until, clip, "Another") and own(window) == ["Another"]


def test_pro_keeps_as_many_as_wanted(open_window, until, clip):
    window = open_window(PRO)
    for count in range(1, 4):
        assert record(window, until, clip, f"Voice {count}")
    assert own(window) == ["Voice 3", "Voice 2", "Voice 1"] and not locked(window)


def test_the_voice_that_comes_with_the_app_does_not_count(open_window, until, clip):
    window = open_window(FREE)
    window.new_voice.built_in.click()
    (built_in,) = window.library.voices
    assert built_in.built_in and json.loads((built_in.folder / "voice.json").read_text())["built_in"]
    assert record(window, until, clip) and not locked(window)
    again = open_window(FREE)  # it still knows at the next start
    assert own(again) == ["Mine", "Built-in voice"] and not locked(again) and not again.library.has_room


def test_a_voice_that_waits_to_be_saved_is_not_lost(open_window, save_voices, until, clip):
    save_voices("Mine")
    window = open_window(PRO)
    window.go("new")
    window.new_voice.add_file(clip)
    until(lambda: window.library.draft.transcript)
    window.new_voice.allowed.click()
    window.set_plan(FREE)
    window.new_voice.save.click()
    assert window.offer.isVisible() and window.library.draft and own(window) == ["Mine"]
    window.offer.reject()
    window.go("clone")
    window.go("new")
    assert window._stack.currentWidget() is window.new_voice and not window.offer.isVisible()
    window.set_plan(PRO)
    window.new_voice.save.click()
    assert len(own(window)) == 2


def test_going_back_to_free_locks_voices_and_deletes_none(open_window, save_voices):
    first, second, third = save_voices("First", "Second", "Third")
    window = open_window(PRO)
    assert window.library.voice.name == "Third" and not locked(window)
    window.set_plan(FREE)
    assert locked(window) == {"Second", "Third"} and window.library.voice.name == "First"
    assert window.clone.stage.name.text() == "First"
    row = window.sidebar.rows[third.id]
    assert row.note == "Pro" and row.accessibleName() == "Third, needs Pro"
    row.click()
    assert window.offer.isVisible() and "First" in window.offer.words.text() and window.library.voice.name == "First"
    window.offer.reject()
    window.go("voices")
    cards = window.voices.cards
    assert [cards[voice.id].use.text() for voice in (first, second, third)] == ["Use", "Pro", "Pro"]
    cards[second.id].use.click()
    assert window.offer.isVisible() and window._stack.currentWidget() is window.voices
    assert all(voice.original.is_file() for voice in (first, second, third))

    window.library.delete(window.library.voice)
    assert locked(window) == {"Third"} and window.library.voice.name == "Second"
    window.set_plan(PRO)
    assert not locked(window) and not window.offer.isVisible() and cards[third.id].use.text() == "Use"
    row.click()
    assert window.library.voice.name == "Third"


def test_a_locked_voice_is_not_chosen_at_the_next_start(open_window, save_voices):
    save_voices("First", "Second")
    before = open_window(PRO)
    before.library.choose(before.library.voices[0])
    before.close()
    assert open_window(FREE).library.voice.name == "First"


def test_voices_from_before_there_were_plans_are_the_users_own(save_voices):
    (voice,) = save_voices("Old")
    file = paths.voices_dir() / voice.id / "voice.json"
    data = json.loads(file.read_text())
    for name in ("built_in", "clean", "used"):
        del data[name]
    file.write_text(json.dumps(data))
    (again,) = voices.load_all()
    assert (again.built_in, again.clean, again.used) == (False, False, 0.0)


# ----- the offer -----


def test_the_offer_fits_who_gets_it(open_window, save_voices, monkeypatch, app):
    pages, asked, entered = [], [], []
    monkeypatch.setattr(offer_screen.QDesktopServices, "openUrl", lambda url: pages.append(url.toString()))
    save_voices("Mine")
    window = open_window(FREE)
    who, offer = window.sidebar.account, window.offer
    who.check.connect(lambda: asked.append(True))
    who.sign_in.connect(entered.append)
    who.get_pro.emit()
    assert offer.words.text() == ABOUT_PRO and offer.get.isVisible() and not offer.enter.isVisible()
    offer.get.click()
    assert pages == [UPGRADE] and offer.isVisible() and "press Check again" in offer.news.text()
    offer.again.click()
    assert asked and offer.isVisible()
    offer.close_it.click()
    window.set_plan(GUEST)
    window.go("new")
    assert offer.enter.isVisible() and not offer.get.isVisible() and not offer.again.isVisible()
    assert offer.account_first.isVisible() and not offer.news.isVisible()
    offer.register.click()
    assert entered == ["Create an account"] and not offer.isVisible()


def test_nothing_is_cut_off_in_the_offer(open_window, save_voices, app):
    save_voices("A name that somebody made much longer than anyone would need to", "Second")
    window = open_window(FREE)
    window.library.choose(window.library.voices[0])
    for news in (
        "",
        "The account service could not be reached. Check your internet connection and try again. " * 2,
        "",
    ):
        window.offer.say(news)
        for _ in range(5):
            app.processEvents()
        for words in window.offer.findChildren(QLabel):
            assert not words.isVisible() or words.height() >= words.heightForWidth(words.width()), words.text()
    assert window.offer.height() < 320  # it shrinks again
