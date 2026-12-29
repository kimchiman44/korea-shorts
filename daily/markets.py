"""EU-declared imports only. No non-EU reporters and no national 8-digit CN data."""
from datetime import date
from pathlib import Path
import json,re
from urllib.parse import urlencode
from studio.base import read,now
from .channel import fingerprint
from .feeds import get,source,narrate
from .heritage import Skip
import requests

CATALOG=read(Path(__file__).with_name('markets.json'))
API='https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409?'
LINK='https://ec.europa.eu/eurostat/databrowser/view/DS-045409/default/table?lang=en'
TERMS='https://ec.europa.eu/eurostat/help/copyright-notice'

def figures(s,limit):
    code=s['code']
    if not re.fullmatch(r'\d{4}(?:\d{2})?',code):raise Skip('product detail')
    dims=dict(freq='A',reporter='EU27_2020',partner='KR',product=code,flow='1',indicators='VALUE_IN_EUROS')
    u=API+urlencode({**dims,'sinceTimePeriod':'2015'})
    raw=get(u)
    j=json.loads(raw)
    if (j['source']!='ESTAT' or j['extension']['id']!='DS-045409' or j['id']!=[*dims,'time']
            or j['size'][:-1]!=[1]*6 or j['class']!='dataset'):raise Skip('wrong table')
    categories={k:v['category'] for k,v in j['dimension'].items()}
    if any(categories[k]['index']!={expected:0} for k,expected in dims.items()):raise Skip('wrong flow')
    if categories['product']['label'][code]!=s['definition']:raise Skip('product changed')
    dates=categories['time']['index']
    if sorted(dates.values())!=list(range(len(dates))):raise Skip('time axis')
    data={}
    for year,i in dates.items():
        value=j['value'].get(str(i))
        if (int(year)<=limit and type(value)==int and value>0 and not j.get('status',{}).get(str(i))):
            data[int(year)]=value
    if len(data)<4 or max(data)<limit-1:raise Skip('incomplete import figures')
    return u,raw,data

def money(n):
    scale,unit=(10**8,'억 유로') if n>=100000000 else (10000,'만 유로')
    value=round(n/scale,1 if n/scale<100 else 0)
    if value>=10000:raise Skip('large amount')
    if not value:raise Skip('amount too small')
    return str(int(value) if value.is_integer() else value)+unit

