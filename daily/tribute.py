"""A separate fourth programme. Commentary is original. Numeric text is built
only after matching the source country, unit, year and indicator."""
from datetime import date
import requests
from . import feeds,markets
from .channel import fingerprint,TRIBUTE_START
from .desk import DATA,read,Skip

SPECIALS=read(DATA/'tribute.json')
# Call, object or scene, what exactly was measured, personal dedication.
# Never present the imagined family scene as an interview or the statistic
# as a measurement of the contribution of a particular age group.
MEMORY={
'IS.SHP.GOOD.TU':('항구의 야간조','아버지, 저 상자 안에/우리 물건도 들었을까요?/부두에 쌓인 컨테이너들./길이 이십 피트짜리 한 개를/한 단위로 바꿔 세면,/한국 항만의 물동량은 이렇습니다.',
 '숫자 옆에 적히지 않는 건/배가 떠날 때까지/부두를 떠나지 못한 사람들입니다./지금 오십 대, 육십 대가 된/항만의 아버지들./여러분이 대한민국을/세계와 이어 주셨습니다.'),
'IT.MLT.MAIN.P2':('아버지의 집 전화','옛집 전화번호,/아직 외우고 계십니까?/아버지 퇴근이 늦는 날이면/괜히 전화기 옆에 앉아 있던 시절./우리나라 백 명당/유선전화 가입 건수를 봤습니다.',
 '전화벨을 기다리던 아이에게/가장 반가운 소리는/수화기 너머 아빠 목소리였죠./오십 대, 육십 대 아버지들./그때 늦은 밤까지 일하신 덕에/우리 집도, 대한민국도 자랐습니다.'),
'EG.USE.ELEC.KH.PC':('불 켜진 창문','아버지는 왜 매번/불 좀 끄라고 하셨을까요?/집과 공장에서 쓴 전기까지/나라 전체의 소비량을/인구수로 나눠 봤습니다./한국의 한 사람당 연간 기록입니다.',
 '창문마다 불이 켜지는 저녁,/그 불빛을 지키려고/밤에도 일터를 지킨 분들이 있죠./이제 오십 대, 육십 대가 되신/전력 현장의 아버지들./이 야경에서 가장 자랑스러운 건/바로 여러분입니다.'),
'IT.NET.USER.ZS':('첫 인터넷 연결','전화선을 꽂고 기다리던/그 접속음, 기억하세요?/아버지와 컴퓨터 한 대를/번갈아 쓰던 집도 있었죠./우리나라 인구 가운데/인터넷을 이용한 비율입니다.',
 '한 집씩 문을 두드려/인터넷을 연결하던 기사님들./오십 대, 육십 대가 되신 지금/아이들이 손안에 든 세상에/여러분이 이어 놓은/대한민국의 길이 있습니다.'),
'IS.AIR.PSGR':('활주로의 배웅','아버지, 손 한번 흔들어 주세요./비행기 창밖을 보면/마지막까지 땅에 남아/배웅하는 분들이 있습니다./한국에 등록된 항공사가/한 해에 실어 나른 승객 수입니다.',
 '우리가 이륙하고 나면/다음 비행기를 맞을 사람들./지금의 오십 대, 육십 대 선배님들./한국의 하늘길을 연 분들 중엔/비행기를 타지 않고도/수많은 여행을 함께한/여러분이 계셨습니다.'),
'GB.XPD.RSDV.GD.ZS':('연구실의 불빛','실험이 또 실패했다면/아버지는 뭐라고 하셨을까요?/다시 한번 해 보자./그 한 번에도 비용이 듭니다./한국의 국내 총생산 대비/연구 개발비 비율입니다.',
 '연구비 장부 어디에도/실패한 날의 마음은 안 적힙니다./오십 대, 육십 대 연구자 여러분./빈칸 앞에 다시 앉은 그 끈기가/지금의 대한민국 기술을/우리 손으로 만들게 했습니다.'),
'IS.AIR.GOOD.MT.K1':('화물기의 밤','비행기에 손님 대신/짐을 태우는 아버지./무게가 똑같은 화물도/멀리 갈수록 실적은 커집니다./무게와 거리를 함께 센/한국의 항공 화물 운송량입니다.',
 '떠나는 건 화물이지만/함께 실리는 건 약속입니다./제날짜에 보내겠다는 약속./오십 대, 육십 대가 되신/공항의 아버지들./그 약속을 지켜 주신 덕에/대한민국의 이름도 날았습니다.'),
'IT.NET.BBND.P2':('벽을 통과한 선','아버지 공구통에서 보던/둘둘 감긴 선, 기억나세요?/집집마다 문턱을 넘어/세상을 연결해 온 길입니다./한국 인구 백 명당/고속 유선 인터넷 가입 건수죠.',
 '가족이 돌아가며 쓰더라도/계약 하나면 한 건입니다./그 집을 찾아가 선을 잇고/신호를 확인했던 기사님들./이제 오십 대, 육십 대가 된/여러분의 손길이/대한민국을 이어 줬습니다.'),
'IS.RRS.TOTL.KM':('침목 위의 발자국','철길 두 줄이 보이는데/길이는 한 번만 셉니다./같은 구간에 오가는 선로를/나란히 두 줄로 깔아도/노선 거리는 그대로죠./우리나라 철도 노선 길이입니다.',
 '고향 가는 길이 멀다고/투정하던 시절이 있었습니다./그 길을 먼저 걸어가며/선로를 살핀 아버지들./오십 대, 육십 대가 되신 지금,/대한민국 곳곳에 남은 길이/여러분의 이력서입니다.'),
'IP.PAT.RESD':('작업대의 발명가','아버지의 낡은 수첩에/무슨 그림이 있었을까요?/머릿속 생각을 그림으로 옮기고/글로 풀어낸 뒤에도/특허를 받기까지는 길이 남습니다./한국 거주자의 한 해 특허 출원입니다.',
 '신청한 건수라서/등록된 수와는 다릅니다./더 나은 방법을 찾던/오십 대, 육십 대 발명가 여러분./대한민국 기술에 담긴/그 수많은 고민에 경의를 표합니다.'),
'NV.IND.MANF.ZS':('기름 묻은 작업복','아버지는 왜 현관에서/작업복부터 벗으셨을까요?/기름 묻은 그 옷을 떠올리며/공장에서 만든 가치를 봅니다./국내 총생산에서/한국 제조업 부가가치가 차지한 몫입니다.',
 '한 나라의 통계로 보면/작업복은 보이지 않죠./기계를 닦고 부품을 맞추던/오십 대, 육십 대 아버지들./대한민국을 만든 옷에/훈장을 달 수 있다면/저는 그 작업복에 달겠습니다.'),
'NE.EXP.GNFS.ZS':('부두를 떠난 약속','아버지, 배가 떠납니다./항구에서 저 배를 보며/한시름 놓은 분들 계실 겁니다./한국의 상품과 서비스 수출액을/국내 총생산과 견준/비율을 살펴봤습니다.',
 '바다를 건넌 물건 외에/서비스도 포함한 수치입니다./주문서 한 장을 받아 들고/납기를 맞추느라 애쓰신/오십 대, 육십 대 일꾼들./여러분이 지켜 낸 신용이/대한민국의 자랑입니다.'),
'EG.ELC.HYRO.ZS':('물길을 지키는 사람들','댐에 물이 가득 차면/전기도 그만큼 나올까요?/물의 양과 발전량은 다릅니다./우리나라 전체 발전량에서/물의 힘으로 만든 전기가/차지한 몫을 봤습니다.',
 '해마다 비율은 바뀌어도/설비를 살피는 일은 남습니다./오십 대, 육십 대가 되신/수력 발전소의 선배님들./물길 끝에서 불을 밝힌 여러분은/대한민국이 기억할 기술자입니다.'),
'SP.POP.SCIE.RD.P6':('흰 가운의 세월','반년씩 연구한 두 사람이/한 명으로 잡힐 수 있습니다./연구에 쓴 시간을/전일제 기준으로 바꾸기 때문이죠./한국 인구 백만 명당/그렇게 환산한 연구원 수입니다.',
 '하얀 가운을 입고/같은 질문에 매달린 세월./오십 대, 육십 대 연구자 여러분./후배들에게 물려주신 건/실험 결과만이 아닙니다./우리 손으로 해낼 수 있다는/대한민국의 자신감입니다.'),
'TX.VAL.ICTG.ZS.UN':('작은 기판의 자부심','아버지 손바닥보다 작은/저 부품은 어디로 갔을까요?/컴퓨터와 통신 장비 같은/정보 통신 기술 제품이/한국의 상품 수출액에서/차지한 비율입니다.',
 '서비스를 뺀 상품 기준이죠./작은 부품을 들여다보며/불량 하나를 더 찾아내던/오십 대, 육십 대 선배님들./대한민국의 기술을 믿게 하는 건/끝까지 확인하는 그 눈입니다.'),
'IS.RRS.PASG.KM':('기차로 고향 가던 날','아버지와 기차를 탔던 날,/둘이서 백 킬로미터를 갔다면/기록은 이백 인킬로미터./승객마다 이동한 거리를/모두 더하기 때문입니다./우리나라 철도 여객 수송 기록입니다.',
 '그 수많은 길 가운데/기억에 남는 건/아버지 어깨에 기대어 가던 길./오십 대, 육십 대 아버지들./여러분이 데려다주신 곳에서/다음 세대의 대한민국이 자랐습니다.'),
}

