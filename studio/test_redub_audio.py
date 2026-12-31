"""Offline tests for Typecast take alignment. Audio is synthetic test noise."""
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf
from scipy import signal

from .base import FPS, SR
from . import narrator
from .quality import _audio, _captions
from .redub_audio import sync
from .score import mix


class RedubAudioTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name) / "staging"
        self.source = Path(work.name) / "voice.wav"
        self.ep = {"beats": [(f"철길 {i}", "철길입니다.", "철도", "철길", 0) for i in range(15)]}
        self.make_audio()

    def make_audio(self, length=2.031, mute=None):
        rate = 24000
        rng = np.random.default_rng(53)
        x = np.zeros(round(rate * (len(self.ep["beats"]) * length + 1.4)))
        self.cues = []
        for i in range(len(self.ep["beats"])):
            start = .7 + i * length
            end = start + length - .21
            self.cues.append([start, end])
            if i != mute:
                samples = x[round(start * rate):round(end * rate)]
                samples[:] = signal.sosfilt(
                    signal.butter(3, [200, 2800], btype="bandpass", fs=rate, output="sos"),
                    rng.normal(0, .14, size=len(samples)))
        sf.write(self.source, x, rate)

    def render(self):
        return sync(self.ep, self.folder, self.source, self.cues)

    def test_continuous_audio_srt_alignment_and_metadata(self):
        source = self.source.read_bytes()
        lines = self.render()
        json.dumps(lines)
        x, sr = sf.read(self.folder / "voice.wav")
        self.assertEqual(sr, SR)
        self.assertEqual(x.ndim, 1)
        self.assertEqual(len(x), sum(s["frames"] for s in lines) * (SR // FPS))
        self.assertLess(abs(x).max(), .95)
        self.assertEqual(lines[0]["start"], 0)
        self.assertEqual(lines[-1]["end"], len(x) / SR)
        self.assertEqual(lines[0]["speed"], 1.)
        for i, line in enumerate(lines):
            self.assertAlmostEqual(line["speech_start"], .06 + i * 2.031, delta=.021)
            self.assertLessEqual(line["start"], line["speech_start"])
            self.assertLessEqual(line["speech_end"], line["end"])
            if i:
                self.assertEqual(lines[i-1]["end"], line["start"])
            line["box"] = (60, 300, 900, 500)
        report = {"errors": []}
        _captions(self.folder, lines, [], report)
        self.assertEqual(report["errors"], [])
        self.assertEqual((self.folder / "script.txt").read_text().split("\n\n발음용 대본\n\n")[1],
                         "\n".join(beat[1] for beat in self.ep["beats"]))
        self.assertEqual(self.source.read_bytes(), source)
        with self.assertRaisesRegex(ValueError, "empty narration"):
            self.render()

    def test_edit_only_between_utterances(self):
        from .redub_audio import _shorten_pauses
        # Only a marked, silent pause may be shortened. A sustained sound in a
        # later nominal pause must survive, even when metadata reports a gap.
        x = np.ones(30 * SR) * .1
        x[SR:2*SR] = 0.
        original = x.copy()
        cues = np.array([[0.,1.],[2.,3.],[4.,6.]])
        y, aligned = _shorten_pauses(x, cues)
        self.assertAlmostEqual((len(x)-len(y))/SR, .48)
        self.assertTrue(np.array_equal(original[:SR], y[:SR]))
        self.assertTrue(np.array_equal(original[2*SR:], y[-28*SR:]))
        np.testing.assert_allclose(aligned, [[0.,1.],[1.52,2.52],[3.52,5.52]])

    def test_missing_speech_fails_before_output(self):
        self.make_audio(mute=6)
        with self.assertRaisesRegex(ValueError, "silence|Missing speech"):
            self.render()
        self.assertFalse(self.folder.exists())

    def test_reject_bad_timings_and_overwrite(self):
        for timings in (self.cues[:-1], self.cues[::-1], [[float("nan"), 1]] + self.cues[1:],
                        self.cues[:-1] + [[36., 38.]]):
            with self.assertRaises(ValueError):
                sync(self.ep, self.folder, self.source, timings)
        with self.assertRaisesRegex(ValueError, "empty narration"):
            sync(self.ep, self.source.parent, self.source, self.cues)
        self.assertFalse(self.folder.exists())

    def take(self):
        speech = json.dumps([b[1] for b in self.ep["beats"]], ensure_ascii=False).encode()
        return dict(wav=self.source, timings=self.cues, voice_id=narrator.VOICE, profile=narrator.REVISION,
                    speechHash=hashlib.sha256(speech).hexdigest(),
                    sha256=hashlib.sha256(self.source.read_bytes()).hexdigest())

    def test_wrong_narrator_script_or_audio_never_calls_f1(self):
        from daily import film
        take = self.take()
        with patch("studio.voice.narrate", side_effect=AssertionError), \
             patch.object(film, "install_fonts", side_effect=AssertionError):
            for bad in [{}, {"voice_id": "F1"}, {"profile": "old"}, {"voice_id":"tc_677f2ac4934cbfb52bee8a9c"}, {"sha256": "0"*64},
                        {"speechHash": "0"*64}, {"timings": self.cues[:-1]}]:
                with self.assertRaises(ValueError):
                    film.make(self.folder, self.ep, [], "story", take={**take, **bad} if bad else {})
            self.assertFalse((self.folder / "delivery.json").exists())

    def test_typecast_metadata_and_blocking_qa(self):
        from daily import film
        from studio.base import read, write
        self.ep.update(topic="철길", style="industry", title="철길", tags=["철도"],
                       sources=[], id="90_k1234567890123")
        def mix_stub(folder, scenes, style):
            write(folder / "audio.json", dict(cleared_audio=[]))
        def render_stub(ep, scenes, assets, folder):
            (folder / "film.mp4").write_bytes(b"offline-test")
        def cut_stub(ep, scenes, assets, variant):
            for scene in scenes:
                scene["media"] = "test"

        with patch("studio.voice.narrate", side_effect=AssertionError), \
             patch.object(film, "cut", side_effect=cut_stub), \
             patch.object(film, "install_fonts"), patch.object(film, "mix", side_effect=mix_stub), \
             patch.object(film.edit, "render", side_effect=render_stub), \
             patch.object(film, "audit") as audit, patch("builtins.print"):
            for i, (passed, errors, warnings) in enumerate([
                (False, [], []), (True, ["failure"], []), (True, [], ["warning"]), (True, [], [])
            ]):
                audit.return_value = dict(passed=passed, errors=errors, warnings=warnings)
                folder = self.folder / str(i)
                if i == 3:
                    film.make(folder, self.ep, [], "story", take=self.take())
                else:
                    with self.assertRaises(film.Skip):
                        film.make(folder, self.ep, [], "story", take=self.take())
                self.assertEqual((folder / "delivery.json").exists(), i == 3)
            voice = read(folder / "sources.json")["voice"]
            self.assertEqual((voice["provider"], voice["preset"]), ("Typecast", "재준"))
            self.assertTrue(voice["synthetic"])
            self.assertEqual(voice["license"], "https://typecast.ai/kr/pricing/api/")
            self.assertIn("Typecast 재준", read(folder / "upload.json")["description"])
            self.assertTrue(self.source.exists())

    def test_missing_automatic_audio_is_held_instead_of_falling_back(self):
        from daily import film, channel
        with patch.object(channel, "WORK", self.folder), patch("studio.voice.narrate", side_effect=AssertionError):
            with self.assertRaises(film.Skip):
                film.make(self.folder, self.ep, [], "story")
            self.assertFalse((self.folder / "delivery.json").exists())

    def test_regular_and_tribute_require_same_script_profile_and_digest(self):
        from daily import film, channel
        from studio.base import write
        take = self.take()
        audio = self.folder / "audio"
        audio.mkdir(parents=True)
        path = audio / (take['speechHash'] + ".json")
        path.with_suffix('.wav').write_bytes(take.pop('wav').read_bytes())
        write(path, take)
        with patch.object(channel, "WORK", self.folder), patch.object(film, 'install_fonts'):
            for category in ('technology', 'tribute'):
                ep = dict(self.ep, category=category)
                staged = film._staged_take(ep)
                self.assertEqual(staged['profile'], narrator.REVISION)
                scenes = film._redub(self.folder / category, ep, staged)
                self.assertEqual(len(scenes), len(ep['beats']))
            with self.assertRaises(film.Skip):
                film._staged_take(dict(self.ep, beats=self.ep['beats'][:-1]))

    def test_excessive_speedup_rejected(self):
        self.make_audio(length=4.1)
        with self.assertRaisesRegex(ValueError, "duration"):
            self.render()
        self.assertFalse(self.folder.exists())

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_pitch_preserving_tempo_and_encoded_mix(self):
        self.make_audio(length=3.15)
        lines = self.render()
        self.assertGreater(lines[0]["speed"], 1.)
        self.assertLessEqual(lines[-1]["end"], len(lines) * 3.)
        self.assertGreaterEqual(lines[-1]["end"], 25.)
        mix(self.folder, lines, "industry")
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(self.folder / "mix.wav"),
                        "-c:a", "aac", "-b:a", "192k", str(self.folder / "film.mp4")], check=True)
        report = {"errors": [], "warnings": []}
        _audio(self.folder, lines, [], report)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertEqual(len(report["sound"]["phrases"]), len(lines))


if __name__ == "__main__":
    unittest.main()
