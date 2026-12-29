"""Offline contract tests. No credentials, API calls or posting."""
import datetime as dt
import json
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from . import insights as m


def report(names, rows):
    return {'columnHeaders': [{'name': name} for name in names], 'rows': rows}


def curves():
    # Intentionally vary row and column order. Replays at the start exceed 100%.
    return report(m.CURVE[::-1], [[1.5-i*.01, i/100] for i in range(100, 0, -1)])


def public_video(index, duration='PT35S'):
    return dict(id=f'public{index:05}', snippet=dict(channelId=m.BENCHMARK, title='한국 과학 1위?',
                publishedAt='2026-12-22T05:00:00Z'), contentDetails=dict(duration=duration),
                status=dict(privacyStatus='public'), statistics=dict(viewCount='1000'))


def benchmark(videos):
    return Mock(side_effect=[
        dict(items=[dict(id=m.BENCHMARK, contentDetails=dict(relatedPlaylists=dict(uploads='UU' + 'b'*22)))]),
        dict(items=[dict(contentDetails=dict(videoId=item['id'])) for item in videos]),
        dict(items=videos)
    ])


class ReadOnlyBridge(unittest.TestCase):
    today = dt.date(2026, 12, 29)

    def setUp(self):
        self.rows = [[f'private{i:04}', 1000-i*100, 80+i] for i in range(8)]
        self.durations = {v: 40 for v, _, _ in self.rows}
        self.styles = {v: ('story' if i < 5 else 'tribute-brisk') for i, (v, *_) in enumerate(self.rows)}
        self.sections = {v: 'food' for v in self.durations}
        self.get = Mock(side_effect=[report(m.SUMMARY, [[10000, 20, 3, 92.5]])] + [curves()]*4)
        self.yt = benchmark([public_video(i) for i in range(4)])

    def collect(self):
        return m.collect(self.yt, self.get, 'test-secret', self.today, self.styles,
                         self.durations, self.sections, rows=self.rows)

    def test_data_minimization_budgets_and_units(self):
        data = self.collect()
        self.assertFalse(data['warnings'])
        self.assertNotIn('private', json.dumps(data))
        self.assertNotIn('test-secret', json.dumps(data))
        self.assertEqual(data['channel']['netSubscribers'], 17)
        self.assertEqual(data['channel']['subsPer1000'], 2)
        self.assertEqual(data['sections']['food'], dict(videos=5, views=4000, medianViewPercentage=82))
        self.assertEqual(data['sections']['tribute']['videos'], 3)
        self.assertEqual([c['section'] for c in data['curves']], ['food', 'tribute', 'food', 'tribute'])
        points = data['curves'][0]['points']
        self.assertEqual((points[0], points[-1]), ([.4, 149.0], [40, 50.0]))
        self.assertEqual(len(points), 100)
        self.assertEqual(self.get.call_count, 5)
        for i, call in enumerate(self.get.call_args_list):
            self.assertEqual(len(call.args), 1)
            self.assertEqual(call.kwargs, dict(token='test-secret', label='Insights'))
            self.assertEqual(call.args[0].split('?')[0], m.ANALYTICS)
            params = parse_qs(urlsplit(call.args[0]).query)
            self.assertEqual(params['ids'], ['channel==MINE'])
            self.assertEqual(params['startDate'], ['2026-11-27'])
            self.assertEqual(params['endDate'], ['2026-12-26'])
            if i:
                self.assertEqual(params['dimensions'], ['elapsedVideoTimeRatio'])
                self.assertEqual(params['metrics'], ['audienceWatchRatio'])
                self.assertRegex(params['filters'][0], r'^video==private\d{4}$')
            else:
                self.assertNotIn('dimensions', params)
        self.assertEqual([c.args[1] for c in self.yt.call_args_list], ['channels','playlistItems','videos'])
        self.assertEqual(self.yt.call_args_list[0].kwargs['id'], m.BENCHMARK)
        self.assertEqual(self.yt.call_args_list[1].kwargs['maxResults'], 50)
        self.assertEqual(len(data['competitors']), 4)

    def test_public_age_privacy_format_and_ownership(self):
        v = [public_video(i) for i in range(11)]
        v[0]['snippet']['publishedAt'] = '2026-12-26T15:00:00Z'  # KST 27, too young
        v[1]['snippet']['publishedAt'] = '2026-12-14T14:59:00Z'  # KST 14, too old
        v[2]['snippet']['channelId'] = 'another'
        v[3]['status']['privacyStatus'] = 'unlisted'
        v[4]['contentDetails']['duration'] = 'PT1M1S'
        v[5]['snippet']['liveBroadcastContent'] = 'live'
        v[6]['statistics']['viewCount'] = 'NaN'
        v[7]['snippet']['title'] = ['bad']
        v[8]['id'] = 'x&external=true'
        v[9]['contentDetails']['duration'] = 'PT24S'
        v[10]['contentDetails']['duration'] = 'PT1M'
        v[10]['snippet']['title'] = '한글\u202e\n  11,172자'
        self.yt = benchmark(v + [v[-1]])
        data = self.collect()
        self.assertNotIn('external', self.yt.call_args.kwargs['id'])
        self.assertEqual(data['competitors'], [dict(channel='끝에서 끝까지',
                         title='한글 11,172자', views=1000, duration=60, ageDays=7,
                         publishedAt='2026-12-22T05:00:00+00:00',
                         url='https://www.youtube.com/watch?v=public00010')])
        self.assertIn('benchmark_thin', data['warnings'])

    def test_missing_and_malformed_data_do_not_fabricate_metrics(self):
        self.get = Mock(side_effect=[report(m.SUMMARY, [[None, 2, 3, 50]]),
                                     report(m.CURVE, [[.1, .9]]*100), report(m.CURVE, []),
                                     RuntimeError('test-secret'), curves()])
        data = self.collect()
        self.assertEqual(data['channel'], {})
        self.assertEqual(len(data['curves']), 1)
        self.assertEqual(len(data['competitors']), 4)
        self.assertIn('summary_unavailable', data['warnings'])
        self.assertIn('curve_unavailable', data['warnings'])
        self.assertNotIn('test-secret', json.dumps(data))

    def test_insufficient_evidence_or_private_rows_not_queried(self):
        self.rows = [None, ['private0000', 49, 80], ['private0001', 51, float('nan')],
                     ['invalid&tag', 99, 80], ['private0003', 100, None], ['unknown1234', 91, 4]]
        self.yt = Mock(return_value=dict(items=[dict(id='unexpected')]))
        self.get = Mock(return_value=report(m.SUMMARY, [[0, 0, 1, 0]]))
        data = self.collect()
        self.assertEqual(data['channel']['netSubscribers'], -1)
        self.assertIsNone(data['channel']['subsPer1000'])
        self.assertFalse(data['sections'] or data['curves'] or data['competitors'])
        self.assertEqual(self.yt.call_count, 1)
        self.assertEqual(self.get.call_count, 1)

    def test_optional_deadline_prevents_more_network_calls(self):
        with patch.object(m.time, 'monotonic', side_effect=[1] + [40]*20):
            data = self.collect()
        self.get.assert_not_called()
        self.yt.assert_not_called()
        self.assertTrue(data['sections'])
        self.assertFalse(data['channel'] or data['curves'] or data['competitors'])


if __name__ == '__main__':
    unittest.main()
