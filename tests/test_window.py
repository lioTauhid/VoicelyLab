"""The whole window, driven like a user would, with a humming stand-in for the models."""

import time
from types import SimpleNamespace

import numpy as np
import pytest
import soundfile as sf
from PySide6.QtCore import QMimeData, QPoint, QPointF, QProcess, QRect, Qt, QUrl
from PySide6.QtGui import QDropEvent, QFontMetricsF, QPainterPath, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QScrollArea

from kontholab import audio, catalog, downloads, paths, results, voices
from kontholab.ui.samples import SampleRow


@pytest.fixture
def window(app, monkeypatch):
    from kontholab.ui import processes
    from kontholab.ui.window import Window

    start = processes._start
    stand_ins = {"kontholab.worker": "tests.fake_worker", "kontholab.listen": "tests.fake_listen"}

    def start_stand_in(parent, module, *arguments, log):
        return start(parent, stand_ins[module], *arguments, log=log)

    monkeypatch.setattr(processes, "_start", start_stand_in)
    monkeypatch.setattr(downloads, "missing", lambda files, root: [])
    window = Window()
    window.show()
    yield window
    window.close()


@pytest.fixture
def clip(tmp_path, speech):
    path = tmp_path / "ভাইয়ের গলা.wav"
    sf.write(path, speech(6), audio.RATE)
    return path


@pytest.fixture
def noisy_clip(tmp_path, speech):
    path = tmp_path / "noisy.wav"
    sf.write(path, speech(6, noise=0.01), audio.RATE)
    return path


@pytest.fixture
def add(window, until):
    """Add a voice from a file, the way a user does: choose, look it over, allow, save."""

    def add(path, wait=True):
        window.go("new")
        window.new_voice.add_file(path)
        if wait:
            until(lambda: window.library.draft.transcript)
        window.new_voice.allowed.click()
        window.new_voice.save.click()
        return window.library.voice

    return add


def rows_of(window):
    return window.clone.samples.cards[0].rows


def tick_only(window, *models):
    for name, row in window.clone.models.rows.items():
        row.tick.setChecked(name in models)


def seen(widget, area):
    view = area.viewport()
    return view.rect().contains(widget.mapTo(view, widget.rect().center()))


# ----- the first steps -----


def test_first_steps_are_explained(window, clip, add):
    screen = window.new_voice
    assert screen.isVisible() and screen.title.text() == "Add your voice" and not window.clone.isVisible()
    assert screen.built_in.isVisible() and not screen._back.isVisible()
    voice = add(clip)
    assert (voice.name, voice.transcript) == ("ভাইয়ের গলা", "এগুলো শোনা কথা")  # filled in by itself
    clone = window.clone
    assert clone.isVisible() and clone.stage.name.text() == "ভাইয়ের গলা" and clone.generate.isEnabled()
    clone.text.setPlainText("  ")
    assert not clone.generate.isEnabled() and "Type something" in clone.hint.text()


def test_the_built_in_voice_is_offered_until_there_is_a_voice(window):
    window.new_voice.built_in.click()
    voice = window.library.voice
    assert window.clone.isVisible() and voice.name == "Built-in voice"
    assert voice.transcript and not voice.warnings and 5 <= voice.seconds <= 15
    window.go("new")
    assert window.new_voice.title.text() == "New voice"
    assert not window.new_voice.built_in.isVisible() and window.new_voice._back.isVisible()


def test_nothing_is_cut_off_in_the_smallest_window(window, noisy_clip, until, add, monkeypatch, on_disk):
    """Every page must be content with the width it gets, beside its scroll bar and in every state."""
    voice = add(noisy_clip, wait=False)
    voice.name = "একটা খুব লম্বা নামের কণ্ঠ যেটা এক লাইনে আঁটে না, আর কোনো ছোট জায়গাতেও না"
    window.library.listed.emit()
    window.resize(window.minimumSize())
    clone = window.clone
    clone.stage.open_words(True)
    clone.models._more.click()

    def wide_enough(area):
        most = area.width() - area.verticalScrollBar().sizeHint().width()
        return area.widget().minimumSizeHint().width() <= most

    def check(state):
        for name in ("clone", "new", "voices", "models", "settings"):
            window.go(name)
            until(lambda: window.width() == window.minimumWidth())
            for area in filter(QScrollArea.isVisible, window._screens[name].findChildren(QScrollArea)):
                assert wide_enough(area), (state, name, area.widget().minimumSizeHint().width(), area.width())

    check("nothing downloaded")
    for state in ("waiting", "downloading"):
        monkeypatch.setattr(window.downloader, "state", lambda item, state=state: state)
        for line in window.models.lines.values():
            line._package.done, line._package.total, line._package._start = 5e8, 9e9, (time.monotonic() - 99, 1e8)
        window.downloader.changed.emit("")
        check(state)
    monkeypatch.setattr(window.downloader, "state", lambda item: "")
    on_disk(*(model.id for model in catalog.MODELS))
    window.downloader.changed.emit("")
    clone.text.setPlainText("Everybody speaks this.")
    clone.generate.click()
    until(lambda: not window.runner.busy)
    check("all there")
    window.library.start_draft(*audio.read_audio(noisy_clip), voice.name)
    window.new_voice.refresh()
    check("a new voice to look over")
    window.new_voice.again.click()
    for language in window.new_voice.language.options.values():
        language.click()
        until(lambda: window.new_voice.script.height() > 100)
        script = window.new_voice.script
        assert script.verticalScrollBar().maximum() == 0  # all of the text is in sight


def test_no_letter_is_cut_off(window, clip, until, add):
    """In no place that shows the user's own words. No others reach as far out of their line as these."""
    from kontholab.ui.widgets import OneLine

    words = "উদ্ভূত অদ্ভুত বন্ধু পৌঁছুন"
    voice = add(clip)
    window.library.rename(voice, words)
    window.library.set_words(voice, f"{words}\n{words}")
    clone = window.clone
    clone.stage.open_words(True)
    clone._refresh()
    tick_only(window, "omnivoice")
    clone.text.setPlainText("\n".join([words] * 5))
    clone.generate.click()
    until(lambda: not window.runner.busy)

    def letters_fit(font, middle, height):
        """Whether they do in a place of this height, with their line around this middle."""
        shape, metrics = QPainterPath(), QFontMetricsF(font)
        shape.addText(0, 0, font, words)
        base = middle + (metrics.ascent() - metrics.descent()) / 2
        top, bottom = base + shape.boundingRect().top(), base + shape.boundingRect().bottom()
        return top >= -0.1 and bottom <= height + 0.1

    def lines(screen):
        window.go(screen)
        shown = window._screens[screen]
        until(lambda: any(line.isVisible() and words in line.text() for line in shown.findChildren(OneLine)))
        return [line for line in shown.findChildren(OneLine) if line.isVisible() and words in line.text()]

    names, cards = lines("clone"), lines("voices")
    assert (len(names), len(cards)) == (3, 1)  # the chosen voice, two lines on the samples, and the voice's card
    for line in names + cards:
        middle = line.contentsRect().top() + line.contentsRect().height() / 2
        assert letters_fit(line.font(), middle, line.height()), line.text()
    window.go("clone")
    for box in (clone.stage.words.box, clone.text):
        for end in (QTextCursor.MoveOperation.Start, QTextCursor.MoveOperation.End):
            box.moveCursor(end)
            middle = box.cursorRect().top() + box.cursorRect().height() / 2
            assert letters_fit(box.font(), middle, box.viewport().height()), (box.accessibleName(), end)


