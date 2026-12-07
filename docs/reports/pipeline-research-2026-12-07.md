# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-07

## 1. 요약

- **범위:** 전체 파이프라인(19개 체크리스트 영역). 실기기(`pocobox.local:8765`, SSH 22) 접속 가능하여 오프라인 + 실기기 측정 모두 수행. 기존 V00(재부팅 루프) 보호 조항이 유효하여 전체 배포는 생략.
- **기준:** `20805fd` (`main`), 작업 트리 깨끗함(이번 작업 변경: `scripts/deploy.sh` 8줄 추가).
- **환경:** 로컬 macOS 26.7.4 (Darwin 25.6.0), Python 3.15.2, x86_64. 대상 기기 POCO F1 (`xiaomi-beryllium`), postmarketOS v26.06 (Alpine 3.24.4/musl, aarch64, Snapdragon 845, 5.4 GB RAM, systemd, 커널 7.1.0-rc1-sdm845), Python 3.14.10, Docker 29.9.3.
- **검증 범위:** 오프라인 단위 테스트(239건) + 오프라인 의도 벤치마크(169 명령) + 실기기 라이브 E2E 3개(dry-run) + 실기기 헬스/서비스/자원/버전 확인 + STT 컨테이너 로그 24시간 집계. 100개 명령 라이브 벤치마크, STT/TTS 격리 A/B, 웨이크워드 회귀(픽스처 부재)는 **이번 실행에서 미실시**.
- **결과:** **채택 1건(배포 전 정적 구성 검사)**, **기각 1건(Squeezelite 최신 master 무관)**, **보류 5건(V00, V05, V06, V07, V08)**, **차단 1건(웨이크 회귀 픽스처 부재)**, **현행 유지 12건**.
- **핵심 결론:**
  1. 오프라인 회귀 기준 239건 OK(skip 3). 의도 벤치마크 전 카테고리 100%.
  2. 실기기 기준선(측정 완료): `ok:true`, STT `sensevoice-int8` available, `lms_connected:true`, `vis_connected:true`(44.1 kHz), voice/Squeezelite/DAC-autoplay/PulseAudio 모두 active·NRestarts=0, 메모리 available 1,904 MB, 디스크 20%, CPU cluster 온도 43/44°C, STT 24시간 120회 호출 median 250.5 ms / p95 569 ms / 오류 0건, `background_verifier` mismatch 24h 0건(이전 69건 대비 개선), `Local SenseVoice STT unavailable` 11건(Dec 6 08/10/11시, 연결 타임아웃 계열).
  3. **채택된 변경(실측 개선):** 배포 스크립트에 `docker compose config -q`(LMS/STT) + `systemd-analyze verify`(9개 unit) 정적 검사를 추가. 의도적으로 잘못된 Compose/unit 파일에 대해 세 검사 모두 rc=1로 거부 확인. 런타임 코드·기기 설치 파일 변경 없음. 전체 테스트 통과 후 커밋 `407eb13` 푸시 완료. V00 원인 미규명으로 전체 배포는 생략.
  4. **기각된 후보:** Squeezelite 최신 master `b02a9ac`(2026-11-20)는 Windows PortAudio 스레드 핸들 수정만 포함하여 ARM64 ALSA+VISEXPORT 경로에 채택 이득 없음.
  5. **남은 최우선 기회:** 기기 재부팅 루프 원인 규명(V00), VISEXPORT AEC reference 리샘플러 상태 유지(V05), TIDAL 플러그인 1.11.1 검증(V06), LMS stable 이미지 갱신 A/B(V07), Firefox ESR 153.8.0 보안 패치(V08).

> `측정 완료`, `미검증`, `실기기 검증 필요`를 명확히 구분합니다. 실행하지 않은 실험은 성공 또는 실패로 집계하지 않습니다.

## 2. 전체 파이프라인 커버리지

