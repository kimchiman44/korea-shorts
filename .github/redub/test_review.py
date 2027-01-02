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
        with patch.object(c,'yt',side_effect=[dict(items=[self.video]),dict(items=[after])]), \
             patch.object(c,'request',return_value=dict(id='original',status=after['status'])) as req:
            r.cancel_one('mock','original',self.record)
            req.assert_called_once()
            self.assertEqual(req.call_args.kwargs['body'],dict(id='original',status=after['status']))
            self.assertEqual(req.call_args.args[1],'PUT')

    def test_eventual_read_and_write_only_disclosure(self):
        status=r.preserved(self.video)
        after=dict(self.video,status={k:v for k,v in status.items() if k!='containsSyntheticMedia'})
        responses=[dict(items=[v]) for v in (self.video,self.video,after)]
        with patch.object(c,'yt',side_effect=responses), \
             patch.object(c,'request',return_value=dict(id='original',status=status)) as req, \
             patch.object(r.time,'sleep') as sleep:
            r.cancel_one('mock','original',self.record)
            req.assert_called_once()
            sleep.assert_called_once_with(1)

    def test_omitted_optional_fields_are_preserved_by_api(self):
        self.video['status'].pop('selfDeclaredMadeForKids')
        self.video['status'].pop('containsSyntheticMedia')
        status=r.preserved(self.video)
        after=dict(self.video,status={**status,'selfDeclaredMadeForKids':False})
        with patch.object(c,'yt',side_effect=[dict(items=[self.video]),dict(items=[after])]), \
             patch.object(c,'request',return_value=dict(id='original',status=status)) as req:
            r.cancel_one('mock','original',self.record)
            self.assertNotIn('containsSyntheticMedia',req.call_args.kwargs['body']['status'])
            self.assertNotIn('selfDeclaredMadeForKids',req.call_args.kwargs['body']['status'])

    def test_changed_setting_or_unremoved_schedule_is_not_accepted(self):
        status=r.preserved(self.video)
        for current in ({**status,'embeddable':False}, self.video['status']):
            after=dict(self.video,status=current)
            with patch.object(c,'yt',side_effect=[dict(items=[self.video])]+[dict(items=[after])]*6), \
                 patch.object(c,'request',return_value=dict(id='original',status=status)) as req, \
                 patch.object(r.time,'sleep'),patch('builtins.print'):
                with self.assertRaisesRegex(c.Closed,'Private status not confirmed'):
                    r.cancel_one('mock','original',self.record)
                req.assert_called_once()

    def test_rescheduled_or_public_after_write_is_not_accepted(self):
        status=r.preserved(self.video)
        for fields in (dict(publishAt='2099-02-01T10:00:00Z'),dict(privacyStatus='public')):
            after=dict(self.video,status={**status,**fields})
            with patch.object(c,'yt',side_effect=[dict(items=[self.video]),dict(items=[after])]), \
                 patch.object(c,'request',return_value=dict(id='original',status=status)) as req:
                with self.assertRaises(c.Closed):
                    r.cancel_one('mock','original',self.record)
                req.assert_called_once()

    def test_receipt_mismatch_is_not_accepted(self):
        status=r.preserved(self.video)
        for receipt in (dict(id='other',status=status),dict(id='original',status={**status,'containsSyntheticMedia':False})):
            with patch.object(c,'yt',return_value=dict(items=[self.video])), \
                 patch.object(c,'request',return_value=receipt) as req:
                with self.assertRaises(c.Closed):
                    r.cancel_one('mock','original',self.record)
                req.assert_called_once()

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

    @patch('builtins.print')
    def test_no_permission_no_update(self, _print):
        with patch.object(r,'roster',return_value={self.record['key']:self.record}), \
             patch.object(r,'inventory',return_value={'original':self.video}),patch.object(c,'request') as req:
            self.assertFalse(r.cancel('mock',can_edit=False))
            req.assert_not_called()

    def test_snapshot(self):
        self.assertEqual(len(r.roster()),62)


pubspec=importlib.util.spec_from_file_location('publish',Path(__file__).with_name('publish.py'))
pub=importlib.util.module_from_spec(pubspec)
pubspec.loader.exec_module(pub)