def test_the_keyboard_stays_near_a_button_that_vanishes(window, clip, until, add):
    add(clip)
    tick_only(window, "omnivoice")
    clone = window.clone
    window.activateWindow()
    until(window.isActiveWindow)
    QTest.mouseClick(clone.generate, Qt.MouseButton.LeftButton)
    assert not clone.generate.isVisible()
    assert clone.isAncestorOf(window.focusWidget()) and not isinstance(window.focusWidget(), type(clone.stop))
    until(lambda: not window.runner.busy)
    window.sidebar.screens["models"].click()
    assert window.focusWidget() is window.models


def test_going_from_screen_to_screen(window):
    window.new_voice.built_in.click()
    side = window.sidebar
    for name in ("voices", "models", "settings", "new", "clone"):
        side.screens[name].click()
        assert window._screens[name].isVisible() and side.screens[name].isChecked()
        assert [other for other, row in side.screens.items() if row.isChecked()] == [name]
    (row,) = side.rows.values()
    assert row.isChecked()  # the chosen voice, on the screen that shows it
    side.screens["models"].click()
    assert not row.isChecked()
    row.click()
    assert window.clone.isVisible() and row.isChecked()
    for name in ("speak", "dub", "transcribe"):  # not made yet
        side.screens[name].click()
        assert not side.screens[name].isEnabled() and window.clone.isVisible()


def test_the_window_is_held_by_its_top(window, monkeypatch, until):
    """On a Mac the screens reach up into the title bar, so what no button wants there moves the window."""
    held = []
    window.menuBar().hide()  # a real Mac shows it at the top of the display, not in the window
    until(lambda: window.sidebar.mapTo(window, QPoint()).y() == 0)
    monkeypatch.setattr("kontholab.ui.window.MAC", True)
    monkeypatch.setattr(window, "windowHandle", lambda: SimpleNamespace(startSystemMove=lambda: held.append(1)))

    def press(x, y):
        below = window.childAt(x, y)
        QTest.mousePress(below, Qt.MouseButton.LeftButton, pos=below.mapFrom(window, QPoint(x, y)))
        QTest.mouseRelease(below, Qt.MouseButton.LeftButton, pos=below.mapFrom(window, QPoint(x, y)))
        return bool(held) and held.pop()

    window.new_voice.built_in.click()
    for name in window._screens:
        window.go(name)
        assert all(press(x, 8) for x in (120, 400, window.width() - 100)), name
        assert not press(400, 300)


# ----- a new voice -----


def test_a_new_voice_is_saved_only_with_permission(window, clip, until):
    screen = window.new_voice
    screen.add_file(clip)
    assert screen.title.text() == "Check your new voice" and screen.name.text() == "ভাইয়ের গলা"
    assert voices.load_all() == [] and window.sidebar.rows == {}
    assert not screen.save.isEnabled() and "permission" in screen._hint.text()
    screen.allowed.click()
    assert screen.save.isEnabled()
    screen.name.setText("  ")
    assert not screen.save.isEnabled() and "name" in screen._hint.text()
    screen.name.setText("আব্বুর গলা")
    until(lambda: screen.words.box.toPlainText() == "এগুলো শোনা কথা")
    screen.words.box.setPlainText("ঠিক করা কথা")
    screen.save.click()
    (saved,) = voices.load_all()
    assert (saved.name, saved.transcript) == ("আব্বুর গলা", "ঠিক করা কথা")
    assert not (saved.folder / voices.DRAFT).exists()


def test_a_voice_that_is_not_saved_leaves_nothing(window, clip, home):
    screen = window.new_voice
    screen.add_file(clip)
    folder = window.library.draft.folder
    assert folder.is_dir()
    window.go("models")
    window.go("new")  # it is still there to look over
    assert screen.title.text() == "Check your new voice"
    screen.again.click()
    assert screen.title.text() == "Add your voice" and not folder.exists()
    screen.add_file(clip)
    folder = window.library.draft.folder
    window.close()
    assert not folder.exists() and list((home / "voices").iterdir()) == []


def test_what_a_crash_left_behind_is_cleared(home, speech, app):
    from kontholab.ui.window import Window

    reference = audio.prepare_reference(speech(6), audio.RATE)
    kept, lost = voices.create("Kept", "words", reference), voices.draft("Lost", "words", reference)
    window = Window()
    assert [voice.id for voice in window.library.voices] == [kept.id]
    assert kept.original.is_file() and not lost.folder.exists()
    window.close()


def test_a_file_can_be_dropped(window, clip):
    screen, data = window.new_voice, QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(clip))])
    left, none = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    drop = QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, data, left, none)
    screen.dropEvent(drop)
    assert window.library.draft.name == "ভাইয়ের গলা" and not screen.drop.isVisible()


def test_unusable_file_is_explained(window, tmp_path):
    path = tmp_path / "x.wav"
    path.write_bytes(b"nope")
    window.new_voice.add_file(path)
    assert window.new_voice.file_problem.isVisible() and window.library.draft is None
    assert voices.load_all() == []


class FakeMicrophone:
    """Delivers a prepared recording through the same callback a real microphone would use."""

    recording = None

    def __init__(self, samplerate, channels, dtype, callback):
        self._callback, self._rate = callback, samplerate

    def start(self):
        for begin in range(0, len(self.recording), 1024):
            block = self.recording[begin : begin + 1024, None]
            self._callback(block, len(block), None, None)

    def stop(self):
        pass

    close = stop


@pytest.fixture
def microphone(monkeypatch):
    import sounddevice as sd

    monkeypatch.setattr(sd, "InputStream", FakeMicrophone)
    monkeypatch.setattr(sd, "query_devices", lambda kind: {"default_samplerate": 48_000.0})
    monkeypatch.setattr(audio, "_devices", lambda: sd)
    return FakeMicrophone


@pytest.fixture
def record(window, microphone, speech):
    """Record so many seconds of somebody reading the text aloud. Every sentence of it takes four."""

    def record(seconds, silence=0.0, **options):
        window.go("new")
        after = np.zeros(int(silence * 48_000), np.float32)
        microphone.recording = np.append(speech(seconds, 48_000, **options), after)
        window.new_voice.record.click()
        window.new_voice.record.click()
        return window.library.draft

    return record


def test_recording_becomes_a_voice_with_its_words(window, record, until):
    from kontholab.ui.new_voice import SCRIPTS

    screen, library = window.new_voice, window.library
    draft = record(16, silence=1)
    assert not screen.recording and screen.choose.isEnabled()
    assert screen.name.text() == "My voice" and screen.again.text() == "Record again"
    until(lambda: draft.transcript == SCRIPTS["Bangla"])
    assert 15 < draft.seconds < 16.5 and "a good length" in screen.tips[1].words.text()
    screen.allowed.click()
    screen.save.click()

    window.go("new")
    screen.language.options["English"].click()
    draft = record(16, silence=1)
    assert screen.name.text() == "My voice 2" and not screen.allowed.isChecked()  # asked again for every voice
    until(lambda: draft.transcript == SCRIPTS["English"])
    screen.allowed.click()
    screen.save.click()
    assert [row.text() for row in window.sidebar.rows.values()] == ["My voice", "My voice 2"]
    assert library.voice.name == "My voice 2"


