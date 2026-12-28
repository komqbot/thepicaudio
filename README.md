# ThePicAudio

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
