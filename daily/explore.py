"""Extract grounded, visual details instead of asking a text model to invent facts."""
import random,re
from datetime import date
from .heritage import Skip,evidence,items
from .scripts import episode

# Exclude previous channel topics, aliases and strongly related site names.
PREVIOUS="""대릉원 성산일출봉 직지 천제연폭포 하회탈 순천만 남대문시장 흥인지문 팔만대장경 보신각 무등산
동궁과월지 안압지 경기전 소나무 옹기 석가탑 사물놀이 수문장 근정전 지삿개 북한산 광화문 까치
신라금관 해운대 서울지하철 울릉도 장승 한라산 남산서울타워 지리산 숭례문 진도개 진돗개 덕수궁
호랑이 인천공항 다보탑 한강 인정전 제주해녀 갯벌 온돌 산림복원 수원화성 창덕궁 하회마을 해인사
종묘 탈춤 씨름 농악 한지 연등회 남사당 줄타기 불국사 청계천 경복궁 경회루 반포대교 광안대교
롯데월드타워 자갈치시장 향원정 첨성대 한양도성 설악산 북촌 돌하르방 한글 훈민정음 감천문화마을""".split()

# Each entry needs the literal term in a description, never the absence of a feature.
# The second and third phrases explain the general term, not an inferred historical event.
LENSES = [
 ('갯돌','해변에 깔린 돌','파도에 밀린 돌은 서로 부딪히며/모서리가 조금씩 닳아 갑니다.','돌의 둥근 모서리를'),
 ('방풍림','바람을 막는 숲','나무가 바람의 세기를 줄여/숲 뒤쪽을 보호해 줍니다.','숲과 바닷가 사이를'),
 ('돌무지','겹겹이 쌓인 돌','크고 작은 돌이 쌓여서/무더기를 이룬 모습을 가리킵니다.','돌의 크기 차이를'),
 ('적석목곽분','돌로 덮은 나무방','나무로 만든 덧널을/돌로 덮어 쌓은 무덤입니다.','흙으로 덮인 윤곽을'),
 ('횡혈식','옆으로 낸 길','무덤방 옆에서 통로를 따라/안으로 들어갈 수 있는 구조죠.','무덤의 입구 쪽을'),
 ('배수로','물이 빠져나가는 길','비가 내리면 어디로 물을 뺄지/미리 생각해야 하는 부분이죠.','땅의 높낮이를'),
 ('막새','지붕의 끝','끝부분이 보이도록 처마 끝에/얹는 기와를 가리킵니다.','처마의 끝부분을'),
 ('우물마루','우물 정 모양','마루 널을 끼운 모습이/한자 우물 정 자와 닮았죠.','마루의 나뭇결을'),
 ('사랑채','집 안의 손님맞이','손님을 맞이하는 용도로도/쓰이던 한옥의 공간입니다.','방에서 대문으로 이어지는 길을'),
 ('안채','집 안쪽의 생활 공간','한옥에서 살림의 중심이 되는/안쪽 건물을 가리킵니다.','건물과 마당의 관계를'),
 ('회랑','건물을 잇는 길','지붕을 얹은 긴 복도가/건물 사이를 이어 주기도 하죠.','건물을 잇는 길을'),
 ('석축','돌을 쌓은 벽','돌의 크기가 일정한지/틈은 어떻게 메웠는지 살펴보세요.','돌 사이의 간격을'),
 ('토성','흙으로 쌓은 성','흙은 구하기 쉽지만/비와 바람을 견뎌야 합니다.','흙의 높낮이를'),
 ('목조 건물','건축물의 뼈대','나무로 뼈대를 짜는 방식입니다./나무를 어디서 잇는지가 중요하죠.','나무가 만나는 곳을'),
 ('벽돌조','벽돌이 받치는 무게','벽돌을 쌓은 벽이/건물의 무게를 받는 방식입니다.','창문 주위의 벽돌을'),
 ('배흘림','기둥의 굵기','기둥 한가운데가/살짝 불룩해지는 모양입니다.','기둥의 위아래를'),
 ('주심포','기둥 머리','지붕을 떠받치는 공포가/기둥 위에만 놓이는 방식이죠.','기둥 위를'),
 ('다포','기둥 사이','기둥 위뿐 아니라 그 사이에도/지붕을 받치는 공포가 놓이죠.','기둥 사이를'),
 ('맞배지붕','지붕의 옆선','책을 펼쳐 엎어 놓은 듯/두 면이 맞물리는 지붕입니다.','지붕의 양 끝을'),
 ('팔작지붕','지붕 옆면','옆에서 보면 윗부분에/삼각형이 보이는 지붕이죠.','건물의 옆선을'),
 ('겹처마','처마의 두 겹','서까래 위에 부연을 덧대/처마를 두 겹으로 만듭니다.','처마 밑을'),
 ('온돌','바닥 아래','아궁이의 열기가 지나가며/방바닥을 덥히는 방식이죠.','방과 부엌의 위치를'),
 ('누마루','높이 띄운 마루','바닥을 높여서 만든 마루라/그 아래에도 공간이 생기죠.','마루 아래를'),
 ('옹성','문 밖의 벽','성문 바깥을 다시 감싸서/출입구를 보호하는 시설이죠.','성문으로 들어가는 길을'),
 ('암문','숨은 출입구','눈에 잘 띄지 않게 만든/성의 작은 출입구입니다.','성벽이 꺾이는 곳을'),
 ('수구','물이 가는 길','물이 드나들 수 있도록/따로 낸 구멍을 뜻합니다.','물이 흐르는 방향을'),
 ('해자','성 밖의 도랑','적이 접근하기 어렵도록/성 주변을 파 놓은 도랑이죠.','성벽 바깥을'),
 ('봉수','불과 연기','불빛과 연기를 신호로 삼아/소식을 멀리 전하던 방식이죠.','먼 산의 능선을'),
 ('성벽','방어의 선','성벽을 볼 때는 높이만큼/어디를 지나는지도 중요하죠.','성벽과 지형의 관계를'),
 ('기단','맨 아래의 받침','건축물 아래에서/몸체를 받쳐 주는 부분이죠.','바닥과 맞닿은 부분을'),
 ('옥개석','돌로 만든 지붕','석탑에서 지붕처럼 덮이는/돌을 가리키는 말입니다.','층마다 지붕의 선을'),
 ('지붕돌','돌의 옆선','말 그대로 돌로 만든/지붕을 가리키는 말이죠.','지붕 끝이 그리는 선을'),
 ('연꽃무늬','돌에 핀 꽃','활짝 핀 꽃을 옆에서 볼 때와/위에서 볼 때를 떠올려 보세요.','꽃잎이 놓인 방향을'),
 ('연화문','꽃잎의 배열','한자로 연화는 연꽃이죠./연꽃을 본떠 만든 무늬입니다.','꽃잎이 반복되는 모습을'),
 ('귀부','거북의 등','비석을 떠받치는 받침에/거북 모양을 새긴 겁니다.','비석의 발밑을'),
 ('이수','비석 위의 용','용의 모습을 새긴/비석의 머릿돌을 뜻합니다.','비석 꼭대기를'),
 ('명문','새겨진 글자','돌이나 금속 같은 재료에/글을 새긴 기록을 말하죠.','글자가 놓인 자리를'),
 ('목탑','나무로 세운 탑','재료가 나무인 탑을 뜻하죠./돌로 만든 석탑과 구별됩니다.','탑이 선 자리를'),
 ('금당','절의 중심','절에서 부처님을 모시는/중심 건물을 뜻합니다.','건물 사이의 거리를'),
 ('초석','기둥 아래 돌','나무 기둥 아래 받치는 돌을/우리말로는 주춧돌이라 하죠.','기둥이 놓일 자리를'),
 ('주춧돌','바닥에 남은 단서','기둥이 서는 자리 아래/하중을 받는 돌입니다.','돌 사이의 간격을'),
 ('돌방무덤','돌로 만든 방','돌을 이용해 방처럼 만든/매장 공간이 특징입니다.','무덤 안쪽의 구조를'),
 ('봉분','흙으로 덮인 표면','무덤 위로 흙을 쌓아/도톰하게 만든 부분입니다.','무덤 위의 곡선을'),
 ('토기','흙이 남긴 단서','흙으로 빚어서 구운 그릇이죠./모양과 무늬가 단서가 됩니다.','흙으로 만든 형태를'),
 ('기와','지붕의 흔적','지붕을 덮는 작은 조각이/건물의 단서가 되기도 하죠.','건물이 놓였던 자리를'),
 ('주상절리','바위 속 기둥','뜨거운 암석이 식으며 줄어들 때/기둥 모양으로 갈라진 틈이죠.','바위가 갈라진 방향을'),
 ('해식동굴','파도가 만든 공간','파도가 해안의 바위를 깎아서/만들어 낸 동굴입니다.','파도가 닿는 높이를'),
 ('퇴적암','겹쳐진 시간','쌓인 퇴적물이 굳어서/만들어진 암석입니다.','바위의 단면을'),
 ('화강암','땅속에서 생긴 돌','땅속의 마그마가 천천히 식어/굳으면서 만들어진 돌입니다.','바위 표면의 알갱이를'),
 ('현무암','용암의 흔적','용암이 빠르게 식으면서/만들어지는 암석입니다.','바위의 표면을'),
 ('절리','바위가 갈라진 선','바위가 갈라져 생긴 틈이죠./틈이 이어지는 방향도 다양합니다.','갈라진 선의 방향을'),
 ('폭포','물의 높이 차','흐르던 물이 갑자기 떨어질 때/그 높이 차가 눈에 들어옵니다.','물이 떨어지는 지점을'),
 ('계곡','산 사이의 길','물이 흐르는 길을 따라가면/산의 높낮이가 드러납니다.','물이 굽이치는 지점을'),
 ('석회암','물이 바꾼 돌','석회암은 이산화탄소가 녹은 물에/조금씩 녹을 수 있습니다.','물과 돌이 만나는 곳을'),
 ('은행나무','부채 모양 잎','잎맥이 둘로 갈라지기를 거듭해/부채처럼 넓게 퍼집니다.','가지가 뻗은 방향을'),
 ('느티나무','나무가 만든 그늘','가지가 옆으로 뻗어 나가면/그 아래 넓은 그늘이 생기죠.','가지가 펼쳐진 폭을'),
 ('철새','계절에 따른 이동','번식하는 곳과 겨울을 나는 곳을/오가는 새를 말합니다.','주변의 먹이터를'),
 ('등대','바다의 길잡이','어두운 바다에서 배가/위치를 확인할 때 쓰는 표지죠.','바다에서 보일 모습을'),
 ('철도','기차가 다니던 길','선로를 따라가다 보면/도시와 도시가 이어집니다.','길이 이어지는 방향을'),
 ('붉은 벽돌','작은 벽돌 한 장','긴 면과 짧은 면을 섞는 방법에 따라/벽의 무늬도 달라집니다.','벽돌의 긴 쪽과 짧은 쪽을'),
 ('스테인드글라스','색이 있는 빛','색유리를 조합해서/빛으로 그림을 보여 주는 방식이죠.','빛이 들어오는 방향을'),
 ('화강석','돌 표면의 알갱이','화강암을 건축 재료로 쓸 때/흔히 화강석이라고 부릅니다.','돌 표면의 무늬를'),
]

