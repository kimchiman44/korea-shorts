"""Build original Korean comparisons from live, typed and attributed records."""
import hashlib,json,math,re
from datetime import date
from pathlib import Path
from functools import lru_cache
from collections import Counter
import requests
from bs4 import BeautifulSoup
from studio.base import UA,read,now
from .channel import fingerprint
from .explore import korean
from .heritage import Skip

ROOT=Path(__file__).parent
BANK='https://api.worldbank.org/v2/'
OLY='https://www.olympedia.org/countries/KOR'
CREDIT='CC BY 4.0 https://creativecommons.org/licenses/by/4.0/'
CLIPS=read(ROOT/'cards.json')
NUM='영일이삼사오육칠팔구'

@lru_cache(maxsize=80)
def get(url):
    if not (url.startswith(BANK) or url.startswith(OLY) or url.startswith('https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409?')):raise Skip('source domain')
    r=requests.get(url,headers={'User-Agent':UA},timeout=(7,22),allow_redirects=False)
    if r.status_code!=200 or len(r.content)>3000000:raise Skip('no data')
    return r.content

def pronounce(s):
    def number(m):
        n,_,frac=m[0].partition('.')
        if not frac and s[m.end():m.end()+1] in ('개','번') and 0<int(n)<100:
            hi,lo=divmod(int(n),10)
            return ['','열','스무' if lo==0 else '스물','서른','마흔','쉰','예순','일흔','여든','아흔'][hi]+['','한','두','세','네','다섯','여섯','일곱','여덟','아홉'][lo]
        return (korean(int(n)) if int(n) else '영')+(' 점 '+''.join(NUM[int(i)] for i in frac) if frac else '')
    return re.sub(r'\d+(?:\.\d+)?',number,s).replace('%',' 퍼센트').replace('TEU',' 티이유').replace('km',' 킬로미터').replace('kg',' 킬로그램').replace('kWh',' 킬로와트시').replace('GDP',' 국내 총생산')

def narrate(parts):
    return '/'.join(t+'~'+pronounce(t) if re.search('[0-9A-Za-z]',t) else t for t in parts)

def source(name,url,terms,claim,raw,**metadata):
    return dict(name=name,url=url,terms=terms,claim=claim,status='matched',checked=now(),
                body_sha256=hashlib.sha256(raw).hexdigest(),**metadata)

def series(s,year):
    k=s['code']
    u=BANK+'sources/2/series/'+k+'/metadata?format=json'
    meta=json.loads(get(u))['source'][0]
    record=meta['concept'][0]['variable'][0]
    fields={v['id']:v['value'] for v in record['metatype']}
    if (meta['id']!='2' or record['id']!=k or fields['License_Type']!='CC BY-4.0'
        or fields['IndicatorName']!=s['metric'] or not fields['Source']):raise Skip('indicator licence or name')
    url=BANK+f'country/KOR/indicator/{k}?date=2000:{year}&format=json&per_page=50'
    raw=get(url)
    head,rows=json.loads(raw)
    if head['sourceid']!='2' or head['pages']!=1 or head['total']!=len(rows):raise Skip('incomplete WDI data')
    data={}
    for row in rows:
        v=row['value'];y=int(row['date'])
        if (row['countryiso3code']!='KOR' or row['indicator']['id']!=k or row['indicator']['value']!=s['metric']
            or y in data or not 2000<=y<=year):raise Skip('incorrect WDI series')
        if v is None:continue
        if type(v) not in (int,float) or not math.isfinite(v) or v<0 or (s['unit']=='%' and v>100):
            raise Skip('bad measurement')
        data[y]=v
    if len(data)<10:raise Skip('short series')
    a,b=min(data),max(data)
    if b-a<10 or min(data[a],data[b])<=0:raise Skip('short range')
    credit=fields['Source'].split(', uri:')[0].split(', publisher:')[0].split(', note:')[0]
    if len(credit)>210 or '<' in credit or '>' in credit:raise Skip('credit length')
    fact=source('세계은행 WDI · '+credit+' · 수치 환산 및 반올림 · '+CREDIT,url,
        ['KOR',k,str(a),str(data[a]),str(b),str(data[b])],s['topic']+' 양 끝 연도 비교',raw,
        metadata_url=u,license='CC BY 4.0',provider=fields['Source'],metric=s['metric'],unit=s['unit'],
        divisor=s['scale'],values={str(y):data[y] for y in (a,b)},updated=head['lastupdated'])
    return a,b,data[a]/s['scale'],data[b]/s['scale'],fact

