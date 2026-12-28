# Picture 1.0과 믹서 연결

[완전한 JSON](../examples/picture/dock.cues.json)과 [상태 CSV](../examples/picture/state.csv)를 함께 본다. python scripts/video.py schema로 필드명과 범주를 확인한다. JSON 최상위에 schema_version, sample_rate_hz, channels, duration_s, seed, sources, cues, master, export, validation을 둔다. brief와 picture_sha256은 선택 사항이다. 해시를 고정하면 다른 캡처에 적용하는 실수를 잡는다. 전체 길이를 화면 길이에 맞춘다.

- id는 고유 식별자, event는 화면 사건이다. start_s ≤ sync_s < end_s로 구간을 지정한다. category는 continuous, impact, transition, ambient, ui, mechanism, accent 중 하나다. intensity와 confidence는 각각 연출 강도와 근거 확신도(0~1)다. perspective, criteria, notes에 청취 위치, 소스 선택 조건, 불확실성과 연출 의도를 적는다. 강도에서 자동으로 게인을 정하지 않는다.
- 시간은 첫 표시 프레임부터 초로 기록하고 프로젝트 샘플로 반올림한다. marker가 있으면 event가 일치하는 occurrence번째(기본 1) 로그 시각에 sync를 맞춰 전체 구간을 이동한다. 이후 offset_s만큼 연출을 이동한다. 구간을 벗어나면 거부한다.
- layers마다 role과 source를 지정한다. 클립 시작은 확정된 sync에서 소스 내부의 anchor_s를 뺀 값이다. 기본 anchor는 sync와 시작 사이의 시간이다. 끝은 큐의 끝이며 소스가 짧으면 기존 믹서의 길이 정책을 확인한다. 필요에 따라 fade_in_s, fade_out_s, gain_db, pan, operations를 지정한다. 각 레이어가 트랙 하나를 차지한다. 트랙 효과의 꼬리는 다음 큐까지 이어질 수 있다.
- CSV 헤더 또는 JSON 배열의 각 행에 증가하는 time_s를 둔다. velocity(m/s), acceleration(m/s²), throttle(0~1), distance_m는 수치, engine_state, landing_state, event는 상태와 표식이다. 상태 전환에 event를 기록한다. 영상과 다른 시계의 로그는 먼저 공통 표식으로 맞춘다.
- automation.gain_db 또는 automation.pan에서 field의 값이 input 양 끝을 벗어나면 경계에 고정하고 output 양 끝 사이로 선형 매핑한다. 예를 들어 throttle 0→1을 −40→−4 dB로 매핑할 수 있다. 시간 보간은 linear, step, smooth다. 전역 초 기준으로 필드당 1~128점을 쓴다. 같은 항목의 고정값과 자동화는 동시에 지정할 수 없다. 거리→팬 등은 제작자가 선택한 연출 규칙이다.
- cues는 기존 [Mix 프로젝트](mix_project.md)를 만든다. 소스와 내보내기 경로 기준을 유지하려고 시트 옆에 새 JSON을 쓴다. metadata.cues의 resolved_sync_s, sync_sample, display_frame과 해시를 검토한다. 최대 128큐, 레이어 합계 24개다. --dry-run은 컴파일 결과만 출력한다. 실제 소스 해석과 렌더 검증은 mix.py --dry-run으로 진행한다.
