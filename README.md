# ThePicAudio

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