@pytest.mark.parametrize("seconds, sentences", [(14, 3), (28, 4)])  # stopped inside the last one; too much was said
def test_a_recording_ends_with_a_whole_sentence(window, record, until, seconds, sentences):
    from kontholab.text import sentences as split
    from kontholab.ui.new_voice import SCRIPTS

    screen, draft = window.new_voice, record(seconds)
    assert screen.clip.sound.seconds > 4 * sentences + 0.5
    until(lambda: draft.transcript)
    assert draft.transcript == " ".join(split(SCRIPTS["Bangla"])[:sentences])
    assert draft.seconds == 4 * sentences == pytest.approx(screen.clip.sound.seconds, abs=0.01)
    assert screen.tips[1].words.text() == f"{4 * sentences} s, up to your last whole sentence"
    assert screen.words.box.toPlainText() == draft.transcript


def test_words_typed_while_the_app_listens_are_kept(window, record, until):
    draft = record(14)
    window.new_voice.words.box.setPlainText("যা বলেছি")
    until(lambda: not window.library.is_listening(draft))
    assert draft.transcript == "যা বলেছি" and draft.seconds > 12.5  # and they are the words of the whole clip


def test_a_voice_saved_while_the_app_listens(window, record, until):
    draft = record(14)
    window.new_voice.allowed.click()
    window.new_voice.save.click()
    until(lambda: draft.transcript)
    (saved,) = voices.load_all()
    assert saved.seconds == 12 and saved.transcript == draft.transcript
    assert window.clone.stage.clip.sound.seconds == pytest.approx(12, abs=0.01)


def test_a_noisy_reading_is_cleaned_from_its_final_clip(window, record, until):
    draft = record(14, noise=0.01)
    assert window.library.is_cleaning(draft) and window.library.is_listening(draft)
    until(lambda: not window.library.is_cleaning(draft))
    assert draft.wav == draft.cleaned and sf.info(draft.cleaned).duration == draft.seconds == 12


def test_a_short_recording_is_not_called_good(window, record):
    record(8)
    assert "Only 8" in window.new_voice.tips[1].words.text() and "closer voice" in window.new_voice.tips[1].words.text()


@pytest.mark.parametrize("read_to_the_end", [True, False])
def test_without_the_listening_models(window, microphone, speech, monkeypatch, read_to_the_end):
    """The words are those of the text, if all of it seems to have been read."""
    from kontholab.ui.new_voice import SCRIPTS

    monkeypatch.setattr(downloads, "missing", lambda files, root: files)
    screen = window.new_voice
    microphone.recording = speech(16, 48_000)
    screen.record.click()
    screen._tick.stop()  # the test is the clock
    for _ in range(16 * 20 if read_to_the_end else 8 * 20):
        screen._recorder.level = 0.3
        screen._follow_recording()
    screen.record.click()
    assert window.library.draft.transcript == (SCRIPTS["Bangla"] if read_to_the_end else "")
    assert "MB download" in screen.words.fill.text()


def test_the_notes_while_recording(window, microphone, speech):
    screen, notes = window.new_voice, []
    for seconds in (6, 15, 23):
        microphone.recording = speech(seconds, 48_000)
        screen.record.click()
        assert screen.recording and screen.state.text() == f"Recording, 0:{seconds:02}"
        assert not screen.choose.isEnabled() and not screen.language.isVisible()
        notes.append(screen._state_note.text())
        screen.record.click()
        screen.again.click()
    assert [note.split(".")[0] for note in notes] == ["Keep going", "Enough for a good clone", "That is all it needs"]
    microphone.recording = speech(31, 48_000)
    screen.record.click()
    assert not screen.recording and window.library.draft  # it ends by itself


def test_the_text_to_read_stays_where_it_is(window, microphone, speech, app):
    screen = window.new_voice
    microphone.recording = speech(8, 48_000)

    def place():
        for _ in range(5):
            app.processEvents()
        return screen.script.mapTo(window, QPoint(0, 0))

    before = place()
    screen.record.click()
    assert screen.recording and place() == before


def test_the_words_light_up_only_while_somebody_reads(window, microphone, speech):
    screen = window.new_voice
    microphone.recording = speech(6, 48_000)
    screen.record.click()
    screen._tick.stop()  # the test is the clock

    def read(level, seconds):
        for _ in range(int(seconds * 20)):
            screen._recorder.level = level
            screen._follow_recording()
        marks = screen.script.extraSelections()  # kept, because the cursor lives only as long as its list
        return marks[0].cursor.selectedText()

    assert read(0.0, 3) == ""  # nobody has begun
    first = read(0.3, 6)
    assert first and screen.script.toPlainText().startswith(first)
    waits = read(0.0, 5)
    assert abs(len(waits) - len(first)) < 25 and read(0.0, 5) == waits
    assert read(0.3, 25) == screen.script.toPlainText()


@pytest.mark.parametrize("language", ["Bangla", "English"])
@pytest.mark.parametrize("seconds", [12, 15, 18])
def test_the_words_light_up_at_the_pace_of_the_reader(app, language, seconds):
    from kontholab.ui.new_voice import SCRIPTS, Follower

    words = SCRIPTS[language]
    follower, place, off = Follower(words), 0, []
    for sign in (count for count, letter in enumerate(words, 1) if letter in ",.!?।"):
        for _ in range(round((sign - place) / len(words) * seconds * 20)):
            follower.hear(0.3, 0.05)
        off.append(abs(follower.share * len(words) - sign))  # before the pause that puts it right
        for _ in range(8):
            follower.hear(0.001, 0.05)
        place = sign
    assert follower.share == 1 and np.mean(off) < 12  # letters: two words


def test_leaving_the_screen_switches_the_microphone_off(window, microphone, speech):
    microphone.recording = speech(8, 48_000)
    window.new_voice.record.click()
    window.go("models")
    assert not window.new_voice.recording and not audio.Recorder.running
    window.go("new")  # what was said so far is kept
    assert window.new_voice.title.text() == "Check your new voice"


def test_a_silent_or_missing_microphone_is_explained(window, microphone, monkeypatch, speech):
    import sounddevice as sd

    screen = window.new_voice
    microphone.recording = speech(5, 48_000) * 0
    screen.record.click()
    screen.record.click()
    assert "silent" in screen.mic_problem.text() and window.library.draft is None

    def broken(kind):
        raise sd.PortAudioError("no device")

    monkeypatch.setattr(sd, "query_devices", broken)
    screen.record.click()
    assert "No microphone" in screen.mic_problem.text() and not screen.recording


# ----- the chosen voice -----


def test_editing_the_words_is_saved(window, clip, add):
    voice = add(clip)
    stage = window.clone.stage
    assert not stage.words.isVisible() and "Words filled in" in stage.status.text
    stage.toggle.click()
    assert stage.words.isVisible() and stage.toggle.text() == "Hide words"
    stage.words.box.setPlainText("নতুন  কথা ")
    assert stage.words.box.toPlainText() == "নতুন  কথা "  # left alone while it is typed
    assert voices.load_all()[0].transcript == voice.transcript == "নতুন কথা"
    stage.words.box.setPlainText("")
    assert "Words missing" in stage.status.text


def test_choosing_another_voice(window, clip, noisy_clip, add, app):
    first, second = add(clip), add(noisy_clip)
    clone = window.clone
    assert clone.stage.name.text() == "noisy"
    window.sidebar.rows[first.id].click()
    assert window.library.voice is first and clone.stage.name.text() == first.name
    assert clone.stage.clip.sound.seconds == pytest.approx(first.seconds, abs=0.1)
    window.close()

    from kontholab.ui.window import Window

    again = Window()
    assert again.library.voice.id == first.id and [v.id for v in again.library.voices] == [second.id, first.id]
    again.close()


