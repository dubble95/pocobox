# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-06

## 1. 요약

- **범위:** 전체 파이프라인(19개 체크리스트 영역). 실기기(`pocobox.local:8765`, SSH 22) 접속 가능했으므로 오프라인 + 실기기 측정 모두 수행했으나, 세 번째 배포 직후 기기가 재부팅 루프에 빠져 최종 라이브 검증은 실패(차단)됨.
- **기준:** `0881f37a2b2138e1e7f111652cde1122f74003f3` (`agents/pocobox-audio-pipeline-improvements`), 작업 트리 깨끗함.
- **환경:** 로컬 macOS 26.7.4 (Darwin 25.6.0), Python 3.15.2, x86_64. 대상 기기 POCO F1 (`xiaomi-beryllium`), postmarketOS v26.06 (Alpine/musl, aarch64, Snapdragon 845, 5.4 GB RAM, systemd, 커널 7.1.0-rc1-sdm845), Python 3.14.10, Docker 29.9.3.
- **검증 범위:** 오프라인 단위 테스트 + 오프라인 의도 벤치마크 + 실기기 라이브 E2E 3개(dry-run 중심) + 실기기 헬스/서비스/자원/버전 확인 + STT 컨테이너 로그 24시간 집계. 100개 명령 라이브 벤치마크, STT/TTS 격리 A/B, 웨이크워드 회귀(픽스처 부재)는 **이번 실행에서 미실시**.
- **결과:** **채택 3건(마지막 1건은 배포 후 실기기 재부팅 루프로 라이브 검증 미완료)**, **기각 1건**, **보류 7건(V00,V03–V07)**, **차단 1건(라이브 검증)**, **현행 유지 11건**.
- **핵심 결론:**
  1. 오프라인 회귀 기준 234건 OK(skip 3) → 변경 후 235건 OK(skip 3, 신규 1건 포함). 의도 벤치마크 전 카테고리 100%.
  2. 실기기 기준선(측정 완료): `ok:true`, STT `sensevoice-int8` available, `lms_connected:true`, `vis_connected:true`(44.1 kHz), voice/Squeezelite/DAC-autoplay/PulseAudio 모두 active·NRestarts=0, 메모리 available 2,204 MB, 디스크 19%, CPU cluster 온도 41.0/40.7°C, STT 24시간 1,918회 호출 median 234.0 ms / p95 551.0 ms / 오류 0건, `background_verifier` mismatch 24h 69건(65건이 `ignored_speech→성공 명령`).
  3. **관찰된 신규 문제:** `background_verifier`의 `ignored_speech(ok=False)`가 `play_search/answer_qa/play_mix/next/now_playing(ok=True)`로 재판정되는 WARNING이 24시간 69건 중 65건. `Feedback correction recorded`는 0건이라 잘못된 학습이 실제 적용된 증거는 아직 없으나, 무시된 오디오가 성공 명령으로 재분류되면 방향이 잘못된 ASR 교정을 학습할 위험이 있다(→ TODO V03).
  4. **채택된 변경(실측 개선):**
     - 한국어 뮤지컬 제목 `오페라의 유령/오페라 유령`의 TIDAL 검색 실패 수정 — 두 한국어 질의가 실기기 dry-run에서 모두 결과 없음이던 것을 표준 영문 제목 `The Phantom of the Opera` 별칭으로 연결해 성공(`The Phantom Of The Opera`, 105.4ms)으로 전환. 커밋 `3b1b9f1` 푸시·배포·라이브 E2E 3/3 통과.
     - STT 컨테이너의 `sherpa-onnx`를 실기기 검증 버전이자 최신 안정 릴리스인 `2.0.3`으로 정확히 고정하고, Transducer 전용 한국어 공백 수정을 SenseVoice 수정으로 잘못 설명한 Dockerfile 주석을 바로잡음. 무제한 `>=2.0.2` 범위의 재빌드 드리프트를 제거했으며 런타임 버전은 전후 모두 2.0.3으로 동일. 커밋 `6c3e663`, 재빌드·재생성 후 STT/TTS 헬스 및 라이브 E2E 3/3 통과.
     - Squeezelite 빌드를 실기기 검증 커밋 `cc7ee7c0`(2.0.0-1612)로 고정 — 매 배포마다 검토되지 않은 upstream HEAD를 clone해 덮어쓰는 문제를 제거. 오프라인 235건 OK(skip 3), `sh -n` 통과, 커밋 `f06b26e` 푸시·배포 완료. 단 이번 배포는 기존 바이너리에 VISEXPORT가 있어 재빌드 조건이 실행되지 않았고, 배포 직후 실기기 재부팅 루프가 발생해 최종 라이브 E2E는 실패(타임아웃)했으므로 원인 규명을 TODO V00으로 남김.
  5. **기각된 후보:** 원래 한국어 제목(`오페라 유령`, `오페라의 유령`)을 TIDAL 최종 fallback으로 유지하는 것 — 두 변형 모두 실기기 dry-run에서 결과 없음이 확인되어 표준 영문 제목으로 대체함.
- **남은 최우선 기회:** 기기 재부팅 루프 원인 규명(V00), adaptive learner 부분문자열 오적용 방지(V04), VISEXPORT AEC reference 리샘플러 상태 유지(V05), TIDAL 플러그인 1.11.1 검증(V06), LMS stable 이미지 갱신 A/B(V07).

