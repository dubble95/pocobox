# PocoBox 광범위 개선 탐색 리포트 — 2026-12-17

## 1. 요약

- **범위:** 대시보드·차임·백그라운드 검증과 함께 음성(STT/wake/AEC), YouTube, TTS, 의존성, 네트워크·보안·운영 파이프라인을 재점검했다. `AGENTS.md` 제약(SenseVoice 2024-07-17, `lang=ko`, `cpuset=4-7`, Docker host networking, direct ALSA/USB DAC, dynamic `wake_cmd_floor`, blind quiz STT, 시크릿 비노출)은 변경하지 않았다.
- **기준:** `520186c`, clean worktree. 배포 후 UI 274.
- **환경:** 실기기 postmarketOS v26.06 (Alpine 3.24.4), kernel `7.1.0-rc1-sdm845`, aarch64, Python 3.14.11, sherpa-onnx 2.0.4, SenseVoice INT8 2024-07-17, Vosk `vosk-model-small-en-us-0.15`, Supertonic-3, native Squeezelite 2.0.0-1612, LMS `stable`.
- **결과:** 채택 3건(대시보드 숨김 폴링, 차임 캐시, 백그라운드 검증 로컬 전용), 후속 실험 8건 보류. SenseVoice·Vosk·Squeezelite·LMS·Supertonic·AEC 1.3은 현행 유지.
- **검증:** 최종 오프라인 전체 테스트 356건 OK(skip 3), 라이브 E2E 3/3, dry-run 100/100, `/health` ok·주요 서비스 active·failed unit 0.

> `측정 완료`, `미검증`, `실기기 검증 필요`를 구분했다.

## 2. 탐색 결과와 판정

| 영역 | 관찰 | 조치 | 상태 |
| --- | --- | --- | --- |
| Dashboard polling | 200ms metrics가 탭이 숨겨져도 계속 `/display/state` 요청 | Page Visibility로 숨김 tick 중지, 복귀 시 metrics+slow 즉시 갱신 | **채택·측정 완료** |
| Chime 합성 | 동일 notes/volume 차임을 매번 Python으로 재합성 | 최대 32개 WAV 메모이제이션 | **채택·측정 완료** |
| Background verifier | 저장된 명령 클립 재해석이 Gemini/OpenAI fallback까지 진행 가능 | `use_cloud_fallback=False` 명시, STT 장애 시 cloud audio도 차단 | **채택·측정 완료** |
| Local STT | 24시간 journal 기준 p50 252.8ms, p95 328.1ms, ERROR 0 | SenseVoice 2024-07-17·sherpa-onnx 2.0.4·`lang=ko`·`cpuset=4-7` 유지 | 현행 유지 |
| Wake/AEC | wake telemetry TP 2/FP 2, AEC3 억제 p50 9.2dB | Vosk 0.3.50·현행 게이트·AEC 1.3 유지 | 현행 유지 |
| YouTube | yt-dlp 2026.12.12 업그레이드 후보 | 20개 영상 paired 전까지 2026.12.06·client 순서 유지 | **보류 D19** |
| TTS | Chirp 3 스트리밍은 외부 전송·과금·자격 증명 필요 | Supertonic/edge-tts·로컬 우선·내장 스피커 유지 | **보류 T01** |
| 배포 의존성 | edge-tts/NumPy/Docker base 재현성 고정 여지 | 검증 버전·hash·digest부터 별도 검토 | **보류 D20** |
| AEC | WebRTC AudioProcessing 2.1 후보 | API 변경·native wrapper·운영 패키지 영향으로 격리 A/B 필요 | **보류 A16** |
| 원음 클립 권한 | `UMask=0077`, WAV/JSON 0600·디렉터리 0700 후보 | 다른 UID 읽기 워크플로 확인·회귀 후 적용 | **보류 S01** |
| 네트워크 | `connection.auth-retries=0` 자동 재연결 후보 | AP 재부팅·잘못된 비밀번호 대조 실험 필요 | **보류 N01** |
| LMS CLI 9090 | 외부 CLI 사용 여부가 불명확 | 사용자 승인 전 nftables/host networking 유지 | **보류 S02** |
| Cloud retry | 고정 0.35초 1회 재시도 | Retry-After·지수 백오프·총 대기 상한 paired 평가 | **보류 D18** |

## 3. 기준선과 검증

| 명령/측정 | 환경 | 결과 |
| --- | --- | --- |
| 오프라인 단위 테스트(변경 전 기준선) | 로컬 | 352건 OK(skip 3) |
| 의도 데이터셋 | 로컬 | 180/180 |
| 실기기 dry-run | 실기기 | 100/100 |
| 라이브 E2E | 실기기 | 3/3 OK |
| STT journal 24h(기준선 기록) | 실기기 | n=2,264, p50 252.8ms, p95 328.1ms, ERROR 0 |
| STT journal 24h(후속 재확인) | 실기기 | n=2,216, p50 253.6ms, p95 329.1ms, max 808.1ms |
| Wake/AEC telemetry | 실기기 | wake TP 2/FP 2; AEC3 n=184, p50 9.2dB, p90 23.0dB |
| 최종 오프라인 테스트 | 로컬 | 356건 OK(skip 3) |
| 배포 후 | 실기기 | UI 274, `/health` ok, 주요 서비스 active, failed unit 0 |

후속 STT 수치는 수집 시각이 달라 24시간 창에 포함된 표본 수가 바뀐 것이며, 성능 개선이나 회귀 판정으로 사용하지 않았다.