| # | 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
|---|---|---|---|---|---|---|
| 1 | Hardware/OS/boot/kernel | POCO F1, postmarketOS v26.06 (Alpine 3.24.4/musl, aarch64, SD845, 5.4 GB, systemd, 7.1.0-rc1) | 부트 이미지 단일점, 노후 배터리 전압 저하 | Alpine 3.25.0(2026-12-03, 커널 7.3)은 메이저 업그레이드로 독립 적용 불가. 3.24.4(2026-11-05)는 보안 수정 포함이나 기기 적용 여부 미확인. pmOS 장치별 DTB/boot 개선 미확인. | 현행 유지 | 실기기 확인됨, 부트/커널 변경 불필요 |
| 2 | Network/always-on | NetworkManager autoconnect, mDNS, systemd 재시작·의존성, nftables | 전원 절전/슬립으로 상시 대기 중단 위험 | 다른 네트워크 스택 교체 근거 미확인. Wi-Fi 재접속·Docker host networking DNS 회귀는 변경 시에만 측정. | 현행 유지 | SSH/HTTP 접속 확인됨, 서비스 정상 |
| 3 | LMS/catalog(TIDAL) | `lmscommunity/lyrionmusicserver:stable` (sha256:a8709ab, 2026-10-24), TIDAL 1.10.0 | TIDAL 검색 순위/빈 응답, TLS 1.3 연결 지연(상류 수정 `ceb85d66`) | LMS stable 최신 `8ef55482`(2026-12-03). TIDAL 1.11.1(2026-12-03)은 9 commits 차이, native DASH Hi-Res·토큰 처리·CD 폴백·메타데이터 변경 포함 → 단순 patch 아님. 분리 검증 필요. | 보류(V06, V07) | 현재 9.1.2 동작 정상, TLS 지연 실측 없음, 이미지 갱신·플러그인 단독 검증 필요 |
| 4 | Playback/Squeezelite/ALSA | 네이티브 ARM64 Squeezelite `cc7ee7c0`(2.0.0-1612), direct ALSA+VISEXPORT | DAC busy-at-startup 크래시 루프(2026-12-03 5회) | 최신 master `b02a9ac`(2026-11-20)는 Windows PortAudio 수정만. `-r 48000` 지정은 DAC 지원 rate·bit-perfect 성격 영향. | 채택(커밋 고정) + 기각(최신 master) | 커밋 고정 채택(`f06b26e`), 최신 master 채택 이득 없음 |
| 5 | USB DAC automation | `pocobox_dac_autoplay.py`, udev/systemd, `dac-autoplay.env` | 연결/분리 경쟁, 반복 핫플러그, PA가 USB 카드 점유 | ALSA `-EBUSY`, PA `module-switch-on-connect` aggressive 가능성. 반복 attach/detach, DAC busy, pause-on-detach, 내장 스피커 오출력 검증 우선. | 현행 유지 / 핫플러그 검증 | PA·JACK 호환 그래프 도입은 라우팅 재구성, 현재 문제 실측 없이 교체 근거 없음 |
| 6 | Mic/speaker routing/PulseAudio | PulseAudio 17, mic·내장 스피커 chime/TTS만 PA, 음악은 direct ALSA | 캡처 장치 정확도, 내장 스피커 격리 | PipeWire 성숙하나 PA·JACK 호환 그래프 도입 필요 → 현재 문제 실측 없이 교체 근거 없음. | 현행 유지 / PipeWire 보류 | 오디오 카드 2개 확인(DAC + F1 내부), 분리 경로 동작 |
| 7 | AEC/DSP(WebRTC AEC3/RNNoise) | `audio_aec.py`(WebRTC AEC3 + VISEXPORT shm), `audio_dsp.py`(21탭 FIR, 바이쿼드, RNNoise), `libpocobox_aec3.so` | 에코 잔여, 음성 왜곡, CPU, **reference 리샘플러 상태 비유지·무음 패딩** | WebRTC APM 약 10ms PCM 프레임 전제, 현행 AEC3 프레임 규약 유지. 44.1→16kHz **상태 유지형 Speex 리샘플러** 위상·버퍼 정렬 개선 가설로 검증 가치. RNNoise 0.2(2024-04-15) 최신, SSE4.1/AVX2 최적화라 ARM 교체 근거 약함. | 현행 유지 / 리샘플러 검증(V05) | 네이티브 재빌드·롤백 필요, API 변경 가능성, 실기기 A/B 필요 |
| 8 | VAD/recording | `continuous_listener.py`(동적 기상 후 바닥, 롤링 레코더), `audio_capture.py` | 클리핑, 엔드포인터 지연, 프루닝 레이스(수정됨) | Silero VAD 6.3(2026-11-23, 같은 파일명·API drop-in) 짧은 pause·종료 지연 개선 발표. 같은 threshold에서 6.2보다 엄격 → 동적 post-wake floor 대체 금지, **shadow 판정**으로 한국어·BGM·잡음 데이터 비교 필요. | 현행 유지 / shadow 검증 | 레이스 수정 채택됨, Silero 추가 게이트로만 검토 |
| 9 | Wake word(Vosk) | `wakeword.py`(Vosk `vosk-model-small-en-us-0.15`, Kaldi 문법, 신뢰도 게이트) | 2026-12-04 측정(참고): TP 5, FN 3, FP 2, TN 20, 재현율 62.5%, 정밀도 71.4%, 모든 FN/FP가 음악 중 발생. 이번 실행 `/health false_wake_rejected_count=0`만 확인. | Vosk API 최신 0.3.50(2024-04-22). 한국어 small 모델 음악·TV·false-wake 비교 자료 **미확인** → 모델 교체 없이 TP/FN/FP/TN 회귀 확보 우선. | 현행 유지 / 한국어 대안 미확인(차단) | 픽스처 부재로 실기기 회귀 차단 |
| 10 | Local STT(SenseVoice/sherpa-onnx) | sherpa-onnx 2.0.3(2026-11-22), SenseVoice-Small INT8 2024-07-17, `STT_LANG=ko`, `cpuset: 4-7` | Qwen3-ASR(이전 실기기 측정): 2.8–3.4초 지연(10–12배 느림), 짧은 클립 빈 결과, 숫자 누락, 언어 오탐. 운영 로그: 120회 median 250.5 ms. | SenseVoice 2025-09-09 모델은 Cantonese fine-tune으로 한국어 인식 저하 → 교체 금지. whisper.cpp 1.9.6도 모델·런타임 교체이므로 POCO F1 비교 없이 채택 안 함. 2024-07-17 HF artifact revision 401로 미확인. | 기각(Qwen3) + 현행 유지(SenseVoice) | SenseVoice 현행 유지, `sherpa-onnx==2.0.3` 정확히 고정 채택(`6c3e663`) |
| 11 | ASR correction/context | `adaptive_learning.py`(스키마 v1, 2회 확인 승인, 상한 200), `aliases.py`(ASR 정규화) | active_rules 0, pending_rules 2, **부분문자열 오적용 위험(`쇼핑`→`쇼팽`이 `쇼핑몰`을 `쇼팽몰`로 변경)** | Kiwi 0.25.0(2026-11-20) fuzzy 교정은 편집거리 기반이나 공식 문서상 분석 속도 2배 이상 느려질 수 있음. 외부 엔진 도입보다 기존 adaptive learner의 부분문자열 오교정·토큰 경계·blind quiz 제외 회귀 먼저 검증. | 현행 유지 / 경계 처리 검증(V04 완료) | 현재 Jamo/적응형 학습 유지, 오프라인 평가 후 검토 |
| 12 | Intent/routing+LLM fallback | `rule_parser.py`(오프라인 규칙 Fast-Path), `cloud_stt_intent.py`(하이브리드 + 클라우드 폴백) | 전체 명령 데이터셋 100%, 명령당 4.2 ms(오프라인 벤치마크) | Gemini 3.1 Flash-Lite stable(2026-05 업데이트) structured outputs/function calling 지원 → JSON Schema 검증 후보. 단 로컬 schema·허용 intent 검증과 **텍스트 전용 fallback** 유지, 클라우드 호출 증가 측정 필요. Qwen2.5-0.5B 모델 교체 안 함. | 현행 유지 / 구조화 출력 검증 | 텍스트 전용 클라우드 페이로드 유지, 로컬 스키마/비즈니스 규칙 가드 유지 |
| 13 | Execution/verification | `executor.py`, `background_verifier.py`, `feedback.py` | 실제 LMS/TIDAL 결과, 드라이런 동일성, verifier mismatch 24h 0건(이전 69건) | `ignored_speech`를 성공 명령으로 재해석해 학습하는 경로 차단(V03 완료). dry-run parity, 중복 실행, timeout, 재시도 검증 필요. | 현행 유지 / verifier 강화(V03 완료) | 실기기 라이브 E2E dry-run 통과, verifier 안전장치 적용됨 |
| 14 | TTS | `tts.py`(edge-tts 7.3.1 + Google TTS + kokoro-en + supertonic-ko), STT 컨테이너 Supertonic-3 KO+EN INT8 | 2026-12-04 격리 측정(참고): ko median 4306 ms, en median 2312 ms, 편차 큼. 이번 실행 TTS A/B 미실시. | edge-tts 7.4.2(2026-11-30)는 connector 재사용 오류 수정이나 **connector 소유·종료 책임 동작 변경** 있고 7.3.1과 29 commits 차이 → 무실측 업그레이드 대상 아님. Supertonic-3 HF revision `3cadd1ee`, last modified 2026-05-18 확인 → 모델 변경 없이 revision 고정 적절. 구형 코드 저장소 archived이나 모델 폐기 아님. | 현행 유지 / edge-tts 보류 | 7.4.2 업그레이드 저위험이나 효과 미검증, 스트리밍은 PCM 경로 변경 필요 |
| 15 | Quiz | `english_quiz.py`(내장 문제은행, LLM 생성 옵션, 이중언어 내레이션) | 문제/정답 정확도, 채점, 세션 상태 | 대체 문제은행 미조사. 현행 문제은행·세션 상태·TTS fallback 유지, `transcribe_blind_audio()`에 기대 정답 전달 안 하는 격리 유지. CEFR 공식 페이지 403으로 내용 미확인. | 현행 유지 | 오프라인 테스트 통과, 퀴즈 비활성, blind 격리 확인 |
| 16 | Display/dashboard(Firefox/kiosk) | Firefox ESR 153.7.0-r0, `pocobox-kiosk-start.sh`(crash 복구 팝업 비활성·자동 재시작), cage | Firefox 153.7.0은 MFSA2026-133(high, 권한 상승·sandbox escape·use-after-free) 미포함. 최신 ESR 153.8.0(2026-11-24) Linux ARM64 build 제공. | **V00 재부팅 원인 규명 전에는 패키지 변경·배포 금지(V08).** 이후 같은 ESR 계열 패치만 적용하고 kiosk 자동 기동, `/display` Now Playing/SSE, `/dashboard`, 터치·회전, Firefox/cage 재시작 루프 검증. 카메라·마이크·telemetry 정책 변경이나 major 버전 업그레이드 포함 안 함. Alpine 3.24.4 저장소에 153.8.0 패키지 없으면 임의 외부 바이너리 교체 안 하고 보류. | 보류(V08) | 보안 패치 가치는 있으나 V00 보호 조항 우선 |
| 17 | Telemetry | `telemetry.py`, `/health` 엔드포인트, 서비스/컨테이너 로그 | p50/p95 오류 신호, 경계 로그/스토리지, 사용자 텍스트 로그 노출 | 외부 관측 스택 도입보다 로컬 p50/p95·오류·재시작 지표 유지. Prometheus 지침처럼 raw 전사·사용자 ID 등 고카디널리티 값을 label에 넣지 않고, bounded label과 단위 명확한 지표만 추가. | 현행 유지 / 저침습 개선 검증 | 프라이버시·진단 가치 균형, 사용자 선택 필요 |
| 18 | Testing/deployment | `tests/`(239 테스트), `scripts/deploy.sh`(Phase 1-4), `voice.env.example`(0600) | 결정론적 오프라인 제품, 재현 가능 배포 | **채택:** `docker compose config -q` + `systemd-analyze verify` 정적 검사 추가(작은 하위호환 CI gate). Compose digest resolution/lock 기능 활용하되 **새 latest digest가 아니라 현재 검증된 digest** 기록. 실제 현행 LMS digest `sha256:a8709ab`(2026-10-24), STT sherpa 2.0.3 확인. | 채택(정적 검사) + 보류(digest 고정) | 재현성 향상, 현재 배포 정상, digest 고정은 별도 검증 필요 |
| 19 | Security/privacy/supply chain | env 파일 0600, nftables 방화벽, 로컬 우선, 텍스트 전용 클라우드 escalation | 로컬 우선 동작, 시크릿/녹음 처리 | 기본 드롭 nftables(SSH/mDNS 의존), 루프백 전용 대시보드 분리. pip hash-checking은 모든 requirement·전이 의존성 exact pin·hash 요구 → **버전 변경 없는 재현성 개선**으로 검토. sherpa checksum, Docker digest, 선택적 artifact attestation 활용하되 새 버전 자동 pull 방식은 채택 안 함. | 현행 유지 / 동일 버전 고정 검증 | 현재 설정으로 실기기 동작 검증됨, 완화 불필요 |