def test_a_noisy_recording_is_cleaned_and_the_original_kept(window, noisy_clip, until, add):
    library, stage, clone = window.library, window.clone.stage, window.clone
    voice = add(noisy_clip, wait=False)
    assert library.is_cleaning(voice) and stage.clean.isChecked() and not stage.clean.isEnabled()
    assert not clone.generate.isEnabled() and "being cleaned" in clone.hint.text()
    until(lambda: not library.is_cleaning(voice) and voice.transcript)
    assert voice.wav == voice.cleaned and stage.clean.isChecked() and not stage.advice.isVisible()

    clone.text.setPlainText("Say this.")
    tick_only(window, "pocket")
    clone.generate.click()
    until(lambda: not window.runner.busy)
    until(lambda: "0.81" in rows_of(window)["pocket"].status.text())
    assert results.load_recent()[0].voice == "noisy, cleaned"

    stage.clean.click()  # back to the recording as it was
    assert voice.wav == voice.original and "noise behind the voice" in stage.advice.text()
    assert not voices.load_all()[0].clean
    stage.clean.click()  # and again, now without any work
    assert not library.is_cleaning(voice) and voices.load_all()[0].clean


def test_a_clean_recording_is_left_alone(window, clip, until, add):
    voice = add(clip)
    assert not window.library.is_cleaning(voice) and not window.clone.stage.clean.isChecked()
    window.clone.stage.clean.click()  # but it can be cleaned
    until(lambda: not window.library.is_cleaning(voice))
    assert voice.clean


def test_cleaning_that_fails_leaves_the_recording(window, noisy_clip, monkeypatch):
    from kontholab.ui import processes

    monkeypatch.setattr(processes, "listen", lambda parent, task, *files, then: then(None))
    window.library.start_draft(*audio.read_audio(noisy_clip), "Noisy", "its words", all_read=True)
    window.library.keep_draft("Noisy")
    stage = window.clone.stage
    assert not stage.clean.isChecked() and not window.library.voice.clean
    stage.clean.click()
    assert "could not be cleaned" in stage.advice.text() and not stage.clean.isChecked()


def test_a_voice_deleted_while_it_is_cleaned(window, noisy_clip, until, add):
    library, voice = window.library, add(noisy_clip, wait=False)
    library.delete(voice)
    until(lambda: not library._cleaning and not library._listening)
    assert library.voice is None and voices.load_all() == []
    window.go("clone")
    assert window.new_voice.isVisible()  # nothing left to clone


def test_the_cleaner_is_downloaded_when_first_wanted(window, noisy_clip, until, monkeypatch, add):
    library, stage, started = window.library, window.clone.stage, []
    monkeypatch.setattr(downloads, "missing", lambda files, root: files)
    monkeypatch.setattr(window.downloader, "start", lambda item, files, root: started.append((item, len(files))))
    voice = add(noisy_clip, wait=False)
    assert not library.is_cleaning(voice) and stage.clean.note == "11 MB download"
    stage.clean.click()
    assert started == [("cleaner", 1)] and stage.clean.isChecked() and not voice.clean
    monkeypatch.setattr(downloads, "missing", lambda files, root: [])
    window.downloader.done.emit("cleaner")
    until(lambda: not library.is_cleaning(voice))
    assert voice.clean


def test_a_download_that_fails_is_explained_where_it_was_asked_for(window, noisy_clip, monkeypatch, add):
    monkeypatch.setattr(downloads, "missing", lambda files, root: files)
    monkeypatch.setattr(window.downloader, "start", lambda item, files, root: None)
    voice, stage = add(noisy_clip, wait=False), window.clone.stage
    stage.clean.click()
    window.downloader.failed.emit("cleaner", "The connection kept failing.")
    assert stage.advice.text() == "The connection kept failing." and not stage.clean.isChecked()
    stage.toggle.click()
    stage.words.fill.click()
    window.downloader.failed.emit("transcriber", "Not enough disk space.")
    assert stage.advice.text() == "Not enough disk space." and not voice.transcript


# ----- all voices -----


def test_renaming_and_deleting_a_voice(window, clip, noisy_clip, add, until):
    first, second = add(clip), add(noisy_clip)
    window.go("voices")
    screen = window.voices
    assert list(screen.cards) == [second.id, first.id]
    card = screen.cards[first.id]
    until(card.isVisible)
    titles = {action.text(): action for action in card.more.menu.actions()}
    titles["Rename"].trigger()
    card.edit.setText("আব্বুর গলা")
    QTest.keyClick(card.edit, Qt.Key.Key_Return)
    assert card.name.text() == first.name == "আব্বুর গলা" and not card.edit.isVisible()
    assert window.sidebar.rows[first.id].text() == "আব্বুর গলা"
    titles["Rename"].trigger()
    card.edit.setText("not this")
    QTest.keyClick(card.edit, Qt.Key.Key_Escape)
    assert first.name == "আব্বুর গলা" == voices.load_all()[0].name

    titles["Delete…"].trigger()
    assert card.ask.isVisible() and card.ask.no.hasFocus()
    QTest.keyClick(card.ask.no, Qt.Key.Key_Escape)
    assert not card.ask.isVisible() and len(voices.load_all()) == 2
    titles["Delete…"].trigger()
    card.ask.yes.click()
    assert [voice.id for voice in voices.load_all()] == [second.id] and list(screen.cards) == [second.id]
    assert list(window.sidebar.rows) == [second.id]
    screen.cards[second.id].use.click()
    assert window.clone.isVisible() and window.library.voice is second


def test_when_a_voice_last_spoke():
    from kontholab.ui.voices_screen import when

    now = time.time()
    assert (when(now), when(now - 86_400)) == ("today", "yesterday")
    assert when(time.mktime((2024, 3, 5, 12, 0, 0, 0, 0, -1))) == "5 Mar 2024"


# ----- text and models -----


def test_only_models_that_speak_the_language_run(window, clip, add):
    add(clip)
    clone = window.clone
    clone.text.setPlainText("আমি বাংলায় কথা বলি")
    bangla = ["omnivoice", "chatterbox-bn", "qwen3-tts-bn", "fish-s2", "zonos3"]
    assert [m.id for m in clone.plan()[0]] == bangla
    assert [name for name, row in clone.models.rows.items() if row.isVisible()] == bangla
    assert clone.models._more.text() == "5 more do not speak Bangla"
    clone.models._more.click()
    assert clone.models._others.isVisible() and "Pocket TTS · English" in clone.models._others.text()
    clone.text.setPlainText("I speak English")
    english = ["omnivoice", "chatterbox-en", "pocket", "voxcpm2", "qwen3-tts", "fish-s2", "zonos3", "openvoice"]
    assert [m.id for m in clone.plan()[0]] == english
    clone.language.setCurrentIndex(clone.language.findData("fr"))
    assert [m.id for m in clone.plan()[0]] == ["omnivoice", "voxcpm2", "qwen3-tts", "fish-s2", "zonos3"]
    tick_only(window)
    assert clone.plan() == ([], "Tick at least one model.")


def test_the_example_text_follows_the_language(window, clip, add):
    from kontholab.ui.clone_screen import SAMPLES

    add(clip)
    clone = window.clone
    assert clone.text.toPlainText() == SAMPLES["bn"]
    clone.language.setCurrentIndex(clone.language.findData("en"))
    assert clone.text.toPlainText() == SAMPLES["en"]
    clone.text.setPlainText("my own words")
    clone.language.setCurrentIndex(clone.language.findData("bn"))
    assert clone.text.toPlainText() == "my own words"