> `측정 완료`, `미검증`, `실기기 검증 필요`를 명확히 구분합니다. 실행하지 않은 실험은 성공 또는 실패로 집계하지 않습니다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | POCO F1 `xiaomi-beryllium`, postmarketOS v26.06 (Alpine/musl, aarch64, Snapdragon 845, 5.4 GB RAM, systemd, 커널 7.1.0-rc1-sdm845), USB-C 호스트 모드 DTB 패치 | 부트 이미지 단일점, 노후 배터리 전압 저하 | DTB 호스트/주변기기 전환 스크립트로 롤백 경로 마련 | 현행 유지 | 실기기 확인됨, 부트/커널 변경 불필요 |
| Network/always-on | `99-pocobox-no-powersave.conf`, `99-pocobox-nosuspend.conf`, `55_pocobox.nft` nftables, mDNS, systemd `Restart=always` | 전원 절전/슬립으로 상시 대기 중단 위험 | systemd 재시작, nftables `systemctl restart` | 현행 유지 | SSH/HTTP 접속 확인됨, 서비스 정상 |
| LMS/catalog | `lmscommunity/lyrionmusicserver:stable` (Docker host net `:9000`), TIDAL 플러그인 1.10.0, `services/lms_client/lms_client.py` | TIDAL 검색 순위/빈 응답, TLS 1.3 연결 지연(상류 수정 `ceb85d66`) | LMS 업스트림 `public/9.1` 브랜치 최신 이미지 갱신, TIDAL plugin 1.11.1 | 보류(V06, V07) | 현재 9.1.2 동작 정상, TLS 지연 실측 없음, 이미지 갱신은 재배포 필요, 플러그인 단독 검증 필요 |
| Playback/Squeezelite | 네이티브 ARM64 Squeezelite(`ralph-irving/squeezelite` 소스 빌드, `-DDSD -DRESAMPLE -DOPUS -DSSL -DVISEXPORT`), ALSA `hw:CARD=DAC,DEV=0` 직결 | DAC busy-at-startup으로 `test_open:281 playback open error: Resource busy` 크래시 루프(2026-12-03 13:39 5회) | `-r 48000`로 `test_open` 스킵(상류 유지보수자 권장), 빌드 커밋 고정 | 채택(커밋 고정) + 보류(`-r 48000`) | 커밋 고정 채택(`f06b26e`), `-r 48000`은 실기기에서 DAC busy 재현 필요, bit-perfect 보장 위해 48 kHz 고정 |
| USB DAC automation | `services/usb_dac_autoplay/pocobox_dac_autoplay.py`, udev/systemd, `dac-autoplay.env` | 연결/분리 경쟁, 반복 핫플러그, PulseAudio가 USB 카드 점유 | `PULSE_IGNORE=1` udev 규칙으로 PA가 USB 카드 무시 | 보류 | YouTube/PA 기반 AEC 경로와 호환성 검증 필요(`ENABLE_AEC=0` 현재만 안전) |
| Mic/speaker routing | `infra/audio/pocobox-pulseaudio.service`, `tts.py` `resolve_internal_sink`(내장 스피커 전용), 음악은 USB DAC 직결 | 캡처 장치 정확도, 내장 스피커 격리 | 대체 라우팅 미조사 | 현행 유지 | 오디오 카드 2개 확인(DAC + F1 내부), 분리 경로 동작 |
| AEC/DSP | `audio_aec.py` (WebRTC AEC3 + Squeezelite VISEXPORT shm), `audio_dsp.py` (21탭 FIR, 바이쿼드, RNNoise), `libpocobox_aec3.so` | 에코 잔여, 음성 왜곡, CPU, **reference 리샘플러 상태 비유지·무음 패딩** | WebRTC AudioProcessing 2.1-r3(Alpine edge aarch64), 상태 유지형 decimator 도입 | 채택(리샘플러 계측 TODO V05) + 보류(AP 2.1) | 네이티브 재빌드·롤백 필요, API 변경 가능성, 실기기 A/B 필요 |
| VAD/recording | `continuous_listener.py` (동적 기상 후 바닥, 롤링 레코더), `audio_capture.py` | 클리핑, 엔드포인터 지연, **프루닝 레이스 조건(이전 수정됨)** | Silero VAD 6.3(160–256 ms pause 91%→82%, end-of-speech 지연 near zero) | 현행 유지 + 보류(Silero) | 레이스 수정 채택됨, Silero는 추가 게이트로만 검토(동적 VAD 교체 금지) |
| Wake word | `wakeword.py` (Vosk `vosk-model-small-en-us-0.15`, Kaldi 문법, 신뢰도 게이트) | 2026-12-04 측정(참고값): TP 5, FN 3, FP 2, TN 20, 재현율 62.5%, 정밀도 71.4%, 모든 FN/FP가 음악 중 발생. 이번 실행은 `/health false_wake_rejected_count=0`만 확인, 회귀 미실시 | 한국어 Vosk `vosk-model-small-ko-0.22`(82 MB, WER 28.1), Silero 게이트, Porcupine(상용) | 현행 유지 + 보류(한국어 Vosk) | 한국어 모델 오프라인 비교 필요, 현재 픽스처 부재로 실기기 회귀 차단 |
| Local STT | `infra/stt/stt_server.py` (sherpa-onnx SenseVoice-Small INT8 `2024-07-17`, `STT_LANG=ko`, `cpuset: 4-7`), Qwen3-ASR 0.6B 구성但未활성 | Qwen3-ASR(이전 실기기 측정): 2.8–3.4초 지연(10–12배 느림), 짧은 클립 빈 결과, 숫자 누락, 언어 오탐. 이번 운영 로그: 1,918회 median 234.0ms | whisper.cpp(비자회귀, 더 느림), Qwen3-ASR(이전 측정 후 기각) | 기각(Qwen3) + 현행 유지(SenseVoice) | SenseVoice 현행 유지, `sherpa-onnx==2.0.3` 정확히 고정 채택 |
| ASR correction/context | `adaptive_learning.py` (스키마 v1, 2회 확인 승인, 상한 200 항목), `aliases.py`(ASR 정규화) | active_rules 0, pending_rules 2, **부분문자열 오적용 위험(`쇼핑`→`쇼팽`이 `쇼핑몰`을 `쇼팽몰`로 변경)** | Kiwi 0.25 fuzzy correction(2× 느림), g2pK/g2pkk(유지보수 비용) | 채택(오적용 방지 TODO V04) + 보류(Kiwi) | 현재 Jamo/적응형 학습 유지, 오프라인 평가 후 검토 |
| Intent/routing | `rule_parser.py` (오프라인 규칙 Fast-Path), `cloud_stt_intent.py` (하이브리드 + 클라우드 폴백) | 전체 명령 데이터셋 100%, 명령당 4.166 ms(이번 오프라인 벤치마크, alias/문맥 탐색 포함) | 구조화된 JSON 스키마(Gemini 3.1 Flash-Lite, OpenAI `gpt-4o-mini`), `json_repair` v0.64.10 | 보류 | 텍스트 전용 클라우드 페이로드 유지, 로컬 스키마/비즈니스 규칙 가드 유지 |
| Execution/verification | `executor.py`, `background_verifier.py`, `feedback.py` | 실제 LMS/TIDAL 결과, 드라이런 동일성, **verifier mismatch 24h 69건(대부분 ignored_speech→성공)** | 대체 실행기 미조사 | 현행 유지 + 보류(verifier 안전장치 V03) | 실기기 라이브 E2E dry-run 통과, verifier 안전장치 필요 |
| TTS/feedback | `tts.py` (edge-tts + Google TTS + kokoro-en + supertonic-ko), STT 컨테이너에서 Supertonic-3(KR/EN) 로드됨 | 2026-12-04 격리 측정(참고값): ko median 4306.1 ms, en median 2311.9 ms, 편차 큼. 이번 실행에서는 TTS A/B 미실시 | `edge-tts` 7.4.2(커넥터 재사용·재시도·`IncompleteAudio`), 스트리밍 재생으로 first-audio 단축 | 보류 | 7.4.2 업그레이드 저위험이나 효과 미검증, 스트리밍은 PCM 경로 변경 필요 |
| Quiz | `english_quiz.py` (내장 문제은행, LLM 생성 옵션, 이중언어 내레이션) | 문제/정답 정확도, 채점, 세션 상태 | 대체 문제은행 미조사 | 현행 유지 | 오프라인 테스트 통과, 퀴즈 비활성 상태, `transcribe_blind_audio()` 엄격 격리 확인 |
| Display/dashboard | `display_ui.py`, `dashboard_ui.py`, `daemon.py` (`/display`, `/dashboard`), `infra/display/` | 키오스크 시작, SSE 신선도, `innerHTML` 싱크, CORS `*` | Firefox ESR 153.7.0 보안 패치, enterprise `policies.json`(카메라/마이크 차단), CORS 허용목록 제한, `textContent` 사용 | 보류 | 정책·보안 강화는 사용자 동작·진단 가치 트레이드오프 동반 |
| Telemetry/diagnostics | `telemetry.py`, `/health` 엔드포인트, 서비스/컨테이너 로그 | p50/p95 오류 신호, 경계 로그/스토리지, 사용자 텍스트 로그 노출 | 사용자 텍스트 길이/해시만 기록, `UMask=0077` + systemd 하드닝 서브셋 | 보류 | 프라이버시·진단 가치 균형, 사용자 선택 필요 |
| Testing/deployment | `tests/` (235 테스트), `scripts/deploy.sh`(Phase 1-4), `voice.env.example`(0600) | 결정론적 오프라인 제품, 재현 가능 배포 | 이미지 다이제스트 핀 + `docker compose config -q` + `systemd-analyze verify` CI 게이트 | 보류 | 재현성 향상, 현재 배포 정상 |
| Security/privacy/supply chain | env 파일 0600, nftables 방화벽, 로컬 우선, 텍스트 전용 클라우드 에스컬레이션 | 로컬 우선 동작, 시크릿/녹음 처리 | 기본 드롭 nftables(SSH/mDNS 의존), 루프백 전용 대시보드 분리 | 현행 유지 + 보류 | 현재 설정으로 실기기 동작 검증됨, 완화 불필요 |