상태는 `adopted`, `rejected`, `deferred`, `blocked`, `keep-current`, `not tested` 중 하나 이상을 사용합니다.

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
|---|---|---|---|---|
| `python3 -m unittest discover -s tests -p "test_*.py" -v` (변경 전) | macOS 26.7.4, Python 3.15.2, 오프라인 | 239 테스트, 1회 | **OK (skipped=3), 8.639초**, 실패 0 | 없음 |
| `python3 tests/run_voice_benchmark.py` (변경 전) | macOS, 오프라인 규칙+별칭 엔진 | 169 명령, 1회 | **169/169 (100.0%), 820.07 ms 총계, 명령당 4.852 ms**, 모든 카테고리 100% | 없음 |
| `POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v` (변경 전) | pocobox, 실기기 dry-run | 3 테스트, 1회 | **3/3 OK, 12.410초** | 없음 |
| STT 컨테이너 로그 집계 (`docker logs --since 24h pocobox-stt`) | pocobox, SenseVoice 운영 로그 | 120회 호출 | **audio mean 2.013s, latency median 250.5 ms, p95 569 ms, min 218 ms, max 684 ms, 오류 라인 0건** | 전사 텍스트는 수집·기록하지 않고 숫자만 집계 |
| `background_verifier` mismatch 집계 (`journalctl -u pocobox-voice --since "24 hours ago"`) | pocobox | 24시간 | **총 0건** (이전 69건 대비 개선) | 신규 관찰 문제(V03) 해결 확인 |
| `run_voice_benchmark.py --live … --live-limit 100` | — | — | **미실시** | 이번 실행에서는 라이브 E2E 3개만 수행 |
| STT/TTS 격리 A/B(5회 반복) | — | — | **미실시** | 채택 후보가 STT/TTS 정확도·지연 변경이 아니므로 생략 |
| 웨이크워드 회귀 | — | — | **미실시(차단)** | `tests/fixtures/audio` 및 wake 클립 부재 |

