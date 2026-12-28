# 합성 레시피 synthesis-1.0

[전체 예제 6개](../examples/synthesis) · [합성 원리](sound_synthesis.md)

## 최소 실행 예

아래 내용을 새 폴더의 tone.json으로 저장한다. 100 ms의 측정용 단일 신호다.

```json
{
  "schema_version": "synthesis-1.0",
  "duration_s": 0.1,
  "sample_rate_hz": 48000,
  "channels": 1,
  "seed": 42,
  "combine": "sum",
  "layers": [{"generator":"sine","params":{"frequency_hz":500,"amplitude":0.4}}],
  "operations": [{"op":"fade_in","params":{"duration_s":0.005}},
                 {"op":"fade_out","params":{"duration_s":0.01}}],
  "format": {"container":"WAV","subtype":"FLOAT"},
  "output": "take-01/tone.wav",
  "validation": {"frames":4800,"channels":1,"sample_rate_hz":48000,"max_peak":0.5}
}
```

모든 최상위 키는 필수다. UTF-8 JSON만 사용하며, 중복 키와 미등록 필드를 거부한다.
식, 플러그인 경로, Python, 셸 또는 외부 IR 입력은 지원하지 않는다.
output은 JSON 위치 기준 로컬 하위 경로이며 마지막 폴더는 새 폴더여야 한다.
그 위 디렉터리는 미리 준비한다. dry-run도 같은 경로 조건을 적용한다.
기존 결과를 유지하고 재실행할 때 take-02 등으로 변경한다.

- duration_s는 0.001~30초, sample_rate_hz는 정수 8000~192000 Hz,
  channels는 1 또는 2, seed는 0~2^63−1 정수다. 입력 프레임 수는
  round(duration_s × sample_rate_hz)이다. 후처리로 바뀐 길이와 Hz가 최종 검사 대상이다.
- combine은 sum, format은 예제와 같은 FLOAT WAV다. validation은 {}도 된다.
  frames, channels, sample_rate_hz는 최종 결과와 정확히 일치할 양의 정수다.
  max_peak는 선형 샘플 피크 상한 (0,1]이다. 생략하면 초과 시 경고만 남는다.
- 각 레이어에는 generator가 필요하고 params, envelope, modulation은 선택이다.
  배열 순서가 난수 스트림의 인덱스다. 각 레이어에 PCG64와 SeedSequence([seed, index])를 쓴다.
  순서가 바뀌면 같은 seed에서도 잡음이 달라진다.

## 자동화와 단위

--list-generators의 이름을 --describe-generator에 전달한다. params에 범위·단위·기본값,
automatable에 곡선 허용 키, modulation에 각 모드의 설정이 있다.
자동화 값은 숫자 또는 다음처럼 같은 형태의 곡선이다.

```json
{
  "generator": "pulse",
  "params": {
    "frequency_hz": {"points":[[0,150],[0.1,400]],"interpolation":"exponential"},
    "width": {"points":[[0,0.5,"smooth"],[0.1,0.25]]}
  },
  "envelope": {"adsr":{"attack_s":0.005,"decay_s":0.02,"sustain":0.4,"release_s":0.03}},
  "modulation": {"mode":"fm","rate_hz":20,"depth":{"points":[[0,0],[0.1,30]]}}
}
```

- points는 1~128개의 [초, 값, 선택적 다음 구간 방식]이다. 시간은 0부터 지속 시간
  사이에서 엄격히 증가한다. 기본 linear, exponential(양수 전용), smooth, step을 쓴다.
  envelope는 0~1의 곡선 또는 adsr 객체다. attack_s + decay_s + release_s는
  지속 시간 이하여야 하며 sustain은 0~1이다. 값은 amplitude에 곱한다.
- amplitude는 선형 0~4, 기본 1이다. 주파수는 Hz, phase_rad는 초기 라디안이다.
  frequency_hz, width(0.01~0.99), amplitude는 해당 생성기에서 자동화할 수 있다.
  스윕은 start_hz, end_hz로 경로를 지정한다. impulse의 at_s는 렌더 안으로 반올림돼야 한다.
- 발진기와 스윕에 사인 변조기 하나를 지정할 수 있다. rate_hz와 depth 모두
  자동화할 수 있다. am과 ring은 비율, fm은 Hz, pm은 rad이다.
  디튠과 FM을 적용한 주파수 및 변조 주파수는 0 초과, 현재 Hz의 절반 미만이다.
- operations는 [기존 연산 배열](audio_recipe.md)이다. 외부 IR을 읽는 convolution은
  처리 레시피에서 실행한다. 합성에서는 gain의 db만 곡선으로 지정할 수 있다.
  예: {"op":"gain","params":{"db":{"points":[[0,-24],[0.05,0]]}}}.
  직전 단계 출력의 시작과 Hz 기준이다. 나머지 DSP의 필터 주파수, 지연, 이펙트
  설정 등은 고정값만 허용한다. dB 곡선은 linear, smooth, step이 일반적이다.

## 실행, 기록, 제한

--dry-run은 실제 합성과 후처리 및 메모리 분석을 수행한다. WAV와 이력을 저장하지 않는다.
실행 성공 시 stdout의 JSON 및 새 폴더의 provenance.json에서 recipe, seed, rng,
layers의 적용값과 보이스별 배음 수, history, versions와 코드 해시, validation,
analysis, warnings, output_sha256을 확인한다. 실제 파일을 재디코딩해 FLOAT 샘플과
Hz를 대조한다. 실패 시 stderr JSON과 종료 코드 1을 확인한다. 인자 오류는 2다.
재현성 비교 시 입력 레시피의 출력 경로만 바꾸고 출력 SHA-256과 측정값을 대조한다.
다른 라이브러리 버전과 플랫폼에서 비트 단위 동일성은 보장하지 않는다.

256 KiB 이하, 1~32 레이어, 최대 32단계, 150만 프레임, 프레임 × 레이어 1200만,
고조파 작업량 4800만을 상한으로 둔다. 시간 확장·리샘플링·잔향 등은 보수적으로
미리 추산하므로 이후 trim이 있어도 거부될 수 있다. 모든 신호와 분석 배열을
메모리에 유지하므로 제한이 OS 차원의 메모리 격리를 제공하지는 않는다.

## 후속 기술 부채

- 배포 포맷: 현재 FLOAT WAV. 엔진별 인코딩 및 정수 PCM 디더링은 별도 단계다.
- 장시간 렌더: 상태 연속성을 유지하는 블록 처리와 최대 메모리 측정이 남아 있다.
- 최종 안전성: 샘플 피크 검사와 True Peak 경고를 제공한다. 정수 변환, 재인코딩,
  장치별 재생 헤드룸과 청감은 별도로 검토한다.
