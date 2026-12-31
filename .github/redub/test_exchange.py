"""Offline-only exchange checks. All videos, jobs and reservation times are fixtures."""
import importlib.util
import json
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit


def setUpModule():
    global pub, c, r, x
    offline = AssertionError('Unexpected external access')
    for guard in (patch('os.environ', {}), patch('socket.getaddrinfo', side_effect=offline),
                  patch('socket.socket.connect', side_effect=offline)):
        unittest.enterModuleContext(guard)
    spec = importlib.util.spec_from_file_location('publish', Path(__file__).with_name('publish.py'))
    pub = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pub)
    c, r = pub.c, pub.r
    for module, field in ((c, 'request'), (c, 'auth'), (c, 'ledger'), (r, 'roster'),
                          (r, 'inventory'), (pub, 'current'), (pub, 'store')):
        unittest.enterModuleContext(patch.object(module, field, side_effect=offline))
    x = pub.exchange()


def video(vid, title, topic, voice, slot=None):
    status = dict(privacyStatus='private', uploadStatus='processed', license='youtube',
                  embeddable=True, publicStatsViewable=True, selfDeclaredMadeForKids=False,
                  containsSyntheticMedia=True)
    if slot:
        # YouTube returns UTC while the internal ledger uses Korean local time.
        status['publishAt'] = c.parse(slot).astimezone(c.UTC).isoformat().replace('+00:00', 'Z')
    snippet = dict(title=title, channelId=c.CHANNEL, tags=['kd-'+topic],
                   publishedAt='2026-12-31T11:30:00Z', liveBroadcastContent='none',
                   description='AI로 합성한 한국어 내레이션 · '+voice+' | 내레이션 전용')
    return dict(id=vid, snippet=snippet, status=status, etag='test-'+vid,
                contentDetails=dict(caption='false', duration='PT38S'))


class Fixture(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(x.p, 'now', return_value=c.parse('2027-01-01T00:20:00+09:00')))
        self.videos, self.roster, self.jobs = {}, {}, {}
        for i, clock in enumerate(('10:00', '12:30', '20:00')):
            original, old = f'original-{i}', f'old-{i}'
            title, topic = f'연습용 제목 {i}', c.fingerprint(f'연습용 주제 {i}')
            key = r.digest(original)
            slot = f'2027-01-01T{clock}:00+09:00'
            self.roster[key] = dict(key=key, topic=topic, title=c.fingerprint(title),
                                    slot=f'2027-01-10T{clock}:00+09:00', captions=False)
            self.jobs[key] = dict(video=r.digest(old), state='confirmed', topic=topic, slot=slot,
                                  category=('technology', 'food', 'history')[i],
                                  reservedAt='2026-12-31T20:30:00+09:00', sha256=r.digest('test-'+old))
            self.videos[original] = video(original, title, topic, 'Supertonic 3 F1')
            self.videos[old] = video(old, title, topic, 'Typecast 미소', slot)


class Exchange(Fixture):
    def test_matching_three_does_not_mutate_inputs(self):
        inputs = self.videos, self.roster, self.jobs
        snapshot = deepcopy(inputs)
        x.verify(*inputs)
        self.assertEqual(inputs, snapshot)

    def test_final_three_require_new_voice_and_no_old_reservation(self):
        for i in range(3):
            previous = self.videos[f'old-{i}']
            del previous['status']['publishAt']
            job = self.jobs[r.digest(f'original-{i}')]
            vid = f'new-{i}'
            job.update(video=r.digest(vid), sha256=r.digest('test-'+vid),
                       reservedAt='2027-01-01T00:05:00+09:00')
            self.videos[vid] = video(vid, previous['snippet']['title'], job['topic'],
                                     'Typecast 재준', job['slot'])
        x.verify(self.videos, self.roster, self.jobs, fresh=True)
        with self.assertRaises(c.Closed):
            x.verify(self.videos, self.roster, self.jobs)
        self.videos['old-2']['status']['publishAt'] = self.videos['new-2']['status']['publishAt']
        with self.assertRaises(c.Closed):
            x.verify(self.videos, self.roster, self.jobs, fresh=True)

    def test_changed_predecessor_is_held(self):
        for field, change in (
            ('snippet', dict(channelId='another channel')),
            ('snippet', dict(title='다른 제목')),
            ('snippet', dict(tags=['kd-'+'a'*24])),
            ('snippet', dict(description='Typecast 재준')),
            ('snippet', dict(liveBroadcastContent='upcoming')),
            ('status', dict(privacyStatus='public')),
            ('status', dict(privacyStatus='unlisted')),
            ('status', dict(uploadStatus='rejected')),
            ('status', dict(publishAt='2027-01-01T10:01:00+09:00')),
        ):
            with self.subTest(field=field, change=change):
                videos = deepcopy(self.videos)
                videos['old-0'][field].update(change)
                with self.assertRaises(c.Closed):
                    x.verify(videos, self.roster, self.jobs)

    def test_missing_or_wrong_identity_is_held(self):
        for vid in ('original-1', 'old-1'):
            videos = deepcopy(self.videos)
            del videos[vid]
            with self.subTest(missing=vid), self.assertRaises(c.Closed):
                x.verify(videos, self.roster, self.jobs)
        jobs = deepcopy(self.jobs)
        jobs[r.digest('original-1')]['video'] = r.digest('old-0')
        with self.assertRaises(c.Closed):
            x.verify(self.videos, self.roster, jobs)

    def test_foreign_reservation_cannot_be_claimed_or_cleared(self):
        for clock in ('10:00', '17:30'):
            with self.subTest(clock=clock):
                other = video('unrelated', '별도 예약', 'b'*24, '별도 음성',
                              f'2027-01-01T{clock}:00+09:00')
                with self.assertRaises(c.Closed):
                    x.verify({**self.videos, 'unrelated':other}, self.roster, self.jobs)