def report(s,when):
    code=s['code']
    url,raw,values=figures(s,date.today().year-1)
    b=max(values)
    a=max(min(values),b-10)
    if a not in values or b-a<3 or any(y not in values for y in range(a,b+1)):raise Skip('missing base year')
    old,new=values[a],values[b]
    v1,v2=money(old),money(new)
    if abs(new/old-1)<.12 or v1==v2:raise Skip('small difference')
    rise=new>old
    change=round((max(old,new)-min(old,new))/old*100)
    if change>=10000:raise Skip('outlier')
    product=s['name']
    topic=f'유럽연합의 한국산 {product} 수입 {b}년'
    headline=f'한국산 {product}, 유럽연합의 수입액은 어떻게 달라졌을까? ({a}~{b})'
    direction='늘었습니다.' if rise else '줄었습니다.'
    intro=s['intro'].split('/')
    # Differentiate a reversal from a new high or a two-point comparison.
    peak=max(values,key=values.get)
    if a<peak<b and values[peak]>max(new,old)*1.1:
        x=money(values[peak])
        story=intro+['유럽연합이 한국에서 들여온',product+' 품목입니다.',
              f'{a}년 수입액은',f'약 {v1}.','그런데 중간에 더 큰 숫자가 나옵니다.',
              f'{peak}년에는',f'약 {x}까지 올랐습니다.',f'그 뒤 {b}년에는',f'약 {v2}였습니다.',
              '두 해만 비교하면 놓치기 쉬운','중간의 변화가 보이시죠?']
        left,right=5,10
    elif b==peak:
        story=intro+['유럽연합의 한국산 수입 통계에서',product+' 항목을 봤습니다.',
              f'{a}년부터 {b}년까지','어느 해에 가장 많이 썼을까요?',
              f'마지막 해인 {b}년,',f'약 {v2}였습니다.',
              f'{b-a}년을 거슬러 올라가면',f'{a}년에는',f'약 {v1}였죠.',
              '이 두 해의 수입액을 비교하면',f'약 {change}% {direction}']
        left,right=10,7
    else:
        story=intro+['유럽연합이 한국에서 수입한',product+' 품목입니다.',
              f'먼저 {a}년에는',f'약 {v1}를 기록했습니다.',
              f'{b-a}년이 지난 뒤에는','얼마로 달라졌을까요?',
              f'{b}년에 집계된 금액은',f'약 {v2}.','두 시점 사이의 변화율을 보면',
              f'약 {change}% {direction}']
        left,right=5,9
    story+=['유럽연합 스물일곱 나라의','유로화 기준 수입 금액입니다.',
            '가격이 달라져도 바뀌는 값이라','실제 물량의 변화와는','차이가 날 수 있습니다.']
    points={a,b}
    if a<peak<b and len(story)>13 and '중간' in story[6]:points.add(peak)
    claim=' · '.join(f'{t}년 {values[t]} EUR' for t in sorted(points))
    f=source(f'Eurostat, DS-045409 · {now()[:10]} · 금액 환산·비교 {LINK}',url,
             ['EU27_2020','KR','IMPORT',code]+[str(values[y]) for y in sorted(points)],
             claim,raw,metric=s['definition'],license_url=TERMS,license='Eurostat reuse with acknowledgement',
             product=code,years=sorted(points),edits='유로화 수입액 반올림, 시점 간 증감 비교')
    return dict(s,kind='imports',angle='import-'+code,topic=topic,title=headline,tag='한국무역',script=narrate(story),
            label='품목 예시 · 해외 자료 포함',cover=[product,'유럽으로 간 규모'],
            graph={left:v1,right:v2},bars={left:[a,b,old,new,v1,v2,0],right:[a,b,old,new,v1,v2,1]},
            measure='유럽연합의 한국산 수입액',facts=[f])

def options(section,when,topics,rank=None):
    tried=0
    group=[s for s in CATALOG if s['category']==section]
    if not group:return
    offset=when.toordinal()%len(group)
    ordered=group[offset:]+group[:offset]
    for s in (rank(ordered) if rank else ordered):
        # One episode per product per complete EU reporting year.
        limit=date.today().year-1
        if fingerprint(f"유럽연합의 한국산 {s['name']} 수입 {limit}년") in topics:continue
        if tried>=10:break
        tried+=1
        try:
            item=report(s,when)
            if fingerprint(item['topic']) not in topics:yield item
        except (Skip,ValueError,TypeError,KeyError,IndexError,AttributeError,requests.RequestException):
            continue

# Only member states as *declaring* authorities. Ignore all other reporters.
MEMBERS=dict(zip('AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK'.split(),
    '오스트리아 벨기에 불가리아 키프로스 체코 독일 덴마크 에스토니아 스페인 핀란드 프랑스 그리스 크로아티아 헝가리 아일랜드 이탈리아 리투아니아 룩셈부르크 라트비아 몰타 네덜란드 폴란드 포르투갈 루마니아 스웨덴 슬로베니아 슬로바키아'.split(),strict=True))