# Distinct professions, hand-written scenes. The evidence for each market
# story is regenerated from the declared Korean import flow on every run.
TRADES={
'890120':('조선소 용접공','불꽃 너머로 보이던 바다','아버지, 배 한 척에/용접 자국이 얼마나 남을까요?/철판과 철판 사이를/불꽃으로 이어 가던 손입니다.','배는 멀리 떠나도/그 손길은 선체에 남습니다./대한민국 조선소의 자랑입니다.'),
'8703':('자동차 조립공','아버지가 조인 마지막 나사','시동을 거는 순간,/누군가 조여 놓은 나사를/떠올려 보신 적 있으세요?','나사 하나까지 책임지던 마음,/그게 세계로 달려간/우리 자동차의 힘입니다.'),
'1006':('벼농사 짓는 아버지','쌀 한 톨이 바다를 건넌 날','밥 한 톨도 남기지 마라./그 말씀, 기억나십니까?/허리를 굽혀 모를 심던 논에서/이 이야기는 시작됩니다.','우리가 지은 밥상마다/당신의 한 해가 담겼습니다./대한민국의 식탁을 지켜 주셨습니다.'),
'8542':('반도체 현장 기술자','먼지 한 톨을 쫓던 아버지','작업복에 얼굴까지 가리면/아버지를 알아볼 수 있을까요?/먼지 한 톨도 경계하던/그 일터를 떠올려 봅니다.','얼굴이 보이지 않아도/그 솜씨는 숨길 수 없습니다./우리나라 반도체를 키운 손입니다.'),
'080830':('배 농사 짓는 아버지','배 한 알에 쓴 일 년','아버지, 이건 왜 싸매세요?/나뭇가지에 매달린 종이봉투./그 안에서 배가 자랍니다.','명절마다 깎아 주신 배 한 쪽./그 안에 든 농부의 자부심을/이제야 조금 알 것 같습니다.'),
'8429':('건설기계 기술자','커다란 삽을 만든 손','모래밭에 앉아 놀던 아이가/가장 부러워한 건 뭘까요?/팔을 쭉 뻗는 굴착기,/그리고 그걸 만드는 아버지.','흙을 퍼 올리는 저 팔 뒤엔/대한민국 기술자의/억센 두 팔이 있습니다.'),
'210310':('간장 만드는 장인','한 숟가락에 담긴 기다림','음식이 싱거울 때 아버지가/살짝 보태던 한 숟가락./그 맛이 어디까지 갔을까요?','집집마다 간을 맞추던 솜씨가/이제 국경을 건너갑니다./우리 밥상의 자존심입니다.'),
'850760':('전지 제조 기술자','다시 켜지는 불빛','충전이 다 됐습니다./참 익숙한 말이죠?/꺼졌던 기계에 다시 불을 켜는/전지를 만드는 분들이 있습니다.','다시 시작할 힘을 담은 전지./대한민국의 내일에도/그 힘을 채워 주셨습니다.'),
'401110':('타이어 기술자','빗길을 생각한 손','타이어에 파인 홈을 보면/비 오는 날이 떠오릅니다./그 길을 달릴 가족까지/생각하던 분들이 있겠죠.','가족이 무사히 돌아오는 길,/대한민국 기술자의 손길이/바퀴마다 새겨져 있습니다.'),
'190230':('제면 기술자','한 가닥이 건너간 바다','한 젓가락 들어 올리면/김이 모락모락 올라오는 면./아버지의 야식으로 익숙한 맛이/바다 건너에도 닿았습니다.','면발 한 가닥의 굵기까지/끝내 맞춰 내던 집념./우리 먹거리에 담긴 힘입니다.'),
'847950':('로봇 제작 기술자','로봇 팔을 가르친 손','로봇이 똑같은 동작을/수없이 되풀이합니다./그런데 맨 처음 그 동작은/누가 가르쳐 줬을까요?','정확한 동작 하나를 위해/수없이 고쳐 보던 손길./대한민국 자동화의 스승입니다.'),
'8418':('냉동 설비 기사','한여름에 겨울을 만든 사람','얼음물이 제일 반가운 계절,/누군가는 열기 속에서/차가운 공기를 만드는 기계를/조립하고 시험합니다.','차가운 기술 한가운데/뜨거운 마음이 있었습니다./우리 여름을 지켜 온 마음입니다.'),
'121221':('해조류 양식 어민','식탁까지 밀려온 파도','마른 김 한 장을 들면/손끝에서 바스락거리죠./그 얇은 한 장에/몇 번의 파도가 지나갔을까요?','파도가 높던 날에도/바다를 일터로 삼은 여러분./대한민국 바다의 자랑입니다.'),
'8450':('세탁기 생산 기술자','작업복을 빨아 주던 기계','일터에서 세탁기를 만들고/집에 오면 바로 그 기계에/작업복을 넣던 아버지라면/어떤 기분이었을까요?','매일 쌓이는 빨랫감 앞에서/가족에게 시간을 돌려준/대한민국의 기술입니다.'),
'8534':('회로 기판 기술자','손바닥 위에 그린 길','지도처럼 복잡한 초록색 판./아버지는 이 작은 판 위에서/전기가 다닐 길을 만들었습니다.','작은 길을 만들던 그 손이/대한민국 전자 산업에/커다란 길을 열었습니다.'),
'0303':('냉동 수산물 작업자','바다에서 멈춘 시계','생선을 잡는 순간부터/시간과 싸우는 사람들이 있죠./신선할 때 얼려 두는 일도/바다에서 시작된 기술입니다.','떨어져 사는 가족에게도/바다의 맛을 전해 준 손길./그 수고를 기억합니다.'),
'8504':('전력 기기 기술자','전봇대 위 작은 공장','전봇대에 매달린 변압기를/올려다보신 적 있으세요?/전압을 바꿔 주는 그 장치도/누군가의 손에서 출발했습니다.','길 위에 묵묵히 서 있는 기계./그 뒤에 있는 여러분이/대한민국의 불빛을 지킵니다.'),
'8482':('베어링 기술자','작은 쇠구슬의 힘','무거운 바퀴가 부드럽게 돕니다./그 한가운데를 들여다보면/조그만 쇠구슬을 만날 때가 있죠.','기계가 도는 자리마다/정밀함을 새겨 넣은 손./대한민국 산업을 돌린 손입니다.'),
'0902':('차밭을 가꾼 농부','찻잔 속의 봄','아버지와 마주 앉은 찻상./찻잎을 거두던 손이/잔 안에서 봄을 풀어냅니다.','차 한 잔 건네는 그 손에서/우리 땅이 품은 향이 납니다./당신이 가꿔 온 대한민국입니다.'),
'9018':('의료기기 기술자','병원에서 만난 아버지의 기술','진료실에서 의료 기구를 보면/환자와 의사를 떠올리게 되죠./그 사이에 또 한 사람이 있습니다.','작은 기구 하나를 만들면서도/그 끝에 닿을 사람을 생각한/대한민국의 기술자들입니다.'),
'8708':('부품 공장 기술자','이름 없는 부품의 자부심','도로에서 차를 알아보긴 쉬워도/그 안에 들어간 부품을 보고/회사를 맞히기는 어렵죠.','회사 이름은 잘 몰라도/당신이 만든 부품이 달릴 때/가족은 누구보다 자랑스럽습니다.'),
'080610':('포도 농가의 아버지','알알이 맺힌 수고','한 송이에 포도알이 몇 개일까요?/한 알씩 솎아 내는 손에/농부의 한 계절이 담깁니다.','한 알을 위해 손을 내밀던/그 정성으로 키운 우리 과일./대한민국 땅의 자랑입니다.'),
'842710':('지게차 제작 기술자','짐을 들어 주는 아버지','어릴 때 두 팔로 번쩍/아이를 들어 올리던 아버지./더 무거운 짐도 들어 올리게/기계를 만든 분들이 있죠.','두 팔로 감당하기 벅찬 일을/기술로 해낸 여러분 덕에/우리 일터의 짐이 가벼워졌습니다.'),
'151550':('방앗간 아버지','골목 끝의 고소한 냄새','병뚜껑을 열기도 전에/어딘지 알 수 있던 가게./골목에 고소한 냄새를 퍼뜨리던/방앗간을 기억하시나요?','마지막 한 방울까지 받아 내던/당신의 수고가 있어/한국의 향이 먼 곳까지 갑니다.'),
}