class Apply(Fixture):
    """In-memory owner API and compare-and-swap ledger; no archive or film files."""
    def setUp(self):
        super().setUp()
        self.start = deepcopy(self.videos)
        self.config = dict(originals=list(self.roster), exchange='2027-01-01', recordedOn='2026-12-31')
        self.state = dict(clearedAt='2026-12-31T20:00:00+09:00', jobs=deepcopy(self.jobs))
        self.revision = 0
        self.sessions, self.sent, self.updates = {}, [], []
        self.fail_last = None
        self.enterContext(patch.object(x, 'PREVIOUS', r.digest(json.dumps(self.jobs, sort_keys=True))))
        self.enterContext(patch.object(x, 'notice'))
        self.enterContext(patch.object(x.p, 'current', side_effect=lambda: (self.revision, deepcopy(self.state))))
        self.enterContext(patch.object(x.p, 'store', side_effect=self.store))
        self.enterContext(patch.object(x.p, 'reviewed', side_effect=self.reviewed))
        self.enterContext(patch.object(c, 'ledger', return_value=('test', c.Reservations())))
        self.enterContext(patch.object(c, 'request', side_effect=self.request))
        self.enterContext(patch.object(r, 'inventory', side_effect=lambda token: deepcopy(self.videos)))
        # cancel_one checks its own wall clock through r.matches.
        clock = SimpleNamespace(now=lambda tz: x.p.now().astimezone(tz))
        self.enterContext(patch.object(r, 'dt', SimpleNamespace(datetime=clock)))
        self.enterContext(patch('time.sleep', side_effect=AssertionError('Unexpected polling')))

    def store(self, revision, state):
        self.assertEqual(revision, self.revision)
        self.state = deepcopy(state)
        self.revision += 1
        return self.revision

    def reviewed(self, folder, source):
        i = self.config['originals'].index(source['key'])
        item = dict(sha256=r.digest(f'new-media-{i}'), category=self.jobs[source['key']]['category'],
                    variant='story', topic=f'연습용 주제 {i}')
        meta = dict(title=f'연습용 제목 {i}', description='Typecast 재준')
        path = Mock()
        path.read_bytes.return_value = bytes([i])
        path.stat.return_value.st_size = 1
        return item, meta, path

    def request(self, url, method='GET', token='', body=None, headers=None, label='', session=False):
        self.assertEqual(token, 'fixture')
        if method == 'GET' and url.startswith(c.API+'videos?'):
            ids = parse_qs(urlsplit(url).query)['id'][0].split(',')
            return dict(items=[deepcopy(self.videos[vid]) for vid in ids])
        if method == 'POST' and label == 'Begin insert':
            self.assertIs(session, True)
            self.assertEqual(body['status']['privacyStatus'], 'private')
            self.assertNotIn('publishAt', body['status'])
            i = len(self.sessions)
            self.assertLess(i, 3)
            location = f'https://www.googleapis.com/upload/youtube/fixture/{i}'
            self.sessions[location] = (i, deepcopy(body))
            return location
        if method == 'PUT' and url in self.sessions:
            i, payload = self.sessions[url]
            self.assertEqual(body, bytes([i]))
            key = self.config['originals'][i]
            job = self.state['jobs'][key]
            self.assertEqual((job['state'], job['phase']), ('pending', 'sending'))
            self.assertEqual(self.state['superseded'][key], self.jobs[key])
            self.assertNotIn(i, self.sent)
            self.sent.append(i)
            if i == 2 and self.fail_last == 'rejected':
                raise c.Closed('Send private replacement HTTP 403 forbidden')
            vid = f'new-{i}'
            new = video(vid, '', job['topic'], '')
            new['snippet'].update(payload['snippet'])
            new['status'].update(payload['status'])
            self.videos[vid] = new
            if i == 2 and self.fail_last == 'lost':
                raise c.Closed('Send private replacement response unconfirmed')
            return dict(id=vid)
        if method == 'PUT' and url == c.API+'videos?part=status':
            self.assertEqual(self.sent, [0, 1, 2])
            if not self.updates:
                self.assertTrue(all(row.get('phase') in ('private', 'exchanging')
                                    for row in self.state['jobs'].values()))
            vid = body['id']
            self.assertRegex(vid, r'^(old|new)-[012]$')
            previous = self.videos[vid]
            self.assertEqual(headers, {'If-Match':previous['etag']})
            self.assertEqual(body['status']['privacyStatus'], 'private')
            self.assertEqual('publishAt' in body['status'], vid.startswith('new-'))
            self.updates.append(vid)
            previous['status'] = dict(body['status'], uploadStatus='processed')
            previous['etag'] += '-changed'
            return deepcopy(previous)
        self.fail('Unexpected request in offline simulation')

    def apply(self):
        x.apply('fixture', self.config, self.roster)

    def test_verified_exchange_keeps_all_three_slots_and_originals(self):
        self.apply()
        self.assertEqual(self.updates, ['old-0','new-0','old-1','new-1','old-2','new-2'])
        self.assertEqual(self.state['superseded'], self.jobs)
        for i, key in enumerate(self.config['originals']):
            job = self.state['jobs'][key]
            self.assertEqual((job['state'], job['video'], job['voice']),
                             ('confirmed', r.digest(f'new-{i}'), '재준'))
            self.assertNotIn('phase', job)
            self.assertEqual(self.start[f'original-{i}'], self.videos[f'original-{i}'])
            self.assertTrue(r.private(self.videos[f'old-{i}']))
            self.assertEqual(self.videos[f'new-{i}']['status']['publishAt'],
                             self.start[f'old-{i}']['status']['publishAt'])
        self.assertEqual(pub.quota(self.state, c.Reservations(), x.p.now()), 0)

    def assert_last_upload_held(self, failure):
        self.fail_last = failure
        with self.assertRaises(c.Closed):
            self.apply()
        last = self.state['jobs'][self.config['originals'][-1]]
        self.assertEqual((last['state'], last['phase']), ('pending', 'sending'))
        self.assertEqual('new-2' in self.videos, failure == 'lost')
        checkpoint = deepcopy(self.state)
        with self.assertRaises(c.Closed):
            self.apply()
        self.assertEqual(self.state, checkpoint)
        self.assertEqual(self.sent, [0, 1, 2])
        self.assertEqual(self.updates, [])
        for vid, original in self.start.items():
            self.assertEqual(self.videos[vid], original)
        for vid in self.videos.keys() - self.start.keys():
            self.assertTrue(r.private(self.videos[vid]))

    def test_third_media_rejected_never_unschedules_or_resends(self):
        self.assert_last_upload_held('rejected')

    def test_third_media_accepted_but_receipt_lost_never_unschedules_or_resends(self):
        self.assert_last_upload_held('lost')

    def test_before_midnight_no_attempt_even_with_quota(self):
        x.p.now.return_value = c.parse('2026-12-31T23:59:59+09:00')
        for job in self.state['jobs'].values():
            job['reservedAt'] = '2026-12-30T20:30:00+09:00'
        x.PREVIOUS = r.digest(json.dumps(self.state['jobs'], sort_keys=True))
        self.assertEqual(pub.quota(self.state, c.Reservations(), x.p.now()), 3)
        with self.assertRaises(c.Closed):
            self.apply()
        self.assertEqual(self.revision, 0)
        self.assertFalse(self.sessions or self.sent or self.updates)
        self.assertEqual(self.start, self.videos)


class SharedBudget(unittest.TestCase):
    def test_kst_midnight_includes_superseded_attempts(self):
        before = c.parse('2026-12-31T14:59:59Z')
        after = c.parse('2026-12-31T15:00:00Z')
        spent = dict(state='confirmed', reservedAt='2026-12-31T14:59:58Z')
        legacy = c.Reservations({'legacy': spent.copy()})
        state = dict(jobs={'current':spent.copy()}, superseded={'old':spent.copy()})
        self.assertEqual(pub.quota(state, legacy, before), 0)
        self.assertEqual(pub.quota(state, legacy, after), 3)
        state['superseded']['old']['reservedAt'] = after.isoformat()
        self.assertEqual(pub.quota(state, legacy, after), 2)
        state['jobs']['new'] = dict(state='pending', reservedAt='2026-12-31T15:00:00Z')
        self.assertEqual(pub.quota(state, legacy, after), 1)


if __name__ == '__main__':
    unittest.main()
