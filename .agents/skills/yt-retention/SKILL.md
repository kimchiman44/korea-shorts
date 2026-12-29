---
name: yt-retention
description: "영상별 시청 지속률 CSV에서 쇼츠 첫 3초, 급격한 이탈 구간과 중반 하락을 분리하고 자막에 맞춰 다음 편의 한 가지 수정을 제안할 때 사용한다."
---

# 시청 지속률 곡선과 대본 대조

먼저 [채널 제작 기준](../voice.md)을 읽는다. `$yt-retention`에는 같은 영상의 시청 지속률 CSV, 실측 길이, 가능한 경우 시간 정보가 있는 자막을 쓴다. Studio 참여도 화면에서 내보낸 자료나 이미 확보한 곡선을 사용한다. 평균 시청 비율만으로 특정 이탈 초를 만들지 않는다.

1. CSV의 첫 두 열이 재생 위치와 시청 비율인지 확인한다. 위치가 오름차순인지, 유효한 점이 전체 여덟 개 이상이고 도입 구간에 두 개 이상인지, 단위가 초·백분율·비율 중 무엇인지 확인한다. 36초 영상의 20초 지점과 20% 지점은 다르다.
2. 입력 단위에 맞는 아래 한 명령만 선택한다. `--duration`에는 실제 영상 길이를 초로 넣는다. 자막이 없으면 `--transcript`를 생략한다.

```bash
python3 -IB .agents/skills/yt-retention/retention.py studio.csv --axis percent --unit percent --duration 36 --opening 3 --transcript transcript.srt --json
python3 -IB .agents/skills/yt-retention/retention.py seconds.csv --axis seconds --unit percent --duration 36 --opening 3 --json
python3 -IB .agents/skills/yt-retention/retention.py ratios.csv --axis ratio --unit ratio --duration 36 --opening 3 --json
```

3. 도입부 첫 관측값에서 최저값을 뺀 폭을 확인한다. 3초 시점의 관측값이 없으면 그 시점의 유지율은 미확인으로 남긴다. 도입부에서 제목과 첫 장면이 연결되는지, 급락 전후 자막과 화면이 무엇인지, 중반에 설명이 길어지는지 차례로 확인한다. 반복 재생으로 100%를 넘을 수 있다. 표본 사이의 어느 한 초에 사람들이 떠났다고 단정하지 않는다.
4. 같은 길이·공개 경과·편성 유형의 영상끼리 비교한다. 시청 비율이 90%에서 70%로 바뀌면 20%p 하락이다. 차이를 만든 원인은 가설로 표시한다.

대표 이탈 구간 하나와 당시 발화, 다음 편에서 바꿀 요소 하나, 비교할 지표와 시점을 제시한다. 예를 들어 첫 질문과 동시에 결과물이 변하도록 바꾸고 3초 유지율을 비교한다. 근거가 약하면 더 필요한 자료만 적고 기존 영상과 예약을 유지한다.
