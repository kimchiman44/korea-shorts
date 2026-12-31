"""Offline commercial narration tests. No credentials or network required."""
import base64
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from studio import typecast_api as tc


VOICE = tc.narrator.VOICE
STOCK = dict(voice_id=VOICE, voice_type='original', voice_name={'kor': '재준'},
             gender='male', age='middle_age', models=[dict(version=tc.MODEL)])
SCRIPT = ['한국의', '기술입니다.']


def recording(text):
    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as f:
        f.setparams((1, 2, 24000, 0, 'NONE', ''))
        f.writeframes(b'\x00\x30\x00\xd0' * 12000)
    chars = [dict(start=i / len(text), end=(i + 1) / len(text), text=c)
             for i, c in enumerate(text)]
    return dict(audio_format='wav', audio_duration=1, characters=chars,
                audio=base64.b64encode(buffer.getvalue()).decode())


class BatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name)
        self.charges = []
        self.account = dict(plan='lite', credits=dict(plan_credits=200000, used_credits=0))
        self.voices = [STOCK]
        self.generate = recording
        self.api = self.enterContext(patch.object(tc, '_api', side_effect=self.fake))

    def fake(self, path, body=None):
        if path == '/v1/users/me/subscription':
            return self.account
        if path.startswith('/v3/voices?'):
            return self.voices
        if path.startswith('/v1/voices/recommendations?'):
            return [dict(voice_id='uc_private'), dict(voice_id=VOICE)]
        self.assertEqual(path, '/v1/text-to-speech/with-timestamps?granularity=char')
        self.assertEqual(body['language'], 'kor')
        self.assertEqual(body['voice_id'], VOICE)
        self.assertEqual(body['output'], dict(audio_format='wav', target_lufs=-18, audio_tempo=1.04, audio_pitch=0))
        self.assertEqual(body['prompt'], dict(emotion_type='smart'))
        self.assertEqual(body['model'], 'ssfm-v31')
        self.charges.append(body['text'])
        return self.generate(body['text'])

    def batch(self, scripts=(SCRIPT,), cap=300):
        return tc.synthesize_batch(scripts, self.cache, max_credits=cap)

    def test_continuous_audio_reuse_across_calls_and_duplicate_scripts(self):
        result, duplicate = self.batch([SCRIPT, SCRIPT], tc.estimate(SCRIPT))
        repeated, = self.batch(cap=0)
        self.assertEqual(self.charges, ['한국의 기술입니다.'])
        self.assertEqual(result['timings'], [(0., .3), (.4, 1.)])
        self.assertEqual(result['duration'], 1.)
        self.assertTrue(result['wav'].is_file())
        self.assertEqual([r['credits'] for r in (result, duplicate, repeated)], [10, 0, 0])
        self.assertEqual(tc.choose_voice('재준'), VOICE)

    def test_no_swapped_clone_female_or_child(self):
        for fields in [dict(voice_type='custom'), dict(voice_id='uc_private'),
                       dict(gender='female'), dict(age='child'), dict(voice_name={'kor':'다른 보이스'}), dict(models=[])]:
            self.voices = [{**STOCK, **fields}]
            with self.assertRaises(tc.TypecastError):
                self.batch()
        self.assertFalse(self.charges)

    def test_voice_is_pinned_and_old_cache_is_preserved(self):
        path = self.cache / 'voice.id'
        path.write_text('tc_677f2ac4934cbfb52bee8a9c')
        with self.assertRaises(tc.TypecastError):
            self.batch()
        self.assertEqual(path.read_text(), 'tc_677f2ac4934cbfb52bee8a9c')
        self.assertFalse(self.charges)
        with self.assertRaises(tc.TypecastError):
            tc.choose_voice('미소')

    def test_subscription_validation(self):
        for plan in ['free', 'custom', '', None]:
            self.account['plan'] = plan
            with self.assertRaises(tc.TypecastError):
                self.batch()
        self.account['plan'] = 'plus'
        for used in [-1, True, '0', None, 210000]:
            self.account['credits']['used_credits'] = used
            with self.assertRaises(tc.TypecastError):
                self.batch()
        self.assertFalse(self.charges)

    def test_preflight_margin_total_and_recheck(self):
        with self.assertRaises(tc.TypecastError):
            self.batch([SCRIPT, ['우리나라']], cap=12)
        self.account['credits']['used_credits'] = 199000
        with self.assertRaises(tc.TypecastError):
            self.batch()
        self.assertFalse(self.charges)
        with patch.object(tc, 'remaining', side_effect=[100000, 99999, 0]):
            with self.assertRaises(tc.TypecastError):
                self.batch([SCRIPT, ['우리나라']])
        self.assertEqual(len(self.charges), 1)

    def test_timeout_never_posted_twice_or_bypassed(self):
        def timeout(text):
            raise tc.TypecastError('response unconfirmed')
        self.generate = timeout
        with self.assertRaises(tc.TypecastError):
            self.batch()
        self.assertEqual(len(list(self.cache.glob('*/requested'))), 1)
        with self.assertRaises(tc.TypecastError):
            self.batch([['다른 영상'], SCRIPT])
        self.assertEqual(len(self.charges), 1)

    def test_corrupted_audio_stops_without_rebilling(self):
        result, = self.batch()
        result['wav'].write_bytes(b'bad')
        with self.assertRaises(tc.TypecastError):
            self.batch()
        self.assertEqual(len(self.charges), 1)

    def test_misalignment_retains_wav_without_approving(self):
        self.generate = lambda text: recording(text + '오류')
        for _ in range(2):
            with self.assertRaises(tc.TypecastError):
                self.batch()
        self.assertEqual(len(self.charges), 1)
        self.assertEqual(len(list(self.cache.glob('*/voice.wav'))), 1)
        self.assertFalse(list(self.cache.glob('*/timing.json')))

    def test_reject_invalid_lines_before_sending(self):
        for lines in [[], ['한' * 2001], ['일\n이'], [''], ['english'], '한글']:
            with self.assertRaises(tc.TypecastError):
                self.batch([lines])
        self.api.assert_not_called()


class TransportTests(unittest.TestCase):
    @patch.dict(os.environ, {'TYPECAST_API_KEY': 'test-credential'})
    @patch.object(tc, 'build_opener')
    def test_redirect_and_exception_cannot_leak_or_retry(self, connection):
        client = connection.return_value
        client.open.return_value.__enter__.return_value.status = 307
        with self.assertRaisesRegex(tc.TypecastError, 'HTTP 307'):
            tc._api('/v1/test', {})
        self.assertIsInstance(connection.call_args.args[0], tc._NoRedirect)
        client.open.assert_called_once()
        self.assertEqual(client.open.call_args.args[0].host, 'api.typecast.ai')
        self.assertIsNone(tc._NoRedirect().redirect_request(None, None, 307, None, None, 'https://elsewhere.invalid'))
        client.open.side_effect = OSError('test-credential')
        with self.assertRaises(tc.TypecastError) as caught:
            tc.remaining()
        self.assertNotIn('test-credential', str(caught.exception))

    @patch.dict(os.environ, {'TYPECAST_API_KEY': ''})
    @patch.object(tc, 'build_opener')
    def test_key_required(self, connection):
        with self.assertRaises(tc.TypecastError):
            tc.remaining()
        connection.assert_not_called()


if __name__ == '__main__':
    unittest.main()
