# Audio Recipe 1.0

[실행 예제](../examples/normalize.json)를 작업 폴더로 복사하고 같은 폴더에
input.wav를 준비한다. 예제는 20 ms 이상이고 DC 제거와 페이드 후 에너지가
남아 있는 입력을 전제로 한다. 실행 명령의 레시피 위치는 현재 디렉터리 기준이다.

## 계약

UTF-8 JSON 객체 하나를 사용한다. 다음 일곱 필드가 모두 필요하다.
중복 키, 추가 필드, 숫자 대신 넣은 문자열·bool, 미등록 연산은 오류다.

|필드|형식과 의미|
|---|---|
|schema_version|문자열 "1.0"|
|input|읽을 로컬 오디오 경로|
|output|새 실행 폴더 안의 WAV 경로. 예: review-01/processed.wav|
|format|{"container":"WAV","subtype":"FLOAT"} 고정. 32비트 부동소수점|
|seed|null 고정. 난수를 사용하는 연산이 없다|
|operations|순서대로 적용하는 배열. 빈 배열은 디코딩 후 그대로 기록|
|validation|검사 객체. {}이면 기본 검사만 실행|

각 단계는 {"op":"gain","params":{"db":-6}} 형태다. params 생략 시 기본값을
채운다. 필수 IR과 채널 목록은 직접 지정한다. JSON의 문자열을 실행하거나
경로에 환경 변수를 치환하지 않는다. 연산의 이름과 범위는
[연산 문서](audio_processing.md)와 CLI의 --describe-operation에서 확인한다.

입력, 출력, IR은 **레시피 파일이 있는 폴더**를 기준으로 하위 경로만 허용한다.
절대 경로, 상위 이동, 외부로 연결된 링크와 와일드카드는 거부한다.
출력 파일을 바로 감싸는 폴더는 새 이름이어야 하며 그 위 경로는 존재해야 한다.
예를 들어 outputs/run01/a.wav라면 outputs는 미리 만들고 run01은 비워 두는 대신
새 이름을 정한다. 재실행은 run02처럼 경로를 바꾼다. 출처와 사용권 자료는
원본과 함께 보관한다. WAV로 변환할 때 원본 태그를 자동 복제하지 않는다.

validation 안의 키는 모두 선택 사항이다.

- frames, channels, sample_rate_hz는 양의 정수로 최종 결과와 정확히 일치해야 한다.
- max_peak는 선형 절대 진폭 상한 (0, 1]이다. 예를 들어 −3 dBFS는 약 0.707946이므로
  float 반올림을 고려해 0.71로 검사할 수 있다. True Peak 제한은 따로 확인한다.
- 모든 단계의 빈 배열과 비유한 값은 실패한다. 저장 후 FLOAT WAV를 다시 읽어
  전체 샘플, 채널, 프레임, subtype과 Hz를 확인한다.

## 실행과 이력

--dry-run은 디코딩과 DSP, 최종 수치 검증까지 수행한다. WAV, 이력, PNG를 쓰지
않으며 디스크 기록과 전후 분석은 생략한다. --plots는 실제 실행에서 before와
after 하위 폴더에 PNG 여섯 장씩 추가한다. 성공 시 stdout에 JSON 한 개를 출력한다.
종료 코드 0은 성공, 1은 실행 오류(JSON stderr의 errors와 history 확인),
2는 CLI 구문 오류다. 실패와 dry-run 기록은 호출자가 표준 스트림에서 수집한다.

성공 시 임시 폴더를 새 결과 폴더로 이동한다. provenance.json에 recipe 원문 객체,
기본값을 적용한 history, 단계별 frames·channels·sample_rate_hz·peak, 원본과 출력 및
IR의 SHA-256, Python·플랫폼·패키지·FFmpeg 버전과 모듈 해시, validation,
warnings, errors, before와 after 분석, 주요 지표의 after − before인 delta를 기록한다.
측정 불가 값이 있는 차이는 null이다. 분석기의 경고는 before.warnings와
after.warnings에서도 확인한다. 각 단계의 결과 길이는 history를 기준으로 한다.

중간 float 신호는 절댓값 1을 초과할 수 있다. validation.over_fs_samples는 최종
절댓값이 1보다 큰 샘플 수다. FLOAT WAV에서 그대로 보존되지만 재생이나 정수
변환 시 잘릴 수 있다. 분석의 clipping_samples는 1 이상인 후보 수다.
두 값 모두 앞선 녹음이나 이펙트 내부의 클리핑 이력을 증명하지 못한다.

같은 입력과 IR, 레시피, 버전, 코드 해시를 맞춘 뒤 결과 해시와 측정값을 비교한다.
라이브러리, 하드웨어, 스레딩 및 플랫폼에 따라 수치 차이가 생길 수 있다.
실행 폴더 경로와 이력은 매번 다를 수 있다. 사용권과 주관적인 청감 평가는
별도로 확인한다.