def test_model_that_needs_the_words_is_skipped_without_them(window, clip, add):
    add(clip)
    window.clone.stage.toggle.click()
    window.clone.stage.words.box.setPlainText("")
    models, note = window.clone.plan()
    assert [m.id for m in models] == ["chatterbox-bn", "zonos3"]
    assert "OmniVoice, Qwen3-TTS Bangla and Fish Audio S2 Pro also need the words" in note
    needing = "OmniVoice, Qwen3-TTS, Qwen3-TTS Bangla and Fish Audio S2 Pro need these words."
    assert needing in window.clone.stage.words.note.text()


def test_text_has_a_limit_and_one_line_height(window):
    from kontholab.ui.clone_screen import MAX_TEXT

    text = window.clone.text
    text.setPlainText("ক" * (MAX_TEXT + 50))
    assert len(text.toPlainText()) == MAX_TEXT
    text.setPlainText("one\ntwo")
    text.moveCursor(QTextCursor.MoveOperation.End)
    text.insertPlainText("\nthree")
    block, heights = text.document().begin(), []
    while block.isValid():
        heights.append(block.blockFormat().lineHeight())
        block = block.next()
    assert heights == [34, 34, 34]


def test_checking_the_words_waits_for_its_files(window, monkeypatch):
    started, check = [], window.clone.check
    monkeypatch.setattr(window.downloader, "start", lambda item, files, root: started.append(item))
    monkeypatch.setattr(downloads, "missing", lambda files, root: list(files))
    check.refresh()
    assert not check.box.isChecked() and "MB download" in check.note.text()
    monkeypatch.setattr(window.downloader, "state", lambda item: "downloading" if started else "")
    check.box.click()
    assert started == ["transcriber"] and check.box.isChecked()
    window.downloader.progress.emit("transcriber", 30.0, 100.0)
    assert check.note.text() == "Downloading, 30%" == window.settings.check.note.text()

    monkeypatch.setattr(downloads, "missing", lambda files, root: [])
    monkeypatch.setattr(window.downloader, "state", lambda item: "")
    window.downloader.done.emit("transcriber")
    assert check.box.isChecked() and check.note.isHidden()
    check.box.click()
    check.refresh()
    assert not check.box.isChecked() and not window.settings.check.box.isChecked()  # one choice on two screens


@pytest.fixture
def on_disk(monkeypatch, home):
    """Models of a few bytes in the test's own folder, with the sizes the catalogue expects of them."""

    def put(*models):
        for model in models:
            for file in catalog.model(model).files + catalog.files_of(catalog.SPEAKER_CHECK):
                target = file.local(paths.models_dir())
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()

    monkeypatch.setattr(downloads.RemoteFile, "present", lambda file, root: file.local(root).is_file())
    monkeypatch.setattr(downloads, "missing", lambda files, root: [f for f in files if not f.present(root)])
    return put


def test_downloading_a_model(window, on_disk, monkeypatch):
    started, state = [], {}

    def start(item, files, root):
        assert root == paths.models_dir()
        started.append(item)
        state[item] = "waiting"

    monkeypatch.setattr(window.downloader, "start", start)
    monkeypatch.setattr(window.downloader, "state", lambda item: state.get(item, ""))
    row, line = window.clone.models.rows["pocket"], window.models.lines["pocket"]
    window.downloader.changed.emit("pocket")
    assert not row.ready and row.tick.isHidden() and "MB" in row.download.text()
    row._name.grab()  # drawing it must not take its tooltip away
    assert row._name.toolTip() == row.model.summary
    assert line.download.text().startswith("Download ") and line.delete.isHidden()
    row.download.click()
    window.downloader.changed.emit("pocket")
    assert started == ["pocket"] and row._state.text() == line._state.text() == "Waiting for the other download"
    state["pocket"] = "downloading"
    window.downloader.progress.emit("pocket", 120e6, 480e6)
    assert row._state.text() == line._state.text() == "25% of 480 MB" and row._bar.value() == 250
    state.clear()
    window.downloader.failed.emit("pocket", "The connection kept failing.")
    assert row.problem.text() == line.problem.text() == "The connection kept failing."
    on_disk("pocket")
    window.downloader.done.emit("pocket")
    assert row.ready and not row.tick.isHidden() and not line.delete.isHidden()


def test_deleting_a_model_keeps_what_others_need(window, on_disk, home):
    on_disk("chatterbox-bn", "voxcpm2", "zonos3")
    window.downloader.changed.emit("")
    window.go("models")
    lines, models = window.models.lines, home / "models"
    assert all(not lines[name].delete.isHidden() for name in ("chatterbox-bn", "chatterbox-en", "zonos3"))
    assert not lines["chatterbox-en"].delete.isEnabled()  # all of its files belong to Chatterbox Bangla too
    lines["chatterbox-bn"].delete.click()
    assert "Delete Chatterbox Bangla?" in lines["chatterbox-bn"].ask.question
    lines["chatterbox-bn"].ask.no.click()
    assert (models / "chatterbox-bangla").is_dir()
    lines["chatterbox-bn"].delete.click()
    lines["chatterbox-bn"].ask.yes.click()
    assert not (models / "chatterbox-bangla").exists() and (models / "chatterbox").is_dir()
    assert not lines["chatterbox-bn"].download.isHidden() and lines["chatterbox-en"].delete.isEnabled()
    lines["zonos3"].delete.click()
    lines["zonos3"].ask.yes.click()
    assert (models / catalog.LLAMA).is_dir()  # VoxCPM2 runs on it
    lines["voxcpm2"].delete.click()
    lines["voxcpm2"].ask.yes.click()
    assert not (models / catalog.LLAMA).exists() and (models / "speaker-check").is_dir()


def test_a_model_without_an_address_shows_only_where_it_is(window, on_disk, monkeypatch):
    monkeypatch.setitem(catalog._PINS["pocket-tts"], "repo", "")
    pocket, line = catalog.model("pocket"), window.models.lines["pocket"]
    assert pocket not in catalog.offered()
    on_disk("pocket")
    window.downloader.changed.emit("")
    assert pocket in catalog.offered()
    window.go("models")
    line.delete.click()
    assert line.ask.question == "Delete Pocket TTS? You cannot get it back."
    line.ask.yes.click()
    assert line.download.isHidden() and window.clone.models.rows["pocket"].download.isHidden()


def test_showing_only_some_models(window):
    window.go("models")
    screen = window.models
    screen.show_only.options["Bangla"].click()
    assert [name for name, line in screen.lines.items() if line.isVisible()] == [
        "omnivoice",
        "chatterbox-bn",
        "qwen3-tts-bn",
        "fish-s2",
        "zonos3",
    ]
    screen.show_only.options["Commercial use"].click()
    assert not screen.lines["omnivoice"].isVisible() and screen.lines["pocket"].isVisible()


# ----- feelings -----