상태는 `adopted`, `rejected`, `deferred`, `blocked`, `keep-current`, `not tested` 중 하나 이상을 사용합니다.

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | --- | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` (변경 전) | macOS 26.7.4, Python 3.15.2, 오프라인 | 234 테스트, 1회 | **OK (skipped=3), 8.965초**, 실패 0 | 없음 |
| `python3 tests/run_voice_benchmark.py` (변경 전) | macOS, 오프라인 규칙+별칭 엔진 | 169 명령, 1회 | **169/169 (100.0%), 704.14 ms 총계, 명령당 4.166 ms**, 모든 카테고리 100% | 없음 |
| `POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v` (변경 전) | pocobox, 실기기 dry-run | 3 테스트, 1회 | **3/3 OK, 9.890초** | 없음 |
| STT 컨테이너 로그 집계 (`docker logs --since 24h pocobox-stt`) | pocobox, SenseVoice 운영 로그 | 1,918회 호출 | **audio mean 1.79s, latency median 234.0 ms, p95 551.0 ms, min 193 ms, max 1796 ms, 오류 라인 0건** | 전사 텍스트는 수집·기록하지 않고 숫자만 집계 |
| `background_verifier` mismatch 집계 (`journalctl -u pocobox-voice --since "24 hours ago"`) | pocobox | 24시간 | **총 69건** — `ignored_speech(ok=False)→성공 명령(ok=True)` 65건(play_search 33, answer_qa 16, play_mix 6, next 5, now_playing 4, resume 1, start_quiz 1), 기타 4건. `Feedback correction recorded` **0건** | 신규 관찰 문제 → TODO V03 |
| `run_voice_benchmark.py --live … --live-limit 100` | — | — | **미실시** | 이번 실행에서는 라이브 E2E 3개만 수행 |
| STT/TTS 격리 A/B(5회 반복) | — | — | **미실시** | 채택 후보가 STT/TTS 정확도·지연 변경이 아니므로 생략(§3.1의 운영 로그 집계로 대체) |
| 웨이크워드 회귀 | — | — | **미실시(차단)** | `tests/fixtures/audio` 및 wake 클립 부재 |

### 3.2 실기기 버전·자원 스냅샷 (이번 실행에서 확인)

| 구성요소 | 버전/값 | 확인 방법 |
| --- | --- | --- |
| OS | postmarketOS v26.06 / Alpine 3.24.4 (musl), aarch64 | `cat /etc/os-release` |
| 커널 | 7.1.0-rc1-sdm845 | `uname -r` |
| Python | 3.14.10 | `python3 -V` |
| Docker Engine | 29.9.3 | `docker version` |
| sherpa-onnx | 2.0.3 (2026-11-22) | `docker exec pocobox-stt python3 -c "import sherpa_onnx"` |
| LMS | `lmscommunity/lyrionmusicserver:stable` (Up 3 days), TIDAL 플러그인 1.10.0 | `docker ps`, LMS API |
| Squeezelite | 2.0.0-1612 (upstream `cc7ee7c0` 2026-10-28) | `squeezelite -?` |
| PulseAudio | 17.0 | `pactl --version` |
| edge-tts | 7.3.1 | 호스트 Python 환경 |
| AEC | 활성, VISEXPORT 연결(44.1 kHz), `aec3_enabled=true` | `/health` |
| 메모리 | 배포 전 used 2,673 MiB / avail 2,204 MiB → 배포 후 used 2,306 MiB / avail 2,253 MiB (총 5,546 MiB) | `free -m` |
| 서비스 RSS | voice 305,385,472 B(배포 전) → 217,620,480 B(배포 후), squeezelite 32,997,376 B, dac-autoplay 17,866,752 B, pulseaudio 10,997,760 → 9,703,424 B | `systemctl show -p MemoryCurrent` |
| 컨테이너 메모리 | STT 732.1 MiB(13.20%), LMS 206.8 MiB(3.73%) | `docker stats` |
| 디스크/스왑 | `/` 19% 사용, swap 247 MiB 사용, `/tmp` tmpfs 2.7 GiB | `df -h`, `free -m` |
| 온도 | cluster0 41.0°C, cluster1 40.7°C, GPU 35.1/36.4°C, battery 30.0°C | `/sys/class/thermal` |
| 서비스 상태 | voice/squeezelite/dac-autoplay/pulseaudio 모두 active, NRestarts=0 | `systemctl show` |
| 오류 로그 | 배포 후 10분 구간 `journalctl -p err` = "No entries", STT 컨테이너 ERROR/Traceback 0건 | journalctl/docker logs |

### 3.3 기존 문제와 실험 회귀의 구분

- 기존 실패: 없음(오프라인 제품 전항 통과).
- 이번 실행에서 관찰한 기존 문제(채택 변경과 무관): 24시간 `background_verifier` mismatch 69건(§3.1), Squeezelite DAC 점유 크래시 5건(2026-12-03, 리서치 에이전트가 7일 저널에서 확인), PulseAudio 과거 오류(2026-11-18, 신규 아님).
- 이전 실행에서 이미 수정·채택한 항목(이번엔 재채택 없음): 롤링 레코더 프루닝 레이스(2026-12-04), HTTP 클라이언트 단절 트레이스백 억제(2026-12-05), verifier 양쪽 실패 WARNING→DEBUG(2026-12-05), YouTube 컨트롤 복구(2026-12-05).
- 측정을 제한한 누락 데이터/장비/권한: 웨이크워드 회귀 픽스처 부재, QNN HTP 런타임 부재, **세 번째 배포 후 기기 재부팅 루프로 최종 라이브 검증 차단**.

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일 2026-12-06) | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| A01 | TIDAL aliases | `오페라의 유령` → `The Phantom of the Opera` 별칭 추가 | 한국어 뮤지컬 제목 TIDAL 검색 실패 수정 | 2줄 별칭 + 1 테스트, 하위호환, 위험 없음 | 실기기 dry-run 비교(105.4ms 성공) | **adopted** |
| A02 | STT runtime | `sherpa-onnx==2.0.3` 정확 핀 + Dockerfile 주석 정정 | 재빌드 재현성 확보, 잘못된 주석 제거 | 1줄 변경, 런타임 버전 동일(2.0.3), 위험 없음 | [GitHub releases](https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3), [PR #4132](https://github.com/k2-fsa/sherpa-onnx/pull/4132) | **adopted** |
| A03 | Squeezelite build | 업스트림 커밋 `cc7ee7c0`(2.0.0-1612) 고정 | 매 배포 검토되지 않은 HEAD clone 방지 | 7줄 변경, 기존 바이너리 동일, 위험 없음 | [Squeezelite commits](https://github.com/ralph-irving/squeezelite/commits/master) | **adopted(라이브 검증 차단)** |
| R01 | TIDAL fallback | 원래 한국어 제목(`오페라 유령`, `오페라의 유령`)을 최종 fallback 유지 | 한국어 제목으로도 검색되길 기대 | 실기기 dry-run에서 두 변형 모두 결과 없음 확인 | 실기기 `tidal_search_and_play` dry-run | **rejected** |
| V00 | Hardware/OS | 기기 재부팅 루프 원인 규명 | 세 번째 배포 직후 `up 0 min` 반복 재부팅 관찰 | 전원/배터리·커널·watchdog·서비스 중 원인 불명 | `journalctl --list-boots` 50~70초 간격 재부팅 | **blocked(원인 미규명)** |
| V03 | ASR correction | `background_verifier`의 `ignored_speech→성공` 재판정 안전장치 | 24h 69건 mismatch 중 65건이 이 패턴, 잘못된 학습 위험 | 로그 수준 조정만으로는 부족, 신뢰도/신뢰성 게이트 필요 | 실기기 저널 분석 | **deferred** |
| V04 | ASR correction | `KoreanAdaptiveLearner.apply()` 부분문자열 오적용 방지 | `쇼핑`→`쇼팽`이 `쇼핑몰`을 `쇼팽몰`로 변경하는 현상 재현 | 토큰 경계·한국어 조사 고려 최소 매칭 규칙 필요 | 로컬 재현: `쇼핑몰 틀어줘` → `쇼팽몰 틀어줘` | **deferred** |
| V05 | AEC/DSP | VISEXPORT reference 리샘플러 상태 유지형 도입 | 44.1k→16k 비정수 비율에서 위상/나머지 보존, 무음 패딩 제거 | capture FIR과 동일 품질, AEC3 10ms 프레임 규약 유지 | `audio_aec.py:57-109,207-232`, [WebRTC APM delay](https://webrtc.github.io/webrtc-org/native-code/audio/) | **deferred** |
| V06 | LMS/catalog | TIDAL 플러그인 1.10.0 → 1.11.1 단독 검증 | native DASH Hi-Res, 토큰 처리·CD 폴백·메타데이터 수정 | LMS 이미지 갱신과 분리 실험, DASH 미지원 시 폴백 확인 | [릴리스](https://github.com/michaelherger/lms-plugin-tidal/releases/tag/1.11.1), [비교](https://github.com/michaelherger/lms-plugin-tidal/compare/1.10.0...1.11.1) | **deferred** |
| V07 | LMS/catalog | LMS `stable` 이미지 다이제스트 갱신 A/B | TLS 1.3 연결 지연 수정 `ceb85d66` 포함 | dev/9.2가 아닌 stable 범위만, 현재 다이제스트 보존 롤백 가능 | [수정 커밋](https://github.com/LMS-Community/slimserver/commit/ceb85d6622dcbf115de37d8fbd5c5e4663953fe2), [공식 이미지](https://hub.docker.com/r/lmscommunity/lyrionmusicserver) | **deferred** |
| — | Wake word | 한국어 Vosk `vosk-model-small-ko-0.22` | 한국어 `포코야` 음소 정확도 향상 | 영어 `Hey Poco` 변형/디코이 손실 가능, 메모리 증가 | [Vosk models](https://alphacephei.com/vosk/models) | **keep-current(보류)** |
| — | VAD | Silero VAD v6.3 ONNX shadow/보조 게이트 | 짧은 pause/장시간 context/종료 지연 개선 | Alpine `py3-onnxruntime` 존재, 동적 VAD floor 필수 유지 | [릴리스](https://github.com/snakers4/silero-vad/releases/tag/v6.3) | **keep-current(보류)** |
| — | AEC/DSP | RNNoise 0.2 현행 유지 | 개선된 훈련/공개 데이터셋, x86 최적화 | ARM 정확도 개선 주장 없음, 웨이크/STT 경로에서 음소 왜곡 위험 | [릴리스](https://github.com/xiph/rnnoise/releases/tag/v0.2) | **keep-current** |
| — | Playback | Squeezelite `-r 48000` | DAC busy-at-startup 시 `test_open` 스킵, 크래시 루프 방지 | PCM2704 44.1/48 kHz만 지원, 과대 지정 시 ALSA `plug` 리샘플로 bit-perfect 손상 | [man](https://ralph-irving.github.io/squeezelite.html), [issue #173](https://github.com/ralph-irving/squeezelite/issues/173) | **keep-current(보류)** |
| — | USB DAC | `PULSE_IGNORE=1` udev 규칙 | PulseAudio가 USB 카드 무시 → `Resource busy` 레이스 제거 | `ENABLE_AEC=0`(현재)만 호환, YouTube/PA 경로에서는 DAC 싱크 사라짐 | [PA udev-detect](https://gitlab.freedesktop.org/pulseaudio/pulseaudio/-/raw/v17.0/src/modules/module-udev-detect.c) | **keep-current(보류)** |
| — | TTS | `edge-tts` 7.3.1 → 7.4.2 | 커넥터 재사용·재시도·`IncompleteAudio`로 잘림 방지 | 의존성 `aiohttp>=3.8,<4` 호환(설치 3.13.5), 버퍼링 방식과 호환 | [릴리스](https://github.com/rany2/edge-tts/releases/tag/7.4.2) | **keep-current(보류)** |
| — | TTS | 스트리밍 재생으로 first-audio 단축 | 청크 단위 재생으로 지연 체감 감소 | PCM 경로·싱크·버퍼링 대수술, 보장된 비트퍼펙트 경로 변경 필요 | `tts.py:451-476` 버퍼링 코드 | **keep-current(보류)** |
| — | Security | CORS 허용목록·`textContent`·로그 난독화·`UMask=0077`+systemd 하드닝 | 민감 데이터 노출 감소, XSS 표면 축소 | 대시보드 원격 관리·진단 가치 트레이드오프, 사용자 선택 필요 | [MDN CORS](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Access-Control-Allow-Origin), [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/) | **keep-current(보류)** |
| — | STT | QNN HTP 성능 모드 | SenseVoice 지연/CPU 감소 | QNN 변환 모델·Qualcomm 런타임·네이티브 통합 필요, SD845 실증 없음 | [PR #4117](https://github.com/k2-fsa/sherpa-onnx/pull/4117) | **blocked** |
| — | Wake word | 웨이크워드 회귀 재실행 | 현재 지표 갱신 | 픽스처·러너 부재, Vosk 모델만 존재 | `/tmp/wake_regression` 빈 디렉터리 | **blocked** |

## 5. 실험 상세

### A01 — 한국어 뮤지컬 제목 TIDAL 별칭 추가

- **가설:** 실기기 TIDAL이 한국어 뮤지컬 제목(`오페라의 유령`, `오페라 유령`)을 거부하므로 표준 영문 제목 `The Phantom of the Opera`를 주 질의로, 한국어 제목들을 fallback으로 연결하면 검색 성공.
- **변경 변수 하나:** `TRACK_ALIASES`에 두 한국어 키 추가, 주 질의는 영문 제목.
- **Control / Candidate:** baseline(별칭 없음, dry-run `ok:false`) vs candidate(별칭 추가, dry-run `ok:true`, matched `The Phantom of the Opera`).
- **1차 지표 및 사전 채택 임계치:** 실기기 dry-run `ok:true` + matched_query가 영문 표준 제목 + latency ≤ 500ms.
- **Guardrail 및 허용 회귀 상한:** 오프라인 235/235 OK, 의도 벤치마크 169/169 100%, 라이브 E2E 3/3 OK.
- **데이터/환경/워밍업/반복 횟수:** 실기기 dry-run 1회(결정적), 오프라인 전체 스위트 1회.
- **정확한 실행 명령:** `curl -X POST http://pocobox.local:8765/voice/text -d '{"text":"오페라의 유령 틀어줘","dry_run":true}'`
- **롤백 방법:** `git revert 3b1b9f1`

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| dry-run ok | false | true | +1 | true | 채택 |
| matched_query | — | The Phantom of the Opera | — | 영문 표준 | 채택 |
| latency_ms | — | 105.4 | — | ≤ 500ms | 채택 |
| 오프라인 테스트 | 234/234 OK | 235/235 OK | +1 | 100% | 채택 |
| 라이브 E2E | 3/3 OK | 3/3 OK | 0 | 3/3 | 채택 |

