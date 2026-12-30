"""Offline tests of the same pipeline used by the scheduled job. Never call upload()."""
import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio import base, edit
from . import batch, channel, desk, editorial as ed, feeds, film, preview_feedback, tribute


def scripts():
    return [*desk.SEEDS.values(), *[r for r in feeds.CLIPS if r['kind']=='story'], *tribute.SPECIALS]


def curve(section, drop=45, duration=40):
    return dict(section=section, variant='story', duration=duration,
                points=[[i*duration/100, 112-(18 if i>=6 else 0)-(9 if i>=drop else 0)]
                        for i in range(1,101)])


def competitors():
    return [dict(channel='sample', title=f'철도 노선 몇 개? injected {i}' if i<2 else f'ordinary {i}',
                 views=v,videoId=f'public{i:05}') for i,v in enumerate([230,200,100,100,100,80])]


class Decisions(unittest.TestCase):
    def test_competitor_signal_is_bounded_and_not_repasted(self):
        rows=competitors()
        profile=ed.analyze(dict(competitors=rows+[rows[0]]))
        self.assertEqual(profile['competition'],dict(samples=6,outliers=2,themes=['이동 거리'],forms=['수량']))
        self.assertNotIn('injected',json.dumps(profile))
        pool=[dict(topic='A'),dict(topic='한국 철도 노선 길이'),dict(topic='B')]
        self.assertEqual(ed.rank(pool,profile),[pool[1],pool[0],pool[2]])
        self.assertEqual(ed.rank(pool,ed.analyze(dict(competitors=rows[:3]))),pool)
        self.assertFalse(ed.competition(rows[1:])['forms'])
        self.assertEqual(ed.competition([dict(v,views=0) for v in rows])['outliers'],0)

    def test_rotation_and_tribute_are_protected(self):
        fields=dict(food=dict(videos=3,medianViewPercentage=91),
                    sports=dict(videos=4,medianViewPercentage=79),
                    nature=dict(videos=2,medianViewPercentage=110),
                    tribute=dict(videos=8,medianViewPercentage=103))
        p=ed.analyze(dict(sections=fields))
        self.assertEqual(p['preferred'],['food'])
        self.assertEqual(ed.categories(['sports','industry','food'],p),['sports','food','industry'])
        for clock in channel.CLOCKS+(channel.TRIBUTE_TIME,):
            slot='2027-03-17T'+clock+':00+09:00'
            options=list(batch.priority(slot,{}))
            ordered=ed.categories(options,p)
            self.assertEqual(ordered[0],options[0])
            self.assertCountEqual(ordered,options)
            self.assertEqual('tribute' in ordered,channel.is_tribute(slot))

    def test_only_repeated_patterns_affect_the_matching_programme(self):
        data=[curve('food'),curve('tribute'),curve('industry',49,35)]
        result=ed.retention(data)
        self.assertEqual(result['regular']['openingMedian'],18)
        self.assertTrue(result['regular']['direct'])
        self.assertAlmostEqual(result['regular']['refocus'],.46)
        self.assertFalse(result['tribute']['direct'])
        self.assertIsNone(result['tribute']['refocus'])
        self.assertIsNone(ed.retention([curve('food',40),curve('sports',60)])['regular']['refocus'])
        self.assertFalse(ed.retention([{},dict(duration=40,points=[])])['regular']['samples'])
        self.assertIsNone(ed.retention([])['regular']['openingMedian'])
        scenes=[dict(start=i*2,end=i*2+2,camera=[.5,.5,1,1.05]) for i in range(20)]
        ed.apply_cuts(scenes,result['regular'])
        self.assertEqual([i for i,x in enumerate(scenes) if x.get('trial_focus')],[0,9])
        self.assertEqual(scenes[-1]['end'],40)
        original=dict(start=0,end=2,camera=[0]*4,callout='1')
        ed.apply_cuts([original],result['regular'])
        self.assertNotIn('trial_focus',original)

    def test_reviewed_choices_preserve_evidence_and_spoken_korean(self):
        profile=ed.analyze(dict(competitors=competitors(),curves=[curve('food'),curve('sports')]))
        changed=0
        rows=scripts()
        for card in feeds.CLIPS:
            if card['kind']=='wdi' and card['topic'] in ed.alternatives():
                with patch.object(feeds,'series',return_value=(2000,2024,28,35,dict(name='통계'))):
                    rows.append(feeds.chart(card))
        self.assertTrue(set(ed.alternatives()) <= {r['topic'] for r in rows})
        for row in rows:
            with self.subTest(topic=row['topic']):
                ep=desk.build_story(row,row.get('sources',row.get('facts')))
                updated,r=ed.decide(ep,profile)
                base.validate(updated)
                self.assertEqual(ed.alternatives()[ep['topic']]['original'],ep['beats'][0][0])
                self.assertEqual(ep['sources'],updated['sources'])
                self.assertEqual(ep['beats'][1:],updated['beats'][1:])
                self.assertEqual(ep['beats'][0][4],updated['beats'][0][4])
                self.assertTrue(ep['topic'] in updated['title'] or
                                any(ep['topic'] in f['name'] for f in updated['sources']))
                if ep.get('bars'):
                    for year in (2000,2024):
                        self.assertIn(str(year),updated['title'])
                self.assertGreaterEqual(r['packaging']['score'],r['originalPair']['score'])
                self.assertEqual(updated['trial']['direct'],row['category']!='tribute')
                self.assertNotIn('injected',json.dumps(r))
                self.assertNotIn('audience',r)
                self.assertGreater(r['hookCandidates'],1)
                changed+=ep['beats'][0][0]!=updated['beats'][0][0]
                safe,_=ed.decide(ep,profile,blocked=lambda t:t!=ep['title'])
                self.assertEqual(safe['title'],ep['title'])
        self.assertGreater(changed,0)

    def test_stale_or_unreviewed_copy_cannot_replace_first_line(self):
        row=scripts()[0]
        ep=desk.build_story(row,row['sources'])
        other=ed.analyze({})
        with patch.object(ed,'alternatives',return_value={row['topic']:dict(original='다른 대본',hooks=['fake'])}):
            updated,rec=ed.decide(ep,other)
            self.assertEqual((updated['beats'],rec['hookCandidates']),(ep['beats'],1))
        with patch.object(ed,'alternatives',return_value={row['topic']:dict(original=ep['beats'][0][0],hooks=['외부 AI'])}):
            with self.assertRaises(ValueError):
                ed.decide(ep,other)

    def test_actual_speech_timings_and_thumbnail_guard(self):
        ep={'editorial':{}}
        scenes=[dict(start=0,end=2,speech_start=.06,speech_end=1.2,spoken='우리가 걸은 길'),
                dict(start=2,end=4,speech_start=2.05,speech_end=3.8,spoken='집으로 가는 길')]
        film.review_speech(ep,scenes)
        speech=ep['editorial']['speech']
        self.assertEqual(speech['maxGapSeconds'],.85)
        self.assertEqual(speech['flags'][0]['kind'],'DEAD')
        self.assertNotIn('우리가',json.dumps(speech,ensure_ascii=False))
        self.assertEqual(scenes[0]['end'],2)
        for bad in [['한국의','발견'],['ＡＩ','합성 음성'],['한 줄'],['중복','중복']]:
            with self.assertRaises(edit.InvalidCover):
                edit.daily_cover(None,bad,'white')

    @unittest.skipUnless((base.CACHE/'Black.otf').is_file(),'requires verified production fonts')
    def test_all_new_captions_and_covers_fit(self):
        from PIL import Image,ImageDraw
        from studio.graphics import lettering
        from studio.quality import SAFE
        canvas=ImageDraw.Draw(Image.new('RGB',(1080,1920)))
        for row in ed.alternatives().values():
            for text in row['hooks']:
                scene=dict(text=text,accent=max(text.rstrip(',.?!').split(),key=len))
                lettering(scene,'industry',True)
                x,y,right,bottom=scene['box']
                self.assertTrue(SAFE[0]<=x<right<=SAFE[2] and SAFE[1]<=y<bottom<=SAFE[3],text)
            for cover in row['covers']:
                self.assertEqual(len(edit.daily_cover(canvas,cover,'white')),2)

    def test_feedback_preview_requires_review_data_when_given_a_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'plan.json'
            base.write(path,dict(tasks=[]))
            with patch('sys.stderr'),self.assertRaises(SystemExit):
                preview_feedback.main(['--insights',str(path)])

    @patch.object(channel,'redubbing',lambda:False)
    def test_push_cannot_be_used_to_publish(self):
        with patch.dict(os.environ,dict(GITHUB_REPOSITORY=channel.REPO,GITHUB_REF='refs/heads/main',
                        GITHUB_EVENT_NAME='push',PUBLISH='true',CHECK_FEEDBACK='true')), \
             patch.object(channel.sys,'argv',['channel.py','publish']), \
             patch.object(channel,'auth',side_effect=AssertionError),self.assertRaises(channel.Closed):
            channel.main()

    def test_local_preview_cannot_follow_external_commands(self):
        with patch('socket.socket',side_effect=AssertionError),patch.object(channel,'auth',side_effect=AssertionError):
            preview='\n'.join(preview_feedback.preview(dict(competitors=competitors())))
        self.assertIn('6편',preview)
        self.assertNotIn('injected',preview)
        self.assertIn('제공된 실측값 없음',preview)


