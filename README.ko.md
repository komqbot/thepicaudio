# ThePicAudio

**AI 지원 사운드 디자인 도구 · v0.1.0-alpha** · [English](README.md)

사건의 타이밍과 청취 위치를 정하고 JSON으로 효과음을 만든 뒤 같은 화면에서 시안을 비교합니다. Python CLI를 직접 쓰거나 선호하는 AI에 레시피 작성을 맡길 수 있습니다. 기본 예제는 자체 합성과 도형 영상을 사용합니다. 유료 서비스나 특정 엔진이 필요하지 않습니다.

## Windows에서 첫 효과음 만들기

64비트 CPython 3.12, PowerShell, 쓰기 가능한 폴더와 휠 다운로드 환경을 준비하세요. ZIP을 풀었다면 SKILL.md가 보이는 폴더에서 아래 첫 두 줄을 건너뜁니다. 설치 스크립트를 먼저 검토하세요. .venv 생성, 고정 버전 설치, pip check, WAV와 효과 처리, FFmpeg 확인을 순서대로 실행합니다. Windows용 imageio-ffmpeg 휠에 실행 파일이 포함됩니다. Python을 찾지 못하면 setup.ps1 뒤에 -Python과 인터프리터 전체 경로를 지정하세요.

### PowerShell

```powershell
git clone https://github.com/komqbot/thepicaudio.git
cd thepicaudio
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup.ps1
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py scripts/check_environment.py
```

```powershell
New-Item -ItemType Directory -Path outputs/first
Copy-Item examples/synthesis outputs/first/synthesis -Recurse
& $py scripts/synthesize.py --recipe outputs/first/synthesis/ui-confirm.json --dry-run
& $py scripts/synthesize.py --recipe outputs/first/synthesis/ui-confirm.json
& $py scripts/analyze.py outputs/first/synthesis/render-ui-confirm/ui-confirm.wav --json-only
```

낮은 음량에서 시작해 포커스 이동과 확인을 구별할 수 있는지 들어 보세요. 다음 시안에서는 first를 새 이름으로 바꾸고 레시피와 원본의 상대 위치를 유지합니다.

## 작업에 따라 시작하기

- **새 효과음** — 사건, 거리, 길이와 오인 가능성을 정합니다. [UI 확인음과 기계 충격음](examples/README.md)에서 신호를 고릅니다.
- **원본 편집** — 레벨과 주파수 분포를 분석하고 [처리 레시피](references/audio_recipe.md)로 순서를 정합니다. 원본과 결과를 같은 조건에서 비교합니다.
- **여러 레이어** — [믹스 프로젝트](references/mix_project.md)에 클립과 자동화, 그룹과 센드를 배치합니다. 마스터와 스템을 따로 확인합니다.
- **화면에 맞추기** — `& $py examples/compare.py`를 실행하고 `outputs/timing/review/index.html`을 엽니다. 도형이 선에 닿는 1초 전후를 반복해 세 시안의 동기를 비교합니다. 블라인드 키는 평가 후 확인합니다.

실제 영상에는 `& $py scripts/video.py contact-sheet --input scene.mp4 --interval 0.5`를 실행합니다. 시트와 사건 전후 프레임을 직접 열어 [큐 시트](references/audio_cue_sheet.md)에 기록하고 [영상 합성](references/sound_to_picture.md)을 진행합니다. 정지 이미지에서 추정한 시간은 가정으로 표시하세요.

### 라이브러리 등록과 검색

아래 명령은 방금 만든 확인음을 검색합니다. 외부 효과음은 $library를 저장소 밖의 실제 폴더로 바꾸고 새 ID를 지정하세요.

```powershell
$library = (Resolve-Path outputs/first/synthesis/render-ui-confirm).Path
& $py scripts/assets.py library add --id local --name "Local sounds" --root $library
& $py scripts/assets.py index --library local --profile light
& $py scripts/assets.py search --query confirm --limit 5
```