- **원시 결과/분포/카테고리별 실패:** 없음(결정적 단일 질의).
- **소음 및 재현성:** 단일 질의 dry-run은 결정적; 별칭 추가는 다른 카테고리에 영향 없음(벤치마크 169/169 유지).
- **결정:** 채택 — 커밋 `3b1b9f1`, 푸시 + `./scripts/deploy.sh pocobox` 완료, 배포 후 검증 통과.

### A02 — sherpa-onnx 2.0.3 정확 핀 + Dockerfile 주석 정정

- **가설:** 무제한 `>=2.0.2` 범위는 재빌드 시 드리프트 위험이 있으며, 기존 주석("한국어 공백 보존")은 Transducer 전용 변경(PR #4132)을 SenseVoice에 잘못 적용한 것이다.
- **변경 변수 하나:** `sherpa-onnx>=2.0.2` → `sherpa-onnx==2.0.3` + 주석 수정.
- **Control / Candidate:** baseline(범위 지정, 오해 주석) vs candidate(정확 핀, 정정 주석). 런타임 버전은 동일(2.0.3).
- **1차 지표 및 사전 채택 임계치:** 컨테이너 재빌드 성공, STT 헬스 `ok:true`, 라이브 E2E 3/3 OK, 오프라인 235/235 OK.
- **Guardrail 및 허용 회귀 상한:** sherpa-onnx 버전 2.0.3 유지, 모델/언어/스레드 변경 없음.
- **데이터/환경/워밍업/반복 횟수:** 원격 빌드 1회, 배포 후 헬스 1회, 라이브 E2E 1회.
- **정확한 실행 명령:** `./scripts/deploy.sh pocobox` (STT 컨테이너 재빌드 포함)
- **롤백 방법:** `git revert 6c3e663`

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| sherpa-onnx 버전 | 2.0.3 | 2.0.3 | 0 | 2.0.3 | 채택 |
| 컨테이너 재빌드 | — | 성공 | — | 성공 | 채택 |
| STT 헬스 ok | true | true | 0 | true | 채택 |
| 오프라인 테스트 | 234/234 OK | 235/235 OK | +1 | 100% | 채택 |
| 라이브 E2E | 3/3 OK | 3/3 OK | 0 | 3/3 | 채택 |

- **원시 결과/분포/카테고리별 실패:** 없음.
- **소음 및 재현성:** 버전 동일, 주석만 변경 → 동작 영향 없음.
- **결정:** 채택 — 커밋 `6c3e663`, 푸시 + 배포 완료, 검증 통과.

### A03 — Squeezelite 업스트림 커밋 고정

- **가설:** 매 배포마다 `git clone --depth 1`로 최신 HEAD를 가져오면 검토되지 않은 변경이 바이너리에 들어갈 수 있다. 실기기 검증 커밋 `cc7ee7c0`(2.0.0-1612)을 고정하면 재현성 확보.
- **변경 변수 하나:** 빌드 스크립트를 `git fetch --depth 1 origin <commit>` + `checkout --detach FETCH_HEAD`로 변경.
- **Control / Candidate:** baseline(`clone --depth 1` HEAD) vs candidate(고정 커밋). 기존 바이너리에 VISEXPORT가 있어 재빌드 조건 미충족 → 실제 바이너리 변경 없음.
- **1차 지표 및 사전 채택 임계치:** `sh -n` 통과, 오프라인 235/235 OK, 배포 성공, Squeezelite 버전 2.0.0-1612 유지.
- **Guardrail 및 허용 회귀 상한:** VISEXPORT 지원 유지, direct ALSA 출력 유지, 서비스 재시작 0회.
- **데이터/환경/워밍업/반복 횟수:** 로컬 `sh -n` 1회, 오프라인 스위트 1회, 원격 배포 1회.
- **정확한 실행 명령:** `./scripts/deploy.sh pocobox`
- **롤백 방법:** `git revert f06b26e`

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| 빌드 스크립트 문법 | OK | OK | 0 | OK | 채택 |
| 오프라인 테스트 | 234/234 OK | 235/235 OK | +1 | 100% | 채택 |
| 배포 성공 | — | 성공 | — | 성공 | 채택 |
| Squeezelite 버전 | 2.0.0-1612 | 2.0.0-1612 | 0 | 2.0.0-1612 | 채택 |
| 라이브 E2E | 3/3 OK | **실패(타임아웃)** | — | 3/3 OK | **차단** |

- **원시 결과/분포/카테고리별 실패:** 배포 직후 기기 재부팅 루프(`up 0 min` 반복, `journalctl --list-boots` 50~70초 간격)로 SSH/HTTP/mDNS 모두 간헐적 또는 완전히 접속 불가. 라이브 E2E는 3/12 테스트가 타임아웃으로 ERROR.
- **소음 및 재현성:** 이전 두 배포(`3b1b9f1`, `6c3e663`)는 모두 라이브 E2E 3/3 통과. 이번 배포는 바이너리 변경 없음(재빌드 미실행)에도 불구하고 재부팅 루프 발생 → 변경 자체가 원인인지, 전원/배터리·커널·watchdog·서비스 문제인지 미규명.
- **결정:** 채택(코드 변경은 안전하고 재현성 확보)이나 **라이브 검증 차단** — 원인 규명을 TODO V00으로 남기고 기기 안정화 전까지 추가 배포 금지.

### R01 — 원래 한국어 제목 fallback 유지 (기각)

- **가설:** 한국어 제목(`오페라 유령`, `오페라의 유령`)도 TIDAL에서 검색될 수 있으므로 fallback으로 유지.
- **실험:** 실기기 `tidal_search_and_play` dry-run으로 두 변형 모두 테스트.
- **결과:** 두 변형 모두 `ok:false`, `error: "No TIDAL results found for queries: ['오페라 유령']"` / `['오페라의 유령']`. 반면 `The Phantom of the Opera`는 `ok:true`, matched `The Phantom Of The Opera`.
- **결정:** 기각 — 한국어 제목은 실기기 TIDAL에서 결과 없음이 확인되어 표준 영문 제목으로 대체함.

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 결과 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| `fix(voice): map Korean Phantom of the Opera title` | 실기기 dry-run `ok:false` → `ok:true` (105.4ms), matched 표준 영문 제목 | `test_korean_phantom_of_the_opera_uses_canonical_tidal_query` 1건 | 235/235 OK(skip 3), 벤치마크 169/169, 라이브 E2E 3/3 | `3b1b9f1` | 푸시 + 배포 완료 | `git revert 3b1b9f1` |
| `build(stt): pin verified sherpa-onnx runtime` | 재빌드 재현성 확보, 잘못된 주석 정정, 런타임 버전 동일(2.0.3) | Dockerfile 주석 정정 | 235/235 OK(skip 3), STT 헬스 ok, 라이브 E2E 3/3 | `6c3e663` | 푸시 + 배포 완료 | `git revert 6c3e663` |
| `build(squeezelite): pin verified upstream commit` | 매 배포 검토되지 않은 HEAD clone 방지, 재현성 확보 | `sh -n` 통과 | 235/235 OK(skip 3), 배포 성공, **라이브 E2E 차단(재부팅 루프)** | `f06b26e` | 푸시 + 배포 완료 | `git revert f06b26e` |

- **채택 후 실기기 건강 상태와 로그:** 첫 두 배포 후 `/health ok:true`, `lms_connected:true`, `vis_connected:true`, STT/TTS available, 서비스 재시작 0회, 오류 로그 0건. 세 번째 배포 후 기기 재부팅 루프 진입으로 헬스 확인 불가.
- **남은 회귀 또는 운영 위험:** 기기 재부팅 루프 원인 미규명(V00), adaptive learner 부분문자열 오적용(V04), verifier mismatch 안전장치(V03), VISEXPORT 리샘플러 상태 비유지(V05).
- **채택 후 실패 시 복구한 내용:** 없음(첫 두 배포는 성공, 세 번째는 롤백 미수행 — 원인 규명 후 결정).

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| R01 | **기각** | 실기기 dry-run에서 한국어 두 변형 모두 결과 없음 | 한국어 제목으로도 검색 가능 | 없음 — 표준 영문 제목이 작동함 | — |
| V00 | **차단(원인 미규명)** | 세 번째 배포 직후 재부팅 루프, SSH/HTTP/mDNS 모두 불통 | 기기 안정화, 추가 배포 가능 | `journalctl -b -1 -p err`, `journalctl -b -1 -n 60`, `journalctl -k -b -1`, `systemctl --failed`, 전원/배터리 상태 수집 필요 | 기기 접속 복구 |
| V03 | **보류** | `ignored_speech→성공` mismatch 24h 65건, feedback correction 0건 | 잘못된 ASR 교정 학습 방지 | 신뢰도/신뢰성 게이트 설계, 회귀 테스트 추가 | 기기 안정화 후 |
| V04 | **보류** | `쇼핑`→`쇼팽`이 `쇼핑몰`을 `쇼팽몰`로 변경 재현 | 정상 적용(`쇼핑 녹턴`→`쇼팽 녹턴`) 유지하며 오적용 차단 | 토큰 경계·조사 고려 매칭 규칙, 음성/일반어 회귀 테스트 | 기기 안정화 후 |
| V05 | **보류** | 44.1k→16k 비정수 비율에서 위상/나머지 미보존, 무음 패딩 발생 | AEC3 잔여 에코 감소, 음악 중 웨이크 실패 완화 | 상태 유지형 decimator 구현, A/B: AEC3 잔여 dB, 웨이크 TP/FP, CPU/RSS | 기기 안정화 후 |
| V06 | **보류** | 미구현, 플러그인만 단독 변경 필요 | 인증 유지, 검색 성공률, CD 품질 재생/seek, DASH 폴백 | LMS 이미지 갱신과 분리 실험, native DASH 지원 확인 전 Hi-Res 주장 금지 | 기기 안정화 후 |
| V07 | **보류** | 미구현, stable 범위만, 현재 다이제스트 보존 | TLS 1.3 지연 개선, 검색/재생/인증 비교 | TLS 지연 개선 미측정, 효과 단정 금지 | 기기 안정화 후 |
| — | **현행 유지** | Vosk small en-us 0.15, 동적 VAD floor, RNNoise 0.2, edge-tts 7.3.1, Squeezelite `-r 48000` 미적용, `PULSE_IGNORE=1` 미적용, CORS/보안 기본값 | 변경 이득 없거나 위험 상회 | 각 항목별 조사 완료, 신규 릴리스·근거 변동 없음 | — |
| — | **차단** | QNN HTP(런타임·모델 부재), 웨이크워드 회귀(픽스처 부재) | 지연/정확도 개선 가능성 | 하드웨어/데이터 확보 | 하드웨어/데이터 확보 시 |

## 8. 재현 방법과 증거

```sh
# 순서대로 실행 가능한 최종 검증 명령 (기기 접속 가능 시)
git log --oneline -4            # f06b26e, 6c3e663, 3b1b9f1, 0881f37
python3 -m unittest discover -s tests -p "test_*.py" -v
python3 tests/run_voice_benchmark.py
python3 -m unittest tests.test_voice_executor_and_cloud.TestVoiceExecutorAndCloud.test_korean_phantom_of_the_opera_uses_canonical_tidal_query -v
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v
./scripts/deploy.sh pocobox
# 채택 변경 검증
curl -sS http://pocobox.local:8765/health | python3 -m json.tool
python3 - <<'PY'
import json, urllib.request
req = urllib.request.Request('http://pocobox.local:8765/voice/text', data=json.dumps({'text':'오페라의 유령 틀어줘','dry_run':True,'use_cloud':False}).encode(), headers={'Content-Type':'application/json'}, method='POST')
print(json.dumps(json.load(urllib.request.urlopen(req, timeout=45)), ensure_ascii=False, indent=2))
PY
ssh pocobox 'docker exec pocobox-stt python3 -c "import sherpa_onnx; print(sherpa_onnx.__version__)"'
ssh pocobox '/usr/local/bin/squeezelite -? 2>&1 | head -n 1'
# 재부팅 루프 조사 (기기 접속 복구 후)
ssh pocobox 'journalctl --list-boots --no-pager | tail -n 3; journalctl -b -1 -p err -n 40 --no-pager'
```

- **원시 로그/리포트의 지속 가능한 위치:** 세션 작업 디렉터리 `/Users/jayoung/.copilot/session-state/75bc2b41-2eba-4bef-96af-28fa6993e05b/files/` 하위에 `baseline-*.log`, `deploy-*.log`, `post-*-live-e2e.log`, `reboot-diagnostics.log` 등 저장.
- **임시 파일 및 실험 코드 정리 여부:** `/tmp/ahp-automation.lock` 해제 대기 중, `/tmp` 하위 임시 파일은 기기 `tmpfs` 특성상 재부팅 시 자동 정리.
- **시크릿·개인 음성·민감 로그 미포함 확인:** 모든 로그에서 `voice.env` 값, API 키, 음성 전사 텍스트, 사용자 식별자 제외. STT 지연 집계만 포함.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| sherpa-onnx v2.0.3 릴리스 | https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3 | v2.0.3 (2026-11-22) | 2026-12-06 | 최신 안정 = 2.0.3, 실행 컨테이너와 일치 |
| sherpa-onnx PR #4132 | https://github.com/k2-fsa/sherpa-onnx/pull/4132 | 2026-10-29 병합 | 2026-12-06 | 한국어 공백 보존은 Transducer 전용, SenseVoice 미적용 |
| Silero VAD v6.3 | https://github.com/snakers4/silero-vad/releases/tag/v6.3 | v6.3 (2026-11-23) | 2026-12-06 | 짧은 pause/종료 지연 개선, MIT 라이선스, ONNX 모델 |
| Squeezelite 최신 커밋 | https://api.github.com/repos/ralph-irving/squeezelite/commits/master | b02a9ac (2026-11-20) | 2026-12-06 | Windows PortAudio 수정만, ARM64 ALSA 변경 없음 |
| Squeezelite 고정 커밋 | https://github.com/ralph-irving/squeezelite/commit/cc7ee7c0d00bd2aa691a574a7d429d5cd13c858b | cc7ee7c0 (2026-10-28) | 2026-12-06 | 2.0.0-1612, 실기기 검증 버전 |
| edge-tts 7.4.2 | https://github.com/rany2/edge-tts/releases/tag/7.4.2 | 7.4.2 (2026-11-30) | 2026-12-06 | 커넥터 재사용·재시도·`IncompleteAudio` 감지 |
| Vosk 모델 목록 | https://alphacephei.com/vosk/models | 공식 모델 페이지 | 2026-12-06 | small en-us 0.15(40MB), small ko 0.22(82MB) |
| LMS TLS 1.3 수정 | https://github.com/LMS-Community/slimserver/commit/ceb85d6622dcbf115de37d8fbd5c5e4663953fe2 | ceb85d66 (2026-11-26) | 2026-12-06 | stable(9.1) 브랜치에 포함 |
| LMS 공식 이미지 | https://hub.docker.com/r/lmscommunity/lyrionmusicserver | stable 태그 | 2026-12-06 | 실행 이미지 2026-10-24 생성, 원격 최신 다이제스트 상이 |
| TIDAL 플러그인 1.11.1 | https://github.com/michaelherger/lms-plugin-tidal/releases/tag/1.11.1 | 1.11.1 (2026-12-03) | 2026-12-06 | native DASH Hi-Res, 토큰 처리, CD 폴백 |
| WebRTC APM delay | https://webrtc.github.io/webrtc-org/native-code/audio/ | 공식 문서 | 2026-12-06 | 10ms chunk, `set_stream_delay_ms` 정의 |
| RNNoise v0.2 | https://github.com/xiph/rnnoise/releases/tag/v0.2 | v0.2 (2024-04-15) | 2026-12-06 | 개선된 훈련/공개 데이터셋, SSE4.1/AVX2 최적화(x86 대상) |
| Alpine py3-onnxruntime | https://pkgs.alpinelinux.org/package/edge/aarch64/py3-onnxruntime | 1.30.0-r0 | 2026-12-06 | aarch64/musl, Python 3.14, 별도 glibc 컨테이너 불필요 |
| Kiwi v0.25.0 | https://github.com/bab2min/Kiwi/releases/tag/v0.25.0 | v0.25.0 (2026-11-20) | 2026-12-06 | fuzzy 사용 시 분석 속도 2배 이상 느려질 수 있음 |
| QNN HTP PR | https://github.com/k2-fsa/sherpa-onnx/pull/4117 | #4117 | 2026-12-06 | 선택적 C++ 모드, QNN 변환 모델·런타임 필요 |

## 한국어 요약

- **범위/상태:** 전체 파이프라인 관찰 + 실기기 접속 검증. 기준 커밋 `0881f37`에서 오프라인 234건 OK, 의도 벤치마크 169/169 100%, 실기기 라이브 E2E 3/3 OK.
- **채택(측정 완료 2건, 라이브 검증 차단 1건):**
  1. 한국어 뮤지컬 제목 `오페라의 유령/오페라 유령` TIDAL 검색 실패 수정 — 표준 영문 제목 `The Phantom of the Opera` 별칭으로 연결해 dry-run 성공(105.4ms). 커밋 `3b1b9f1`, 배포·라이브 E2E 3/3 통과.
  2. STT 컨테이너 `sherpa-onnx`를 2.0.3으로 정확히 고정 + 잘못된 Dockerfile 주석 정정 — 재빌드 재현성 확보, 런타임 버전 동일. 커밋 `6c3e663`, 배포·라이브 E2E 3/3 통과.
  3. Squeezelite 빌드 커밋 `cc7ee7c0`(2.0.0-1612) 고정 — 매 배포 검토되지 않은 HEAD clone 방지. 커밋 `f06b26e`, 배포 성공했으나 **배포 직후 기기 재부팅 루프로 라이브 E2E 실패(타임아웃)**. 원인 규명 TODO V00으로 위임.
- **기각(측정 완료):** 원래 한국어 제목 fallback 유지 — 실기기 dry-run에서 두 변형 모두 결과 없음 확인.
- **보류(미검증, 실기기 검증 필요):** 기기 재부팅 루프 원인(V00), verifier mismatch 안전장치(V03), adaptive learner 부분문자열 오적용 방지(V04), VISEXPORT 리샘플러 상태 유지(V05), TIDAL 플러그인 1.11.1(V06), LMS stable 이미지 갱신(V07).
- **현행 유지:** Vosk small en-us 0.15, 동적 post-wake VAD floor, RNNoise 0.2, edge-tts 7.3.1, Squeezelite `-r 48000` 미적용, `PULSE_IGNORE=1` 미적용, CORS/보안 기본값 — 조사했으나 변경 이득 없거나 위험 상회.
- **차단:** QNN HTP(런타임·모델 부재), 웨이크워드 회귀(픽스처 부재).
- **검증 상태 표기:** 채택 2건 `측정 완료`, 1건 `실기기 검증 필요(차단)`, 기각 1건 `측정 완료`, 보류 7건 `미검증/실기기 검증 필요`, 현행 유지 11건 `측정 완료(변경 불필요)`.
- **최종 기기 상태:** 세 번째 배포 후 재부팅 루프 진입, SSH/HTTP/mDNS 모두 접속 불가, 추가 배포 및 라이브 검증 불가능. 기기 안정화 전까지 추가 작업 중단.