def korean(n):
    if not 0<n<10000:raise Skip('number range')
    return ''.join(('' if x==1 and j else '일이삼사오육칠팔구'[x-1])+['','십','백','천'][j]
                   for j in range(3,-1,-1) if (x:=n//(10**j)%10))

def markers(body):
    found=[]
    for t,label,explain,end in LENSES:
        # Keep complete terms. Reject even a near match if the context is negative.
        pattern=(r'(?<![가-힣])' if t in ['수구','이수','암문','명문','봉수','절리','다포','토기','초석'] else '')+t
        if t=='다포':pattern+=r'(?=식|계|양식| 형식|\(多包)'
        if t=='이수' and not ('비석' in body or '비문' in body):continue
        if t=='이수':pattern+=r'(?=\(螭首|와 |는 |를 |가 |의 |이다)'
        if t=='명문':pattern+=r'(?=\(銘文|이 |을 |과 |에는 |에 |이다)'
        if t=='수구':pattern+=r'(?=\(水口|가 |를 |와 |는 |이다)'
        if not any(re.search(pattern,s) and not re.search(r'없|아니|추측|달리|비교|오인|잘못|모르|않았|아닌',s)
                   for s in re.split('[.。]',body)):continue
        if t in ('갯돌','방풍림','주상절리','해식동굴','퇴적암','화강암','현무암','절리','폭포','계곡','석회암','철새','느티나무','은행나무') and not re.search('바위|지형|해안|형성|산림|나무|자생|서식|식물|번식|계곡|하천|동굴|폭포',body):continue
        if t=='목탑' and '석탑' in body:continue
        if t=='연꽃무늬' and '돌' not in body:label='꽃잎의 배열'
        if t=='봉수' and not re.search('봉수대|봉수지|봉수 시설',body):continue
        if t=='철도' and '철도' not in body.replace('철도끼',''):continue
        if t=='방풍림' and not re.search('해안|바다|섬|파도',body):end='바람이 불어오는 방향을'
        if t=='토성' and re.search('토성리|토성면|토성동',body):continue
        if t=='안채' and any(v in body for v in ['끌어안채','살아온채']):continue
        found.append((t,label,explain,end))
    return found

def eligible(row):
    name=row['ccbaMnm1']
    return bool(re.fullmatch('[가-힣 ]{4,19}',name) and
                not any(x in name.replace(' ','') for x in PREVIOUS))

def candidates(day):
    # Rotate the first page as well as the category, including recent designations.
    r=random.Random(day.toordinal())
    fields=[(13,7),(79,9),(15,2),(11,4),(18,3),(16,7),(12,26)]
    r.shuffle(fields)
    for _ in range(3):
        pools=[]
        for kind,pages in fields:
            try:pool=[row for row in items(kind,r.randint(1,pages)) if eligible(row)]
            except Skip:continue
            r.shuffle(pool)
            pools.append(pool[:18])
        for i in range(18):
            for pool in pools:
                if len(pool)>i:yield pool[i]

def particle(word,a,b):
    return a if (ord(word[-1])-0xac00)%28 else b

def auto(info):
    name=info['ccbaMnm1']
    if not eligible(info) or len(info['content'])<125:raise Skip('unsuitable record')
    designation=info['ccmaName']
    if designation not in ['국보','사적','보물','명승','천연기념물','국가민속문화유산','국가등록문화유산']:raise Skip('category')
    year=info['ccbaAsdt'][:4]
    if not year.isdigit() or not 1900<=int(year)<=date.today().year:raise Skip('designation')
    body=info['content']
    points=markers(body)
    if not points:raise Skip('no independently explainable detail')
    if designation in ('천연기념물','명승'):
        points=[m for m in points if m[0] in ('갯돌','방풍림','주상절리','해식동굴','퇴적암','화강암','현무암','절리','폭포','계곡','석회암','철새','느티나무','은행나무')]
    if not points:raise Skip('no landscape detail')
    if designation=='명승' and points[0][0] in ('폭포','계곡') and len(points)==1:
        raise Skip('require a second landscape feature')
    if designation=='명승' and points[0][0] in ('느티나무','은행나무','철새') and points[0][0] not in name:
        raise Skip('generic background detail')
    t,label,expl,end=points[0]
    extra=[p for p in points[1:] if p[0] not in t and t not in p[0] and p[1]!=label
           and {t,p[0]} not in [{'옥개석','지붕돌'},{'주춧돌','초석'},{'연꽃무늬','연화문'}]]
    terms=[name,designation,year,t]
    era=re.match(r'^(통일신라|삼국시대|조선|고려|신라|백제|대한제국|일제강점기|청동기시대|신석기시대|구석기시대|가야|발해)',info['ccceName'])
    # Use directly reported numeric fields only. Do not date an object by its designation.
    scale=re.search(r'(?:앞면|정면)\s*(\d{1,2})칸[·,에과\s]*(?:옆면|측면)\s*(\d{1,2})칸',body)
    area=re.fullmatch(r'([\d,]+)(?:\.\d+)?㎡',info['ccbaQuan'].replace(' ',''))
    if area and designation not in ('사적','명승'):area=None
    suffix=particle(t,'을','를')
    short=name.split()[-1]
    if len(short)<3:short=name
    checkname='등록' if '등록' in designation else '지정'
    gallery='자연' if designation in ('천연기념물','명승') else '역사'
    lead=f"{name}." if len(name)<14 else name.rsplit(' ',1)[0]+'/'+short+'.'
    var=int(info['key'][-9:-4])%4
    opening=[
        (f'{name}에서 찾는 {label}, {t}의 뜻',f'먼저 {label}{particle(label,"을","를")}/눈으로 따라가 볼까요?/{lead}/국가유산청 해설에 나오는/{t}이라는 말이 힌트입니다.'),
        (f'{name}, {t}{particle(t,"은","는")} 무슨 뜻일까?',f'{t}./이 말의 뜻을 아시나요?/{lead}/이곳을 소개하는 기록에서/만날 수 있는 말입니다.'),
        (f'{name}의 기록에서 찾은 단서, {t}',f'{label}./어디부터 봐야 할까요?/{lead}/이곳의 해설에 등장하는/첫 단서는 {t}입니다.'),
        (f'{t}{suffix} 알면 다르게 보이는 {name}',f'이 장면을 기억해 두세요./{lead}/다시 볼 때는 한 단어에/주목해 보세요./바로 {t}입니다.')]
    if var==1 and t in ['성벽','느티나무','기와','안채','연꽃무늬','기단','은행나무','폭포','계곡','석축','등대','철새','철도']:var=0
    title,hook=opening[var]
    hook=hook.replace(t+'이라는 말',t+particle(t,'이라는','라는')+' 말')
    intro=hook+'/'+expl
    def bays(x):
        return ['','한','두','세','네','다섯','여섯','일곱','여덟','아홉','열','열한','열두'][int(x)] if int(x)<=12 else korean(int(x))
    if scale and min(int(scale[1]),int(scale[2]))>0:
        a,b=bays(scale[1]),bays(scale[2])
        terms.append(scale[0])
        middle=f'규모를 적은 단위도 흥미롭습니다./정면 {a} 칸에/옆면 {b} 칸./여기서 한 칸은/기둥과 기둥 사이를 뜻합니다.'
    elif extra:
        b,lab,desc,tail=extra[0]
        terms.append(b)
        middle=[f'같은 해설에 또 하나/{b}{particle(b,"이","가")} 등장합니다.',f'그럼 {b}{particle(b,"은","는")} 뭘까요?',f'이번에는 {lab}./기록에 나오는 {b}입니다.',f'다음 단서는 {b}입니다.'][var]+'/'+desc
    elif area and 10000<=int(area[1].replace(',',''))<99_990_000:
        terms.append(info['ccbaQuan'])
        size=int(area[1].replace(',',''))
        count=size//10000
        number=['','한','두','세','네','다섯','여섯','일곱','여덟','아홉','열'][count] if count<=10 else korean(count)
        middle=f'이곳의 지정 면적을 볼까요?/한 변이 백 미터인 정사각형은/넓이가 일만 제곱미터죠./그런 정사각형 {number} 개'+('보다 넓습니다.' if float(info['ccbaQuan'].replace(',','').replace('㎡',''))%10000 else '와 같은 넓이입니다.')
    else:raise Skip('need two insights')
    if era and '/' not in info['ccceName'] and '~' not in info['ccceName'] and '∼' not in info['ccceName']:
        terms.append(era[1])
        middle+=f"/국가유산청이 기록한 시대는/{era[1]}입니다."
    speech=korean(int(year))
    action='등록' if checkname=='등록' else '지정'
    stamp=f'{year}년~{speech} 년'
    landing=f'{stamp}/{designation}'+particle(designation,'으로','로')+f' {action}됐습니다.'
    if len(intro+middle)<178:
        landing=[f'그렇다면 이 유산의/공식 {action} 연도는 언제일까요?',
                 f'그렇다면 {short}의/{action} 연도는 언제일까요?',
                 f'여기서 날짜 하나 더./기록에 적힌 {action} 연도입니다.',
                 f'이제 {action} 연도를 볼까요?/{short}'+particle(short,'은','는')][var]+'/'+landing
    ending=[f'이제 첫 장면에서/{end} 찾아보세요.',f'다시 보니 어떠세요?/{label}{particle(label,"이","가")} 눈에 들어오시나요?',
            f'처음의 그 장면입니다./이번에는 {end} 보세요.',f'같은 장면을 한 번 더 볼까요?/{t}, 기억나시나요?'][var]
    clauses='/'.join([intro,middle,landing,ending]).split('/')
    # Very short, isolated nouns are unstable in F1. Join to the next phrase.
    parts=[]
    for line in reversed(clauses):
        if parts and len(line.strip(',.? '))<=3 and '~' not in parts[-1]:
            parts[-1]=line+' '+parts[-1]
        else:parts.append(line)
    script='/'.join(reversed(parts))
    if len(script.split('/'))<15 or len(script.split('/'))>25:raise Skip('too little evidence')
    fact=evidence(info,terms,f'{name}의 해설에 등장하는 용어 및 {action} 기록. 용어 풀이는 일반적인 뜻이며 유산의 현존 상태를 추정하지 않음.')
    ep=episode(info,title,[label,short],script,fact,
               {script.split('/').index(stamp):year+'년'},
               'nature' if gallery=='자연' else 'culture' if designation in ('보물','국가민속문화유산') else 'history')
    return ep
