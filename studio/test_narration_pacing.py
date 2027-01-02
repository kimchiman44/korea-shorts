"""Offline checks using generated speech envelopes and low test tones."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import soundfile as sf

from .base import FPS, SR
from .quality import _audio, _captions
from .redub_audio import _extend_quiet_gaps, _fit, _newsroom, _presence, sync
from .score import mix


class NewsroomTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "render"
        self.source = self.folder.parent / "take.wav"
        self.beats = [(text, spoken, "우주", text, 0) for text, spoken in [
            ("몇 개일까요?", "몇 개일까요?"),
            ("노즐을 보세요", "노즐을 보세요."),
            ("300톤", "삼백 톤."),
            ("그런데", "그런데"),
            ("국내 기술", "국내 기술"),
        ] + [("설명", "설명입니다.")] * 10]

    def fixture(self, spoken=1.75, gap=.58, mute=None):
        # Model character timestamps that assign silence to punctuation.
        cues = []
        t = np.arange(round(SR * spoken)) / SR
        tone = .12 * np.sin(2*np.pi*137*t) * np.hanning(len(t)) ** .25
        data = []
        for i in range(len(self.beats)):
            start = i * (spoken + gap)
            cues.append([start, start + spoken + gap])
            data.extend([tone if i != mute else np.zeros_like(tone), np.zeros(round(SR*gap))])
        sf.write(self.source, np.concatenate(data), SR)
        return cues

    def render(self, **params):
        return sync({"beats": self.beats}, self.folder, self.source, self.fixture(**params),
                    dynamic=True)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_emphasis_without_repitch_and_frame_alignment(self):
        lines = self.render()
        json.dumps(lines)
        self.assertGreater(lines[0]["speed"], 1.04)
        self.assertEqual(lines[1]["speed"], 1.)
        for i in (2, 3, 4):
            self.assertLess(lines[i]["speed"], .995)
        gaps = [b["speech_start"] - a["speech_end"] for a, b in zip(lines, lines[1:])]
        self.assertLess(max(gaps), .43)
        self.assertGreater(gaps[1], gaps[0] + .05)
        x, rate = sf.read(self.folder / "voice.wav")
        self.assertEqual(len(x), sum(s["frames"] for s in lines) * (SR // FPS))
        self.assertLess(np.max(np.abs(x)), .95)
        for s in lines:
            s["box"] = (60, 300, 900, 500)
            y = x[round(s["speech_start"]*rate):round(s["speech_end"]*rate)]
            peak = np.argmax(np.abs(np.fft.rfft(y))) * rate / len(y)
            self.assertAlmostEqual(peak, 137., delta=1.)
        report = {"errors": []}
        _captions(self.folder, lines, [], report)
        self.assertEqual(report["errors"], [])
        self.assertLessEqual(report["captions"]["max_error_ms"], 1.)

    def test_no_cut_through_sound_outside_nominal_cues(self):
        x = .1 * np.ones(6 * SR)
        cues = np.asarray([[0., 1.25], [1.85, 3.25], [3.85, 5.9]])
        with patch("studio.redub_audio._tempo", side_effect=lambda a, rate: a) as tempo:
            y, marks, rates = _newsroom(x, cues, self.beats[:3])
        self.assertEqual(tempo.call_count, 1)
        self.assertEqual(len(tempo.call_args.args[0]), len(x))
        self.assertTrue((y >= .1).all())
        self.assertGreater(y[SR], y[2*SR])
        self.assertGreater(y[4*SR], y[2*SR])
        np.testing.assert_allclose(marks, cues)
        np.testing.assert_allclose(rates, 1.)

    def test_missing_speech_held_before_retiming(self):
        with self.assertRaisesRegex(ValueError, "Missing speech"):
            self.render(mute=2)
        self.assertFalse(self.folder.exists())

    def test_short_take_uses_only_quiet_interiors_and_keeps_word_samples(self):
        x = np.zeros(4*SR)
        cues = np.array([[0., .85], [1.25, 1.8], [2.12, 2.8], [3.22, 4.]])
        for a, b in cues:
            x[round(a*SR):round(b*SR)] = .18
        x[round(1.8*SR):round(2.12*SR)] = .01  # audible breath, not a gap
        y, fixed = _extend_quiet_gaps(x, cues, 4.5)
        self.assertAlmostEqual(len(y)/SR, 4.5*.92+.001, places=4)
        np.testing.assert_allclose(fixed[:, 1]-fixed[:, 0], cues[:, 1]-cues[:, 0])
        self.assertAlmostEqual(fixed[2, 0]-fixed[1, 1], .32)
        self.assertEqual(fixed[0, 0], 0.)
        np.testing.assert_array_equal(x[x!=0], y[y!=0])
        self.assertLessEqual(max(fixed[1:,0]-fixed[:-1,1]), .55)
        with self.assertRaisesRegex(ValueError, 'duration'):
            _extend_quiet_gaps(x, cues, 5.)
        with self.assertRaisesRegex(ValueError, 'duration'):
            _extend_quiet_gaps(np.ones_like(x), cues, 4.5)

    @unittest.skipUnless(shutil.which('ffmpeg'), 'requires ffmpeg')
    def test_two_short_recording_lengths_pass_without_relaxing_limits(self):
        for seconds, count in ((25.8033, 19), (24.7742, 18)):
            with self.subTest(count=count):
                cues = np.array([[i*seconds/count, (i+1)*seconds/count-.25] for i in range(count)])
                x = np.zeros(round(SR * seconds))
                for a,b in cues:
                    x[round(SR*a):round(SR*b)] = .1
                y, marks, speed = _fit(x,cues)
                self.assertGreaterEqual(len(y)/SR, count*1.5)
                self.assertLessEqual(len(y)/SR, count*1.5+.25)
                self.assertGreaterEqual(speed, .92)
                self.assertTrue(np.all(marks[1:,0] > marks[:-1,1]))

    def test_presence_is_gentle_and_does_not_shift_the_timeline(self):
        gains = {}
        for hz in (137, 1500, 2650, 4000, 11000):
            x = .1 * np.sin(2*np.pi*hz*np.arange(SR)/SR)
            y = _presence(x)
            self.assertEqual(x.shape, y.shape)
            gains[hz] = 20 * np.log10(np.std(y[SR//2:]) / np.std(x[SR//2:]))
        self.assertAlmostEqual(gains[2650], 2., delta=.01)
        self.assertTrue(.8 < gains[1500] < 2. and .8 < gains[4000] < 2.)
        self.assertLess(gains[137], .02)
        self.assertLess(gains[11000], .2)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_duration_floor_and_encoded_mix(self):
        lines = self.render(spoken=1.35, gap=.3)
        self.assertGreaterEqual(lines[-1]["end"], 25.)
        self.assertLessEqual(lines[-1]["end"], 60.)
        self.assertGreater(lines[0]["speed"], lines[1]["speed"])
        mix(self.folder, lines, "industry")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(self.folder/"mix.wav"),
                        "-c:a", "aac", "-b:a", "192k", str(self.folder/"film.mp4")], check=True)
        report = {"errors": [], "warnings": []}
        _audio(self.folder, lines, [], report)
        self.assertEqual(report["errors"] + report["warnings"], [])
        self.assertLessEqual(report["sound"]["max_abs_lag_ms"], 80)


if __name__ == "__main__":
    unittest.main()