class Reissue(unittest.TestCase):
    def setUp(self):
        self.now=pub.c.parse('2026-12-30T21:00:00+09:00')
        self.state=dict(jobs={},clearedAt=None)
        self.original=dict(id='before',snippet=dict(title='subject',tags=['kd-'+'a'*24],channelId=c.CHANNEL),
                           status=dict(privacyStatus='private',uploadStatus='processed'))
        self.source=dict(key=r.digest('before'),title=c.fingerprint('subject'),topic='a'*24)

    def test_budget_counts_both_ledgers_and_pending(self):
        legacy=pub.c.Reservations(pub.c.read(r.root/'daily/ledger.json')['slots'])
        self.assertEqual(pub.quota(self.state,legacy,self.now),0)
        tomorrow=self.now+pub.dt.timedelta(days=1)
        self.assertEqual(pub.quota(self.state,legacy,tomorrow),3)
        self.state['jobs']['a']=dict(reservedAt=tomorrow.isoformat(),state='pending')
        self.assertEqual(pub.quota(self.state,legacy,tomorrow),2)
        self.state['retryAfter']=(tomorrow+pub.dt.timedelta(hours=1)).isoformat()
        self.assertEqual(pub.quota(self.state,legacy,tomorrow),0)

    def test_narration_change_keeps_both_attempts_on_their_own_dates(self):
        before=self.now
        after=before+pub.dt.timedelta(days=1)
        self.state['superseded']={str(i):dict(reservedAt=before.isoformat()) for i in range(3)}
        self.state['jobs']={str(i):dict(reservedAt=after.isoformat(),state='confirmed') for i in range(3)}
        for day in (before,after):
            self.assertEqual(pub.quota(self.state,{},day),0)
        self.assertEqual(pub.quota(self.state,{},after+pub.dt.timedelta(days=1)),3)

    def test_slot_spacing_and_capacity(self):
        t=self.now.replace(hour=1)
        slots=[]
        for index in range(3):
            reserved=pub.slot({},self.state,t)
            slots.append(reserved[11:16])
            self.state['jobs'][index]={'slot':reserved}
        self.assertEqual(slots,['10:00','12:30','20:00'])
        self.assertEqual(pub.slot({},self.state,t)[:10],'2026-12-31')
        current={'video':dict(status=dict(privacyStatus='private',publishAt='2026-12-30T09:00:00+09:00'))}
        self.assertEqual(pub.slot(current,{'jobs':{}},t)[11:16],'12:30')

    def test_requested_date_cannot_roll_forward_or_publish_early(self):
        tomorrow=self.now.date()+pub.dt.timedelta(days=1)
        self.assertEqual(pub.requested_day({'publishOn':str(tomorrow)}),tomorrow)
        self.assertIsNone(pub.requested_day({}))
        t=self.now.replace(hour=1)
        self.assertEqual(pub.slot({},self.state,t,tomorrow)[:10],str(tomorrow))
        self.assertIsNone(pub.slot({},self.state,self.now,self.now.date()))
        self.assertIsNone(pub.slot({},self.state,t+pub.dt.timedelta(days=2),tomorrow))

    def test_preview_does_not_store_submit_or_cancel(self):
        self.state['clearedAt']='confirmed'
        key=self.source['key']
        with patch.object(pub,'current',return_value=('s',self.state)), \
             patch.object(pub.c,'ledger',return_value=('l',{})),patch.object(pub.c,'auth',return_value='mock'), \
             patch.object(pub.r,'inventory',return_value={'before':self.original}), \
             patch.object(pub,'now',return_value=self.now),patch.object(pub,'submit') as send, \
             patch.object(pub,'store') as store,patch.object(pub.r,'cancel') as cancel, \
             patch('builtins.print') as output:
            pub.preview(dict(originals=[key],publishOn='2026-12-31'),{key:self.source})
            self.assertIn('2026-12-31T10:00:00+09:00',output.call_args.args[0])
            self.assertFalse(self.state['jobs'])
            send.assert_not_called()
            store.assert_not_called()
            cancel.assert_not_called()

    def test_checkpoint_allows_next_review_tag_to_run(self):
        with patch.dict(pub.os.environ,{'GH_STATE':'test'}), \
             patch.object(pub.c,'request',return_value={'content':{'sha':'new'}}) as request:
            self.assertEqual(pub.store('old',self.state),'new')
            self.assertEqual(request.call_args.kwargs['body']['message'],'Checkpoint narration replacement')

    def test_only_one_retained_original_may_match(self):
        roster={self.source['key']:self.source}
        videos={'before':self.original}
        pub.original_only(videos,self.source,roster)
        with self.assertRaises(pub.c.Closed):
            pub.original_only({**videos,'duplicate':dict(self.original,id='duplicate')},self.source,roster)
        for change in (dict(publishAt='2099-12-31T08:00:00Z'),dict(privacyStatus='public'),dict(uploadStatus='rejected')):
            with self.assertRaises(pub.c.Closed):
                pub.original_only({'before':dict(self.original,status={**self.original['status'],**change})},
                                  self.source,roster)

    def test_gate_blocks_before_edit_and_unconfirmed_delivery(self):
        with patch.object(pub.r,'session',return_value=('mock',False)),patch.object(pub,'current',return_value=('s',self.state)), \
             patch.object(pub.r,'cancel',return_value=False),patch.object(pub,'store') as store, \
             patch.object(pub.c,'ledger') as legacy:
            pub.gate()
            store.assert_not_called()
            legacy.assert_not_called()


if __name__=='__main__':
    unittest.main()
