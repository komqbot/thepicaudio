# ThePicAudio

## 장면에 맞는 사운드 설계

[작업 흐름](references/sound_design_workflow.md)에서 사용 목적과 청취 관점을 먼저 정합니다.
[Brief 양식](references/sound_design_brief.md) → [음향 계획](references/acoustic_design_plan.md)
→ [AI 소스 선택](references/asset_selection.md) → [렌더와 청취 비교](references/critical_listening.md)
순으로 필요한 단계만 사용하세요. 짧은 확인음은 사건과 구분 과제 한 줄로 시작할 수 있습니다.
이전 엔진 시안처럼 장면에서 거부된 경우에는 어떤 관점과 동작이 맞지 않는지 먼저 확인합니다.

- [다섯 제작 요청과 기술 측정 결과](references/sound_design_evaluation.md)
- [JSON Brief·설계 계획](examples/design/briefs.json)과 [실행 프로젝트](examples/design)
- [장르별 설계 패턴](references/sound_design_patterns.md) · [게임 내 재생 정책](references/game_audio_design.md)

## 로컬 효과음 카탈로그

아래 PowerShell 예제에서 경로와 제품명은 보유한 라이브러리에 맞게 바꾸세요.
스크립트는 외부 오디오를 읽고 로컬 SQLite에 메타데이터와 수치만 기록합니다.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py scripts/check_environment.py
& $py scripts/assets.py library add --id factory --name 'Factory SFX' --root 'D:\SFX\Factory'
& $py scripts/assets.py index --library factory --workers 2 --profile light --progress
& $py scripts/assets.py stats
$hits = & $py scripts/assets.py search --query 'industrial motor' --max-duration 6 --limit 10 | ConvertFrom-Json
if ($hits.count -gt 0) {
    $hit = $hits.results[0]
    & $py scripts/assets.py inspect --asset $hit.asset_id
    & $py scripts/assets.py similar --asset $hit.asset_id --limit 5
}
```

처음 등록한 자료의 사용권 상태는 기본적으로 `unknown`입니다. 제작 전 문서와 사용 범위를
확인하세요. 검색 결과의 `source_ref`는 Processing의 input에, `mix_source`는
Mix의 sources 아래 한 항목에 넣습니다. 경로가 바뀌면 재연결 후 인덱싱하고
파일이 달라지면 해시를 재검토합니다. [관리와 라이선스](references/audio_asset_management.md) ·
[검색, 유사도와 레시피 연결](references/audio_asset_search.md)

## 멀티트랙 프로젝트

저장소 루트의 PowerShell에서 실행합니다. 헤드리스 믹서는 외부 파일과
가공·합성 레시피를 같은 타임라인에 올립니다. 예제 5개는 합성 입력만으로 실행됩니다.
아래 명령은 기존 예제 파일을 읽고 새 작업 폴더에 프로젝트와 의존성을 복사합니다.

```powershell
.\.venv\Scripts\python.exe scripts/check_environment.py
.\.venv\Scripts\python.exe scripts/mix.py --describe-schema
$review = New-Item -ItemType Directory -Path ("outputs/review-" + [guid]::NewGuid()) -Force
Copy-Item examples/*.mix.json,examples/metal.json $review.FullName
Copy-Item examples/synthesis $review.FullName -Recurse
$project = Join-Path $review.FullName 'reverb-send.mix.json'
.\.venv\Scripts\python.exe scripts/mix.py --project $project --dry-run
if ($LASTEXITCODE -eq 0) { .\.venv\Scripts\python.exe scripts/mix.py --project $project --stems --plots }
```

실행 전 dry-run의 warnings와 validation을 확인하세요. 실제 실행 시 output의 새 폴더에
마스터, provenance.json, 요청한 스템과 PNG를 저장합니다. 재실행할 때는 프로젝트의
export.output을 새 폴더로 지정하세요.

|프로젝트|검토할 기능|
|---|---|
|[기계 충격](examples/mechanical-impact.mix.json)|가공 레시피 안의 합성 소스, 샘플 단위 타격 배치와 공통 그룹 처리|
|[에너지 활성화](examples/energy-activation.mix.json)|충전과 확인 레이어, 팬 이동, 피치 변환, 딜레이 리턴|
|[엔진 앰비언스](examples/engine-ambience.mix.json)|반복, 크로스페이드, 디튠, 그룹 버스 연결|
|[UI 시퀀스](examples/ui-sequence.mix.json)|같은 소스의 구간 재사용, 레벨·팬 자동화|
|[공유 리버브](examples/reverb-send.mix.json)|pre와 post 센드, 공통 잔향 버스와 여유 시간|

외부 WAV와 합성을 함께 쓰는 JSON은 [프로젝트 형식](references/mix_project.md)에 있습니다.
시간 단위, 팬 법칙, 잔향과 스템 합산 조건은 [멀티트랙 믹싱](references/multitrack_mixing.md)을 참고하세요.

## 원본 파일 없이 사운드 합성하기

환경을 설치한 뒤 저장소 루트의 PowerShell에서 실행합니다. 아래 예제는
레이어 2개로 짧은 UI 확인음을 만들고 WAV와 제작 기록을 새 폴더에 저장합니다.

```powershell
.\.venv\Scripts\python.exe scripts/check_environment.py
.\.venv\Scripts\python.exe scripts/synthesize.py --list-generators
.\.venv\Scripts\python.exe scripts/synthesize.py --describe-generator sine
New-Item -ItemType Directory -Force outputs
if (!(Test-Path outputs/confirm.json)) { Copy-Item examples/synthesis/ui-confirm.json outputs/confirm.json }
.\.venv\Scripts\python.exe scripts/synthesize.py --recipe outputs/confirm.json --dry-run
.\.venv\Scripts\python.exe scripts/synthesize.py --recipe outputs/confirm.json
```

dry-run의 validation, warnings, analysis.metrics를 확인한 뒤 실제로 실행하세요.
output은 레시피 폴더 기준입니다. 기존 폴더가 있으면 새 이름을 지정하세요.
파라미터 탐색은 [레시피 규칙](references/synthesis_recipe.md)과
[파형·변조·에일리어싱](references/sound_synthesis.md)을 참고하세요.

|[예제](examples/synthesis)|확인할 설정|
|---|---|
|[UI 확인음](examples/synthesis/ui-confirm.json)|두 사인파의 가산 합성과 ADSR|
|[에너지 충전](examples/synthesis/energy-charge.json)|펄스 폭·주파수와 AM 속도 변화|
|[기계 엔진 험](examples/synthesis/engine-hum.json)|유니슨, FM, 저역 필터|
|[전원 하강](examples/synthesis/power-down.json)|지수 스윕, PM, 딜레이|
|[바람](examples/synthesis/wind.json)|핑크 노이즈, 다중 구간 곡선, 스테레오 코러스|
|[충격음](examples/synthesis/impact.json)|백색잡음과 저주파 스윕의 합|

## JSON 레시피로 오디오 가공하기

아래 명령은 환경 설치 후 저장소 루트의 PowerShell에서 실행합니다.
먼저 연산 이름과 파라미터의 단위·범위·기본값을 조회하세요.

```powershell
.\.venv\Scripts\python.exe scripts/check_environment.py
.\.venv\Scripts\python.exe scripts/process.py --list-operations
.\.venv\Scripts\python.exe scripts/process.py --describe-operation pitch_shift
```

[예제](examples/normalize.json)를 workspace로 복사하고 해당 폴더에 20 ms 이상의
무음이 아닌 input.wav를 준비합니다. 원본을 보존하고 input과 output을 편집해도 됩니다.

```powershell
New-Item -ItemType Directory -Force workspace
if (!(Test-Path workspace/recipe.json)) { Copy-Item examples/normalize.json workspace/recipe.json }
.\.venv\Scripts\python.exe scripts/process.py --recipe workspace/recipe.json --dry-run
.\.venv\Scripts\python.exe scripts/process.py --recipe workspace/recipe.json --plots
```

dry-run이 성공하면 실제 실행에서 새 폴더에 FLOAT WAV와 provenance.json을
저장합니다. --plots는 전후 그림을 추가합니다. 재실행 시 output의 폴더 이름을
바꾸세요. [레시피 형식과 이력](references/audio_recipe.md) 및
[34개 연산과 제약](references/audio_processing.md)을 확인하세요.

게임과 엔진에 독립적인 오디오 제작 환경입니다. Windows x64용 CPython 3.12와
인터넷 연결이 필요합니다. Python 3.12.16에서 검증했습니다.

## 설치

PowerShell에서 저장소 루트로 이동해 실행합니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

실행 정책 옵션은 해당 프로세스에만 적용됩니다. 처음 실행하면 py -3.12 또는
PATH의 python으로 .venv를 만듭니다. 실행 파일을 직접 지정할 수도 있습니다.

```powershell
.\scripts\setup.ps1 -Python 'C:\Python312\python.exe'
```

기존 .venv가 있으면 재사용합니다. 버전이 다르면 기존 환경을 다른 이름으로
옮긴 뒤 다시 실행하세요. requirements.txt는 간접 의존성까지 고정합니다.
FFmpeg는 imageio-ffmpeg에 포함되며 실행 경로는 검증 결과에 표시됩니다.

## 검증

설치 시 자동 실행됩니다. 이후에는 활성화 없이 다음 명령으로 확인합니다.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/check_environment.py
```

두 명령 모두 종료 코드 0이면 통과입니다. 검증기는 버전과 import,
FFmpeg 실행, 임시 48 kHz float WAV의 샘플 일치 및 -6 dB Gain을 검사합니다.
임시 WAV는 검사 후 자동 삭제됩니다.

## 오디오 분석

저장소 루트에서 실행합니다.

```powershell
.\.venv\Scripts\python.exe scripts/analyze.py input.wav --output outputs/analysis --plots
.\.venv\Scripts\python.exe scripts/analyze.py input.wav second.flac --json-only
.\.venv\Scripts\python.exe -m pytest -q
```

기본값은 outputs/analysis 아래 입력별 고유 폴더에 analysis.json을 저장합니다.
--plots는 PNG 6개를 추가합니다. --json-only는 파일 저장 없이 성공한 입력마다
한 줄의 JSON을 stdout에 출력합니다. 실패는 stderr에 기록하고 다음 파일을
계속 처리합니다. 종료 코드 0은 전체 성공, 1은 일부 또는 전체 실패, 2는 인자 오류입니다.
지표 정의와 한계는 [분석 문서](references/audio_analysis.md)를 참조하세요.
# Visual context and sound to picture

Activate the existing virtual environment and run from the repository root.

```powershell
python scripts/video.py inspect --input scene.mp4
python scripts/video.py contact-sheet --input scene.mp4 --interval 0.5
python scripts/video.py mux --video scene.mp4 --audio master.wav
python scripts/video.py compare --video scene.mp4 --audio a.wav b.wav c.wav --match --blind --output outputs/review
Start-Process outputs/review/index.html
```

Review [visible events](references/visual_sound_design.md), align the
[example cue sheet](references/audio_cue_sheet.md) with capture logs and
follow the [render and review guide](references/sound_to_picture.md).
Use new output folders and duration-matched WAVs. Keep the MP4s beside the HTML.