### 3.2 실기기 버전·자원 스냅샷 (이번 실행에서 확인)

| 구성요소 | 버전/값 | 확인 방법 |
|---|---|---|
| OS | postmarketOS v26.06 / Alpine 3.24.4 (musl), aarch64 | `cat /etc/os-release` |
| 커널 | 7.1.0-rc1-sdm845 | `uname -r` |
| Python | 3.14.10 | `python3 -V` |
| Docker Engine | 29.9.3 | `docker version` |
| sherpa-onnx | 2.0.3 (2026-11-22) | `docker exec pocobox-stt python3 -c "import sherpa_onnx; print(sherpa_onnx.__version__)"` |
| LMS | `lmscommunity/lyrionmusicserver:stable` (sha256:a8709ab, 2026-10-24), TIDAL 1.10.0 | `docker ps`, LMS API |
| Squeezelite | 2.0.0-1612 (upstream `cc7ee7c0` 2026-10-28) | `squeezelite -?` |
| PulseAudio | 17.0 | `pactl --version` |
| edge-tts | 7.3.1 | 호스트 Python 환경 |
| AEC | 활성, VISEXPORT 연결(44.1 kHz), `aec3_enabled=true` | `/health` |
| 메모리 | used 2,939 MiB / avail 1,904 MiB (총 5,546 MiB) | `free -m` |
| 서비스 RSS | voice 342 MB, squeezelite 31.5 MB, dac-autoplay 16.8 MB, pulseaudio 25.2 MB | `systemctl show -p MemoryCurrent` |
| 컨테이너 메모리 | STT 695.5 MiB(12.8%), LMS 166.7 MiB(3.1%) | `docker stats` |
| 디스크/스왑 | `/` 20% 사용, swap 21 MiB 사용, `/tmp` tmpfs 36.7 MiB | `df -h`, `free -m` |
| 온도 | cluster0 43°C, cluster1 44°C, GPU 37/36°C, battery 30°C | `/sys/class/thermal` |
| 서비스 상태 | voice/squeezelite/dac-autoplay/pulseaudio 모두 active, NRestarts=0 | `systemctl show` |
| 오류 로그 | 최근 24시간 `journalctl -p err` = "No entries", STT 컨테이너 ERROR/Traceback 0건 | journalctl/docker logs |

### 3.3 기존 문제와 실험 회귀의 구분