def chart(s):
    a,b,x,y,f=series(s,date.today().year-1)
    def fmt(v):
        part=float(round(v,1 if v<100 else 0))
        if part<=0 or part>=10000:raise Skip('number format')
        return str(int(part) if part.is_integer() else part)+s['unit']
    old,new=fmt(x),fmt(y)
    if old==new:raise Skip('flat endpoints')
    years=b-a
    # Keep the comparisons explicit, including when values fell or fluctuated.
    start=s['lead'].split('/')
    close=s['close'].split('/')
    if s['order']==0:
        middle=[f'{a}년 우리나라 기록은',f'약 {old}.',f'{years}년 뒤에는',f'약 {new}였습니다.',f'{b}년 수치죠.']
        i,j=len(start)+1,len(start)+3
    elif s['order']==1:
        middle=[f'{b}년 한국의 수치는',f'약 {new}였습니다.',f'{years}년을 거슬러 가면',f'{a}년 같은 기준으로',f'약 {old}였죠.']
        i,j=len(start)+4,len(start)+1
    else:
        middle=['한국의 두 시점을 볼까요?',f'{a}년에는 약 {old}.',f'그리고 {b}년에는',f'약 {new}로 집계됐습니다.',f'두 기록의 간격은 {years}년입니다.']
        i,j=len(start)+1,len(start)+3
    stamp=f'{a}년과 {b}년'
    title=s['headline']+' '+stamp+' 비교'
    f['claim']=f"{s['topic']} · {a}년 약 {old}, {b}년 약 {new}."
    return dict(s,title=title,cover=[s['cover'],f'{years}년의 간격'],script=narrate(start+middle+close),
                label=s['label']+' · 자료 화면',tag='한국통계',graph={i:f'{a} · {old}',j:f'{b} · {new}'},
                bars={i:[a,b,x,y,old,new,0],j:[a,b,x,y,old,new,1]},facts=[f])

def sport(s,event=None):
    url=OLY+'/sports/'+s['code']+'.1'
    raw=get(url)
    page=BeautifulSoup(raw,'html.parser')
    if page.h1.get_text(' ',strip=True)!='Republic of Korea in '+s['sport']:raise Skip('wrong sport')
    tally={};year=None;detail={};event_name=''
    for tr in page.select('table tr'):
        heading=tr.find_previous('h2')
        if not heading:continue
        match=re.fullmatch(r'(\d{4}) (?:Summer|Winter) Olympics',heading.get_text(' ',strip=True))
        year=int(match[1]) if match else None
        cols=[td.get_text(' ',strip=True) for td in tr.find_all('td',recursive=False)]
        if year and len(cols)==4 and cols[0]:event_name=cols[0]
        if year and len(cols)==4 and cols[3] in ('Gold','Silver','Bronze'):
            if event and event_name==event[0]:
                detail.setdefault(year,Counter())[cols[3]]+=1
            tally.setdefault(year,Counter())[cols[3]]+=1
    table=BeautifulSoup(get(OLY),'html.parser')
    row=[]
    for t in table.select('table'):
        if not t.find_previous('h3') or t.find_previous('h3').get_text(strip=True)!='Olympic Games':continue
        if t.find_previous('h2').get_text(strip=True)!='Medals by sport':continue
        for tr in t.select('tr'):
            cells=[x.get_text(' ',strip=True) for x in tr.select('td')]
            if cells and cells[0]==s['sport']:row=cells
    total=sum(tally.values(),Counter())
    if (len(row)!=5 or len(tally)<2 or list(map(int,row[1:]))!=
         [total['Gold'],total['Silver'],total['Bronze'],total.total()]):raise Skip('medal totals disagree')
    if event:
        return event_story(s,event,detail,raw,url,row)
    first=min(tally);last=max(tally)
    high=max(tally,key=lambda k:(tally[k].total(),k))
    if high==first and first==last:raise Skip('insufficient editions')
    events=[y for y in tally if tally[y]['Gold']]
    if not events:raise Skip('no gold')
    firstgold=min(events)
    label=s['name'];n=total.total()
    story=[*s['intro'].split('/'),f'한국 {label}의','올림픽 메달 기록입니다.']
    graph={}
    if firstgold!=first:
        story+=['첫 메달을 딴 해는',f'{first}년입니다.','그렇다면 첫 금메달은?',f'{firstgold}년이었죠.',f'그 사이 {firstgold-first}년이 흘렀습니다.']
        graph[5]=f'{first}년';graph[7]=f'{firstgold}년'
    else:
        story+=['첫 메달이 나온 대회부터','금메달이 있었습니다.',f'{first}년이었죠.','그해 한국이 따낸 메달은',f'금메달을 포함해 {tally[first].total()}개.']
        graph[6]=f'{first}년'
    if high!=first:
        story+=['한 대회에서 가장 많이','메달을 가져온 해를 보면',f'{high}년에만 {tally[high].total()}개입니다.']
        graph[11]=f'{high}년 · {tally[high].total()}개'
    else:story+=['그 뒤에도 한국은','시상대에 다시 섰습니다.',f'{last}년에도 메달을 땄죠.']
    story+=[f'{last}년 대회까지 합치면','메달을 딴 대회가',f'모두 {len(tally)}번입니다.',f'그 사이 쌓인 메달은 {n}개.','한 줄로 보이던 기록에',f'{last-first}년의 시간이 담겨 있습니다.']
    graph[15]=f'누적 {n}개'
    title=f'한국 {label}, 올림픽 메달 {n}개가 쌓이기까지 ({first}~{last})'
    f=source('Olympedia · 한국 '+label+' 역대 올림픽 결과',url,
             [s['sport'],str(first),str(firstgold),str(high),str(last)],title,raw,
             first_gold=firstgold,top_count=tally[high].total(),editions=len(tally))
    summary=source('Olympedia · 대한민국 종목별 메달 집계',OLY,row,title,get(OLY))
    return dict(s,title=title,cover=['한국 '+label,f'{n}개의 메달'],script=narrate(story),tag='올림픽기록',
                label='종목 예시 · 해외 경기 포함',graph=graph,facts=[f,summary],sourceAt={15:1})

