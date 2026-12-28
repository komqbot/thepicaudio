# Mix Project 1.0

저장소 루트에서 `.venv\Scripts\python.exe scripts/mix.py --describe-schema`로
필드 목록, 범위, 시간 표현 및 자원 한도를 JSON으로 읽는다.
[라우팅과 시간 규칙](multitrack_mixing.md) · [처리 연산](audio_processing.md)

## 외부 녹음과 합성 레이어

아래 예제는 프로젝트 옆의 recording.wav와 synthesis/impact.json을 사용한다.
실행 전 해당 파일과 사용권 정보를 준비한다. [기계 충격 예제](../examples/mechanical-impact.mix.json)는
외부 녹음 없이 중첩 Processing → Synthesis 입력을 확인할 수 있다.

```json
{
  "schema_version": "mix-1.0",
  "metadata": {"title":"Recording with synthetic impact"},
  "sample_rate_hz": 48000,
  "channels": 2,
  "duration": {"seconds": 2},
  "seed": 42,
  "sources": {
    "field": {"type":"audio","path":"recording.wav","license":"Record actual rights here"},
    "hit": {"type":"synthesis","path":"synthesis/impact.json"}
  },
  "tracks": [
    {"id":"base","name":"Recording","gain_db":-12,
     "clips":[{"source":"field","start":0,"fade_in":64,"fade_out":128}]},
    {"id":"accent","name":"Transient","pan":0.15,"output_bus":"group",
     "clips":[{"source":"hit","start":1200,"gain_db":-8}]}
  ],
  "buses": [{"id":"group","name":"Accent group","gain_db":-3}],
  "master": {"operations":[{"op":"peak_normalize","params":{"target_dbfs":-5}}]},
  "export": {"output":"review-01/master.wav","format":{"container":"WAV","subtype":"FLOAT"}},
  "validation": {"frames":96000,"sample_rate_hz":48000,"channels":2,"max_peak":0.57}
}
```

## 프로젝트 필드

예제의 최상위 필드를 모두 쓴다. seed_policy만 선택 사항이다. JSON은 UTF-8,
최대 512 KiB이다. 중복 키, 비유한 수, 미등록 필드와 연산을 거부한다.
metadata는 제목, 라이선스, 출처 메모 등을 담는 자유 객체다.

- schema_version은 mix-1.0, sample_rate_hz는 8000~192000 정수, channels는 1 또는 2,
  duration은 양의 프레임 수 또는 {"seconds":1.25}이다. seed는 0~2^63−1 정수다.
- seed_policy 기본 recipe는 합성 레시피의 시드를 보존한다. project는 모든 중첩 합성의
  시드를 프로젝트 seed로 대체한다. 같은 시드의 같은 잡음 레이어는 서로 상관될 수 있다.
  합성 레시피에 기록된 원래 시드와 적용된 seed를 dependencies에서 대조한다.
- export는 FLOAT WAV와 새 출력 폴더를 지정한다. review-01/master.wav라면
  프로젝트 폴더에 review-01이 없어야 한다. 상위 경로는 이미 존재해야 한다.
  dry-run에서도 경로를 확인한다. 다시 실행하려면 새 폴더 이름을 정한다.
- validation은 {} 또는 frames, channels, sample_rate_hz, max_peak, analyze_stems의
  부분집합이다. 앞 세 값은 출력과 정확히 일치할 양의 정수다. max_peak는
  선형 마스터 샘플 피크 상한 (0,1]이다. 생략 시 초과 경고만 남긴다.
  analyze_stems=true이면 WAV 스템 내보내기와 별도로 모든 트랙·버스를 분석한다.

## 소스와 경로

sources의 각 ID에 type, path, 선택적 license를 둔다. ID는 영문자로 시작하는
1~48자의 영문자·숫자·밑줄·하이픈이다. 모든 경로는 자신을 선언한 JSON의 폴더
기준이다. 절대 경로, 상위 이동, 외부로 나가는 링크, 임의 명령을 거부한다.
클립과 라우트의 convolution IR은 프로젝트 기준이다.

|type|입력과 해석|
|---|---|
|audio|SoundFile에서 헤더 크기를 먼저 확인할 수 있는 로컬 오디오. 1~2채널, 8~192 kHz. WAV, FLAC 등은 설치된 libsndfile 지원 범위에 따름|
|synthesis|synthesis-1.0 JSON. 기존 합성기를 메모리에서 실행|
|processing|1.0 JSON. input이 .json이면 schema_version에 따라 가공 또는 합성 레시피로 해석. 나머지는 외부 오디오로 해석|