## 4. 채택 변경과 측정

### 4.1 대시보드 숨김 탭 빠른 폴링 중지 — `7420f02`

- `pollFast()`가 `document.hidden`을 확인해 숨김 상태의 주기 요청을 중지한다.
- JavaScriptCore 시뮬레이션: hidden 200ms tick의 metrics 호출 **1→0**, visible tick·복귀 갱신은 각각 1회 유지.
- 전체 오프라인 352건 OK(skip 3), 배포 UI 272, 라이브 E2E 3/3.

### 4.2 차임 WAV 메모이제이션 — `2759cbd`

- `(notes, volume)`별 최대 32개 WAV를 재사용한다.
- 7종×3 volume 21개 WAV가 모두 bit-identical했다.
- 실기기 5쌍 측정에서 합성 p50 **28.444ms→0.00466ms(-99.984%)**.
- 신규 회귀 1건 포함 전체 353건 OK(skip 3), 배포 UI 273, 라이브 E2E 3/3.

### 4.3 백그라운드 검증기 로컬 전용화 — `4109678`

- 저장된 명령 클립 재해석에 `use_cloud_fallback=False`를 명시한다.
- mock에서 외부 호출 **1→0**, STT 장애 시에도 cloud audio 0을 확인했다.
- 일반 음성 명령의 기본 cloud fallback은 유지한다.
- 신규 회귀 3건 포함 전체 356건 OK(skip 3), 배포 UI 274, 라이브 E2E 3/3.

## 5. 보류 후속 실험

- **D18 cloud retry:** 429/503 mock과 synthetic paired로 재시도 성공률·p50/p95·quota·최악 지연을 비교한다. 그 전까지 0.35초 재시도와 텍스트 전용 fallback 유지.
- **D19 yt-dlp 2026.12.12:** 공식 `yt-dlp_linux_aarch64`와 SHA-256을 사용하고 client 순서(`tv_simply,webpage,android_sdkless,android_vr,ios_producer`)를 유지한 채 20개 영상 resolve·HTTP 206·재생 시작·403/502 복구를 현행과 비교한다.
- **D20 dependency pin:** 현행 edge-tts 7.3.1 exact pin/wheel hash, STT Docker `python:3.12-slim` digest, 실기기 설치 NumPy 버전/hash를 검토한다. 임의 최신 승격은 하지 않는다.
- **A16 WebRTC AudioProcessing 2.1:** 별도 실험 환경에서만 빌드하고 현행 1.3과 잔향 억제·STT exact match·wake TP/FP·지연·CPU/RSS를 비교한다. API breaking·native wrapper 재작성·운영 패키지 교체는 사전 승인 없이는 적용하지 않는다.
- **S01 원음 권한:** `UMask=0077`·WAV/JSON 0600·디렉터리 0700 전에 다른 UID 읽기 워크플로를 확인하고 rolling recorder·localhost-only 다운로드·dashboard/health·순환을 회귀 검증한다.
- **N01 NetworkManager:** `connection.auth-retries=0`은 AP 재부팅/인증 드랍 20회와 잘못된 비밀번호 대조 실험 후에만 판단한다. 무한 재시도 위험이 있어 현행 Wi-Fi no-powersave만 유지한다.
- **S02 LMS CLI 9090:** 저장소 클라이언트는 9000 JSON-RPC만 사용하지만 외부 CLI 사용자가 있을 수 있어 사용자 승인 후에만 loopback으로 제한한다.
- **T01 Chirp 3:** 한국어 첫 음성 지연·품질을 현행 Supertonic/edge-tts와 비교하되 과금·자격 증명·gRPC/musl 호환성·외부 텍스트 전송 동의가 선행되어야 한다.

## 6. 출처(2026-12-17 확인)

- yt-dlp 2026.12.12: https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.12
- WebRTC AudioProcessing NEWS: https://gitlab.freedesktop.org/pulseaudio/webrtc-audio-processing/-/raw/master/NEWS
- systemd `UMask=`: https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html#UMask=
- NetworkManager connection settings: https://networkmanager.dev/api/latest/settings-connection.html
- Google Cloud streaming TTS: https://cloud.google.com/text-to-speech/docs/create-audio-text-streaming
- Page Visibility API: https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API

## 7. 한계

- 차임 측정은 합성 자체 p50이며 전체 음성 응답 지연이 같은 비율로 줄었다는 뜻은 아니다.
- 대시보드 측정은 JavaScriptCore 시뮬레이션 기반이며, 실제 Firefox의 백그라운드 탭 throttling까지 포함한 전력 절감량은 측정하지 않았다.
- 백그라운드 로컬 전용화는 외부 호출 경로 차단을 mock으로 검증했고, 장기 quota 절감량은 별도 관측이 필요하다.
- D18–D20, A16, S01, N01, S02, T01은 모두 미검증 후보이며 이번 배포에 포함하지 않았다.
- STT·wake·AEC는 24시간 관측치이며 대조 실험 결과가 아니다.

## 8. 재현 명령

```sh
.venv/bin/python -m unittest discover -s tests -p "test_*.py"
POCOBOX_LIVE=1 .venv/bin/python -m unittest tests.test_live_pocobox_e2e -v
ssh pocobox 'systemctl is-active pocobox-voice.service; journalctl -u pocobox-voice --since "24 hours ago" -p err --no-pager'
```

세부 후속 조건은 `todos.md`, 완료 기록은 `changelog.md`에 유지한다.
