# 한국의 발견

## PC가 꺼져 있을 때의 운영

[Korea Discovery Daily](https://github.com/kimchiman44/korea-shorts/actions/workflows/daily.yml)가 공개 저장소의 GitHub 호스팅 표준 Ubuntu 서버에서 제작한다. 모든 날짜와 시각은 한국 기준이다. 이미 올린 동영상을 고치거나 지우지 않는다.

| 시각 | 실행 내용 |
|---|---|
| 매일 20시 40분 | 채널과 성과 확인, 21일 뒤까지 빈자리 최대 세 개 선정, 제작과 검수 후 예약 |
| 매일 22시 17분 | 같은 범위를 다시 확인한다. 비어 있지 않으면 모델이나 사진을 받지 않고 종료한다. |
| 매일 08시, 12시 30분, 20시 | YouTube에서 예약대로 공개한다. 제작 서버가 이 시간에 켜져 있을 필요가 없다. |

기존 일정은 2027년 1월 14일까지 보호한다. 이튿날부터 빈자리가 있으면 앞 날짜를 우선한다. 세 시간 안에 닥친 시각, 다른 예약과 30분 미만인 시각, 이미 세 편이 잡힌 날은 피한다. 일정은 YouTube에 비공개 영상과 미래 공개 시각을 함께 보내고 처리 상태 및 시각을 다시 읽어 확인한다. 플랫폼 사정으로 예약과 실제 공개가 달라질 수 있다.

### 실행 확인과 중단

- [실행 기록](https://github.com/kimchiman44/korea-shorts/actions/workflows/daily.yml)에서 `CONFIRMED`와 공개 예정 시각을 확인한다. 초록색은 워크플로 성공을 뜻한다. 빈자리가 없는 실행과 점검 실행도 초록색이다.
- [예약 기록](daily/ledger.json)에는 날짜·상태·중복 방지용 해시만 저장한다. 업로드 직전에 `pending`을 먼저 기록한다. 응답이 끊겨도 무작정 다시 보내지 않는다. 이후 해당 영상의 처리와 공개 시각이 일치하면 `confirmed`로 바꾼다. 계속 미확인 상태인 건은 Studio에서 먼저 대조한다.
- 새 제작과 예약을 멈추려면 해당 워크플로의 **Disable workflow**를 선택한다. 또는 저장소 Actions 변수 `SHORTS_PAUSED`를 `true`로 설정한다. 이미 시작한 실행은 별도로 취소한다. 이미 YouTube에 등록된 예약은 유지된다.
- 즉시 확인하려면 **Run workflow**에서 기본값으로 실행한다. 신규 예약을 직접 요청할 때만 예약 체크박스를 켠다. 코드 변경으로 시작된 실행은 업로드하지 않는다.
- 공개 저장소에는 시간표와 검수 기록이 노출될 수 있다. 검사표·대본·자막·출처·콘택트 시트와 별도 썸네일은 Actions에 하루 보관한다. 원본 MP4는 예약 후 서버와 함께 정리한다. 생성한 별도 썸네일을 Shorts에 자동 적용하지 않는다.

### 어떤 부분이 개선되는가

최근 30일의 영상별 시청 비율을 비교하되 집계가 덜 된 마지막 이틀은 제외한다. 조회수 50회 이상인 표본이 각 집단에 세 편 이상이고 중앙값이 4%p 이상 벌어지면 다음 세 편 중 두 편에 우세한 편집 속도를 적용한다. 실험 태그가 충분하지 않으면 기존 영상의 길이를 참고한다. 근거가 약하면 두 속도를 번갈아 시험한다. 음성 속도와 화면 이동 폭, 전환을 제한된 범위에서 조정한다. 제목이나 특정 편집법이 성과를 냈다는 인과관계를 추론하지 않는다. 프로그램이 자기 소스를 수정하지 않는다.

### 자료와 안전장치

- 첫 여섯 편은 수치·출처·사진 순서를 개별 설계했다. 다음부터 [국가유산청 공개 API](https://www.khs.go.kr/html/HtmlPage.do?mn=NS_04_04_03&pg=%2Fpublicinfo%2Fpbinfo3_0202.jsp)의 국보·보물·사적·명승·천연기념물·민속·등록유산 목록을 순회한다. 이전 소재와 최근 해설 주제를 피하고, 기록에서 찾은 구체적인 용어·크기·시대·지정연도 등으로 대본을 조합한다. 유물의 제작 시기와 지정 시기는 구분한다.
- 사진은 해당 유산의 XML에서 사진별 [공공누리 제1유형](https://www.kogl.or.kr/info/licenseType1.do) A 또는 A/F 표기를 확인한다. 짧은 변 850px, 긴 변 1280px 이상인 서로 다른 사진이 최소 일곱 장 필요하다. 원본 링크와 표기는 설명란에 포함한다. 영상 안에는 채널명과 합성 음성 배지를 띄우지 않는다. 음성은 Supertonic 3 F1이며 설명란에 합성 사실을 표시한다.
- 실제 발화 길이와 영상 전 프레임, 화면 정지, 검은 화면, 음량, 자막 안전 영역, 중복 사진, 출처를 검사한다. 경고도 보류한다. 핵심 자료나 시간이 부족하면 빈자리로 남겨 두고 다음 회차에 다시 시도한다. 구문 대조와 사진 설명 매칭은 역사 해석, 발음, 장면의 정확성을 보장하지 않는다. 현재 자동 소재의 범위는 국내 유산 중심이다. 무한한 소재나 조회수·수익을 보장하지 않는다.
- `daily/channel.py`는 표준 라이브러리만 사용한다. 인증은 지정한 공개 저장소의 main과 채널 고유 ID로 제한한다. 암호화된 `YOUTUBE_OAUTH`를 인증이 필요한 단계에서만 읽는다. 비밀번호, 인증 파일, 토큰, YouTube 분석 원본은 커밋하거나 산출물에 넣지 않는다. 저장소 쓰기 권한은 신뢰할 수 있는 사람에게만 부여한다. [연결 해제 및 데이터 처리](https://kimchiman44.github.io/korea-shorts/privacy.html)
- [GitHub 예약 실행](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)은 혼잡 시 지연될 수 있고 공개 저장소에 60일간 활동이 없으면 중단될 수 있다. [Google 인증](https://developers.google.com/identity/protocols/oauth2#expiration) 철회나 채널 한도, 서버 장애, 사용 가능한 자료 소진 시 공개를 강행하지 않는다. 유료 대체 서비스로 전환하지 않는다.

## 기존 14편 수동 제작

기존 Korea Discovery Studio는 별도 제작 전용 워크플로다. 이 절 이하에서는 이 수동 워크플로의 동작을 설명한다.

## 처음 한 편 만들기

1. [Actions의 Korea Discovery Studio](https://github.com/kimchiman44/korea-shorts/actions/workflows/discovery.yml)에서 **Run workflow**를 연다. 브랜치는 `main`이다.
2. 갯벌 편을 다시 만들려면 주제를 `14`로 입력하고 **이력에 있는 주제도 재제작**을 체크한다. 다음 미제작 편을 고르려면 기본값 `자동`으로 실행한다.
3. 실행 페이지의 **Summary**에서 검수 결과를 확인하고 **Artifacts**의 `discovery-…`를 받는다. 보관 기간은 하루다. 일괄 실행 중 한 편이 실패해도 통과한 편은 별도로 저장한다. 실패한 편은 실행 로그에서 `FAILED`를 찾는다.

| 주제 입력 | 동작 |
|---|---|
| 자동 | 이력에 없는 14번을 우선하고 이후 번호순으로 한 편 선택 |
| 14 또는 한국의 갯벌 | 번호, 주제명, 태그 또는 하나의 주제와 일치하는 부분 문자열로 선택 |
| 01,04,13 | 쉼표로 구분한 순서대로 실행 |
| 전체 | 미제작분 일괄 실행. 재제작을 체크하면 14편 모두 실행 |
| 검색 전용 체크 | 입력문을 Wikimedia Commons 검색어로 사용하고 검토 후보만 `commons-review-…`에 저장. 검색어는 공개 가능한 내용만 입력 |

같은 주제 중복 선택이나 모호한 검색은 중단된다. 성공 이력은 `delivery/history.json`으로 Actions 캐시에 저장한다. 캐시 만료, 브랜치 차이, 삭제로 이력이 초기화될 수 있다. 채널의 실제 업로드 이력과 연결되지 않는다. 자동 선택에서 모두 소진됐다면 원하는 번호나 전체를 지정하고 재제작을 체크한다.

## 편집 기준

| 번호 | 주제 | 시청자가 확인할 내용 |
|---|---|---|
| 01 | 한국 김 수출 | 2023~2025년 수출액을 같은 단위로 비교 |
| 02 | 한글 | 입 모양과 ㅁ·ㅂ·ㅍ의 관계 |
| 03 | 직지 | 1377년 금속활자본과 이듬해 목판본 |
| 04 | 한국 조선업 | LNG의 부피 변화와 거제에서 건조한 운반선 |
| 05 | 대한민국 여권 | 2026년 7월 헨리 지수의 목적지 점수와 입국 조건 |
| 06 | 불닭볶음면 | 첫 10억 봉과 최근 10억 봉에 걸린 시간 |
| 07 | 한국 온돌 | 아궁이에서 굴뚝까지의 경로와 현대식 난방 단면 |
| 08 | K9 자주포 | 핀란드의 확정 구매와 인도 예정 시점 |
| 09 | 한국 양궁 | 선에 닿은 화살의 판정 원리와 2024년 경기 |
| 10 | 인천공항 | 신포시장 환승 관광 코스와 참여 조건 |
| 11 | 한국 반도체 및 HBM | 적층 수와 메모리 두께의 관계 |
| 12 | 한국의 산림 복원 | 조림 기간 마을의 버섯 재배 소득 |
| 13 | 제주 해녀 | 숨비소리와 어장 공동 관리 |
| 14 | 한국의 갯벌 | 부리의 쓰임, 이동 경로, 216종 중 24종의 의미 |

[비교 조사](BENCHMARK.md)와 과거 대본 검토 기록 [01~07](studio/FACTS_A.md) · [08~13](studio/FACTS_B.md) · [14](studio/FACTS_C.md)를 함께 읽을 수 있다.

## 코드에서 달라진 점

기존 `render_short.py`, `render_short_v2.py`, `render_batch_v2.py`와 세 워크플로는 그대로 뒀다. Supertonic과 FFmpeg, 구절 단위 합성 후 길이를 재는 발상을 이어받았다. 720×1280 렌더러, 반복 이미지와 단순 도형에 의존한 대체 장면, 기존 음원 코드는 새 작업에서 호출하지 않는다.

- **선정과 근거** · `studio/produce.py`가 편집자가 작성한 `catalog/*.json`에서 주제·대본·제목을 선택한다. `base.py`는 각 근거 URL의 본문에 지정어와 숫자가 있는지 확인한다. 구절마다 자막, 읽을 문장, 검색어, 강조어, 근거 번호를 따로 관리한다. 현재 임의의 새 주제를 입력해 사실과 대본을 자동 창작하는 기능은 없다.
- **원문 장애** · 세 번의 조회에도 연결할 수 없을 때만 근거 정의가 같고 30일 미만인 `verified.json`의 일치 기록을 사용할 수 있다. `verified_snapshot`은 당일 원문 조회가 아니다. 해당 파일에는 확인 시각과 본문 해시 등이 있고 기사 전문은 없다. 원문 내용 불일치, 대체 기록 만료는 실패한다. 갱신 시 원문을 다시 읽고 `base.verify`가 반환한 새 일치 기록으로 해당 항목을 교체한다. 날짜만 바꾸면 안 된다.
- **실사** · `commons.py`에서 조건에 맞는 후보를 찾고 승인된 `media/*.json`의 원본을 내려받는다. 매번 저작자, 라이선스, 원본 주소와 파일 해시를 대조한다. 변경·삭제나 해상도 부족은 보류한다. 사진 위주이며 갯벌 편에는 실사 영상 두 구간을 넣었다. 같은 사진을 다른 구도로 재사용하는 컷이 있다.
- **음성** · `voice.py`가 Supertonic 3 F1으로 한국어를 합성한다. F2와 짧은 문장으로 비교하고 F1을 기본으로 유지했다. 타 모델 비교는 하지 않았다. 숫자와 영문은 발음 대본에 풀어 쓰고 문장 부호, 속도와 쉼으로 강약을 조절한다. 직접 감정을 지정하는 모델 제어는 없다. 앞뒤 무음을 줄이고 실제 파형 길이에 맞춰 30fps 구절 자막을 만든다.
- **화면** · `edit.py`와 `graphics.py`에서 자료별 초점, 확대·이동, 원근에 따른 이동 차이, 마스크, 페이드·와이프, 숫자와 비교 그래프, 지도, 한글 자형, 난방 단면, 과녁과 메모리 적층을 합성한다. 사진의 움직임은 2차원 카메라 효과다. 원본 영상의 음성은 사용하지 않는다.
- **검수** · `quality.py`가 최종 H.264/AAC 전체를 디코딩한다. 1080×1920, 30fps, 25~60초, 평균 컷 1.5~3초, 검은 프레임, 1.5초 이상 정지, 반복 의심 컷, 자막 좌표·SRT, 1.2초 이상 무음, 파형 지연, 음량·피크, 크레디트를 검사한다. 오류가 있으면 `passed`로 이동하지 않는다. 자동 검사는 발음의 정확성, 주장의 의미, 모든 기기의 UI, 초상권 또는 수익화 승인을 보장하지 않는다.

## 결과 파일

| 용도 | 파일 |
|---|---|
| 시청·게시 준비 | `film.mp4` · `thumbnail.jpg` · `captions.srt` · `voice.wav` |
| 편집 확인 | `script.txt` · `storyboard.json` · `contact.jpg` |
| 출처와 메타데이터 | `sources.json` · `title.txt` · `description.txt` · `upload.json` |
| 품질 검사 | `QA.md` · `qa.json` · `audio.json` |

게시할 때에는 설명란의 출처, 라이선스와 수정 사실을 유지한다. 합성 음성 안내는 설명란에 남긴다. 영상 상단에는 장면 설명만 표시하며 채널명은 별도 썸네일에 유지한다. 수동 제작 결과의 `upload_enabled`는 거짓이다. 수동 워크플로에는 전송 단계가 없다.

## 자료와 비용

- [Wikimedia API 정책](https://foundation.wikimedia.org/wiki/Policy%3AWikimedia_Foundation_API_Usage_Guidelines/en)에 맞춰 식별 가능한 User-Agent로 순차 요청한다. 메타데이터 요청 간격은 최소 1.25초, 원본은 다운로드 전 5초 대기한다. 429·503 응답에는 서버 대기 지시를 우선한다. 이는 엔진의 보수적 설정이다. 검색 키워드 일치는 검토 후보를 좁히는 용도다.
- [CC BY](https://creativecommons.org/licenses/by/4.0/), [CC0](https://creativecommons.org/publicdomain/zero/1.0/), [공공누리 제1유형](https://www.kogl.or.kr/info/licenseType1.do), 개별 확인한 퍼블릭 도메인만 사용한다. NC, ND, SA, 저작자 미상 등은 제외한다. 공공기관·NASA 자료도 파일별로 확인한다. 지도 바탕은 [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/), 글꼴은 [Pretendard](https://github.com/orioncactus/pretendard)다. Pexels, Pixabay 및 생성 이미지 서비스는 연결하지 않았다.
- [Supertonic 3 모델 라이선스](https://huggingface.co/supertone-oss-archive/supertonic-3/blob/main/LICENSE)의 사용 제한을 따른다. 모델과 글꼴은 버전과 해시를 고정하고 실행 때 받는다. [GitHub 요금 안내](https://docs.github.com/en/billing/concepts/product-billing/github-actions)를 기준으로 공개 저장소 표준 러너만 허용한다. 비공개 저장소에서는 작업을 건너뛴다. 유료 API나 구독은 사용하지 않는다.
- **배경음악과 효과음**은 포함하지 않았다. 새로 생성하려면 Sound 플러그인이 필요하다. `score.py`는 사용자가 제공하고 상업적 편집 권리를 확인한 파일만 선택적으로 섞는다. `studio/cleared/rights.json` 배열에 `file`, `sha256`, `origin`, `credit`, `commercial_edit_allowed`(true), `style`(all 또는 장르), `cue`(bed 또는 해당 컷의 fx)를 기록한다. 같은 폴더의 48kHz WAV만 인정한다. 음성 구간에서는 별도 음원을 최대 5.5dB 감쇠하며 전체 목표 음량은 −15 LUFS다. 원본 음원은 공개 저장소에 올리지 않는다. 기본 러너에는 별도 음원 파일이 없다.

## 개발용 실행

일반 사용자는 Actions만 사용하면 된다. 소스 점검은 Python 3.12, Git, FFmpeg와 ffprobe, libsndfile이 있는 환경에서 다음처럼 실행한다.

```sh
python -m pip install -r studio/requirements.txt
python -m unittest studio.tests -v
python -m studio.produce 14 --repeat
python -m studio.produce '01,02,03'
python -m studio.produce --discover 'Far Eastern Curlew'
```

새 주제는 `catalog/getbol.json` 구조를 참고해 두 자리 번호로 추가한다. 후보 파일의 사용 조건과 맥락을 확인한 뒤 `media/<id>.json`의 assets와 장면 순서 order를 작성한다. 개별 주제의 연출은 shots 또는 storyboard 함수에서 지정한다. 구절 수와 컷 수가 같아야 한다. 권리 검토를 거치지 않은 검색 결과가 자동으로 완성 영상에 들어가지 않는다.
