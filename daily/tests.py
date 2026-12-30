import datetime as dt
import unittest
from unittest.mock import patch
from . import channel as c
from .heritage import evidence, Skip
from .scripts import FEATURES,feature

class Scheduling(unittest.TestCase):
    now=c.parse('2026-12-07T11:00:00+09:00')

    @patch.dict(c.os.environ,{'GITHUB_EVENT_NAME':'schedule','EXTRA_DAY':'true'})
    def test_never_uses_existing_calendar(self):
        first=c.choose(self.now,set())
        self.assertEqual(first,[f'2026-12-28T{t}:00+09:00' for t in c.CLOCKS])
        self.assertEqual(c.choose(self.now,{first[0]}),first[1:])
        self.assertEqual(c.choose(self.now,set(first)),[])
        self.assertEqual(c.choose(self.now-dt.timedelta(days=1),set()),[])
        self.assertEqual(c.choose(self.now,set(['2026-12-28T10:02:00+09:00'])),first[1:])

    @patch.object(c,'redubbing',lambda:True)
    def test_redub_blocks_scheduled_and_manual_runs_before_auth(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp, patch.object(c,'WORK',c.Path(tmp)), \
             patch.object(c,'auth',side_effect=AssertionError), \
             patch.dict(c.os.environ,dict(GITHUB_REPOSITORY=c.REPO,GITHUB_REF='refs/heads/main',
                        GITHUB_OUTPUT=str(c.Path(tmp)/'outputs'),PUBLISH='true')):
            for event in ('schedule','workflow_dispatch'):
                c.os.environ['GITHUB_EVENT_NAME']=event
                with patch.object(c.sys,'argv',['channel.py','plan']):
                    c.main()
                    self.assertEqual(c.read(c.WORK/'plan.json'),dict(tasks=[]))
                    self.assertIn('count=0',(c.WORK/'outputs').read_text())
                with patch.object(c.sys,'argv',['channel.py','publish']),self.assertRaises(c.Closed):
                    c.main()

    def test_minimum_lead_and_daily_cap(self):
        now=c.parse('2027-01-18T07:01:00+09:00')
        self.assertEqual(c.choose(now,set())[0][11:16],'12:30')
        used={str(now.date())+'T'+h+':00+09:00' for h in ['06:00','10:30','16:00']}
        self.assertEqual(c.choose(now,used)[0][:10],'2027-01-19')
        used.pop()
        self.assertEqual(c.choose(now,used)[1][:10],'2027-01-19')

    def test_new_calendar_includes_empty_days(self):
        now=c.parse('2027-01-04T20:40:00+09:00')
        self.assertEqual(sorted(c.allocation(now,[],{})),
                         ['2027-01-05T'+h+':00+09:00' for h in ('10:00','12:30','17:30')])

    def test_ledger_cooldown_round_trip(self):
        until=c.parse('2027-01-04T20:40:00+09:00')
        book=c.Reservations()
        book.retry_after=until
        with patch.dict(c.os.environ,{'GH_STATE':'mock'}),patch.object(c,'request') as api:
            api.return_value={'content':{'sha':'new'}}
            c.save('old',book)
            api.return_value={'content':api.call_args.kwargs['body']['content'],'sha':'new'}
            sha,restored=c.ledger()
        self.assertEqual(sha,'new')
        self.assertFalse(c.allocation(until-dt.timedelta(seconds=1),[],restored))
        self.assertTrue(c.allocation(until,[],restored))

    def test_verified_reservations_survive_partial_inventory(self):
        now=c.parse('2027-01-04T04:00:00+09:00')
        early,mid,late=['2027-01-04T'+h+':00+09:00' for h in ('08:00','12:30','20:00')]
        book=c.Reservations({mid:dict(state='confirmed',category='food')})
        book.slot_floor={early:1,mid:2,late:1}
        for visible in ([],[mid],[early,mid,mid,late],[early.replace('08:00:00','08:00:25'),mid]):
            held=c.merge_slots(visible,book)
            self.assertEqual(len(held),4)
            self.assertEqual(c.merge_slots(held,book),held)
            self.assertFalse(any(k[:10]==early[:10] for k in c.allocation(now,visible,book)))
        self.assertEqual(len(c.merge_slots([mid]*3,book)),5)
        with patch.dict(c.os.environ,{'GH_STATE':'test'}),patch.object(c,'request') as api:
            api.return_value={'content':{'sha':'new'}}
            c.save('old',book)
            api.return_value={'content':api.call_args.kwargs['body']['content'],'sha':'new'}
            self.assertEqual(c.ledger()[1].slot_floor,book.slot_floor)

    def test_live_inventory_keeps_simultaneous_uploads(self):
        topic='a'*24
        planned='2027-01-18T08:00:00+09:00'
        book={planned:dict(topic=topic,state='confirmed')}
        videos=[dict(id=str(i),contentDetails=dict(duration='PT30S'),
                     status=dict(privacyStatus='public'),
                     snippet=dict(channelId=c.CHANNEL,title='title',publishedAt='2027-01-17T23:00:20Z',
                                  tags=['kd-'+topic] if i==0 else [])) for i in range(3)]
        ids=[dict(contentDetails=dict(videoId=v['id'])) for v in videos]
        with patch.object(c,'channel',return_value='list'), \
             patch.object(c,'yt',side_effect=[dict(items=ids),dict(items=videos)]):
            live,*_=c.inventory('mock',book)
        self.assertEqual(live.count(planned),1)
        self.assertEqual(len(c.merge_slots(live,book)),3)
        self.assertFalse(any(s[:10]==planned[:10] for s in c.allocation(c.parse(planned),live,book)))

    def test_mixed_reservations_at_publish_and_retry(self):
        from itertools import combinations
        now=c.parse('2027-01-18T05:00:00+09:00')
        for k in range(6):
            for busy in combinations(['08:00','10:00','11:30','12:30','16:00','17:30','20:00'],k):
                old={'2027-01-18T'+h+':00+09:00' for h in busy}
                book={}
                tasks=c.allocation(now,old,book)
                self.assertLessEqual(len(tasks),3)
                for slot in tasks:
                    self.assertNotIn(slot,old)
                    self.assertIn(slot,c.allocation(now,old,book))
                    self.assertTrue(all(abs((c.parse(slot)-c.parse(v)).total_seconds())>=7200
                                        for v in old|set(book)))
                    book[slot]=dict(reservedAt=now.isoformat(),state='confirmed',
                                    category='tribute' if c.is_tribute(slot) else 'food')
                self.assertLessEqual(sum(s[:10]=='2027-01-18' for s in book),max(0,3-k))
                self.assertLessEqual(len(c.allocation(now.replace(hour=22),old,book))+len(book),3)

    def test_experiment(self):
        names={str(i):'brisk' if i<3 else 'story' for i in range(6)}
        data=[[str(i),55,67 if i<3 else 78] for i in range(6)]
        self.assertEqual(c.infer(data,names,{}),'story')
        self.assertEqual(c.infer(data[:-1],names,{}),'')
        self.assertEqual(c.infer([],{},{}),'')

    def test_foreign_channel(self):
        with patch.object(c,'yt',return_value={'items':[{'id':'other'}]}):
            with self.assertRaises(c.Closed):c.channel('test')

    def test_insert_never_repeats_if_response_is_lost(self):
        t=self.now
        first=c.choose(t,set())[0]
        saved={}
        def save(sha,slots):
            saved.update(slots)
            return 'sha'
        with patch.object(c,'validate',return_value=({'topic':'안양','variant':'story'},
                   {'title':'돌기둥','description':'설명'},c.Path(__file__))), \
             patch.object(c,'inventory',return_value=(set(),set(),set(),{},{},set())), \
             patch.object(c,'ledger',return_value=('sha',saved)), \
             patch.object(c,'save',side_effect=save),patch.object(c.dt,'datetime',wraps=dt.datetime) as clock, \
             patch.object(c,'request',side_effect=['https://www.googleapis.com/upload/youtube/v3/videos?id=1',
                  c.Closed('connection lost')]) as send:
            clock.now.return_value=t
            for _ in range(2):
                with self.assertRaises(c.Closed):c.upload('test',first,None)
            self.assertEqual(send.call_count,2)
            self.assertEqual(saved[first]['state'],'pending')

    def test_evidence_must_match(self):
        with self.assertRaises(Skip):evidence({'content':'827년'},['829년'],'건립 시기')
        for k,v in FEATURES.items():
            ep,_=feature(dict(content=v[2],ccbaMnm1='우리 유산',key=k,ccmaName='사적',
                              url='https://test',page='https://test'))
            self.assertGreaterEqual(len(ep['beats']),15)

    def test_dynamic_story_is_grounded(self):
        from .explore import auto, korean
        self.assertEqual(korean(1993),'천구백구십삼')
        info=dict(ccbaMnm1='새봄 마을 고택',ccmaName='국가민속문화유산',ccbaAsdt='19720402',
            key='1483500210000',url='https://e',page='https://e',ccbaQuan='1동',ccceName='조선시대',
            content='기단을 만들었다. 앞면 3칸·옆면 5칸으로 구성하였다. '+'가나다 '*42)
        ep=auto(info)
        self.assertIn('정면 세 칸에',[b[0] for b in ep['beats']])
        self.assertIn('앞면 3칸·옆면 5칸',ep['sources'][0]['terms'])
        with self.assertRaises(Skip):auto(dict(info,content='알 수 없는 자료입니다.'*20))
        with self.assertRaises(Skip):auto(dict(info,ccbaMnm1='서울 숭례문'))

    def test_matching_uses_related_subjects(self):
        from .matching import matches
        self.assertGreater(matches('갯돌은 왜 둥글까요','몽돌해안'),matches('갯돌은 왜 둥글까요','나무'))
        self.assertGreater(matches('방풍림','원림'),0)

    def test_licence_rows_must_pair(self):
        from .heritage import photos
        from xml.etree.ElementTree import fromstring
        row=dict(key='1234567890123',params={},ccbaMnm1='기둥')
        root=fromstring('<r><ccbaMnm1>기둥</ccbaMnm1><imageUrl>a</imageUrl></r>')
        with patch('daily.heritage.xml',return_value=(root,'https://test')):
            with self.assertRaisesRegex(Skip,'unpaired'):photos(row)
        for code in ('D/F','B/F','C','F',''):
            root=fromstring('<r><ccbaMnm1>기둥</ccbaMnm1>'+(
                f'<imageUrl>https://www.khs.go.kr/unisearch/images/x/a.jpg</imageUrl><imageNuri>{code}</imageNuri><ccimDesc>기둥</ccimDesc>'*10)+'</r>')
            with patch('daily.heritage.xml',return_value=(root,'https://test')):
                with self.assertRaisesRegex(Skip,'licensed'):photos(row)

    def test_uploaded_time_must_be_verified(self):
        slot='2027-01-15T08:00:00+09:00'
        info=dict(items=[dict(snippet={'channelId':c.CHANNEL},status=dict(
            privacyStatus='private',publishAt='2027-01-14T23:00:00Z',uploadStatus='processed'))])
        with patch.object(c,'yt',return_value=info),patch.object(c.time,'sleep'):
            c.status('token','v',slot)
            with self.assertRaises(c.Closed):c.status('token','v','2027-01-15T20:00:00+09:00')

    def test_never_repeats_same_panorama(self):
        from .film import cut
        ep={'id':'90_k0000000000000','topic':'전경','style':'history','graphics':{},
            'tags':['자료','사적'],'sources':[{'terms':['a','b','c','단서']}]}
        assets=[{'id':str(n),'title':'자료 '+str(n)} for n in range(10)]
        scenes=[dict(text='자료',accent='자료') for _ in range(17)]
        cut(ep,scenes,assets,'story')
        wides=[s['media'] for s in scenes if s.get('panorama')]
        self.assertTrue(wides)
        self.assertEqual(len(wides),len(set(wides)))

    @patch.dict(c.os.environ,{'GITHUB_EVENT_NAME':'workflow_dispatch','EXTRA_DAY':'true'})
    def test_manual_day_respects_existing_slots_and_cap(self):
        busy={f'2026-12-28T{t}:00+09:00' for t in c.CLOCKS}
        more=c.choose(self.now,busy)
        self.assertEqual(more,[f'2026-12-29T{t}:00+09:00' for t in c.CLOCKS])
        self.assertEqual(c.choose(self.now,busy|set(more)),[f'2026-12-30T{t}:00+09:00' for t in c.CLOCKS])
        self.assertEqual(list(c.windows(self.now))[-1][:10],'2027-01-04')

    def test_rotation_and_retry(self):
        from collections import Counter
        from .batch import line_up,priority,LAND
        start=dt.date(2027,1,16)
        days=[str(start+dt.timedelta(days=i)) for i in range(24)]
        for day in days:
            row=line_up(day)
            self.assertEqual(len(set(row)),3)
            self.assertLessEqual(len(set(row)&LAND),1)
        counts=Counter(k for day in days[:8] for k in line_up(day))
        self.assertEqual(counts,{k:2 if k in LAND else 5 for k in c.SECTIONS})
        for idx in range(3):
            self.assertEqual({line_up(d)[idx] for d in days},set(c.SECTIONS))
        slots=[days[0]+'T'+t for t in c.CLOCKS]
        choices=list(priority(slots[1],{slots[0]:'nature'}))
        self.assertEqual(choices[0],'food')
        self.assertEqual(set(choices),set(c.SECTIONS)-LAND)

    def test_directed_features(self):
        from .desk import SEEDS,build_story
        for row in SEEDS.values():
            ep=build_story(row,row['sources'])
            self.assertEqual(len(ep['beats']),len(ep['photo_order']))
            self.assertEqual(set(map(int,row['pins'])),set(ep['photo_order']))

class NewSources(unittest.TestCase):
    def test_cards_and_korean_numbers(self):
        from . import feeds
        from .desk import build_story
        topics=set()
        for s in feeds.CLIPS:
            self.assertNotIn(s['topic'],topics)
            topics.add(s['topic'])
            for q,r in s['queries']:
                self.assertTrue(q and r)
                c.re.compile(r)
            if s['kind']=='story':build_story(s,s['sources'])
        self.assertEqual(feeds.pronounce('2024년 3개 20번 21개 9.2%'),'이천이십사년 세개 스무번 스물한개 구 점 이 퍼센트')

    def test_world_bank_only_korea_cc_by_and_verified_unit(self):
        from . import feeds
        from .desk import build_story
        card=next(s for s in feeds.CLIPS if s['kind']=='wdi')
        fields=dict(IndicatorName=card['metric'],License_Type='CC BY-4.0',Source='test')
        def fetch(url):
            if '/metadata?' in url:
                v=dict(id=card['code'],metatype=[dict(id=k,value=v) for k,v in fields.items()])
                data=dict(source=[dict(id='2',concept=[dict(variable=[v])])])
            else:data=[dict(sourceid='2',pages=1,total=len(rows),lastupdated='2025-12-20'),rows]
            return c.json.dumps(data).encode()
        rows=[dict(date=str(y),indicator=dict(id=card['code'],value=card['metric']),
                   countryiso3code='KOR',value=40+y-2000) for y in range(2000,2021)]
        with patch.object(feeds,'get',side_effect=fetch):
            item=feeds.chart(card)
            self.assertEqual(len(build_story(item,item['facts'])['bars']),2)
            for k,bad in [('License_Type','CC BY-NC'),('IndicatorName','other')]:
                with patch.dict(fields,{k:bad}):
                    with self.assertRaises(Skip):feeds.chart(card)
            for k,bad in [('countryiso3code','PRK'),('value',101),('value',-5),('value',float('nan'))]:
                with patch.dict(rows[0],{k:bad}):
                    with self.assertRaises(Skip):feeds.chart(card)

    def test_reject_wrong_medal_sum_and_exclude_youth(self):
        from . import feeds
        s=next(x for x in feeds.CLIPS if x['kind']=='sport')
        name=s['sport']
        header=f'<h1>Republic of Korea in {name}</h1>'
        tables=''.join(f'<h2>{year} Winter {what}Olympics</h2><table><tr><td></td><td>K</td><td>1</td><td>Gold</td></tr></table>'
                     for year,what in ((1992,''),(1994,''),(2016,'Youth ')))
        html=f'<h2>Medals by sport</h2><h3>Olympic Games</h3><table><tr><td>{name}</td><td>2</td><td>0</td><td>0</td><td>2</td></tr></table>'
        def get(url):return (html if url==feeds.OLY else header+tables).encode()
        with patch.object(feeds,'get',side_effect=get):
            self.assertIn('1992~1994',feeds.sport(s)['title'])
            html=html.replace('>2<','>3<')
            with self.assertRaises(Skip):feeds.sport(s)

    def test_commons_must_match_licence_url(self):
        item=dict(id=9,page='https://commons.wikimedia.org/?curid=9',role='한국',attribution='작가',
                  sha256='a'*64,provider='commons',original='https://upload.wikimedia.org/wikipedia/commons/a/a.jpg',
                  license='CC BY 4.0',license_url='https://creativecommons.org/licenses/by/4.0/')
        desc='작가 '+item['page']+' '+item['license']+' '+item['license_url']
        self.assertTrue(c.valid_photo(item,'한국',desc,'food'))
        self.assertFalse(c.valid_photo(item,'한국',desc,'history'))
        self.assertFalse(c.valid_photo(dict(item,license='CC BY-NC'),'한국',desc,'food'))
        self.assertFalse(c.valid_photo(item,'한국',desc.replace('작가',''),'food'))

    @patch('builtins.print')
    def test_skip_moves_to_next_source(self,output):
        from tempfile import TemporaryDirectory
        from . import batch
        data=[dict(topic=k,title=k) for k in ('첫 후보','다음 후보')]
        with TemporaryDirectory() as root, patch.object(batch,'WORK',c.Path(root)), \
             patch.object(batch,'priority',return_value=['sports']), \
             patch.object(batch,'profiles',return_value=iter(data)), \
             patch.object(batch,'prepare',side_effect=Skip('fact source unavailable')) as attempt:
            with self.assertRaisesRegex(Skip,'No qualified film'):
                batch.produce(0,{'slot':'2027-01-17T08:00:00+09:00'},set(),set(),set(),set(),{})
            self.assertEqual(attempt.call_count,2)

    @patch.dict(c.os.environ,{'GITHUB_EVENT_NAME':'schedule','EXTRA_DAY':'false'})
    def test_retry_partial_day_without_opening_an_empty_day(self):
        now=c.parse('2026-12-08T20:40:00+09:00')
        days=['2026-12-28','2026-12-29','2026-12-30']
        slots=[d+'T'+h+':00+09:00' for d in days for h in c.CLOCKS]
        finished={k:dict(state='confirmed') for k in slots[:-1]}
        self.assertEqual(c.choose(now,set(slots[:-1]),finished),slots[-1:])
        self.assertEqual(c.choose(now,set(slots[:4]),{}),[])
        self.assertEqual(c.choose(now,set(slots),finished),[])

    def test_refuse_an_unverified_market(self):
        from . import markets as m
        card=m.CATALOG[0]
        names=dict(freq='A',reporter='EU27_2020',partner='KR',product=card['code'],flow='1',indicators='VALUE_IN_EUROS')
        dim={k:dict(category=dict(index={v:0})) for k,v in names.items()}
        dim['product']['category']['label']={card['code']:card['definition']}
        dim['time']=dict(category=dict(index={str(t+2020):t for t in range(6)}))
        packet=dict(source='ESTAT',extension=dict(id='DS-045409'),id=list(dim),size=[1]*6+[6],
                    dimension=dim,value={str(i):1000000+i*120000 for i in range(6)})
        packet['class']='dataset'
        with patch.object(m,'get',side_effect=lambda u:c.json.dumps(packet).encode()):
            self.assertEqual(m.figures(card,2025)[2][2025],1600000)
            with self.assertRaises(Skip):m.figures(dict(card,code='12345678'),2025)
            for k,v in [('reporter','KR'),('partner','CN'),('flow','2'),('indicators','QUANTITY')]:
                with patch.dict(dim[k]['category'],{'index':{v:0}}):
                    with self.assertRaises(Skip):m.figures(card,2025)

    @patch('builtins.print')
    @patch.object(c,'redubbing',lambda:False)
    def test_quota_stops_remaining_uploads_before_media_put(self,output):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp, patch.object(c,'WORK',c.Path(tmp)), \
             patch.dict(c.os.environ,dict(GITHUB_REPOSITORY=c.REPO,GITHUB_REF='refs/heads/main',
                        PUBLISH='true',GITHUB_EVENT_NAME='schedule')), \
             patch.object(c.sys,'argv',['channel.py','publish']),patch.object(c,'auth',return_value='test'), \
             patch.object(c,'ledger',return_value=('sha',c.Reservations())),patch.object(c,'save') as store, \
             patch.object(c,'upload',side_effect=c.Closed('Begin insert HTTP 400 uploadLimitExceeded')) as send:
            tasks=[dict(slot='2027-01-17T'+t+':00+09:00') for t in (*c.CLOCKS, c.TRIBUTE_TIME)]
            (c.WORK/'plan.json').write_text(c.json.dumps(dict(tasks=tasks)))
            (c.WORK/'held-0').touch()
            for i in ('1','2'):
                (c.WORK/i).mkdir()
                (c.WORK/i/'delivery.json').touch()
            c.main()
            send.assert_called_once_with('test',tasks[1]['slot'],c.WORK/'1')
            store.assert_called_once()
            after=store.call_args.args[1].retry_after
            self.assertAlmostEqual((after-dt.datetime.now(c.KST)).total_seconds(),86400,delta=5)
            self.assertEqual(c.allocation(after-dt.timedelta(seconds=1),[],store.call_args.args[1]),[])

    def test_pivot_requires_complete_eu_data_and_real_crossover(self):
        from . import markets as m
        from .desk import build_story
        s=m.CATALOG[0]
        dims=dict(freq='A',reporter='DE',partner='KR',product=s['code'],flow='1',indicators='VALUE_IN_EUROS',time='2025')
        cat={k:dict(category=dict(index={v:0})) for k,v in dims.items()}
        cat['product']['category']['label']={s['code']:s['definition']}
        cat['reporter']['category']['index']={'DE':0,'FR':1,'CH':2}
        cat['time']['category']['index']={str(2020+i):i for i in range(6)}
        amounts=[5,4,3,2,2,2,1,1,2,3,4,4,6,6,2,1,1,1]
        doc=dict(source='ESTAT',id=list(dims),extension=dict(id='DS-045409'),dimension=cat,
                 size=[1,3,1,1,1,1,6],value={str(i):x*1000000 for i,x in enumerate(amounts)})
        doc['class']='dataset'
        with patch.object(m,'get',side_effect=lambda u:c.json.dumps(doc).encode()):
            rows=list(m.pivots(s,2025))
            self.assertEqual(len(rows),1)
            self.assertEqual(set(rows[0]['facts'][0]['values']),{'DE','FR'})
            ep=build_story(rows[0],rows[0]['facts'])
            self.assertIn('2023년',ep['beats'][7][0])
            del doc['value']['3']
            self.assertEqual(list(m.pivots(s,2025)),[])

    def test_mixed_pool_is_not_limited_to_seed_films(self):
        from . import markets,feeds
        from .desk import SEEDS
        self.assertEqual(len({x['code'] for x in markets.CATALOG}),len(markets.CATALOG))
        for s in markets.CATALOG:
            self.assertTrue(c.re.fullmatch(r'\d{4}(?:\d\d)?',s['code']))
            for q,regex in s['queries']:
                self.assertTrue(q and regex)
                c.re.compile(regex)
        for name in ['technology','industry','food','sports']:
            self.assertGreaterEqual(sum(r['category']==name for r in feeds.CLIPS),8)
            self.assertTrue(any(r['category']==name for r in SEEDS.values()))


class Tribute(unittest.TestCase):
    now=c.parse('2026-12-25T20:40:00+09:00')
    slot='2026-12-26T17:30:00+09:00'

    def test_two_regular_and_one_tribute(self):
        from .batch import priority
        earlier={'2026-12-26T'+t+':00+09:00' for t in c.CLOCKS}
        tasks=c.allocation(self.now,earlier,{})
        self.assertEqual(tasks,[self.slot]+c.choose(self.now,set()))
        self.assertEqual(list(priority(tasks[0],{})),['tribute'])
        self.assertNotIn('tribute',list(priority(tasks[1],{})))
        self.assertEqual(list(priority(self.slot,{self.slot:'tribute'})),[])

    def test_previously_scheduled_slots_use_capacity(self):
        old={self.slot.replace('17:30',h) for h in ('08:00','12:30','20:00')}
        self.assertFalse([s for s in c.allocation(self.now,old,{}) if s[:10]==self.slot[:10]])
        live=[self.slot.replace('17:30',h) for h in ('08:00','08:00','12:30')]
        self.assertNotIn(self.slot,c.allocation(self.now,live,{}))
        self.assertEqual(sorted(c.merge_slots(live,{live[0]:{}})),sorted(live))
        day=c.parse('2027-01-18T04:00:00+09:00')
        free=c.allocation(day,set(),{})
        self.assertEqual(sorted(s[11:16] for s in free),['10:00','12:30','17:30'])
        one={'2027-01-18T20:00:00+09:00'}
        free=c.allocation(day,one,{})
        self.assertEqual(sorted(s[11:16] for s in free if s[:10]=='2027-01-18'),['10:00','17:30'])

    def test_no_fourth_upload_across_cron_runs(self):
        day=c.parse('2027-01-18T04:00:00+09:00')
        book={}
        for used in range(3):
            free=c.allocation(day,set(book),book)
            self.assertLessEqual(len(free),3-used)
            key=free[0]
            book[key]=dict(category='tribute' if c.is_tribute(key) else 'food',
                           state='pending' if used==2 else 'confirmed',reservedAt=day.isoformat())
        self.assertEqual(c.allocation(day.replace(hour=22),set(book),book),[])
        self.assertTrue(c.allocation(day+dt.timedelta(days=1),set(book),book))

    def test_pending_nearby_or_four_already_booked(self):
        for busy in [{self.slot},{self.slot.replace('17:30','17:18')},
                     {self.slot.replace('17:30',h) for h in ('08:00','10:00','12:30','20:00')}]:
            self.assertNotIn(self.slot,c.allocation(self.now,busy,{}))
        pending={self.slot:dict(state='pending',category='tribute')}
        self.assertNotIn(self.slot,c.allocation(self.now,set(),pending))

    def test_recover_until_cutoff_without_overbooking(self):
        for hour,minute,same in [(12,47,True),(14,30,True),(14,31,False),(22,17,False)]:
            t=self.now.replace(day=26,hour=hour,minute=minute)
            free=c.allocation(t,set(),{})
            self.assertEqual(free[0]==self.slot,same)
            self.assertEqual(sum(map(c.is_tribute,free)),1)
        later=c.parse('2027-01-18T04:00:00+09:00')
        tribute='2027-01-18T17:30:00+09:00'
        ledger={tribute:dict(state='confirmed',category='tribute')}
        self.assertEqual(c.choose(later,{tribute},ledger),
                         ['2027-01-18T'+t+':00+09:00' for t in c.CLOCKS])

    def test_specials_have_evidence_and_cut_lists(self):
        from .tribute import SPECIALS, MEMORY,TRADES,candidates,markets,feeds
        from .desk import build_story
        self.assertEqual(set(MEMORY),{s['code'] for s in feeds.CLIPS if s['kind']=='wdi'})
        self.assertLessEqual(set(TRADES),{s['code'] for s in markets.CATALOG})
        seen=set()
        for s in SPECIALS:
            day=c.TRIBUTE_START+dt.timedelta(days=s.get('from_day',0))
            self.assertEqual(next(candidates(day,seen)),s)
            seen.add(c.fingerprint(s['topic']))
            ep=build_story(s,s['sources'])
            self.assertTrue(7<=len(s['pins'])<=11)
            self.assertTrue(all(src['terms'] and src['url'].startswith('https://') for src in s['sources']))
            self.assertEqual(len(ep['beats']),len(s['order']))
            self.assertEqual(set(map(str,s['order'])),set(s['pins']))
            self.assertEqual(ep['category'],'tribute')
            self.assertIn('오십 대',s['script'])
            self.assertIn('육십 대',s['script'])

    def test_career_copies_both_verified_values(self):
        from .tribute import career,feeds
        s=next(s for s in feeds.CLIPS if s['code']=='IT.MLT.MAIN.P2')
        with patch.object(feeds,'series',return_value=(2000,2024,55.3,40.7,dict(status='matched'))):
            data=career(s)
        self.assertEqual(list(data['graph'].values()),['55.3건','40.7건'])
        for i,text in data['graph'].items():self.assertIn(text,data['script'].split('/')[i])
        self.assertEqual(data['category'],'tribute')
        self.assertIn('오십 대',data['script'])

    def test_separate_pacing_for_tributes(self):
        variants={str(i):('tribute-' if i>=6 else '')+('brisk' if i%6<3 else 'story') for i in range(12)}
        rows=[(str(i),75,98 if 3<=i<9 else 52) for i in range(12)]
        self.assertEqual(c.preferences(rows,variants,{}),('story','brisk'))
        self.assertEqual(c.preferences(rows[:6],variants,{}),('story',''))
