# 효과음 검색과 제작 연결

[라이브러리 등록과 권리 기록](audio_asset_management.md) · [기존 분석기](audio_analysis.md)

## 후보를 좁히는 순서

저장소 루트 PowerShell에서 실행한다. 로컬에서만 동작한다. --help와 각 하위 명령의
--help에서 현재 지원하는 플래그를 확인한다. Windows에서 한글 JSON을 읽을 때는
UTF-8 사용을 권장한다. stdout은 성공 JSON, stderr는 오류 또는 진행률이다.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py scripts/assets.py library list
& $py scripts/assets.py stats
$page = & $py scripts/assets.py search --query 'industrial motor' --min-duration 0.2 --max-duration 8 --rate 48000 --limit 10 | ConvertFrom-Json
if ($page.count -gt 0) {
    $item = $page.results[0]
    & $py scripts/assets.py inspect --asset $item.asset_id
    & $py scripts/assets.py similar --asset $item.asset_id --level-weight 0 --duration-weight 0 --limit 5
    & $py scripts/assets.py similar --asset $item.asset_id --query 'motor' --min-low 0.1 --limit 10
}
```

예를 들어 엔진의 저역 기반을 찾고 있다면 motor, turbine, idle, engine을
각각 검색하고 안정적인 후보를 청취한다. 연속음이 필요한 경우 길이 하한과
--max-silence-ratio, --max-onset-density를 적용한다. 기계적인 질감과 저역을
여러 소스에서 찾을 때는 서로 다른 레이어 후보에 별도 쿼리를 사용한다.
공간감은 stereo_correlation과 모노 합산 청취를, 실제 용도는 장면에서 확인한다.
다음은 필터 조합 예다. 값은 자산 선택 조건이며 품질 통과선이 아니다.

```powershell
& $py scripts/assets.py search --query 'engine' --min-duration 3 --max-centroid 2000 --max-silence-ratio 0.2
& $py scripts/assets.py search --library factory --channels 2 --format WAV --min-low 0.1 --max-high 0.4 --max-rms -10
& $py scripts/assets.py search --license-status confirmed --min-lufs -32 --max-lufs -14
& $py scripts/assets.py search --min-stereo-correlation -0.3 --max-onset-density 2 --limit 20 --offset 20
```

--query는 파일명, 하위 경로, 설명, 임베디드 키워드, 로컬 태그, 카테고리, 라이브러리
이름·공급사·제품을 조회한다. 모두 충족해야 하는 단어로 분리한다.
FTS5에서는 unicode61 토큰의 접두사를 검색하고 사용자 입력을 쿼리 연산자로
실행하지 않는다. FTS5가 없는 환경에서 만든 카탈로그는 casefold된 부분 문자열
일치로 대체한다. 단어 경계와 어미 변화, 다국어 형태소, 번역·동의어, 언어 간
검색에는 한계가 있다. 예를 들어 motor로 motorcycle이나 motorized까지 매치될 수 있다.

--library, --format, --rate, --channels, --license-status, --category는 필수 일치 조건이다.
--tag는 수동 태그나 추출된 키워드 중 하나와 일치해야 한다.
범위 필터는 경계를 포함하며 측정 불가인 null은 범위에서 제외한다.
메타데이터·기술 필터만으로도 검색할 수 있다. --limit 기본 20, 최대 200,
--offset 기본 0이다. count는 현재 페이지의 크기다. next_offset이 null이면 마지막이다.
같은 점수는 상대 경로와 ID 순서로 정렬한다. 스캔·태그 수정 중에는 페이지가 달라질 수 있다.

수동 태그는 원본 태그와 분리한다. 다음 명령은 해당 에셋의 로컬 태그 전체를 교체한다.
값을 지정하지 않으면 지운다. 같은 SHA-256의 다른 라이브러리 파일에는 적용되지 않는다.

```powershell
& $py scripts/assets.py tag --asset $item.asset_id --tags engine idle '저역'
& $py scripts/assets.py search --tag idle
```

## 검색 측정 프로파일

전체 길이, Hz, 채널, 포맷은 헤더 기준이다. 음향 특성은 시작부터 최대 30초 또는
288만 스칼라 샘플 중 먼저 도달하는 지점까지 측정한다. 예를 들어 96 kHz 스테레오는
최대 15초다. partial=true이면 analyzed_s, profile과 warnings를 확인한다.
뒷부분의 변화나 손상을 놓칠 수 있다. 납품 전 원본과 렌더링 결과에 analyze.py를 사용한다.

light와 standard 모두 기존 분석기의 레벨 변환, RMS 블록, 스펙트럼과 채널 상관 계산을
공유한다. 스펙트로그램 이미지, 플롯, 루프 경계, 상세 이벤트 목록을 생성하지 않는다.
standard는 조건을 만족하면 기존 FFmpeg ebur128 호출도 실행한다.
light는 FFmpeg 호출을 생략한다. 표준 프로파일에서 이미 계산한 내용은 재사용할 수 있다.
해시 확인과 디코딩은 작업 스레드에서, SQLite 쓰기는 조정 스레드에서 실행한다.

|필드|계산·단위와 필터 이름|
|---|---|
|duration_s|헤더 프레임 수 / Hz, 초. --min-duration, --max-duration|
|peak|전체 채널 절댓값 최대, 선형 FS. FLOAT는 1 초과 가능|
|rms_dbfs|전체 채널 RMS의 20 log10, dBFS. --min-rms / --max-rms|
|integrated_lufs|standard의 FFmpeg 추정값. 0.4초 미만, 무음, 3채널 이상, 측정 실패 등은 null. --min-lufs / --max-lufs|
|crest_db|20 log10(peak/RMS). 무음은 null. --max-crest-db|
|low, mid, high|창 적용 주파수 전력 비율. 대략 0~250, 250~2000, 2000 Hz 이상. 저역과 고역은 --min-low, --max-high 등으로 지정|
|centroid_hz, rolloff85_hz|에너지 가중 평균과 누적 에너지 85% 지점. --max-centroid, --min-rolloff85-hz|
|flatness|정규화한 평균 전력의 기하평균/산술평균. --min-flatness|
|onset_count, onset_density|스펙트럼 변화의 국소 피크 수와 초당 개수. 4096프레임 미만과 무에너지는 null. --max-onset-density|
|silence_ratio|10ms 블록 중 RMS가 −60dBFS 이하인 프레임 비율. --max-silence-ratio|
|stereo_correlation|앞 두 채널의 피어슨 상관. 모노와 상수 채널은 null. --min-stereo-correlation|
|dynamic_db|블록 RMS의 90·10백분위수 비를 dB로 표현한다. 각 분위수는 −120dBFS에서 하한을 둔다. --min-dynamic-db|

무음에 대해 계산할 수 있는 샘플 피크 0과 무음 비율 1은 그대로 유지한다.
주파수 지표는 2048점 FFT와 1024프레임 홉을 사용한다. 미세 대역별 값은
inspect의 details.features.bands에서 확인한다. 짧은 신호의 제로 패딩과 잔향,
배경 잡음은 측정에 영향을 준다. dynamic_db는 EBU LRA와 정의가 다르다.

## 점수 해석

검색은 ready인 현재 버전의 레코드에 하드 필터를 먼저 적용한다. 설명에
필수 필터, 기준 ID, 검색 단어, 텍스트 점수, 음향 점수와 기준 대비 수치 차이를 제공한다.

- 텍스트 점수는 FTS5의 -BM25 값을 r이라 할 때 r/(r+0.01)이다.
  파일명·경로, 설명, 태그, 카테고리, 제품 정보의 가중치는 각각 4,3,4,3,1이다.
  FTS5 대체 경로는 매칭한 모든 결과에 같은 텍스트 점수를 부여한다.
  검색어와 기준이 모두 없으면 단순 목록의 점수는 0이다.
- similar의 거리 d는 min(1, |후보−기준| / 척도)다. 주파수와 길이는
  log₂(max(0.001,x))로 변환하므로 옥타브 또는 배율 차이를 비교한다.
  기준에서 측정되지 않은 필드는 제외한다. 후보에서만 누락된 필드는 거리 1이다.
  음향 점수는 1 − Σ(가중치 × 거리)/Σ가중치다. 자기 자신을 제외하며 같은 해시의
  별도 파일은 검색할 수 있다. 기준이 무음 등으로 비교할 특징이 부족하면 실패한다.
- 둘을 결합한 경우 모든 텍스트 단어와 필터를 통과한 결과를
  0.4 × 텍스트 점수 + 0.6 × 음향 점수로 정렬한다.
  설명의 차이는 후보−기준을 원 단위로 제공한다. 0~1 값은 검색 순위를 위한 값이다.
  확률, 품질 점수 또는 게임 적합도 척도로 보정하지 않았다.

|특성|가중치|최대 거리 척도|
|---|---:|---:|
|중심 주파수|2|3옥타브|
|85% 롤오프|1|3옥타브|
|평탄도|1|0.5|
|저·중·고 전력 비율|각 1|각 0.6|
|크레스트|1|24dB|
|블록 동적 범위|0.75|60dB|
|온셋 밀도|1|8회/초|
|무음 비율|1|1|
|스테레오 상관|0.5|2|
|재생 시간|0.5|4옥타브, 길이 비율 16배|
|RMS|0.25|36dB|

길이와 레벨을 배제하려면 --duration-weight 0 --level-weight 0을 쓴다.
각 옵션의 범위는 0~10이다. 음향적 유사도는 음향 특성의 차이만 비교한다.
예를 들어 모터와 환풍기가 비슷한 스펙트럼을 보일 수 있다. 의미나 재생 맥락은
텍스트·태그와 별도 청취로 확인한다. 라이선스는 필터와 근거로 사용하며 점수에 가산하지 않는다.

## 검색 결과를 제작에 사용하기

inspect는 details.embedded, 측정 프로파일, 원본 형식과 파일 속성, 중복 ID를 제공한다.
검색 JSON의 results[i].source_ref를 기존 1.0 레시피의 input 전체에 넣는다.
results[i].mix_source는 mix-1.0의 sources 아래 원하는 키에 그대로 넣는다.
아래 PowerShell 예제는 새 폴더에 한 번에 한 후보의 레시피 사본을 만든다.

```powershell
$py = '.\.venv\Scripts\python.exe'
$found = & $py scripts/assets.py search --query 'motor' --license-status confirmed --limit 5 | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $found.count -eq 0) { throw 'No reviewed candidates' }
$candidate = $found.results[0]
& $py scripts/assets.py inspect --asset $candidate.asset_id
$work = New-Item -ItemType Directory -Path ('workspace/review-' + [guid]::NewGuid())
$recipe = Get-Content -Raw -Encoding UTF8 examples/normalize.json | ConvertFrom-Json
$recipe.input = $candidate.source_ref
$path = Join-Path $work.FullName 'review.json'
$recipe | ConvertTo-Json -Depth 64 | Set-Content -Encoding UTF8 $path
& $py scripts/process.py --recipe $path --dry-run
```

가공 예제의 페이드 길이와 무음 조건도 확인한다. 믹스에서는 예를 들어
`$project.sources.motor = $candidate.mix_source`로 기존 motor 항목을 대체할 수 있다.
같은 위치의 합성 레시피나 IR 경로는 그대로 그 JSON 기준이다.
환경 변수 THEPICAUDIO_ASSET_DB는 렌더링 프로세스에서도 동일하게 설정한다.

참조는 library_id, asset_id, sha256을 모두 포함한다. 믹스에는 type=asset이 추가된다.
레시피가 DB 위치·임의 절대 경로·명령을 넘길 수 없다. 실행 시 카탈로그를 읽기 전용으로 열고
ID, 라이브러리, 사용 가능 상태, 루트 경계, 실제 파일의 SHA-256을 대조한다.
이동·교체·오프라인·등록 해제·해시 불일치가 있으면 자동으로 다른 음원을 선택하지 않고 실패한다.
기존 로컬 상대 경로 입력은 카탈로그 없이 동작한다. 검색 가능한 멀티채널·긴 원본도
실제 DSP·믹서의 채널, 샘플레이트, 디코딩 및 작업량 제한에 따라 거부될 수 있다.

제작 이력에서 Processing은 asset과 input_sha256, 믹스는 sources와 dependencies의
asset 및 SHA-256을 확인한다. 라이선스 상태와 문서 참조는 실행 시점의 스냅샷이다.
이력에 남는 상대 경로, 원본 해시, 제품·공급사와 검토 근거를 함께 보관한다.
프리셋의 score와 license_status는 후보를 고르는 단서이며 실제 상업적 허용 여부나
청취 판단을 대신하지 않는다.