- 기존 실패: 없음(오프라인 제품 전항 통과).
- 이번 실행에서 관찰한 기존 문제(채택 변경과 무관): 24시간 `Local SenseVoice STT unavailable` 11건(Dec 6 08/10/11시, 연결 타임아웃 계열), `cloud_http_retry` 2건, 기타 WARNING 35건(분류되지 않음). `background_verifier` mismatch 0건(이전 69건 대비 개선).
- 이전 실행에서 이미 수정·채택한 항목(이번엔 재채택 없음): 롤링 레코더 프루닝 레이스(2026-12-04), HTTP 클라이언트 단절 트레이스백 억제(2026-12-05), verifier 양쪽 실패 WARNING→DEBUG(2026-12-05), YouTube 컨트롤 복구(2026-12-05), ASR 교정 `ignored_speech` 학습 차단(V03, 2026-12-06), 한국어 부분문자열 오교정 방지(V04, 2026-12-06).
- 측정을 제한한 누락 데이터/장비/권한: 웨이크워드 회귀 픽스처 부재, QNN HTP 런타임 부재, **V00 재부팅 원인 미규명으로 전체 배포 생략**.

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일 2026-12-07) | 상태 |
|---|---|---|---|---|---|---|
| A01 | Testing/deployment | `docker compose config -q` + `systemd-analyze verify` 정적 검사 | 잘못된 Compose/unit을 설치·재시작 전에 거부 | 8줄 추가, 런타임 변경 없음, 위험 없음 | Docker Compose `config -q` 문서, systemd-analyze `verify` 문서 | **adopted** |
| R01 | Playback/Squeezelite | 최신 master `b02a9ac`(2026-11-20) | Windows PortAudio 스레드 핸들 수정 | ARM64 ALSA+VISEXPORT 경로에 채택 이득 없음 | Squeezelite commits | **rejected** |
| V00 | Hardware/OS | 기기 재부팅 루프 원인 규명 | 세 번째 배포 직후 `up 0 min` 반복 재부팅 관찰 | 전원/배터리·커널·watchdog·서비스 중 원인 불명 | `journalctl --list-boots` 50~70초 간격 재부팅, 이전 부팅 ADSP/AFE 오류 | **blocked(원인 미규명)** |
| V05 | AEC/DSP | VISEXPORT reference 리샘플러 상태 유지형 도입 | 44.1k→16k 비정수 비율에서 위상/나머지 보존, 무음 패딩 제거 | capture FIR과 동일 품질, AEC3 10ms 프레임 규약 유지 | `audio_aec.py:57-109,207-232`, WebRTC APM delay 문서 | **deferred** |
| V06 | LMS/catalog | TIDAL 플러그인 1.10.0 → 1.11.1 단독 검증 | native DASH Hi-Res, 토큰 처리·CD 폴백·메타데이터 수정 | LMS 이미지 갱신과 분리 실험, DASH 미지원 시 폴백 확인 | [릴리스](https://github.com/michaelherger/lms-plugin-tidal/releases/tag/1.11.1), [비교](https://github.com/michaelherger/lms-plugin-tidal/compare/1.10.0...1.11.1) | **deferred** |
| V07 | LMS/catalog | LMS `stable` 이미지 다이제스트 갱신 A/B | TLS 1.3 연결 지연 수정 `ceb85d66` 포함 | 현재 다이제스트 보존해 롤백 가능, V06과 분리 실험 | [수정 커밋](https://github.com/LMS-Community/slimserver/commit/ceb85d6622dcbf115de37d8fbd5c5e4663953fe2), [공식 이미지](https://hub.docker.com/r/lmscommunity/lyrionmusicserver) | **deferred** |
| V08 | Display/dashboard | Firefox ESR 153.7.0 → 153.8.0 보안 패치 | high 등급 권한 상승·sandbox escape·use-after-free 수정 | V00 규명 전 배포 금지, Alpine 3.24.4 저장소 패키지 여부 미확인 | [Firefox 153.8.0](https://www.firefox.com/en-US/firefox/153.8.0/releasenotes/), [MFSA2026-133](https://www.mozilla.org/security/advisories/mfsa2026-133/) | **deferred** |
| D01 | VAD | Silero VAD 6.3 shadow 검증 | 짧은 pause·종료 지연 개선 | 같은 threshold에서 6.2보다 엄격 → 동적 post-wake floor 대체 금지, shadow 판정 필요 | [Silero 6.3](https://github.com/snakers4/silero-vad/releases/tag/v6.3) | **deferred** |
| D02 | Wake word | 한국어 Vosk `vosk-model-small-ko-0.22` 비교 | 한국어 웨이크워드 직접 인식 | 픽스처 부재로 실기기 회귀 차단, 음악·TV·false-wake 비교 자료 미확인 | [Vosk models](https://alphacephei.com/vosk/models) | **blocked** |
| D03 | TTS | edge-tts 7.3.1 → 7.4.2 A/B | connector 재사용·재시도·`IncompleteAudio` 수정 | 29 commits 차이, connector 소유·종료 책임 동작 변경 → 무실측 업그레이드 대상 아님 | [edge-tts 7.4.2](https://github.com/rany2/edge-tts/releases/tag/7.4.2) | **deferred** |
| D04 | Intent/routing | Gemini 3.1 Flash-Lite structured outputs | JSON Schema 검증으로 클라우드 폴백 신뢰성 향상 | 로컬 schema·허용 intent 검증과 텍스트 전용 fallback 유지, 클라우드 호출 증가 측정 필요 | [Gemini structured outputs](https://aistudio.google.com/docs/structured-output) | **deferred** |
| D05 | Mic/speaker routing | PipeWire 마이그레이션 | PA·JACK 호환 그래프로 라우팅 통합 | 현재 문제 실측 없이 교체 근거 없음, 대규모 재작성 | [PipeWire](https://pipewire.org/) | **keep-current** |
| D06 | Hardware/OS | Alpine 3.24.4 → 3.25.0 메이저 업그레이드 | 커널 7.3, 최신 보안 패키지 | 메이저 업그레이드로 독립 적용 불가, 부트 이미지 단일점 위험 | [Alpine 3.25.0](https://alpinelinux.org/posts/alpine-3.25.0-released/) | **keep-current** |
| D07 | Security/privacy | pip hash-checking·Docker digest 고정 | 버전 변경 없는 재현성 개선 | 모든 requirement·전이 의존성 exact pin·hash 요구, sherpa checksum·Docker digest·artifact attestation 활용 | [pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/) | **deferred** |

## 5. 실험 상세 (채택된 A01)

### A01 — 배포 전 정적 구성 검사

- **가설:** Staged LMS/STT Compose 파일과 PocoBox systemd unit을 설치·재시작 전에 검증하면 잘못된 배포 입력을 조기에 거부할 수 있다.
- **변경 변수 하나:** `scripts/deploy.sh`에 8줄 정적 검사 추가(두 Compose `config -q`, 9개 unit `systemd-analyze verify`).
- **Control / Candidate:** 검사 없음(기존) vs 검사 있음(후보).
- **1차 지표 및 사전 채택 임계치:** 의도적으로 잘못된 Compose 파일 2개와 unit 파일 1개에 대해 세 검사 모두 rc=1로 거부(임계치: 3/3 거부). 정상 파일에 대해서는 rc=0 통과.
- **Guardrail 및 허용 회귀 상한:** 기존 오프라인 239건 OK 유지, 의도 벤치마크 169/169 유지, 라이브 E2E 3/3 유지, 배포 스크립트 `bash -n` 통과.
- **데이터/환경/워밍업/반복 횟수:** 실기기 임시 디렉터리에서 1회 실행(정상/비정상 각각 1회).
- **정확한 실행 명령:** `docker compose -f /tmp/.../docker-compose.yml config -q`, `systemd-analyze verify /tmp/.../pocobox-*.service /tmp/.../pocobox-daily-quiz.timer`.
- **롤백 방법:** `git revert 407eb13` 후 `./scripts/deploy.sh pocobox` 재배포.

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
|---|---:|---:|---:|---|---|
| 정상 Compose LMS rc | 0 | 0 | 0 | rc=0 통과 | 통과 |
| 정상 Compose STT rc | 0 | 0 | 0 | rc=0 통과 | 통과 |
| 정상 unit 9개 rc | 0 | 0 | 0 | rc=0 통과 | 통과 |
| 비정상 Compose LMS rc | (검사 없음) | 1 | - | rc≠0 거부 | 통과 |
| 비정상 Compose STT rc | (검사 없음) | 1 | - | rc≠0 거부 | 통과 |
| 비정상 unit rc | (검사 없음) | 1 | - | rc≠0 거부 | 통과 |
| 오프라인 테스트 | 239 OK | 239 OK | 0 | 239 OK 유지 | 통과 |
| 의도 벤치마크 | 169/169 | 169/169 | 0 | 100% 유지 | 통과 |
| 라이브 E2E | 3/3 | 3/3 | 0 | 3/3 유지 | 통과 |

- **원시 결과/분포/카테고리별 실패:** 없음(모든 검사 통과, 회귀 없음).
- **소음 및 재현성:** 단일 실행이지만 결정론적 정적 분석이므로 재현성 100%.
- **결정:** **채택** — 실측 개선, 모든 가드레일 통과, 운영 위험 없음.
- **근거:** 3/3 비정상 입력 거부 확인, 정상 입력 통과, 기존 테스트·벤치마크·라이브 검증 모두 유지.

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 결과 | 커밋 | Push/배포 | 롤백 |
|---|---|---|---|---|---|---|
| `scripts/deploy.sh`: 정적 구성 검사 추가 | 비정상 Compose/unit 3/3 거부, 정상 통과 | 기존 회귀 테스트로 커버(신규 테스트 불필요) | 239 OK(skip 3), 169/169, 라이브 E2E 3/3 | `407eb13` | Push 완료, **전체 배포 생략(V00 보호)** | `git revert 407eb13` |

- 채택 후 실기기 건강 상태와 로그: 배포 미수행으로 변경 전과 동일(`ok:true`, 모든 서비스 active, STT/LMS 정상, 메모리 available 1,904 MB, 오류 0건).
- 남은 회귀 또는 운영 위험: 없음(런타임 코드 변경 없음).
- 채택 후 실패 시 복구한 내용: 해당 없음(검증 모두 통과).

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
|---|---|---|---|---|---|
| R01 | 기각 | Squeezelite 최신 master는 Windows PortAudio 수정만 포함, ARM64 ALSA+VISEXPORT 경로에 채택 이득 없음 | 없음 | — | — |
| V00 | 차단(보류) | 재부팅 루프 원인 미규명(전원/배터리·커널·watchdog·서비스 중) | 기기 안정화, 배포 재개 | 이전 부팅 `journalctl -b -1 -p err`, `journalctl -k -b -1`, `systemctl --failed`, 전원/배터리 상태 수집 | 기기 접속 안정화, 부팅 직후부터 서비스 관찰 |
| V05 | 보류 | 44.1kHz VISEXPORT 기준 계측·음악 재생 중 AEC3 잔여 에코·웨이크 TP/FP·CPU/RSS A/B 미측정 | AEC3 잔여 에코 감소, 웨이크 실패 감소 | `zero-padding frames / dropped remainder / FIFO underrun` 카운터, reference 연속성 지표 추가 후 상태 유지형 decimator 도입 A/B | 실기기 연결, 음악 재생 중 측정 환경 |
| V06 | 보류 | 기기 인증 유지·검색·CD 재생/seek·DASH 폴백·direct ALSA 비교 불가, V00 배포 금지 | TIDAL native DASH·토큰 처리·메타데이터 개선 | 플러그인 단독 변경 후 인증·검색·재생·seek·CD 폴백·ALSA 연결 기준 버전과 비교 | V00 해결 후 실기기 접근 가능 |
| V07 | 보류 | 실기기 현재 이미지 기준선·회귀 비교 수집 불가, V00 배포 금지 | TLS 1.3 연결 지연 개선 | 현재 다이제스트 보존 후 stable 최신 이미지로 A/B(TIDAL 검색·재생 시작·인증·Squeezelite 연결) | V00 해결 후 실기기 접근 가능 |
| V08 | 보류 | V00 재부팅 원인 규명 전 배포 금지, Alpine 3.24.4 저장소 153.8.0 패키지 여부 미확인 | high 등급 보안 취약점 수정 | 같은 ESR 계열 패치 적용 후 kiosk 자동 기동·`/display`·`/dashboard`·터치·회전·Firefox/cage 재시작 루프 검증 | V00 해결, Alpine 저장소 패키지 확인 |
| D01 | 보류 | Silero 6.3 shadow 판정 데이터 미수집 | 짧은 pause·종료 지연 개선 | 동적 post-wake floor 대체 금지, shadow 모드로 한국어·BGM·잡음 데이터 비교 | 실기기 데이터 수집 파이프라인 |
| D02 | 차단 | 한국어 Vosk 대조 성능 측정 픽스처 부재 | 한국어 웨이크워드 직접 인식 | `tests/fixtures/wake_regression` 클립 수집 후 TP/FN/FP/TN 회귀 | 픽스처 확보 |
| D03 | 보류 | edge-tts 7.4.2 무실측 업그레이드 대상 아님(29 commits, 동작 변경) | connector 재사용·재시도 개선 | 격리 A/B(5회 반복) 후 채택 여부 결정 | 실기기 TTS A/B 환경 |
| D04 | 보류 | 구조화 출력 검증 미실시, 클라우드 호출 증가 미측정 | 클라우드 폴백 신뢰성 향상 | 로컬 schema·허용 intent 검증 유지하며 JSON Schema A/B | 실기기 클라우드 호출 측정 |
| D07 | 보류 | pip hash-checking·Docker digest 고정 미구현 | 버전 변경 없는 재현성 개선 | 모든 requirement·전이 의존성 exact pin·hash, sherpa checksum·Docker digest 기록 | CI 파이프라인 확장 |

- **기각:** 측정 결과와 채택하지 않은 이유를 남깁니다.
- **보류:** 유망하지만 증거가 부족한 경우 다음 측정을 구체화합니다.
- **차단:** 장비/권한/데이터 등 정확한 전제조건을 적습니다.
- **현행 유지:** 조사했으나 변경 이득이 없는 이유를 적습니다.

## 8. 재현 방법과 증거

```sh
# 1. 오프라인 회귀 테스트
python3 -m unittest discover -s tests -p "test_*.py" -v

# 2. 오프라인 의도 벤치마크
python3 tests/run_voice_benchmark.py

# 3. 실기기 라이브 E2E (dry-run)
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v

# 4. 정적 구성 검사 동작 확인 (정상)
ssh pocobox 'docker compose -f /srv/pocobox/lms/docker-compose.yml config -q && echo lms_ok'
ssh pocobox 'docker compose -f /srv/pocobox/stt/docker-compose.yml config -q && echo stt_ok'
ssh pocobox 'systemd-analyze verify /etc/systemd/system/pocobox-*.service /etc/systemd/system/pocobox-daily-quiz.timer && echo systemd_ok'

# 5. 정적 구성 검사 동작 확인 (비정상 - 임시 디렉터리에서)
#   의도적으로 잘못된 Compose/unit 파일을 스테이징한 뒤 위 4번 명령 실행 → 모두 rc=1 확인

# 6. 헬스 체크
curl -s http://pocobox.local:8765/health | python3 -m json.tool
```

- 원시 로그/리포트의 지속 가능한 위치: `/tmp/pocobox-baseline-*.log`, `/tmp/pocobox-candidate-*.log` (임시, 재부팅 시 소멸). 주요 수치는 본 리포트에 요약.
- 임시 파일 및 실험 코드 정리 여부: 완료(임시 디렉터리 제거, 실험 브랜치 없음).
- 시크릿·개인 음성·민감 로그 미포함 확인: `/health` 출력에서 `voice.env` 값 미노출, `journalctl` 전사 텍스트 미수집, STT 로그에서 latency 숫자만 집계.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
|---|---|---|---|---|
| Alpine 3.24.4/3.25.0 릴리스 | <https://alpinelinux.org/releases/> | 3.24.4(2026-11-05), 3.25.0(2026-12-03) | 2026-12-07 | 메이저/마이너 버전, 보안 수정, 커널 버전 |
| NetworkManager 설정 | <https://networkmanager.dev/docs/api/latest/nm-settings-nmcli.html> | latest | 2026-12-07 | autoconnect, mDNS, Wi-Fi 절전 |
| systemd.service 문서 | <https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html> | latest | 2026-12-07 | Restart, 의존성, watchdog |
| TIDAL plugin 1.11.1 | <https://github.com/michaelherger/lms-plugin-tidal/releases/tag/1.11.1> | 1.11.1(2026-12-03) | 2026-12-07 | 9 commits 차이, native DASH·토큰·CD 폴백·메타데이터 |
| TIDAL 1.10.0…1.11.1 비교 | <https://github.com/michaelherger/lms-plugin-tidal/compare/1.10.0...1.11.1> | 9 commits | 2026-12-07 | 변경 파일·범위 확인 |
| LMS public/9.1 최신 | <https://github.com/LMS-Community/slimserver/commit/8ef55482b1cbd586ffd672130ab1b722c4fd43db> | 2026-12-03 | 2026-12-07 | TLS 1.3 지연 수정 `ceb85d66` 포함 |
| Squeezelite commits | <https://github.com/ralph-irving/squeezelite/commits/master> | master `b02a9ac`(2026-11-20) | 2026-12-07 | Windows PortAudio 수정만 |
| Squeezelite man page | <https://ralph-irving.github.io/squeezelite.html> | 2025-10-10 | 2026-12-07 | 옵션·VISEXPORT 문서 |
| ALSA PCM 인터페이스 | <https://www.alsa-project.org/alsa-doc/alsa-lib/pcm.html> | latest | 2026-12-07 | `-EBUSY`, XRUN, non-blocked open |
| PulseAudio Modules | <https://www.freedesktop.org/wiki/Software/PulseAudio/Documentation/User/Modules/> | latest | 2026-12-07 | udev detect, rescue streams, switch-on-connect |
| PulseAudio 17.0 릴리스 | <https://www.freedesktop.org/wiki/Software/PulseAudio/Notes/17.0/> | 17.0 | 2026-12-07 | 변경 사항 요약 |
| PipeWire 개요 | <https://pipewire.org/> | latest | 2026-12-07 | 아키텍처, PA/JACK 호환 |
| WebRTC APM delay | <https://webrtc.googlesource.com/src/+/refs/heads/main/api/audio/audio_processing.h> | main `9202a318` | 2026-12-07 | 10ms 프레임, reverse render, capture delay |
| Speex 리샘플러 | <https://www.speex.org/docs/manual/speex-manual/node7.html> | 1.2beta2 | 2026-12-07 | 상태 유지 API |
| RNNoise 0.2 | <https://github.com/xiph/rnnoise/releases/tag/v0.2> | 0.2(2024-04-15) | 2026-12-07 | 최신 릴리스, SSE4.1/AVX2 최적화 |
| Silero VAD 6.3 | <https://github.com/snakers4/silero-vad/releases/tag/v6.3> | 6.3(2026-11-23) | 2026-12-07 | 같은 파일명·API drop-in, pause/종료 지연 개선 |
| Vosk models | <https://alphacephei.com/vosk/models> | small en-us 0.15 | 2026-12-07 | 모델 목록, 한국어 small 0.22 |
| Vosk API 0.3.50 | <https://github.com/alphacep/vosk-api/releases/tag/v0.3.50> | 0.3.50(2024-04-22) | 2026-12-07 | 최신 릴리스 |
| sherpa-onnx 2.0.3 | <https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3> | 2.0.3(2026-11-22) | 2026-12-07 | 최신 안정 릴리스, checksum.txt 2026-12-07 갱신 |
| sherpa-onnx checksum | <https://github.com/k2-fsa/sherpa-onnx/releases/download/v2.0.3/checksum.txt> | 2026-12-07 | 2026-12-07 | native binary 무결성 검증용 |
| whisper.cpp 1.9.6 | <https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.6> | 1.9.6(2026-11-23) | 2026-12-07 | 비자회귀 모델, 더 느림 |
| SenseVoice 2025-09-09 | <https://huggingface.co/api/models/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09> | 2025-09-09 | 2026-12-07 | Cantonese fine-tune, 한국어 저하 확인 |
| Kiwi 0.25.0 | <https://github.com/bab2min/Kiwi/releases/tag/v0.25.0> | 0.25.0(2026-11-20) | 2026-12-07 | fuzzy 교정, 성능 주의(2× 느림) |
| Gemini 3.1 Flash-Lite | <https://aistudio.google.com/docs/models/gemini-3.1-flash-lite> | stable(2026-05 업데이트) | 2026-12-07 | structured outputs, function calling |
| Gemini structured outputs | <https://aistudio.google.com/docs/structured-output> | latest | 2026-12-07 | JSON Schema 검증 방법 |
| Qwen2.5-0.5B-Instruct | <https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct> | 2024-09 | 2026-12-07 | 모델 카드, 크기·성능 |
| Lyrion CLI reference | <https://lyrion.org/reference/cli/introduction/> | 2024-04 migration | 2026-12-07 | LMS 9.1 변경 포함 |
| edge-tts 7.4.2 | <https://github.com/rany2/edge-tts/releases/tag/7.4.2> | 7.4.2(2026-11-30) | 2026-12-07 | connector 재사용·재시도·IncompleteAudio |
| edge-tts 7.3.1…7.4.2 비교 | <https://github.com/rany2/edge-tts/compare/7.3.1...7.4.2> | 29 commits | 2026-12-07 | 변경 범위·위험도 |
| Supertonic-3 metadata | <https://huggingface.co/api/models/Supertone/supertonic-3> | revision `3cadd1ee`, 2026-05-18 | 2026-12-07 | 모델 revision·last modified |
| Supertonic-3 model card | <https://huggingface.co/Supertone/supertonic-3> | latest | 2026-12-07 | TTS 품질·언어 지원 |
| Archived code repo | <https://github.com/supertone-oss-archive/supertonic> | archived | 2026-12-07 | 코드 저장소 상태, 모델 폐기 아님 |
| CEFR 공식 페이지 | <https://www.coe.int/en/web/common-european-framework-reference-languages> | — | 2026-12-07 | 403, 내용 미확인 |
| Firefox versions JSON | <https://product-details.mozilla.org/1.0/firefox_versions.json> | `FIREFOX_ESR=153.8.0esr` | 2026-12-07 | 최신 ESR 버전 확인 |
| Firefox ESR 153.8.0 | <https://www.firefox.com/en-US/firefox/153.8.0/releasenotes/> | 153.8.0(2026-11-24) | 2026-12-07 | Linux ARM64 build 제공 |
| MFSA2026-133 | <https://www.mozilla.org/security/advisories/mfsa2026-133/> | high | 2026-12-07 | 권한 상승·sandbox escape·use-after-free |
| Firefox admin policies | <https://firefox-admin-docs.mozilla.org/reference/policies/> | latest | 2026-12-07 | 카메라/마이크/telemetry 차단 정책 |
| Prometheus naming | <https://prometheus.io/docs/practices/naming/> | latest | 2026-12-07 | 고카디널리티 label 경고 |
| Docker Compose config -q | <https://docs.docker.com/reference/cli/docker/compose/config/> | latest | 2026-12-07 | 정적 검증, digest resolve/lock |
| systemd-analyze verify | <https://www.freedesktop.org/software/systemd/man/latest/systemd-analyze.html> | latest | 2026-12-07 | unit 파일 정적 검증 |
| Docker image digest 불변성 | <https://docs.docker.com/dhi/explore/security-concepts/digests/> | latest | 2026-12-07 | digest 기반 재현성 |
| pip secure installs | <https://pip.pypa.io/en/stable/topics/secure-installs/> | v26.3 | 2026-12-07 | hash-checking, exact pins |
| GitHub Artifact Attestations | <https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations> | latest | 2026-12-07 | `actions/attest@v4` 사용법 |

**미검증 사항:** SenseVoice 2024-07-17 artifact revision, 한국어 Vosk 대조 성능, Silero·AEC·TIDAL·edge-tts의 POCO F1 실측 효과는 이번 조사에서 확인하지 못했습니다. 실기기 Alpine 3.24.4, Firefox ESR 153.7.0-r0, LMS 이미지 digest `sha256:a8709ab…`는 확인했습니다.

---

## 한국어 요약

**이번 실행에서 채택한 개선:** 배포 스크립트에 `docker compose config -q`(LMS/STT)와 `systemd-analyze verify`(9개 PocoBox service/timer) 정적 검사를 추가해 잘못된 배포 입력을 설치·재시작 전에 거부. 의도적 비정상 입력 3종 모두 rc=1로 거부 확인, 정상 입력 통과, 전체 회귀 테스트(239건)·의도 벤치마크(169/169)·라이브 E2E(3/3) 모두 유지. 커밋 `407eb13` 푸시 완료.

**배포 생략 사유:** 기존 TODO V00(기기 재부팅 루프 원인 미규명) 보호 조항이 유효하여 전체 배포는 수행하지 않음. 실기기는 16시간 57분 안정 가동 중, failed unit 0건, 이전 부팅은 ADSP/AFE 오류와 Wi-Fi 키 제거 실패 기록 후 정상 셧다운.

**주요 지표(실기기 측정 완료):** STT 24시간 120회 median 250.5 ms / p95 569 ms / 오류 0건, `background_verifier` mismatch 0건(이전 69건 대비 개선), 메모리 available 1,904 MB, CPU cluster 43/44°C, 모든 서비스 active·NRestarts=0.

**남은 최우선 기회(기존 TODO 유지 + 신규 V08):**
- V00: 기기 재부팅 루프 원인 규명(최우선)
- V05: VISEXPORT AEC reference 리샘플러 상태 유지형 도입 A/B
- V06: TIDAL 플러그인 1.11.1 단독 검증
- V07: LMS stable 이미지 다이제스트 갱신 A/B
- V08: Firefox ESR 153.8.0 보안 패치(Alpine 3.24.4 패키지 확인 후, V00 해결 후)

**적용하지 않은 제안과 이유:** Squeezelite 최신 master(ARM64 ALSA 경로 무관), Qwen3-ASR/whisper.cpp(이전 실기기 측정에서 지연·정확도 저하), edge-tts 7.4.2(29 commits 동작 변경·무실측), Silero VAD 6.3(동적 VAD 대체 금지·shadow 검증 필요), 한국어 Vosk(픽스처 부재), PipeWire/Alpine 3.25 메이저 업그레이드(대규모 재작성·단일 부트 이미지 위험), pip hash-checking·Docker digest 고정(별도 CI 파이프라인 필요).

**리포트 파일:** `docs/reports/pipeline-research-2026-12-07.md`