def candidates(section,when,topics,cards=None):
    for s in (CLIPS if cards is None else cards):
        if s['category']!=section or fingerprint(s['topic']) in topics:continue
        try:
            if s['kind']=='wdi':yield chart(s)
            elif s['kind']=='sport':yield sport(s)
            elif s['kind']=='story':yield s
        except (requests.RequestException,Skip,ValueError,KeyError,IndexError,TypeError,AttributeError,OverflowError):
            print('Source unavailable or inconsistent:',s['topic'],flush=True)

# Distinct events with results in at least three Games. Do not claim a
# consecutive record, a world ranking or a percentage of individual athletes.
EVENTS={
 'STK':[('1,000 metres, Men','남자 천 미터'),('Relay, Women','여자 계주'),('1,500 metres, Women','여자 천오백 미터'),('Relay, Men','남자 계주')],
 'FEN':[('Sabre, Team, Men','남자 사브르 단체전'),('Épée, Individual, Men','남자 에페 개인전')],
 'BDM':[('Doubles, Women','여자 복식'),('Doubles, Mixed','혼합 복식'),('Doubles, Men','남자 복식'),('Singles, Women','여자 단식')],
 'TTE':[('Singles, Men','남자 단식'),('Doubles, Women','여자 복식'),('Doubles, Men','남자 복식')],
 'ARC':[('Individual, Recurve, Women','여자 리커브 개인전'),('Team, Recurve, Men','남자 리커브 단체전'),('Individual, Recurve, Men','남자 리커브 개인전')],
 'SSK':[('500 metres, Women','여자 오백 미터'),('1,000 metres, Men','남자 천 미터'),('500 metres, Men','남자 오백 미터')],
 'GAR':[('Vault, Men','남자 도마')],
 'HBL':[('Handball, Women','여자부')],
 'SWM':[('400 metres Freestyle, Men','남자 자유형 사백 미터')]}

def event_story(s,event,detail,raw,url,row):
    if len(detail)<3:raise Skip('insufficient editions for event')
    start,end=min(detail),max(detail)
    a,b=max(zip(sorted(detail),sorted(detail)[1:]),key=lambda pair:pair[1]-pair[0])
    n=sum(c.total() for c in detail.values())
    topic='한국 '+s['name']+' '+event[1]+' 올림픽 메달 간격'
    begin=['다음 메달을 기다린 시간,',f'길게는 {b-a}년입니다.'] if b-a>=8 else [
            f'{end-start}년의 시간 속에','메달은 몇 번 나왔을까요?']
    parts=begin+['한국 '+s['name']+',',event[1]+' 이야기입니다.',
            '이 세부 종목의 올림픽 기록에서','한국이 메달을 땄던 해만','시간 순으로 나열해 봤습니다.',
            f'처음은 {start}년,',f'{end}년 대회까지','메달이 나온 대회는',f'모두 {len(detail)}번입니다.',
            '메달과 다음 메달 사이가','가장 길었던 구간을 보면',f'{a}년에서 {b}년까지,',
            f'{b-a}년 차이입니다.','이렇게 모은 한국의 메달은',f'모두 {n}개입니다.']
    title=f'한국 {s["name"]} {event[1]}, 다음 올림픽 메달까지 가장 길었던 간격은?'
    proof=source('Olympedia · 대한민국 '+s['name']+' 세부 종목별 결과',url,
           [s['sport'],event[0],str(a),str(b)],f'{topic} 최대 {b-a}년, {start}~{end}년',raw,years=sorted(detail))
    return dict(s,title=title,topic=topic,cover=[s['name']+' '+event[1],'메달 사이의 시간'],
          tag='올림픽기록',script=narrate(parts),label='종목 예시 · 해외 경기 포함',
          graph={7:f'{start}년',13:f'{a} → {b}',16:f'{n}개'},facts=[proof])

def events(when,topics):
    entries=[s for s in CLIPS if s['kind']=='sport' and s['code'] in EVENTS]
    for i in range(4):
        for s in entries:
            if i>=len(EVENTS[s['code']]):continue
            e=EVENTS[s['code']][i]
            if fingerprint('한국 '+s['name']+' '+e[1]+' 올림픽 메달 간격') in topics:continue
            try:yield sport(s,e)
            except (requests.RequestException,Skip,ValueError,KeyError,IndexError,TypeError,AttributeError):continue