@pytest.mark.parametrize(
    "before, selected, after, wanted",
    [
        ("", "", "", "[sad] "),
        ("One.", "", "", "One. [sad] "),
        ("One. ", "", "Two.", "One. [sad] Two."),
        ("One. ", "Two.", " Three.", "One. [sad] Two. [normal] Three."),
        ("One.\n", "Two.\nThree.", "\nFour.", "One.\n[sad] Two.\nThree. [normal]\nFour."),
        ("[angry] One. ", "Two. ", "Three.", "[angry] One. [sad] Two. [angry] Three."),
        ("One. ", "[happy] Two.", " Three.", "One. [sad] Two. [happy] Three."),
        ("One. ", "Two.", "", "One. [sad] Two."),
        ("হ্যাঁ 😀 ", "আসো।", " যাই।", "হ্যাঁ 😀 [sad] আসো। [normal] যাই।"),
    ],
)
def test_a_feeling_is_put_into_the_text(window, before, selected, after, wanted):
    """Where the cursor is, for all that follows; or around the selected words only."""
    text = window.clone.text
    text.setPlainText(before + selected + after)
    cursor = text.textCursor()
    start, end = (len(part.encode("utf-16-le")) // 2 for part in (before, before + selected))
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
    text.setTextCursor(cursor)
    sad = next(action for action in window.clone.feelings.actions() if action.text() == "Sad")
    sad.trigger()
    assert text.toPlainText() == wanted
    text.undo()
    assert text.toPlainText() == before + selected + after


def test_marks_have_a_colour_of_their_own(window):
    window.clone.text.setPlainText("😀 এক [sad] two [pause 1s] three [laughing]")
    line = window.clone.text.document().firstBlock()
    green = [line.text().encode("utf-16-le")[2 * f.start : 2 * (f.start + f.length)] for f in line.layout().formats()]
    assert [part.decode("utf-16-le") for part in green] == ["[sad]", "[pause 1s]"]  # the last one is not ours


def test_a_voice_learns_a_feeling_once(window, clip, until, add, monkeypatch):
    voice, clone = add(clip), window.clone
    tick_only(window, "omnivoice", "chatterbox-en")
    seen, say = [], SampleRow._say

    def heard(row, words, *more):
        seen.append((row.name, words))
        say(row, words, *more)

    monkeypatch.setattr(SampleRow, "_say", heard)
    clone.text.setPlainText("One. [sad] Two. [normal] Three.")
    assert clone.generate.isEnabled() and clone.hint.text() == "31 characters"  # nothing to do or to know first
    for learning in (True, False):
        seen.clear()
        clone.generate.click()
        until(lambda: not window.runner.busy)
        assert all(row.result for row in rows_of(window).values())
        assert (("Sample 1 (OmniVoice)", "Learning [sad], only this once…") in seen) == learning
        assert not any("Learning" in words for name, words in seen if name != "Sample 1 (OmniVoice)")
    assert [file.name for file in (voice.folder / "feelings").iterdir()] == ["sad from reference.wav"]
    voices.delete(voice)
    assert not voice.folder.exists()


def test_a_text_without_feelings_is_asked_for_as_before(window, clip, add, monkeypatch):
    add(clip)
    tick_only(window, "omnivoice")
    jobs = []
    monkeypatch.setattr(window.runner, "start", jobs.extend)
    for text in ("One. [pause 1s] Two.", "One. [happy] Two."):
        window.clone.text.setPlainText(text)
        window.clone.generate.click()
        window.runner.finished.emit()
    plain, happy = (job.request for job in jobs)
    assert "feelings" not in plain and happy.keys() - plain.keys() == {"feelings"}
    assert happy["feelings"]["happy"][0].endswith("happy from reference.wav")


def test_a_model_that_cannot_have_feelings_says_so(window, clip, until, add):
    add(clip)
    tick_only(window, "omnivoice", "chatterbox-en", "openvoice")
    clone = window.clone
    clone.text.setPlainText("One. [sad] Two.")
    assert clone.generate.isEnabled() and clone.hint.text() == "OpenVoice V2 speaks English without feelings."
    clone.text.setPlainText("One. Two.")
    assert "feelings" not in clone.hint.text()


def test_a_model_has_feelings_only_where_it_can(window, clip, until, add, monkeypatch):
    """ZONOS3 copies them in English, but gets the words wrong when it does so in Bangla."""
    add(clip)
    tick_only(window, "omnivoice", "zonos3")
    clone, jobs = window.clone, []
    monkeypatch.setattr(window.runner, "start", jobs.extend)
    for text, note, able in (
        ("এক। [sad] দুই।", "ZONOS3 Mini speaks Bangla without feelings.", {"omnivoice"}),
        ("One. [sad] Two.", "15 characters", {"omnivoice", "zonos3"}),
    ):
        jobs.clear()
        clone.text.setPlainText(text)
        assert clone.hint.text() == note
        clone.generate.click()
        window.runner.finished.emit()
        assert {job.model.id for job in jobs if "feelings" in job.request} == able


def test_what_feelings_need_is_downloaded_from_their_menu(window, clip, add, monkeypatch):
    add(clip)
    tick_only(window, "omnivoice")
    clone, wanted = window.clone, []
    clone.text.setPlainText("One. [sad] Two.")
    clone.feelings.aboutToShow.emit()
    assert clone.generate.isEnabled() and not clone.fetch.isVisible()
    monkeypatch.setattr(downloads, "missing", lambda files, root: [f for f in files if f.path == "s3gen.safetensors"])

    def start(item, files, root):
        wanted.append((item, [file.path for file in files]))

    monkeypatch.setattr(window.downloader, "start", start)
    window.downloader.changed.emit("")
    assert not clone.generate.isEnabled()
    assert clone.hint.text() == "Feelings need a download of 1.1 GB first. Start it under Add a feeling."
    clone.feelings.aboutToShow.emit()
    assert clone.fetch.isVisible() and clone.fetch.text() == "Download, 1.1 GB"
    clone.fetch.trigger()
    assert wanted == [("acting", ["s3gen.safetensors"])]

    monkeypatch.setattr(window.downloader, "state", lambda item: "downloading" if item == "acting" else "")
    window.downloader.progress.emit("acting", 0.3e9, 1.0e9)
    assert clone.hint.text() == "Downloading what feelings need: 30% of 1.0 GB."
    clone.feelings.aboutToShow.emit()
    assert clone.fetch.text() == "Stop the download"
    monkeypatch.setattr(window.downloader, "state", lambda item: "")
    window.downloader.failed.emit("acting", "The internet connection was lost.")
    assert clone.hint.text() == "The internet connection was lost."
    monkeypatch.setattr(downloads, "missing", lambda files, root: [])
    window.downloader.done.emit("acting")
    assert clone.generate.isEnabled()

    monkeypatch.setattr(downloads, "missing", lambda files, root: [f for f in files if f.path == "s3gen.safetensors"])
    clone.text.setPlainText("One. Two.")  # whoever does not use feelings never hears of this
    assert clone.generate.isEnabled() and clone.hint.text() == "9 characters"


# ----- samples -----


def test_generate_compares_models_and_keeps_the_samples(window, clip, until, add):
    voice, clone = add(clip), window.clone
    clone.text.setPlainText("Two models say this.")
    tick_only(window, "omnivoice", "chatterbox-en")
    assert clone.generate.text() == "Generate 2 samples"
    clone.generate.click()
    assert clone.stop.isVisible() and not clone.generate.isVisible()
    until(lambda: not window.runner.busy)
    until(lambda: all("0.81" in row.status.text() for row in rows_of(window).values()))
    assert clone.generate.isVisible() and clone.generate.isEnabled()
    assert [row.name for row in rows_of(window).values()] == ["Sample 1 (OmniVoice)", "Sample 2 (Chatterbox)"]

    (run,) = results.load_recent()
    assert [r.model for r in run.results] == run.models == ["omnivoice", "chatterbox-en"]
    assert run.voice_id == voice.id and voices.load_all()[0].used > 0
    assert all(run.wav(r.model).is_file() and r.match == 0.81 for r in run.results)

    from kontholab.ui.samples import SamplesView

    again = SamplesView()
    assert [card.run for card in again.cards] == [run]  # still there after a restart
    card = clone.samples.cards[0]
    card.delete.click()
    assert "Delete these 2 samples?" in card.ask.question and card.ask.no.hasFocus()
    card.ask.no.click()
    assert results.load_recent() == [run]
    card.delete.click()
    card.ask.yes.click()
    assert results.load_recent() == [] and clone.samples._empty.isVisible()


def test_generate_stands_with_the_text(window, clip, until, add):
    """At the right end of the tools below it, or under them where both do not fit side by side."""
    add(clip)
    tick_only(window, "omnivoice", "chatterbox-bn", "zonos3")
    clone = window.clone
    card = clone.text.parentWidget()

    def place(widget):
        return QRect(widget.mapTo(card, QPoint(0, 0)), widget.size())

    def beside():
        return place(clone.generate).top() == place(clone.speed).top()

    parts = (clone.language, clone.speed, clone.generate, clone.hint)
    for width, speed, wide in (
        (1280, "Normal", True),
        (1120, "Normal", False),
        (1240, "Slow", True),
        (1240, "A little slower", False),  # the same window, but longer words
        (1280, "A little slower", True),
    ):
        window.resize(width, 800)
        clone.speed.setCurrentText(speed)
        until(lambda width=width, wide=wide: window.width() == width and beside() == wide)
        QTest.qWait(50)  # until all has found its place
        assert beside() == wide
        assert card.isAncestorOf(clone.generate) and place(clone.generate).right() == place(clone.text).right()
        for part in parts:
            least = part.minimumSizeHint()
            assert part.width() >= least.width() and part.height() >= least.height()
            assert not any(place(part).intersects(place(other)) for other in parts if other is not part)

    window.activateWindow()
    until(window.isActiveWindow)
    clone.text.setFocus()
    for _ in ("language", "speed", "pause", "feeling", "generate"):
        QTest.keyClick(window.focusWidget(), Qt.Key.Key_Tab)
    assert window.focusWidget() is clone.generate


def test_new_samples_come_into_view(window, clip, until, add, monkeypatch):
    """The page moves no more than they need, so that what is above stays: Stop, and the voice to compare with."""
    monkeypatch.setattr("kontholab.ui.theme.calm", lambda: True)
    add(clip)
    tick_only(window, "omnivoice", "chatterbox-bn", "zonos3")
    clone, bar = window.clone, window.clone._area.verticalScrollBar()
    for width, height in ((1120, 640), (1280, 800)):
        window.resize(width, height)
        QTest.qWait(50)  # until all has found its place
        bar.setValue(0)
        clone.generate.click()
        until(lambda: bar.value() > 0 and all(seen(row, clone._area) for row in list(rows_of(window).values())[:2]))
        assert seen(clone.stop, clone._area)
        until(lambda: not window.runner.busy)
    until(lambda: all(seen(row.clip.button, clone._area) for row in rows_of(window).values()))  # they have grown
    assert seen(clone.stage.clip.button, clone._area)


def test_shortcut_generates(window, clip, until, add):
    add(clip)
    tick_only(window, "omnivoice")
    window.activateWindow()
    assert window.clone.text.hasFocus()  # ready to type
    QTest.keyClick(window.clone.text, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert window.runner.busy and "\n" not in window.clone.text.toPlainText()
    until(lambda: not window.runner.busy)


def test_the_loaded_model_is_reused_then_unloaded_when_idle(window, clip, until, add):
    add(clip)
    window.clone.text.setPlainText("The same model twice.")
    tick_only(window, "pocket")
    runner, generate = window.runner, window.clone.generate
    generate.click()
    until(lambda: not runner.busy)
    first = runner._process.processId()
    generate.click()
    until(lambda: not runner.busy)
    assert first and runner._process.processId() == first
    assert runner._idle.isActive()
    runner._idle.timeout.emit()
    assert runner._process is None
    generate.click()  # and it comes back when needed
    until(lambda: not runner.busy)
    assert len(results.load_recent()) == 3


def test_a_model_that_has_grown_too_large_starts_afresh(window, clip, until, monkeypatch, add):
    add(clip)
    window.clone.text.setPlainText("The same model twice.")
    tick_only(window, "pocket")
    monkeypatch.setattr("kontholab.ui.processes.RELOAD_ABOVE_MB", 1)
    for count in (1, 2):
        window.clone.generate.click()
        until(lambda: not window.runner.busy)
        assert window.runner._process is None
        assert len(results.load_recent()) == count


def test_a_crash_is_reported_and_the_next_model_still_runs(window, clip, until, add):
    add(clip)
    clone = window.clone
    clone.text.setPlainText("please crash")
    tick_only(window, "omnivoice", "chatterbox-en", "pocket")
    clone.generate.click()
    until(lambda: not window.runner.busy)
    assert all("stopped suddenly" in row.message.text() for row in rows_of(window).values())
    assert len(rows_of(window)) == 3 and results.load_recent() == []

    clone.text.setPlainText("an error")
    clone.generate.click()
    until(lambda: not window.runner.busy)
    assert all(row.message.text() == "this text cannot be spoken" for row in rows_of(window).values())
    assert {row.status.text() for row in rows_of(window).values()} == {"Failed"}


def test_a_failed_sample_can_be_tried_again(window, clip, until, add, monkeypatch):
    add(clip)
    window.clone.text.setPlainText("one try fails")
    tick_only(window, "omnivoice", "pocket")
    window.clone.generate.click()
    until(lambda: not window.runner.busy)
    card = window.clone.samples.cards[0]
    row = card.rows["pocket"]
    # As if it had failed: nothing of it was kept.
    card.run.results = [result for result in card.run.results if result.model != "pocket"]
    row.failed("The model stopped suddenly.", "")
    assert row.again.isVisible() and row.again.isEnabled()
    row.again.click()
    assert not row.again.isVisible() and window.clone.stop.isVisible()
    until(lambda: not window.runner.busy)
    assert [r.model for r in results.load_recent()[0].results] == ["omnivoice", "pocket"]
    assert row.clip.isVisible() and row.name == "Sample 2 (Pocket TTS)"


def test_a_try_that_failed_from_the_start_can_be_repeated(window, clip, until, add):
    add(clip)
    window.clone.text.setPlainText("an error")
    tick_only(window, "pocket")
    window.clone.generate.click()
    until(lambda: not window.runner.busy)
    row = rows_of(window)["pocket"]
    assert not window.clone.samples.cards[0].run.folder.exists()
    row.job.request["text"] = "now it works"
    row.again.click()
    until(lambda: not window.runner.busy)
    assert len(results.load_recent()) == 1 and row.clip.isVisible()


def test_stopping_keeps_what_is_finished(window, clip, until, add):
    add(clip)
    clone = window.clone
    clone.text.setPlainText("a slow one")
    clone.generate.click()
    until(lambda: "Speaking" in rows_of(window)["omnivoice"].status.text())
    clone.stop.click()
    assert not window.runner.busy and window.runner._process is None
    assert {row.status.text() for row in rows_of(window).values()} == {"Stopped"}
    assert clone.generate.isVisible()
    card = clone.samples.cards[0]
    card.delete.click()  # nothing would be lost, so it does not ask
    assert clone.samples.cards == []


def test_scores_and_repeated_parts_are_shown(window, clip):
    run = results.new_run("text", "voice", models=["omnivoice", "zonos3"])
    card = window.clone.samples.add(run, [catalog.model(name) for name in run.models])
    row = card.rows["zonos3"]
    for name in run.models:
        sf.write(run.wav(name), sf.read(clip)[0], audio.RATE)
    row.finished(results.Result("zonos3", "cpu", 6.0, 12.0, 900.0, clear=0.957, again=2))
    assert row.name == "Sample 2 (ZONOS3 Mini)"
    assert row.status.text() == "Words 96% right" and "2 parts spoken again" in row.status.toolTip()
    row.show_match(0.66)
    assert row.status.text() == "Voice match 0.66, close · Words 96% right"

    card.rows["omnivoice"].finished(results.Result("omnivoice", "mps", 6.0, 12.0, 900.0, match=0.81))
    card.set_busy(True)
    assert row.badge.isHidden() and card.rows["omnivoice"].badge.isHidden()  # not before all are there
    card.set_busy(False)
    assert row.badge.isHidden() and not card.rows["omnivoice"].badge.isHidden()
    assert row.clip.button.quiet and not card.rows["omnivoice"].clip.button.quiet


def test_a_text_of_several_lines_is_one_line_on_its_card(window):
    heads = []
    for text in ("One line.", "The first line.\n\nThe second line.\nThe third line."):
        card = window.clone.samples.add(results.new_run(text, "voice", models=["omnivoice"]), [catalog.model("omnivoice")])
        heads.append(card._head.sizeHint().height())
    assert heads[0] == heads[1]


def test_earlier_samples_are_folded(window, clip, until, add):
    add(clip)
    tick_only(window, "omnivoice")
    for text in ("the first", "the second"):
        window.clone.text.setPlainText(text)
        window.clone.generate.click()
        until(lambda: not window.runner.busy)
    window.go("clone")
    new, old = window.clone.samples.cards
    assert (new.run.text, old.run.text) == ("the second", "the first")
    assert new._body.isVisible() and new.toggle.isHidden() and window.clone.samples._earlier.isVisible()
    assert not old._body.isVisible() and old.facts.text().endswith("· 1 sample")
    old.toggle.click()
    assert old._body.isVisible()
    sample = old.rows["omnivoice"].clip
    assert sample.sound.samples is not None and sample.button.isEnabled()
    old.toggle.click()
    assert sample.sound.samples is None  # a folded card needs no memory
    old.toggle.click()
    new.delete.click()
    new.ask.yes.click()
    assert old._body.isVisible() and old.toggle.isHidden() and not window.clone.samples._earlier.isVisible()


class SilentPlayer:
    """Takes every sound and makes none."""

    playing, fraction = True, 0.25

    def play(self, samples, rate, start=0.0):
        self.length = len(samples) / rate

    def seek(self, fraction):
        self.fraction = fraction

    def stop(self):
        pass


def test_one_sound_at_a_time(window, clip, until, add, monkeypatch):
    from kontholab.ui.widgets import Sound

    monkeypatch.setattr(Sound, "_player", SilentPlayer())
    voice = add(clip)
    tick_only(window, "omnivoice")
    window.clone.generate.click()
    until(lambda: not window.runner.busy)
    sample, original = rows_of(window)["omnivoice"].clip, window.clone.stage.clip
    sample.button.click()
    assert Sound._playing is sample.sound and sample.button.toolTip() == "Stop Sample 1 (OmniVoice)"
    until(lambda: sample.time.text() == "0:00")  # it counts up while it plays
    original.button.click()
    assert Sound._playing is original.sound and Sound._player.length == pytest.approx(voice.seconds, abs=0.1)
    assert sample.button.toolTip() == "Play Sample 1 (OmniVoice)" and sample.time.text() == "0:01"
    window.go("models")  # nothing plays out of sight
    assert Sound._playing is None


def test_samples_of_an_earlier_version_still_open(window, clip):
    """Their runs know neither the voice's id nor the models that were asked for."""
    import json

    from kontholab.ui.samples import SamplesView

    run = results.new_run("পুরোনো লেখা", "ভাইয়ের গলা, cleaned")
    sf.write(run.wav("chatterbox-bn"), sf.read(clip)[0], audio.RATE)
    result = {"model": "chatterbox-bn", "device": "cpu", "audio_seconds": 6.0, "work_seconds": 9.0, "peak_mb": 90.0}
    old = {"id": run.id, "created": run.created, "text": run.text, "voice": run.voice, "results": [result]}
    (run.folder / "run.json").write_text(json.dumps(old), encoding="utf-8")
    view = SamplesView()
    (row,) = view.cards[0].rows.values()
    assert row.name == "Sample 1 (Chatterbox Bangla)" and row.clip.button.isEnabled()


# ----- settings, opening and closing -----


def test_settings_survive_a_restart(window, app):
    from kontholab.ui.window import Window

    clone = window.clone
    clone.text.setPlainText("remember me")
    clone.models.rows["pocket"].tick.setChecked(False)
    assert clone.finish.isChecked() and clone.check.box.isChecked()
    clone.finish.click()
    assert not window.settings.finish.isChecked()  # one choice on two screens
    clone.check.box.click()
    clone.speed.setCurrentText("A little slower")
    window.close()
    again = Window().clone
    assert again.text.toPlainText() == "remember me"
    assert not again.finish.isChecked() and not again.check.box.isChecked()
    assert again.speed.currentData() == 0.9
    assert not again.models.rows["pocket"].tick.isChecked() and again.models.rows["omnivoice"].tick.isChecked()
    again.window().close()


def test_appearance_changes_at_once(window):
    from kontholab.ui import theme

    try:
        window.settings.appearance.options["Light"].click()
        assert theme.colours() is theme.LIGHT and window.options.get("appearance") == "Light"
        window.settings.appearance.options["Dark"].click()
        assert theme.colours() is theme.DARK
    finally:
        theme.set_appearance("Automatic")


def test_closing_the_window_ends_what_still_runs(window, noisy_clip, add):
    ended = QProcess.ProcessState.NotRunning
    voice = add(noisy_clip, wait=False)
    running = [process for process in window.findChildren(QProcess) if process.state() != ended]
    assert window.library.is_cleaning(voice) and running
    window.close()
    assert all(process.state() == ended for process in running)
    assert voices.load_all()[0].wav.name == "reference.wav"


def test_the_app_ends_only_after_the_window_has_closed(window, until, monkeypatch):
    asked = []
    monkeypatch.setattr(QApplication, "quit", lambda: asked.append(True))
    window.close()
    assert not asked  # ⌘Q closes the window as well, and a second one inside it ends the app before all is saved
    until(lambda: asked)


def test_speed_and_pauses(window, clip, until, add):
    add(clip)
    clone = window.clone
    clone.text.setPlainText("One.")
    clone.text.moveCursor(QTextCursor.MoveOperation.End)
    clone.add_pause()
    clone.text.insertPlainText("Two.")
    assert clone.text.toPlainText() == "One. [pause 1s] Two."
    tick_only(window, "pocket")
    clone.speed.setCurrentText("Slow")
    clone.generate.click()
    until(lambda: not window.runner.busy)
    (run,) = results.load_recent()
    assert run.speed == 0.8 and run.results[0].audio_seconds == pytest.approx(3.5, abs=0.1)
