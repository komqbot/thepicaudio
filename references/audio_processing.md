# Audio Processing 1.0

scripts.audio_processing.process(x, sr, steps, history)는 입력 배열과 Hz,
순서가 있는 연산 목록, 기록용 빈 리스트를 받아 처리 배열과 Hz를 반환한다.
IR이 필요하면 audio_recipe.run을 이용하거나 resolve_ir(name, record)로
검증한 경로를 제공한다. 연산 추가 시 operation에 스키마와 함수를 등록하고
기본값·경계값·측정 테스트를 추가한다. 레시피는 등록된 이름만 선택한다.

## 공통 규칙

- float32 [프레임, 채널], 1~32채널, 8000~192000 Hz. 단계마다 현재 Hz를 쓴다.
  시간은 초 × Hz를 가장 가까운 정수 프레임으로 반올림한다. Hz 파라미터는
  필터에서 현재 샘플레이트의 절반보다 작아야 한다.
- 아래 표에서 괄호는 포함 범위, 등호 뒤는 기본값이다. 비율은 무차원이다.
  공통 규칙은 길이·채널·Hz 유지, 채널별 동일 설정, 별도 지연 보정과 꼬리 추가 없음이다.
  인과 필터의 위상 지연과 이펙트의 내부 지연은 신호에 남을 수 있다.
  각 플러그인은 단계마다 초기 상태에서 시작한다.
- P는 Pedalboard 플러그인이다. 모노·스테레오 3프레임 이상이며 채널 연동은
  플러그인 구현에 따른다. T는 tail_s=0 (0~60초)만큼 끝에 무음을 덧붙인 뒤
  처리한다. 출력은 그만큼 길어지고 이후 잔향은 잘린다. 다음 단계는 이 길이를 받는다.

## 편집과 진폭

|op|파라미터와 동작|
|---|---|
|trim|start_s=0, end_s=0 (각 0~86400초). 끝 0은 파일 끝. [시작, 끝) 구간만 유지하며 범위를 벗어나거나 비면 거부|
|reverse|시간축만 반전|
|pad|before_s=0, after_s=0 (각 0~60초). 양쪽에 해당 길이의 0 추가|
|remove_dc_offset|채널별 산술평균을 뺌|
|gain|db=0 (−120~60 dB). 진폭에 10^(db/20)을 곱함|
|peak_normalize|target_dbfs=−1 (−120~0 dBFS). 전체 최대 절댓값 기준|
|rms_normalize|target_dbfs=−18 (−120~0 dBFS). 전 채널 통합 RMS 기준. 순간 피크 초과 가능|
|fade_in, fade_out|duration_s=0.05 (0.00001~3600초). 2프레임부터 입력 길이까지. 양 끝 포함 선형 0→1 또는 1→0|

정규화는 모든 채널에 같은 배율을 적용하며 무음은 거부한다.

## 시간, 필터와 다이내믹

|op|파라미터와 동작|
|---|---|
|resample|sample_rate_hz=48000 (정수 8000~192000 Hz). SciPy 다상 필터. 길이는 ceil(N × 새 Hz / 이전 Hz), 이후 Hz 갱신|
|pitch_shift|semitones=0 (−24~24 반음). 길이 유지 목표|
|time_stretch|factor=1 (0.25~4, 속도 배율). 2면 길이는 약 절반. 실제 길이는 라이브러리 반환값|
|low_pass, high_pass|cutoff_hz=1000 (10~95000 Hz). SciPy 2차 Butterworth SOS|
|band_pass|low_hz=200, high_hz=1000 (10~95000 Hz), low < high. 2차 원형의 대역통과 변환|
|low_shelf, high_shelf, peak_eq|P. cutoff_frequency_hz=1000 (10~95000 Hz), gain_db=0 (−24~24 dB), q=0.707 (0.1~10)|
|compressor, noise_gate|P. threshold_db 각각 −24, −60 (−100~0 dB), ratio=4 (1~100), attack_ms=5 (0.1~1000 ms), release_ms=100 (1~5000 ms)|
|limiter|P. threshold_db=−1 (−60~0 dB), release_ms=100 (1~5000 ms). 메이크업 게인이 있어 설정값이 출력 피크 상한을 보장하지 않음|

피치와 시간 변환은 Pedalboard의 오프라인 변환을 사용한다. 모노·스테레오
2048프레임 이상만 허용한다. 트랜지언트와 신호 양 끝이 변할 수 있다.

## 공간과 질감

|op|파라미터와 동작|
|---|---|
|reverb|P T. room_size=0.5, damping=0.5, wet_level=0.33, dry_level=0.4, width=1 (모두 0~1)|
|delay|P T. delay_seconds=0.25 (0.001~2초), feedback=0 (0~0.95), mix=0.5 (0~1). 반사음이 지연 시간 뒤 등장|
|convolution|ir 필수. 모노 IR은 전 채널 공유, 다채널 IR은 동일 채널 수로 대응. IR을 현재 Hz로 변환 후 SciPy 전체 컨볼루션. N+IR길이−1 프레임. IR 선행 무음 포함, 자동 정규화 없음|
|distortion|P. drive_db=12 (0~48 dB)|
|saturation|drive_db=6 (0~48 dB). 선형 증폭 뒤 tanh, 별도 오버샘플링 없음|
|bitcrush|P. bit_depth=8 (정수 1~24 bit). 샘플 진폭 양자화|
|chorus, phaser|P T. rate_hz=1 (0.01~20 Hz), depth=0.5, mix=0.5 (각 0~1), feedback=0 (−0.9~0.9). 내부 지연·위상 변조 포함|
|tremolo|rate_hz=5 (0.01~100 Hz), depth=0.5 (0~1). 모든 채널에 동기화한 코사인 게인 1~(1−depth), 시작값 1|

## 채널

|op|파라미터와 동작|
|---|---|
|mono|모든 채널의 산술평균으로 1채널. 역상 상쇄 가능|
|stereo|모노 복제 또는 기존 2채널 유지. 3채널 이상은 먼저 매핑|
|pan|position=0 (−1 왼쪽~1 오른쪽). 모노를 복제하거나 스테레오에 cos, sin 동일전력 가중치 적용. 중앙은 각 −3.01 dB, 출력 2채널|
|channel_map|indices 필수. 현재 채널의 0 기반 인덱스 1~32개. 복제·재배열 허용, 출력 채널 수는 목록 길이|

## 성능과 검토

파일 전체와 중간 배열, WAV 재검증 및 분석용 메모리를 사용한다. 높은 Hz에서 긴
패딩, 긴 IR, 반복 시간 확장, 다채널 변환은 메모리를 크게 늘릴 수 있다.
실시간 처리나 자원 격리를 제공하지 않는다. 긴 작업은 먼저 짧은 복사본으로
검토한다. dry-run도 DSP 비용이 든다. 기술적 성공 후에도 [분석 조건](audio_analysis.md),
전후 피크와 청취 결과를 함께 검토한다.
