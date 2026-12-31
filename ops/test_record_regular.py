"""No network, channel access or billable recording."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from daily import batch, channel as c, desk, film
from ops import record_regular as regular
from studio import narrator, typecast_api as tc
from studio.base import write
from studio.test_typecast_api import recording, STOCK


class RegularNarration(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.enterContext(patch.dict(regular.os.environ, dict(
            GITHUB_REPOSITORY=c.REPO, GITHUB_REF='refs/heads/main',
            GITHUB_RUN_ATTEMPT='1', GITHUB_EVENT_NAME='schedule', PUBLISH='true',
            TYPECAST_API_KEY='mock'),clear=True))
        self.enterContext(patch.object(c, 'WORK', self.work))
        self.enterContext(patch.object(batch, 'WORK', self.work))
        self.enterContext(patch.object(c, 'redubbing', return_value=False))
        self.enterContext(patch.object(c, 'request', side_effect=AssertionError))
        self.book=c.Reservations()
        self.book.voice_attempts={}
        self.read_ledger,self.save_ledger=c.ledger,c.save
        self.enterContext(patch.object(c,'ledger',return_value=('sha',self.book)))
        self.saved=self.enterContext(patch.object(c,'save',return_value='saved'))
        self.charges=[]
        self.api=self.enterContext(patch.object(tc,'_api',side_effect=self.fake))
        self.task=dict(slot='2027-02-10T10:00:00+09:00',variant='story')
        write(self.work/'plan.json',dict(tasks=[self.task],titles=[],topics=[]))

    def fake(self, path, body=None):
        if path.startswith('/v3/voices?'):return [STOCK]
        if path.endswith('subscription'):
            return dict(plan='lite',credits=dict(plan_credits=200000,used_credits=0))
        self.assertTrue(self.saved.called)
        self.assertEqual(body,narrator.request(body['text']))
        self.charges.append(body['text'])
        return recording(body['text'])

    def draft(self):
        row=next(r for r in desk.SEEDS.values() if r['category']=='technology')
        ep=desk.build_story(row,[dict(f,status='matched') for f in row['sources']])
        assets=[dict(sha1=str(i)) for i in range(7)]
        with patch.object(batch,'priority',return_value=['technology']), patch.object(
                batch,'profiles',return_value=[row]), patch.object(batch,'prepare',return_value=(ep,assets)), \
                patch.object(batch,'make',side_effect=AssertionError),patch('builtins.print'):
            batch.main(prepare_only=True)
        self.api.assert_not_called()
        return ep

    def test_prepare_record_stage_and_finish_same_take(self):
        ep=self.draft()
        regular.run()
        self.assertEqual(len(self.charges),1)
        take=film._staged_take(ep)
        self.assertTrue(take['wav'].is_file())
        self.assertEqual(take['profile'],narrator.REVISION)
        self.assertEqual(take['voice_id'],narrator.VOICE)
        with patch.object(batch,'make',side_effect=lambda staging,*args: staging.mkdir()) as render, \
             patch.object(batch,'validate',return_value=(dict(category='technology'),{},None)):
            batch.finish()
            self.assertEqual(render.call_args.args[1]['graphics'],ep['graphics'])
            self.assertTrue((self.work/'0').exists())

    def test_regular_never_records_during_redubs_or_replays(self):
        with patch.object(c,'redubbing',return_value=True),self.assertRaises(c.Closed):
            regular.run()
        for fields in [dict(GITHUB_EVENT_NAME='push'),dict(GITHUB_RUN_ATTEMPT='2'),
                       dict(PUBLISH='false'),dict(TYPECAST_API_KEY='')]:
            with patch.dict(regular.os.environ,fields),self.assertRaises(c.Closed):
                regular.run()
        self.api.assert_not_called()
        self.saved.assert_not_called()

    def test_uncertain_request_and_daily_limit(self):
        lines=[['검증된 대본입니다.']]
        regular.claim(lines,'2027-01-02')
        with self.assertRaises(c.Closed):
            regular.claim(lines,'2027-01-03')
        with self.assertRaises(c.Closed):
            regular.claim([['하나'],['둘'],['셋']],'2027-01-02')
        self.saved.assert_called_once()
        self.assertFalse(self.charges)

    def test_missing_or_altered_voice_cannot_enter_either_publisher(self):
        write(self.work/'qa.json',dict(passed=True,errors=[],warnings=[],media=dict(
            width=1080,height=1920,fps=30,seconds=30)))
        write(self.work/'delivery.json',dict(key='1234567890123',variant='story',topic='한국'))
        for voice,name in [(dict(narrator.PROFILE,preset='미소'),'미소'),
                           (dict(narrator.PROFILE,model='ssfm-v30'),'재준'),
                           (narrator.PROFILE,'미소'),(None,'재준')]:
            write(self.work/'sources.json',dict(voice=voice))
            write(self.work/'upload.json',dict(title='한국',handle='@한국의발견스토리',
                description=f'한국 AI로 합성한 한국어 내레이션 · Typecast {name} | 검수'))
            with self.assertRaisesRegex(c.Closed,'narrator'):
                c.validate(self.work)

    def test_preserve_claim_across_ledger_checkpoint(self):
        self.book.voice_attempts={'a'*64:'2027-01-02'}
        # Exercise the live codec without a GitHub request.
        with patch.dict(regular.os.environ,dict(GH_STATE='mock')), patch.object(c,'request') as api:
            api.return_value={'content':{'sha':'abc'}}
            self.save_ledger('old',self.book)
            api.return_value=dict(content=api.call_args.kwargs['body']['content'],sha='abc')
            self.assertEqual(self.read_ledger()[1].voice_attempts,self.book.voice_attempts)