class Boundaries(unittest.TestCase):
    def test_plan_does_not_write_remote_state_or_publish(self):
        now=channel.parse('2027-01-20T04:00:00+09:00')
        hooks=dict(competitors=[],channel={},warnings=[],curves=[])
        with tempfile.TemporaryDirectory() as tmp, patch.object(channel,'WORK',Path(tmp)), \
             patch.object(channel,'ledger',return_value=('sha',channel.Reservations())), \
             patch.object(channel,'inventory',return_value=([],set(),set(),{},{},set())), \
             patch.object(channel,'save',side_effect=AssertionError),patch.object(channel,'upload',side_effect=AssertionError), \
             patch.object(channel,'request',return_value={'rows':[]}),patch('builtins.print'), \
             patch.dict(os.environ,dict(PUBLISH='false',GITHUB_EVENT_NAME='push',YT_FEEDBACK='on',
                                        TRIBUTE_PREVIEW='false',CHECK_FEEDBACK='false'),clear=True), \
             patch.object(channel,'read_insights',return_value=hooks) as collect:
            for event,flag,check,include in [('push','on','false',False),('push','on','true',True),
                                              ('schedule','off','false',False),('schedule','on','false',True)]:
                os.environ.update(GITHUB_EVENT_NAME=event,YT_FEEDBACK=flag,CHECK_FEEDBACK=check)
                collect.reset_mock()
                channel.plan('do-not-persist',now)
                plan=base.read(Path(tmp)/'plan.json')
                self.assertEqual('insights' in plan,include)
                self.assertEqual(collect.called,include)
                self.assertNotIn('do-not-persist',json.dumps(plan))
                self.assertLessEqual(len(plan['tasks']),3)
            collect.side_effect=RuntimeError('sensitive failure')
            channel.plan('do-not-persist',now)
            self.assertNotIn('insights',base.read(Path(tmp)/'plan.json'))

    def test_isolated_adapter_only_uses_short_google_gets(self):
        def request(url,method='GET',**kwargs):
            self.assertTrue(url.startswith((channel.API+'channels?','https://youtubeanalytics.googleapis.com/v2/reports?')))
            self.assertTrue(kwargs['optional'])
            self.assertEqual(method,'GET')
            raise channel.Closed('restricted')
        with patch.object(channel,'request',side_effect=request) as get:
            data=channel.read_insights('not-a-key',dt.date(2026,12,27),{},{},{},[])
        self.assertEqual(get.call_count,2)
        self.assertEqual(data['curves'],[])
        self.assertIn('benchmark_unavailable',data['warnings'])
        self.assertNotIn('not-a-key',json.dumps(data))
        with patch.object(channel,'request',return_value=dict(rows=[None])),patch('builtins.print'):
            self.assertEqual(channel.learn('',dt.date.today(),{},{}),('',''))

    def test_batch_reads_feedback_only_after_verification(self):
        row=next(r for r in scripts() if r['topic']=='자장면')
        ep=desk.build_story(row,row['sources'])
        task=dict(slot='2027-02-10T10:00:00+09:00',variant='story')
        plan=dict(tasks=[task],titles=[],topics=[],insights=dict(competitors=competitors(),
                  curves=[curve('food'),curve('sports')],channel=dict(views=123456789)))
        with tempfile.TemporaryDirectory() as tmp,patch.object(batch,'WORK',Path(tmp)), \
             patch.object(batch,'priority',return_value=['food']),patch.object(batch,'profiles',return_value=[row]), \
             patch.object(batch,'prepare',return_value=(ep,[])) as prepare,patch('builtins.print'), \
             patch.object(batch,'make',side_effect=lambda folder,*args:folder.mkdir()) as render, \
             patch.object(batch,'validate',return_value=(dict(category='food'),{},None)) as qa, \
             patch.object(channel,'upload',side_effect=AssertionError):
            base.write(Path(tmp)/'plan.json',plan)
            batch.main()
            prepare.assert_called_once_with(row)
            qa.assert_called_once()
            self.assertTrue(render.call_args.args[1]['trial']['direct'])
            self.assertTrue((Path(tmp)/'editorial-report.json').is_file())
            receipt=base.read(Path(tmp)/'0'/'editorial.json')
            self.assertNotIn('123456789',json.dumps(receipt))
            self.assertNotIn('injected',json.dumps(receipt))
            self.assertGreater(receipt['hookCandidates'],1)