def pivots(s,limit):
    code=s['code']
    if not re.fullmatch(r'\d{4}(?:\d{2})?',code):raise Skip('product detail')
    dims=dict(freq='A',partner='KR',product=code,flow='1',indicators='VALUE_IN_EUROS')
    url=API+urlencode({**dims,'sinceTimePeriod':'2015'})
    raw=get(url);j=json.loads(raw)
    if (j['source']!='ESTAT' or j['extension']['id']!='DS-045409' or j['class']!='dataset'
        or j['id']!=['freq','reporter','partner','product','flow','indicators','time']):
        raise Skip('reporter table changed')
    cat={k:v['category'] for k,v in j['dimension'].items()}
    if (any(cat[k]['index']!={v:0} for k,v in dims.items())
        or cat['product']['label'][code]!=s['definition']):raise Skip('different product')
    dates=cat['time']['index'];reporters=cat['reporter']['index'];width=len(dates)
    if (j['size']!=[1,len(reporters),1,1,1,1,width] or sorted(dates.values())!=list(range(width))
            or sorted(reporters.values())!=list(range(len(reporters)))):raise Skip('invalid matrix')
    clean={}
    for region,name in MEMBERS.items():
        if region not in reporters:continue
        data={}
        for y,col in dates.items():
            pos=str(reporters[region]*width+col)
            n=j['value'].get(pos)
            if int(y)<=limit and type(n)==int and n>0 and not j.get('status',{}).get(pos):data[int(y)]=n
        clean[region]=data
    b=max((y for x in clean.values() for y in x),default=0)
    if b<limit-1:return
    a=b-5
    # Highlight one real reversal, never infer final consumption or company sales.
    pairs=[]
    for u,x in clean.items():
        for v,y in clean.items():
            if not all(t in x and t in y for t in range(a,b+1)):continue
            if min(x[a],x[b],y[a],y[b])<100000 or x[a]<1.25*y[a] or y[b]<1.25*x[b]:continue
            if sum((x[t]>y[t])!=(x[t+1]>y[t+1]) for t in range(a,b))!=1:continue
            if any(x[t]==y[t] for t in range(a,b+1)):continue
            at=next(t for t in range(a,b+1) if y[t]>x[t])
            pairs.append((min(x[b],y[b]),u,v,at))
    for _,u,v,at in sorted(pairs,reverse=True):
        x,y=clean[u],clean[v];country,other=MEMBERS[u],MEMBERS[v]
        product=s['name']
        title=f'한국산 {product} 수입액, {country}·{other}의 순서가 바뀐 해는?'
        topic=f'한국산 {product} 수입 비교 '+ ' '.join(sorted([country,other]))
        st=[f'{country}, 그리고 {other}.','두 나라의 순서가 바뀌었습니다.',f'한국산 {product},',
            '각국이 신고한 수입액을','같은 유로화 단위로 봤습니다.',
            f'{a}년에는 {country} 쪽이','더 큰 금액을 기록했죠.',
            f'그런데 {at}년,',f'{other} 쪽이 앞서기 시작합니다.',
            f'{b}년 수입액을 보면' if at<b else '바로 그해 수입액을 보면',
            f'{country} 쪽은 약 {money(x[b])},',f'{other} 쪽은 약 {money(y[b])}입니다.',
            '여기서 꼭 구분할 게 있습니다.','수입 신고를 마친 뒤에도','다른 나라로 이동할 수 있어서',
            '마지막에 어디서 팔렸는지까지','보여 주는 수치는 아닙니다.']
        vals={region:{str(k):clean[region][k] for k in range(a,b+1)} for region in (u,v)}
        f=source(f'Eurostat, DS-045409 · {now()[:10]} · 신고국 비교·반올림 {LINK}',url,
          ['KR',code,u,v,str(x[b]),str(y[b])],f'{a}~{b}년 중 두 신고국 순위 교차는 {at}년',
          raw,values=vals,license_url=TERMS,license='Eurostat reuse with acknowledgement',metric=s['definition'])
        yield dict(s,kind='imports',angle='import-'+code,topic=topic,title=title,tag='한국무역',script=narrate(st),
            label='품목 예시 · 해외 자료 포함',cover=[product,'뒤바뀐 순서'],
            graph={5:f'{a} · {country}',7:f'{at}년',10:country,11:other},facts=[f])

def regions(section,when,topics):
    # Prefer a product with fewer past comparisons, even across new reporting years.
    pool=[s for s in CATALOG if s['category']==section]
    if not pool:return
    offset=(when.toordinal()*7)%len(pool)
    import itertools
    def past(s):
        return sum(fingerprint(f"한국산 {s['name']} 수입 비교 {i} {j}") in topics
            for i,j in itertools.combinations(sorted(MEMBERS.values()),2))
    for s in sorted(pool[offset:]+pool[:offset],key=past)[:6]:
        try:
            for item in pivots(s,date.today().year-1):
                if fingerprint(item['topic']) not in topics:
                    yield item
                    break
        except (Skip,ValueError,KeyError,TypeError,IndexError,AttributeError,requests.RequestException):
            continue
