# Audio Analysis 1.0

## 데이터와 결과

저장소 루트에서 `from scripts.audio_analysis import analyze` 후
`report, display = analyze(path)`로 호출한다. report는 JSON 호환 dict,
display는 원본 배열, RMS 배열, (주파수 Hz, 정규화 전력, 시간별 최대 전력 이미지,
열 간격 초)이다. scripts.audio_io.read_audio는 float32 (프레임, 채널),
원래 Hz, 메타데이터를 반환한다. write_wav는 새 FLOAT WAV만 생성한다.

source는 경로, 파일 바이트, 포맷, subtype, 디코더와 디코딩된 채널 수,
프레임 수, Hz를 기록한다. 저작권 태그나 라이선스는 추론하지 않는다.
SoundFile 실패 시 FFmpeg의 첫 오디오 스트림을 임시 float WAV로 변환한다.
이때 format은 확장자, subtype은 null이다. 손실 압축 지연이나 패딩에 따라
길이가 달라질 수 있다. 빈 입력, 비유한 샘플, 디코딩 실패는 오류다.
디코더가 복구하거나 정상 종료한 잘린 파일은 통과할 수 있다.

parameters는 분석 설정, metrics는 측정값, events는 시간 목록,
warnings는 입력별 주의 사항, limitations는 일반 한계다. null은 미정의 또는
측정 불가다. 채널별 배열은 파일 순서다. FS 기준 진폭 1을 0 dBFS로 두며
진폭 dB는 20 log10으로 변환한다. 0의 로그는 null이다.

## 시간 및 레벨

|키|계산과 해석|
|---|---|
|duration_s|디코딩 프레임 수 / Hz, 초|
|sample_peak, sample_peak_dbfs|전체 채널 최대 절댓값 FS와 dBFS. 샘플 사이 피크 제외|
|rms, rms_dbfs|모든 샘플 제곱 평균의 제곱근 FS와 dBFS. 무음과 DC 포함|
|crest_db|20 log10(peak/RMS), dB. 무음은 null|
|dc_offset|채널별 산술평균 FS. 짧은 비대칭 신호도 평균이 치우칠 수 있음|
|clipping_samples|채널별 절댓값 1 이상 샘플 수. 양의 정수 PCM 최대치는 1 미만일 수 있고 이미 감쇠한 클리핑은 놓침|
|integrated_lufs|FFmpeg ebur128 통합 라우드니스 LUFS. 400 ms 미만 또는 표시값 −70 이하를 null 처리|
|true_peak_dbtp|같은 필터의 peak=true 최대 재구성 피크 dBTP 추정치. 완전 무음은 null|
|stereo_correlation|앞 두 채널 전체 Pearson 상관계수 −1~1. 상수 채널 또는 모노는 null. 시간별 상쇄는 따로 확인|
|loop_jump|채널별 첫 샘플 − 마지막 샘플 FS. 기울기와 잔향, 실제 반복 지점은 미반영|
|silence_s|약 10 ms 비중첩 블록의 전체 RMS가 −60 dBFS 이하인 연속 구간 [시작, 끝). 마지막 부분 블록 포함. 짧은 변동은 묻힐 수 있음|

레벨 필터에는 디코딩한 float PCM을 원래 Hz로 전달한다. 모노는 단일 채널로
측정한다. 3채널 이상은 배치 불명으로 두 필터 수치를 생략한다. FFmpeg 요약의
소수 첫째 자리 정밀도에 의존하며 별도 표준 적합성 인증은 수행하지 않았다.

## 주파수와 이벤트

2048점 실수 FFT를 1024샘플 간격으로 적용한 STFT다. Hann 창을 사용하고
마지막 부분은 실제 길이의 Hann 창(4샘플 미만은 직사각형)과 제로 패딩을 사용한다.
창 제곱합으로 나눈 단측 전력(DC와 Nyquist 외 2배)을 채널 평균한 뒤 시간 합산하고
전체 합으로 나눈 값을 p로 둔다. 빈 간격은 Hz/2048이다. 실제 분해능은 창 길이에
의존하며 끝점의 단발 신호는 사라질 수 있다. FFT와 STFT는 그림 및 집계의
중간값이며 JSON에는 요약치를 저장한다.

- band_energy_fraction은 0, 60, 250, 500, 2000, 4000, 6000 Hz 경계의
  하한 포함·상한 제외 p 합이다. inf는 Nyquist까지다. 대역 밖은 생략한다.
- dominant_hz는 최대 전력의 0.1% 이상인 내부 국소 최대 빈을 전력순으로 최대
  5개 반환한다. DC와 Nyquist는 제외하며 기본음 판정에는 사용할 수 없다.
- centroid_hz는 p 가중 평균 Hz, rolloff85_hz는 누적 85% 최초 도달 Hz다.
- flatness는 전력 기하평균 / 산술평균(무차원)이다. 0 빈이 있으면 0이다.
  창 적용 후 에너지가 없으면 세 지표는 null, 대역은 0, 피크는 빈 목록이다.
- onsets_s는 전력 제곱근의 양의 빈별 증가량 합에서 중앙값 3배와 최대값
  15% 중 큰 값 이상인 국소 피크의 프레임 시작 초다. 최소 간격은 약 50 ms
  (홉 단위 내림, 최소 한 홉)다. 첫·마지막 프레임은 제외된다. 완만한 시작은
  누락되거나 잡음이 검출될 수 있다.

## 그림과 해석

waveform은 최대 2000구간의 전 채널 최소·최대, rms는 최대 2000구간의
블록 최대치, spectrum과 bands는 p와 대역 합을 표시한다. spectrogram은
최대 1000열로 시간축 최대 전력을 모아 전체 최대 대비 −100~0 dB로 표시한다.
시간축은 파일 길이에 맞춘 근사치다. stereo는 앞 두 채널 약 2만 점을 등간격
추출하므로 주기적 패턴이 누락될 수 있다. 모노에는 안내문을 표시한다.

파일별로 순차 실행하지만 PCM 전체와 중간 배열, FFmpeg 전달용 복사본이
메모리에 올라간다. 긴 파일은 길이와 채널 수에 비례해 메모리와 처리 시간이
늘어난다. FFmpeg 대체 경로에는 임시 디스크 공간도 필요하다.

AI는 같은 설정과 채널 조건에서 비교하고 null과 경고를 먼저 확인한다.
높은 피크, 역상, 무음, 경계 차이는 검토 후보로 기록한다. 의도, 청감상 결함,
미학적 적합성은 실제 청취와 사용 맥락을 통해 판단한다.