ERRORS=(Skip,ValueError,KeyError,IndexError,TypeError,AttributeError,OverflowError,requests.RequestException)

def career(card):
    name,opening,closing=MEMORY[card['code']]
    data=feeds.chart(card)
    a,b,x,y,left,right,_=next(iter(data['bars'].values()))
    intro=opening.split('/')
    j=len(intro)
    mid=[f'{a}년에는 약 {left}.',f'{b-a}년이 지난',f'{b}년에는',f'약 {right}였습니다.']
    if card['order']==1:
        mid=[f'{a}년 기록부터 볼까요?',f'약 {left}.',f'그리고 {b}년에는',f'약 {right}였습니다.']
    i=j+int(card['order']==1)
    return dict(data,category='tribute',angle='work-'+card['code'],topic=name,
        title=f'{name}, 그 시절을 기억하세요? {card["topic"]}에 담긴 사람들',
        cover=[name,'그때를 기억하세요?'],tag='우리아버지',measure=card['topic'],
        script=feeds.narrate(intro+mid+closing.split('/')),
        graph={i:left,j+3:right},bars={i:[a,b,x,y,left,right,0],j+3:[a,b,x,y,left,right,1]})

def voices(card,topics):
    # Only one tribute per occupation until unrepresented trades are exhausted.
    # For later returns require an entirely new pair of destination records.
    code=card['code']
    role,headline,intro,ending=TRADES[code]
    first='산업 현장의 '+role
    if fingerprint(first) not in topics:
        data=markets.report(card,date.today())
        a,b,x,y,left,right,_=next(iter(data['bars'].values()))
        start=intro.split('/')+['유럽연합이 한국에서 들여온',card['name']+' 품목입니다.']
        i=len(start)+1
        story=start+[f'{a}년 수입액은',f'약 {left}.',f'그리고 {b}년에는',f'약 {right}였습니다.',
            '수량이 아닌 금액 기준입니다.','지금 오십 대, 육십 대가 되신',role+' 여러분.']+ending.split('/')
        yield dict(data,category='tribute',topic=first,title=f'{headline} | {role}에게 보내는 편지',
             cover=[role,'당신의 손길'],tag='대한민국산업',script=feeds.narrate(story),
             graph={i:left,i+2:right},bars={i:[a,b,x,y,left,right,0],i+2:[a,b,x,y,left,right,1]})
        return
    for data in markets.pivots(card,date.today().year-1):
        if fingerprint(data['topic']) in topics:continue
        fact=data['facts'][0]
        (u,x),(v,y)=fact['values'].items()
        a,b=sorted(x)[0],sorted(x)[-1]
        c,d=markets.MEMBERS[u],markets.MEMBERS[v]
        label=' '.join(sorted([c,d]))
        topic=f'{role}의 수출 일지 '+label
        if fingerprint(topic) in topics:continue
        left,right=markets.money(x[b]),markets.money(y[b])
        if left==right:continue
        year=next(k for k in sorted(x) if y[k]>x[k])
        # No claim that the goods ended up with local consumers.
        story=['선배님, 이 두 나라에','우리 물건이 얼마나 갔을까요?',c+' 그리고 '+d+'.',
               '한국산 '+card['name']+',','두 나라의 수입 신고액입니다.',
               f'{a}년엔 {c} 쪽이 컸지만',f'{year}년에 순서가 바뀝니다.',
               f'{b}년 기록을 보면',c+' 쪽은 약 '+left+',',d+' 쪽은 약 '+right+'.',
               '최종 판매지가 아니라','수입을 신고한 나라 기준이죠.',
               '오십 대, 육십 대가 되신',role+' 여러분께,']+ending.split('/')
        yield dict(data,category='tribute',topic=topic,title=f'{role}의 수출 일지 | {c}·{d}의 순서가 바뀐 해',
                   cover=[role,'두 나라의 기록'],tag='수출현장',script=feeds.narrate(story),
                   graph={2:c+' · '+d,6:year+'년',8:c,9:d})
        return

def careers(topics):
    cards={s['code']:s for s in feeds.CLIPS if s['kind']=='wdi'}
    for code,(name,_,_) in MEMORY.items():
        if fingerprint(name) in topics:continue
        try:yield career(cards[code])
        except ERRORS:continue

def trades(when,topics):
    cards={s['code']:s for s in markets.CATALOG}
    pool=list(TRADES)
    start=(when-TRIBUTE_START).days*5%len(pool)
    pool=pool[start:]+pool[:start]
    for code in sorted(pool,key=lambda k:fingerprint('산업 현장의 '+TRADES[k][0]) in topics):
        try:yield from voices(cards[code],topics)
        except ERRORS:continue

def candidates(when,topics):
    for d in SPECIALS:
        if (when-TRIBUTE_START).days>=d.get('from_day',0) and fingerprint(d['topic']) not in topics:
            yield d
    # Keep different story forms in circulation. The publisher also blocks
    # previously booked titles, subject IDs and recently used angles.
    streams=[careers(topics),trades(when,topics)]
    if (when-TRIBUTE_START).days%2:streams.reverse()
    while streams:
        for stream in streams[:]:
            row=next(stream,None)
            if row is None:streams.remove(stream)
            else:yield row
