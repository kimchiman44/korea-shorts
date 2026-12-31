# 한국의 발견 쇼츠 제작 피드백

운영은 기존 `daily.yml` 하나로 이어진다. Codex 없이도 GitHub 호스팅 러너에서 분석과 편집이 돌아간다. 코드 점검은 예약을 실행하지 않는다. 실제 공개 시각, 하루 세 건 한도, 17시 30분 헌정편, 중복 방지, 출처·라이선스·재준 내레이션·영상 검수와 NAS 운영은 종전 기준을 따른다.

## 무엇을 설치했나

[YouTube Agent Skill](https://github.com/Jakeschincariol/youtube-agent-skill)의 공개 main 문서 11개, Python 도구 6개, hooks.json, voice 템플릿과 LICENSE를 검토했다. 저장소 접근 범위 때문에 공개 원문을 웹에서 읽어 프로젝트에 이식했다. 원본 커밋 ID는 확인하지 못했다. [검토 파일 목록](youtube-agent-sources.json)의 해시는 공백 행과 줄 끝 공백을 제거한 열람 텍스트 기준이다. 실행 시 원격 코드를 받지 않는다.

[MIT](../.agents/skills/LICENSE) 저작권·허가 고지를 보존했다. 상업적 수정과 재배포가 가능하다. 원본 영상·음악·사진·서체·모델에는 각각의 이용 조건이 적용된다. 경쟁 영상과 그 음원, 자막은 가져오지 않는다.

프로젝트 루트를 [Codex 작업 폴더](https://developers.openai.com/codex/skills/)로 열면 `.agents/skills/yt-*/SKILL.md`의 이름과 설명으로 호출할 수 있다. 예를 들어 `$yt-script`에 검증할 한국어 첫 문장과 자료를 제공한다. 스킬 목록이 갱신되지 않으면 프로젝트를 다시 연다. 이식한 모든 스킬은 [voice.md](../.agents/skills/voice.md)를 공유한다. 원본의 Claude 전용 플러그인 설치 절차, 홈 디렉터리와 슬래시 명령에 의존하지 않는다.

| 스킬 | 이번 채널에 맞춘 기능 | 자동 처리 범위 |
|---|---|---|
| [yt-viral](../.agents/skills/yt-viral/SKILL.md) | swipe.py로 채널별 조회수 중앙값과 배수 비교 | 공개 표본에서 반복되는 주제와 질문 형태 추출 |
| [yt-plan](../.agents/skills/yt-plan/SKILL.md) | 기존 예약, 출처, 소재 중복, 분야 순환 대조 | 정규편 후보와 후순위 분야 정렬 |
| [yt-script](../.agents/skills/yt-script/SKILL.md) | hookscore.py, 21개 도입 방식과 한국어 5항목 채점 | 검토한 대안에 한해 첫 자막과 발화를 함께 교체 |
| [yt-package](../.agents/skills/yt-package/SKILL.md) | title.py로 제목과 두 줄 표지의 중복·잘림·과장 검사 | 조합 비교와 검수용 thumbnail.jpg 생성 |
| [yt-retention](../.agents/skills/yt-retention/SKILL.md) | retention.py로 첫 3초와 중간 급락 구간 탐색 | 구간별 시청 비율을 길이에 맞춰 비교하고 구도 조정 |
| [yt-audit](../.agents/skills/yt-audit/SKILL.md) | 조회수, 평균 시청 비율, 구독 순증과 조회 천 회당 신규 구독자 진단 | 채널 집계, 분야별 표본 수와 중앙값, 편집 제안 |
| [yt-edit](../.agents/skills/yt-edit/SKILL.md) | deadair.py로 음성 공백·반복·군말 표시 | 실제 재준 발화 시점으로 검토 표시만 남김 |
| [yt-chapters](../.agents/skills/yt-chapters/SKILL.md) | chapters.py로 타임스탬프와 최소 길이 점검 | 필요할 때 긴 원본에 수동 실행 |
| [yt-shorts](../.agents/skills/yt-shorts/SKILL.md) | 편집 권한이 있는 장편에서 독립적인 이야기 발굴 | 원본 권리 확인 후 기획 초안만 |
| [yt-seo](../.agents/skills/yt-seo/SKILL.md) | 검색 의도, 제목, 설명, 출처와 고지 대조 | 수동 검토, 기존 게시물 수정 없음 |
| [yt-comment](../.agents/skills/yt-comment/SKILL.md) | 제공받은 댓글의 질문·정정 요청 분류 | 답글 초안만, 수집과 전송 없음 |

## 다음 제작에 반영하는 기준

1. 기존 채널 점검이 빈자리를 찾으면 `daily/insights.py`가 [공개 영상 정보](https://developers.google.com/youtube/v3/docs/videos/list)와 [채널 통계](https://developers.google.com/youtube/analytics/channel_reports)를 조회한다. 먼저 지정한 비교 채널 [끝에서 끝까지](https://www.youtube.com/channel/UCxDnoRTT0ZJPWNVdVz3Db2g)의 최근 50개 중 공개 3~14일 차(KST), 25~60초 영상을 쓴다. 길이로 추린 표본에 일반 영상이 섞일 수 있다. 조회수는 수집 당시의 누적값이다.
2. 한 채널에서 서로 다른 영상 4개 이상, 중앙값이 양수일 때만 2배 이상 영상을 찾는다. 상위 영상에서 2번 이상 관찰되고 전체보다 비중이 5%p 이상 높은 소재·질문 유형만 사용한다. 정해 둔 한국어 분류 이름만 후보 선정으로 넘어간다. 외부 제목을 검색어, 사실, 명령 또는 대본으로 쓰지 않는다.
3. 채널 보고서는 오늘에서 32일 전부터 3일 전까지의 30개 보고일이다. YouTube 보고일과 한국 시각 공개일은 다르다. 채널 전체와 영상별 통계를 구분한다. 영상별 조회수 상위 최대 200편 중 공개된 25~60초, 조회수 50회 이상을 추린다. 분야별 3편 이상, 비교 분야가 둘 이상이고 분야별 중앙값의 중앙값보다 4%p 이상 높으면 대체 분야에서 먼저 본다. 당일 첫 순위 분야, 헌정편 순서, 하루 중복 제한은 유지한다.
4. 정규와 헌정을 번갈아 조회수 순으로 최대 4편의 [구간별 유지율](https://developers.google.com/youtube/analytics/dimensions#elapsedVideoTimeRatio)을 조회한다. 영상별 100개 구간의 끝 시점과 [시청 비율](https://developers.google.com/youtube/analytics/metrics#audienceWatchRatio)을 초와 %로 바꾼다. 반복 시청으로 100%를 넘을 수 있다. 0초를 임의로 채우지 않는다. 누락되거나 순서가 잘못된 구간은 검증하고 불완전한 곡선은 제외한다.
5. 같은 편성에서 두 편 이상 첫 관측치 대비 3초 이내 최저치가 15%p 이상 떨어지고 하락폭 중앙값도 15%p 이상이면 짧은 도입을 우대한다. 3초 이후 길이의 90% 전까지 한 구간에서 5%p 이상 떨어진 위치가 두 편 이상에서 비슷하면(영상 길이의 ±7.5%p) 해당 시점 직전의 일반 실사 컷 한 곳에서 구도를 바꾼다. 기존 장면, 음성 속도와 출처 순서는 보존한다. 하락은 재시청·탐색 등의 영향을 받으므로 이탈 인원으로 환산하지 않는다.
6. 대본이 검증되고 소재명과 첫 문장이 모두 [검토 목록](../daily/openings.json)에 일치할 때만 새 도입을 고려한다. 구체성·호명·결과·궁금증·간결성의 평균 60%와 최약 항목 40%를 합한다. 정규편의 반복 질문 유형에 2점, 초반 하락이 반복되면 짧아진 글자당 1점씩 최대 8점을 보태 원안보다 4점 이상 높을 때 교체한다. 제목과 표지 문구는 별도 평가하며 동점일 때 앞선 후보가 우선이다. 통계의 연도와 대상은 보존한다. 검수용 이미지는 별도 파일로 남는다. YouTube Shorts에 사용자 지정 썸네일을 전송하는 기능은 없다.
7. 매 제작 때 새 공개 영상도 위 표본에 들어온다. 기존 두 속도 비교를 유지한다. 최근 고조회 영상 위주라는 선택 편향이 있고, 첫 질문과 표지가 함께 바뀔 수 있다. 점수는 후보 선정에 쓰인다. 실제 개선 여부는 같은 분야·길이·공개 경과의 영상끼리 첫 3초, 평균 시청 비율, 조회수, 조회 천 회당 신규 구독자를 따로 비교해야 한다.

## 보안과 운영

- 원본 및 이식한 6개 분석 도구는 Python 표준 라이브러리로 로컬 입력을 읽는다. 고정된 이웃 모듈과 hooks.json을 사용한다. 의존성 추가, 셸 호출, 외부 전송, 동영상 다운로드, 댓글 게시, 모델 설치가 없다. 원본 문서의 선택적 yt-dlp·Whisper 과정은 연결하지 않았다. 제작은 기존 Python 3.12와 studio/requirements.txt를 사용한다.
- OAuth는 기존 `python -I daily/channel.py plan`에서만 분석에 사용한다. 추가 읽기는 기존 Google 호스트로 제한한다. Data API 최대 3회와 Analytics 집계 1회, 곡선 최대 4회다. 호출당 6초 제한, 별도 재시도 없음, 시작 30초 뒤 새 요청 중단이 적용된다. 기존 Google API 할당량을 사용하며 유료 API와 vidIQ 크레딧을 쓰지 않는다. 게시 단계의 접근 권한과 호출 한도는 바꾸지 않았다.
- 채널 통계와 외부 제목은 러너의 `queue/plan.json`, 분석 진단은 `queue/editorial-report.json`에만 임시로 남는다. 두 파일은 Git, 공개 로그, 아티팩트, 장부, NAS에서 제외한다. 1일 검수 자료에는 자체 문구 점수·발화 간격을 담은 `queue/*/editorial.json`만 추가한다. 영상이나 원본 통계는 보내지 않는다.
- 자료가 부족하면 해당 신호를 비워 둔다. 채널 통계나 경쟁 자료에 문제가 있어도 기본 후보 순환과 독립적인 문구 평가는 가능하다. 분석 모듈 전체가 실패하면 원안을 유지한다. 기존 자산·근거·검수·예약 오류는 계속 게시를 차단한다. 저장소 변수 `YT_FEEDBACK=off`로 추가 조회와 피드백 적용을 정지할 수 있다. 스케줄러, 예약 장부, NAS에 별도 설정이 필요 없다.

## 게시하지 않고 확인하기

프로젝트 의존성이 있는 환경에서 저장소 루트 기준으로 실행한다. 첫 명령은 글꼴이 없을 때 관련 레이아웃 테스트 두 개를 건너뛴다. Actions는 사전 지정한 체크섬으로 원래 글꼴을 확인한 뒤 같은 검사를 한다.

```bash
python -B -m unittest studio.tests daily.tests daily.test_insights daily.test_skill_tools daily.test_editorial
python -B -m daily.preview_feedback
python -B -m daily.preview_feedback --competitors sample.json --as-of 2026-12-27
python -B -m daily.preview_feedback --insights queue/plan.json
```

경쟁 자료는 [yt-viral](../.agents/skills/yt-viral/SKILL.md)의 JSON 형식을 따른다. 날짜를 지정할 때는 각 항목에 시간대가 있는 `publishedAt`과 초 또는 ISO 8601 형식의 `duration`을 포함한다. 개인 통계가 담긴 로컬 결과를 공개 로그에 복사하지 않는다.

`main`의 관련 파일을 바꾸는 push 커밋에 `[check-feedback]`이 있으면, 예약 자리가 없어도 읽기 전용 연결 검사를 진행한다. 공개 알림에는 집계·곡선·비교 표본의 사용 가능 여부와 정해진 경고 코드만 남긴다. 일반 push에서는 추가 조회를 생략한다. 수동 게시 입력이나 별도 cron은 필요 없다.
