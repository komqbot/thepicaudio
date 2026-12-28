# 외부 효과음 라이브러리 관리

[검색과 프로젝트 연결](audio_asset_search.md) · [분석 기준](audio_analysis.md)

## 등록 예시

저장소 루트의 PowerShell에서 실행한다. 아래 공급사와 제품명은 등록 형식을 보여 주는 가상 예다.
실제 원본 폴더, 구매 내역과 사용 조건은 사용자 자료로 확인한다.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py scripts/check_environment.py
& $py scripts/assets.py library add --id factory --name 'Industrial Machines' --root 'D:\SFX\Machines' --vendor 'Example Vendor' --product 'Workshop Vol 1' --document 'Docs\License.pdf'
& $py scripts/assets.py library add --id personal --name 'Field recording' --root 'E:\Recordings'
& $py scripts/assets.py library list
& $py scripts/assets.py index --library factory --profile light --workers 2 --progress
& $py scripts/assets.py index --all --profile standard --workers 2
& $py scripts/assets.py stats
& $py scripts/assets.py issues --library factory --limit 50
```

실재하는 문서가 없으면 --document를 생략한다. 등록만 하면 파일 분석은 시작되지 않는다.
다른 디스크로 폴더를 옮긴 뒤에는 다음과 같이 루트를 갱신하고 전체 스캔을 완료한다.

```powershell
& $py scripts/assets.py library relink --id factory --root 'F:\Audio\Machines'
& $py scripts/assets.py index --library factory --verify
& $py scripts/assets.py library edit --id factory --product 'Workshop Vol 1' --license-info '구매 증빙과 계약 적용 범위 검토 필요'
```

library remove --id factory는 카탈로그의 라이브러리·자산·사용자 태그·전문 인덱스와
다른 파일이 참조하지 않는 측정 캐시를 정리한다. 원본 디렉터리는 조작하지 않는다.
해제 후 다시 등록하면 기존 ID를 재사용할 수 없으므로 위치 변경에는 relink를 사용한다.

--metadata는 JSON 객체다. PowerShell 인용 문제를 피하려면 라이브러리명과 제품은
전용 옵션에 넣고 기타 메모만 객체로 넘긴다. 라이브러리 ID는 1~64자의 영문 숫자,
밑줄, 하이픈으로 지정하고 영문자 또는 숫자로 시작한다. 이름·vendor·product를
바꾸면 검색 문서를 다시 만들며 오디오를 다시 분석하지 않는다.

## 로컬 DB

기본 위치는 workspace/assets.sqlite3이다. 별도 위치를 쓰려면 다음처럼 프로세스,
믹스, 검색이 동일한 카탈로그를 가리키게 한다.

```powershell
$env:THEPICAUDIO_ASSET_DB = 'C:\AudioCatalog\assets.sqlite3'
& $py scripts/assets.py stats
```

검색 CLI에만 적용할 때는 하위 명령 앞에 --db 경로를 지정한다.
위치는 라이브러리 바깥의 로컬 쓰기 가능 폴더를 사용한다. DB에는 경로와 메타데이터,
문서 참조, 해시, 분석 요약이 들어간다. PCM·플롯·미리 듣기 파일은 저장하지 않는다.
자산이나 라이선스 문서를 저장소로 옮길 필요가 없다. WAL/SHM과 DB 파일은 Git에서
제외한다. 출력 이력에도 로컬 경로와 사용권 정보가 들어가므로 외부 공유 전에 검토한다.

- SQLite의 libraries는 루트·공급사·제품·라이선스·스캔 상태를, assets는 라이브러리와
  상대 경로의 고유 조합·파일 속성·태그·오류를 관리한다. content는 SHA-256별
  메타데이터·측정값을 공유한다. 같은 바이트라도 라이선스와 사용자 태그는 각 레코드에 속한다.
- PRAGMA user_version과 config.schema_version은 1이다. 초기화 시에만 스키마를 생성한다.
  호환되지 않는 DB를 자동으로 덮어쓰지 않는다. 구조 변경 전에는 연결을 닫고 카탈로그를
  백업하며, 명시적 마이그레이션을 적용해야 ID와 태그가 보존된다. 새 DB에서 원본만
  재스캔하면 이전 고정 참조와 수동 태그는 복구되지 않는다.
- 분석 버전은 별도다. 분석 코드의 VERSION이 바뀌면 다음 index가 이전 결과를
  교체한다. 새 측정이 끝나기 전까지 이전 버전은 검색에서 제외한다.
  light로 만든 측정은 standard 요청 시 승격하고 standard는 light 요청에도 재사용한다.

## 스캔과 장애 복구

1. 하위 폴더를 재귀 순회한다. 링크·정션을 따라가지 않는다. 문서·이미지·압축파일 등
   제외 목록은 scripts/asset_index.py에 있다. 일반 오디오 후보를 헤더로 판독한다.
2. 상대 경로, 바이트 크기와 mtime_ns가 같고 버전과 프로파일이 맞는 ready 항목은
   디코딩과 해시를 생략한다. 같은 크기와 시각으로 교체한 파일은 --verify로 검출한다.
   실제 제작에서는 고정된 SHA-256을 다시 확인한다.
3. 새 파일과 변경 파일은 SHA-256을 전체 스트림에서 계산한다. 같은 내용의 측정값은
   배치 안에서도 공유한다. 파일을 옮겼을 때 같은 라이브러리에서 사라진 기존 경로와
   동일 해시가 매칭되면 이전 ID를 이어받는다. 같은 해시의 여러 원본이 동시에 이동하면
   경로 기반 귀속은 모호할 수 있다. 같은 경로의 내용 교체는 ID를 유지하고 해시가 바뀐다.
4. 단일 SQLite 작성자와 1~4개의 읽기 작업자가 동작한다. 기본 1, 한 배치 최대 64개다.
   완료한 배치마다 트랜잭션을 커밋한다. --progress는 stderr에 진행 JSON을 출력한다.
   중단 후 같은 index 명령을 다시 실행하면 폴더를 다시 순회하고 커밋된 변경 없는 파일을
   건너뛴다. 강제 종료로 running이 남아도 새 토큰으로 작업을 재개한다. 같은 라이브러리에
   동시에 여러 스캔을 걸면 이전 스캔의 다음 쓰기를 거부한다.
5. --limit N은 처음 N개까지의 시험 스캔이다. 나머지는 제한 없이 다시 실행한다.
   라이브러리 전체 순회가 성공한 경우에만 누락을 missing으로 표시한다.
   루트가 오프라인이면 실패하고, 폴더 읽기 오류가 있으면 partial로 남긴다.
   전체 순회가 끝나기 전에는 마지막으로 알려진 항목이 검색될 수 있다.
6. error는 손상·읽기 오류 등, unsupported는 해석이 불가능한 기타 후보,
   stale은 재연결 후 재검증 대기 상태다. stats에는 디렉터리 오류가,
   issues와 inspect에는 파일별 문제가 있다. 한 파일의 오류는 정상 파일의 등록을 막지 않는다.
   파일을 외부에서 복구한 뒤 재인덱싱한다.

## 형식과 메타데이터 경계

설치된 SoundFile/libsndfile에서 합성 WAV, FLAC, OGG/Vorbis, MP3, AIFF를 확인했다.
제작기는 자체 디코딩 및 길이·채널 제한을 추가로 적용한다. 인덱스는 SoundFile로 헤더와
샘플을 읽는다. FFmpeg로만 열리는 파일은 검색 단계에서 누락될 수 있다.
일반 태그는 SoundFile.copy_metadata가 실제 반환한 값만 details.embedded.tags에 둔다.

|데이터|확인한 범위와 한계|
|---|---|
|WAV RIFF LIST/INFO|코드별 문자열. INAM 제목과 IKEY 키워드를 합성 WAV에서 검사|
|BWF bext|description, originator, originator_reference, 날짜·시각, time_reference를 고정 오프셋으로 읽음. 합성 fixture에서 설명과 originator 확인|
|iXML|UTF-8 XML의 텍스트 노드를 대문자 이름별 배열로 수집. CATEGORY, NOTE, KEYWORDS 확인. 모든 계층·속성의 의미 보존이나 표준 적합성 검증은 제공하지 않음|
|UCS 후보|파일명 첫 밑줄 전의 영문 대문자 시작 코드와 임베디드 CATEGORY·CATID 활용. 사전 대조 전까지는 추정치. 공식 분류표를 제공하지 않음|

RIFF/WAVE의 메타데이터 읽기는 총 1 MiB, 최대 4096개 청크로 한정한다. 손상과
측정 경고는 inspect에서 확인한다. RF64의 ds64, 모든 BWF 확장, UTF-16 iXML,
중첩 데이터의 완전한 복원은 검증하지 않았다. 같은 시험 파일에서 번들 FFmpeg의
ffmetadata 출력은 title·IKEY·comment·encoded_by를 노출했고 iXML CATEGORY와
NOTE는 출력하지 않았다. 전문 태그는 별도 RIFF 파서로 읽고 FFmpeg는 음량 측정에 쓴다.

## 라이선스와 출처

|상태|근거|
|---|---|
|unknown|검토 기록 없음. 기본값|
|document|등록 때 실제 파일을 확인한 라이선스 문서의 상대 경로가 있음|
|confirmed|사용자가 확인한 범위와 근거를 --license-info로 명시한 경우에만 설정|
|restricted|용도 제한이 알려짐. 제한 조건을 검토한 뒤 필요한 사용 범위를 사용자에게 확인|

문서 파일은 라이브러리 루트 안에 둔다. 등록 화면의 정보는 사용자 기록이다.
문서를 자동 해석하거나 상업적 사용권을 승인하지 않는다. 문서 이동·개정과 에셋별 예외를
검토하고 프로젝트 사용 범위가 다른 경우 별도 라이브러리로 분리한다.
라이선스는 라이브러리 단위이며 같은 해시를 가진 다른 제품에는 승계되지 않는다.
가공·믹스의 미확인·제한 상태는 경고로 전달된다. 렌더링 성공은 배포 허가를 뜻하지 않는다.

## ?? ?? ??

??? ????? ?? ?? ??? WAV? DB? ??? ?? ? ???? ???.
??? ???? ??.

```powershell
.\.venv\Scripts\python.exe tests/benchmark_asset_search.py --count 1000 --workers 2 --profile light
.\.venv\Scripts\python.exe tests/benchmark_asset_search.py --count 10000 --workers 2 --profile light
```

Windows x64, Python 3.12.16, SQLite 3.55.0, FTS5, ??? 2??? ????.
16 kHz, ??, ??? 0.25?? ?? ?? FLOAT WAV?. ?? ??? ????.
?? ???? ???? ???????????????SQLite ??? ????.
??? ?? ??? ???? ?? ??? ??? ???? ??? ??? ????
?? ???? ?? ??? ?? ? ??. ??? ?? DB ???? 20?? 100?
????. CLI ???? ???JSON ????? ??? ???? ???.

|??|?? ??|?? ??? ??|?? ??|?? ?? ??|???+?? ??? / p95|??? ??? / p95|
|---:|---:|---:|---:|---:|---:|---:|
|1,000|5.77?|1.98?|0.094?|0.413?|1.53 / 1.74 ms|4.39 / 4.82 ms|
|10,000|51.34?|20.33?|1.173?|5.211?|9.73 / 10.64 ms|139.98 / 149.30 ms|

? ???? ????? ?? ??? ?? ??? 0????. ? ??? LUFS ??
?? ???? ??. ??? 1??? 16 kHz ?? 40?? standard? ?? ???
?? ??? 1?? 2.65?, 2?? 1.82???? ? ?? ?? 40??? LUFS?
????. ?????? ?? ??, ??, ??? ??, ???? ???
FFmpeg ???? ?? ??? ????. libsndfile? FFT ?????? ??
??? ??? ?? ???? ???? ???. ??? ??? ?? ?? ??
??? ????? ??? ????? ?????? ??? ??? ?? ???.