사용권과 청취 적합성을 각각 확인합니다. 경로, 계약서, SQLite 카탈로그와 출력은 비공개로 관리합니다. [라이브러리](references/audio_asset_management.md) · [검색과 유사도](references/audio_asset_search.md)

## AI 도구 연결

검토한 폴더를 아래 위치 중 한 곳에 두고 그 안에서 설치를 실행합니다. 압축을 풀면 thepicaudio 바로 아래에 SKILL.md가 있어야 합니다. Clone할 때는 대상 위치를 직접 지정할 수 있습니다. 필요한 경우 앱을 다시 시작해 목록을 확인합니다.

- **Codex** — 사용자 `~/.agents/skills/thepicaudio` 또는 프로젝트 `.agents/skills/thepicaudio`에서 `$thepicaudio`로 호출합니다. 기존 로컬 작업에서 사용했습니다. 새 계정의 ZIP 등록은 미검증입니다.
- **Claude Code** — 사용자 `~/.claude/skills/thepicaudio` 또는 프로젝트 `.claude/skills/thepicaudio`에 넣고 `/thepicaudio`를 시도합니다. 공식 구조를 참고했고 실행은 미검증입니다.
- **ChatGPT 웹** — 계정에서 Skills → Add → Upload from your computer를 사용할 수 있다면 현재 화면의 파일 요건을 확인합니다.
- **Claude 웹** — 코드 실행을 사용할 수 있다면 Customize → Skills에서 스킬 폴더를 포함한 ZIP 업로드를 선택합니다. 두 웹 환경 모두 실행 미검증입니다. 로컬 가상환경과 개인 드라이브는 별도로 관리해야 합니다.

[Codex](https://developers.openai.com/codex/skills/) · [Claude Code](https://code.claude.com/docs/en/skills) · [ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) · [Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude)

다른 AI에는 [SKILL.md](SKILL.md)와 관련 참조만 전달해 JSON 초안을 받고 로컬에서 검토 후 실행할 수 있습니다. 게임별 Audio Design Guide는 저장소 밖에 두고 필요한 부분만 지정하세요.

> 가이드의 UI 규칙을 우선해 줘. 두 번째 점등에서 구매가 확정돼. 대사를 가리지 않게 어택 시점만 다른 두 시안을 새 폴더에 만들고 실제로 들어 봐야 할 점을 알려 줘.

## 지원 범위와 한계

Windows x64와 Python 3.12를 우선합니다. 로컬 캐시 휠로 검증했으며 공개 인덱스에서 새로 내려받는 과정과 GitHub 호스팅 CI는 확인이 필요합니다. Linux와 macOS는 실험적이며 미검증입니다. 해당 플랫폼에 맞는 휠이 있어야 합니다.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
.venv/bin/python -m pip check
.venv/bin/python scripts/check_environment.py
```

인코딩 오류 시 FFmpeg 코덱을 확인하고 IMAGEIO_FFMPEG_EXE로 호환 빌드를 선택하세요. 긴 PCM과 다수 레이어는 메모리를 많이 씁니다. 영상 비교는 한 번에 최대 60초입니다. 실제 브라우저 전환 지연과 게임에서의 청취 적합성은 장치에서 검토하세요. [보안](SECURITY.md) · [측정 한계](references/audio_analysis.md)

## 라이선스와 기여

직접 작성한 코드와 문서는 [MIT](LICENSE)를 따릅니다. 재배포 전에 [Pedalboard 등 외부 구성 요소의 조건](THIRD_PARTY_NOTICES.md)을 검토하세요. 자체 합성 신호로 재현할 수 있는 기여를 환영합니다. [기여 방법](CONTRIBUTING.md) · [변경 이력](CHANGELOG.md) · [로드맵](ROADMAP.md)

저장소에서 가상환경을 활성화하고 `python tools/package.py`를 실행하면 dist 아래에 소스 ZIP을 생성합니다. 테스트와 배포 도구는 Clone한 저장소에서 사용할 수 있습니다.