중첩 레시피는 원래 output 필드를 유지하지만 중간 파일을 생성하지 않는다.
상위 폴더로 이동할 수 없으므로 공용 음원은 이를 참조하는 JSON과 같은 폴더나
하위에 둔다. 정규화된 경로로 캐시하며 같은 파일의 상충하는 타입, 현재 해석 중인
경로 재진입과 8단계 초과를 거부한다. 처리 IR도 원본과 같이 해시·캐시한다.
다른 믹스 프로젝트를 소스로 포함할 수 없다. 외부 자료의 라이선스는 직접 입력한다.

## 트랙, 버스와 클립

- tracks는 하나 이상의 트랙, buses는 빈 배열도 된다. 각각 id와 name이 필요하고
  트랙은 clips도 필요하다. 트랙·버스 ID는 대소문자를 무시해 유일해야 한다.
  master는 예약어다. 참조할 때는 실제 ID의 대소문자를 맞춘다.
- 공통 선택 키는 gain_db(기본 0), operations(기본 []), output_bus(기본 master),
  sends(기본 [])다. 트랙에만 mute, solo(기본 false)와 스테레오 pan(기본 0)을 둔다.
  master는 gain_db와 operations만 받는다. 각 send는 {"bus":"room","db":-12,"mode":"post"}
  형태다. mode는 pre 또는 post, 레벨은 −120~24 dB 고정값이다.
- 클립은 source와 start가 필수다. offset, duration, trim_in, trim_out, fade_in,
  fade_out, crossfade는 모두 프로젝트 시간 단위다. duration을 제외한 기본값은 0이다.
  repeat는 최초 재생을 포함한 1~256회다. pitch_semitones는 −24~24,
  stretch는 0.25~4의 속도 배율이다. 2는 약 절반 길이다. 두 처리는 각각 적용
  시점에 2048프레임 이상이 필요하다. 뒤이어 operations 배열을 적용한다.
  가공된 정확한 길이는 routes의 클립 기록을 확인한다.
- gain_db(−120~24 dB)와 pan(−1~1)은 상수 또는
  {"points":[[0,-12],[0.2,-3,"step"],[0.8,-9]],"interpolation":"smooth"} 형태다.
  점의 시간은 항상 초다. 클립에서는 전체 반복 구간의 로컬 시간, 트랙·버스·마스터에서는
  프로젝트 시간이다. 1~128개 점을 시간순으로 지정한다. linear는 수치 선형,
  smooth는 양 끝 기울기 0, exponential은 양수끼리만, step은 왼쪽 값 유지다.
  dB 값 자체를 보간하고 진폭으로 변환한다. 임의 플러그인 파라미터 곡선은 거부한다.

## 내보내기와 이력

--dry-run은 디코딩, 라우팅, 전체 DSP, 수치 분석을 수행하고 디스크 출력을 생략한다.
--stems는 트랙과 버스의 post WAV, --plots는 마스터 그림 6장을 추가한다.
종료 코드 0은 stdout JSON 성공, 1은 stderr JSON 실행 실패, 2는 인자 오류다.
성공 시 임시 폴더에서 검증한 후 새 결과 폴더로 이동한다. 기존 파일을 갱신하지 않는다.
실패 기록은 stderr에서 수집한다.

provenance.json에는 project, project_sha256, dependencies, sources, seed,
seed_policy, order, routes, versions, resources, validation, levels, analysis,
stem_analysis, warnings, hashes가 있다. 모든 WAV는 읽어서 길이·Hz·채널·형식과
샘플을 대조한다. SHA-256은 WAV 전체 바이트 기준이다. libsndfile의 FLOAT WAV
PEAK 청크에서 생성 시각만 0으로 고정한다. 플랫폼이나 플러그인 버전이 달라지면
결과가 달라질 수 있다.

## 비용과 보류 사항

--describe-schema의 limits를 먼저 확인한다. 최대 60초이면서 288만 프레임,
24트랙, 128클립, 12버스, 32소스, 64의존 파일, 노드당 센드 8개다.
오디오 원본은 256 MiB 이하이며 파일당 288만 프레임 이하다.
작업량은 4800만 샘플, 처리 단계 128개, 합성 포함 누적 작업 2억 4천만,
합성 배음 계산은 전체 9600만으로 제한한다. 합성별 제한도 적용한다.
처리 단계 예산에는 IR 길이, 패딩과 잔향을 반영한다. 메모리 추정 상한은 768 MiB다.
전체 PCM과 버스 합을 보유하고 임시 배열과 플러그인 메모리도 필요하므로
예산은 실측 RSS와 다를 수 있다. 긴 파일용 스트리밍, 자동 지연 보상,
정수·배포용 코덱 변환과 재인코딩 뒤 피크 관리는 후속 과제다.
