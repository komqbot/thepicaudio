# 로컬 영상 비교

저장소 루트, 활성화한 가상환경에서 실행한다. 각 --output은 새 경로를 사용한다. 산출물 폴더의 provenance.json에 입력 해시, 매개변수, 도구 버전, 경고와 산출물 해시를 남긴다. JSON 경로와 녹화 자료는 로컬에서 관리한다.

## 화면과 트랙 확인

```powershell
python scripts/video.py inspect --input scene.mp4 --timeline
python scripts/video.py inspect --input frames --fps 30
python scripts/video.py inspect --input art.webp --still-duration 3
python scripts/video.py contact-sheet --input scene.mp4 --interval 0.5 --output outputs/overview
python scripts/video.py detect --input scene.mp4 --cut 0.2 --motion 0.03
python scripts/video.py frames --input scene.mp4 --times 0.967 1 1.034
python scripts/video.py frames --input scene.mp4 --start 0.9 --end 1.1
python scripts/video.py extract-audio --input scene.mp4 --audio-track 0
```

PNG, JPEG, WebP 단일 이미지와 같은 크기의 정렬된 이미지 폴더, FFmpeg가 디코딩하는 MP4, MOV, WebM 첫 영상 스트림을 쓴다. [화면 검토 지침](visual_sound_design.md)을 따른다. 첫 표시 PTS가 0초다. --times는 해당 시각에 보이는 프레임을 고른다. 구간은 시작을 포함하는 프레임부터 끝 시각 직전까지, 오디오도 같은 프레임 경계에 맞춘다. VFR은 실제 PTS를 사용한다. 마지막 프레임 길이는 추정될 수 있다. 기존 오디오는 0부터 세는 트랙 번호로 선택하고 모니터용 48 kHz 스테레오 FLOAT WAV로 추출한다.

## 3초 예제 실행

아래 $scene에는 3초 영상 경로를 넣는다. 아래 명령으로 생성한 도형 영상의 접촉 기준은 1초다. 다른 장면에는 [큐와 상태](audio_cue_sheet.md)를 새로 맞춘다. 시안 비교는 같은 영상을 공유한다.

```powershell
python examples/scene.py
$scene = 'outputs/gate.mp4'
$d = 'outputs/docking'
New-Item -ItemType Directory -Force outputs | Out-Null
Copy-Item examples/picture $d -Recurse
Copy-Item examples/design/signals "$d/signals" -Recurse
python scripts/video.py cues --input $scene --cue-sheet "$d/dock.cues.json" --states "$d/state.csv" --output "$d/scene.mix.json"
python scripts/mix.py --project "$d/scene.mix.json" --dry-run
python scripts/mix.py --project "$d/scene.mix.json" --stems
python scripts/video.py mux --video $scene --audio "$d/take-lock/master.wav"
python scripts/video.py compare --video $scene --audio "$d/take-lock/master.wav" --cue-sheet "$d/dock.cues.json" --states "$d/state.csv" --stems --output "$d/review"
```

## 실제 장면 시안

```powershell
python scripts/video.py compare --video scene.mp4 --audio a/master.wav b/master.wav c/master.wav --mode mix --original-db -6 --match --blind --start 1 --end 4 --output outputs/review
```

기본 replace는 효과음만 사용한다. mix는 선택한 원음도 더한다. 기존 효과가 포함된 녹화본은 중복 재생을 확인한다. 원음 기준 영상도 같은 구간과 공통 헤드룸을 쓴다. 원음이 없으면 무음이다. --origin project는 전체 길이, segment는 잘린 구간 길이의 WAV를 받는다. 48 kHz 환산 길이 차이가 1샘플을 넘으면 거부하며 --fit은 잘라내거나 무음으로 채운다. --match는 효과음끼리 측정 가능한 통합 LUFS, 다음으로 RMS를 사용해 작은 쪽으로 감쇠한다. 최종 합산 후 공통 피크 여유를 적용한다. 지각 음량은 장면에서 다시 확인한다.

전체 호환 영상은 복사를 시도한다. 구간 편집이나 변환이 필요하면 H.264 4:2:0으로 한 번 인코딩한다. --transcode로 강제할 수 있다. MP4 오디오는 AAC다. provenance에서 프레임 PTS 차이, 디코딩 길이, 시작 시각과 피크 근처 상관 지연을 확인한다. 무음이나 주기 신호에서는 지연 추정이 어렵다. 입력 600초·18,000프레임, 한 번에 256장 이하, 믹스와 비교는 60초 이하, 모노·스테레오 마스터 1~3개다. 검사도 전체 영상을 디코딩한다.

## 사용자 평가

폴더 전체를 유지하고 index.html을 H.264/AAC 지원 브라우저에서 연다. 같은 구간의 IN/OUT을 지정하고 재생 중 및 정지 중에 A/B/C를 전환한다. 사건 버튼으로 접점에 이동하고 버전별 점수와 시간 메모를 남긴다. JSON을 저장해 다시 불러온다. 로컬 자동 저장은 브라우저별로 다르다. --blind는 표시를 섞고 제작 정보를 숨긴다. 평가자에게는 HTML과 같은 위치의 MP4만 전달한다. review-key.json과 제작 이력은 평가 후 대조한다. 마스터와 스템은 전체 길이 및 원래 레벨을 유지한다.

평가 JSON의 switches에서 seek_error_ms는 전환 목표와 탐색 후 미디어 시계 차이다. 지원 브라우저에서 presented_s가 있으면 frame_delta_ms를 해당 프레임 간격과 비교한다. VFR에서는 표시 프레임 시작이 목표보다 앞설 수 있다. 첫 표시 콜백이 누락되면 다시 측정한다. 전환 시 파일 로딩 공백이 생길 수 있고 구간 반복은 브라우저 이벤트에 의존한다. 오디오 장치 지연과 실제 화면 출력은 별도 측정 대상이다.
