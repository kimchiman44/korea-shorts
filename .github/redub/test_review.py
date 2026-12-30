import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('review',Path(__file__).with_name('channel_review.py'))
r=importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
c=r.c


class Review(unittest.TestCase):
    def setUp(self):
        self.video=dict(id='original',snippet=dict(channelId=c.CHANNEL,title='original'),
            status=dict(privacyStatus='private',license='youtube',embeddable=True,publicStatsViewable=True,
                        selfDeclaredMadeForKids=False,containsSyntheticMedia=True,publishAt='2099-01-01T10:00:00+09:00'),
            contentDetails={})
        self.record=r.record(self.video)

    def test_update_preserves_original(self):
        after=dict(self.video,status=r.preserved(self.video))
        with patch.object(c,'yt',side_effect=[dict(items=[self.video]),dict(items=[after])]),patch.object(c,'request') as req:
            r.cancel_one('mock','original',self.record)
            req.assert_called_once()
            self.assertEqual(req.call_args.kwargs['body'],dict(id='original',status=after['status']))
            self.assertEqual(req.call_args.args[1],'PUT')

    def test_public_rescheduled_live_and_wrong_id_are_protected(self):
        cases=[dict(self.video,status={**self.video['status'],**fields}) for fields in
               [dict(privacyStatus='public'),dict(privacyStatus='unlisted'),dict(publishAt='2099-02-02T10:00:00Z'),dict(publishAt='')]]
        cases.extend(dict(self.video,snippet={**self.video['snippet'],**fields}) for fields in
                     [dict(channelId='other'),dict(liveBroadcastContent='upcoming'),dict(title='replacement')])
        cases.append(dict(self.video,id='other'))
        for item in cases:
            with patch.object(c,'yt',return_value=dict(items=[item])),patch.object(c,'request') as req:
                with self.assertRaises(c.Closed):
                    r.cancel_one('mock','original',self.record)
                req.assert_not_called()

    def test_no_permission_no_update(self):
        with patch.object(r,'roster',return_value={self.record['key']:self.record}), \
             patch.object(r,'inventory',return_value={'original':self.video}),patch.object(c,'request') as req:
            self.assertFalse(r.cancel('mock',can_edit=False))
            req.assert_not_called()

    def test_snapshot(self):
        self.assertEqual(len(r.roster()),62)


if __name__=='__main__':
    unittest.main()
