# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-11

## 1. 요약

- **범위:** 전체 음성·오디오 파이프라인(19개 영역). 재생을 바꾸는 음원/핫플러그 실험은 수행하지 않음.
- **기준:** `c69d9f8a823815398611929fbb7d175c9ad3fc8a` (`agents/pocobox-daily-automation-setup`, `origin/main`과 동일), 작업 트리 clean.
- **환경:** 로컬 macOS 26.7.4 / Python 3.15.2. 실기기 Alpine 3.24.4, kernel `7.1.0-rc1-sdm845`, Python 3.14.10, PulseAudio 17.0, sherpa-onnx 2.0.4, SenseVoice INT8 2024-07-17.
- **검증 범위:** 오프라인 전체 테스트, 오프라인/라이브 dry-run 의도 벤치마크, 라이브 E2E, `/health`·`/ready`, PulseAudio/오디오 상태, 24시간 STT 지연 분포. 배포는 런타임 변경이 없어 생략.
- **결과:** 채택 0건, 기각 0건, 보류 3건, 차단 2건, 현행 유지 14건, 미검증 0건.
- **핵심 결론:**
  1. **LMS 9.2.0 이미지 신규 발행**(2026-12-11 02:50 UTC, `sha256:a8176c35…`, arm64 `sha256:77ec2050…`) — CUESHEET 로그 폭탄 수정(`aa5e0b66`, 2026-12-10 21:36Z)이 포함됐을 가능성이 높으나 `stable` 태그는 여전히 9.1.2-stable(`sha256:260891cf…`, 12-04)이고 사용자 결정이 “stable만 사용”이므로 채택 보류.
  2. **Alpine `dbus` 1.16.6-r0 보안 업그레이드**(CVE-2026-143951/143952, 2026-12-10 02:40Z)가 v3.24 main에 존재하나, 기기는 postmarketOS systemd 저장소 핀(`99991.16.2-r1`) 때문에 적용되지 않음. 저장소 우선순위 변경은 systemd/mDNS/greetd/PulseAudio 호환성 리스크가 있어 TODO로 등록.
  3. **sherpa-onnx master**에 **FireRedVAD export**(PR #4467, 12-10 09:53Z)와 **Supertonic duration 안전 가드**(PR #4258, 12-10 02:21Z)가 머지됐으나 PyPI 2.0.4(12-09)에는 미포함. 다음 릴리스 대기 TODO 등록.
  4. **Firefox ESR 153.9** 고위험 MFSA 수정(2026-12-10 edge 반영)은 v3.24/v3.25 stable에 백포트 없음 → 기존 D10 차단 유지.
  5. **Gemini 4 계열 / Transcribe 1 / Transcribe Live 1** 공개 — 로컬 우선·텍스트 전용 폴백·비용/프라이버시 제약과 충돌해 기각.
  6. **Kiwipiepy 0.25.1**은 yank 해제(2026-11-20)됐으나 Alpine musl 휠 부재로 소스 빌드 필요 → 기존 V15 보충, 신규 TODO 아님.
- **남은 최우선 기회:** ① `dbus` 보안 패치 안전 마이그레이션 검증, ② LMS `stable` 승격 시 9.2.0 채택, ③ sherpa-onnx 다음 릴리스 Supertonic 가드/FireRedVAD paired A/B.

> 표기: `측정 완료`, `미검증`, `실기기 검증 필요`. 실행하지 않은 실험은 성공으로 세지 않는다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
|---|---|---|---|---|---|
| Hardware/OS/boot/kernel | Alpine 3.24.4, kernel `7.1.0-rc1-sdm845`, uptime 4d16h | 클러스터 44.6°C, battery 32.5°C, 부하 1.14/2.33/3.68 정상 | postmarketOS 기기 문서에서 generic SDM845 포트 특성 재확인 | keep-current | 커널/DTB 이동은 검증된 롤백 없이 적용 불가 |
| Network/always-on | NetworkManager no-powersave, mDNS·SSH 정상 | 새 연결 오류 없음 | Alpine 3.24 유지선 확인 | keep-current | 안정성 회귀 가능성 대비 이득 미확인 |
| LMS/catalog | `stable@sha256:260891cf…` (9.1.2-stable, 12-04 빌드) | 24h 오류 0, 로그 폭탄 흔적 없음 | **9.2.0 이미지 신규 발행**(12-11 02:50Z, `sha256:a8176c35…`), CUESHEET 수정 포함 가능성 높음 | deferred | stable 승격 전까지 핀 유지(사용자 stable-only 결정) |
| Playback/Squeezelite | Squeezelite 1612, direct ALSA `hw:CARD=DAC` | 새 underrun 없음 | upstream 1613은 Windows PortAudio 전용 | keep-current | aarch64 재생 경로에 불필요한 변경 |
| USB DAC automation | card0 USB DAC, autoplay active NRestarts 0 | 새 핫플러그 결함 없음 | 실제 탈착 실험 미수행 | keep-current + not tested | 재생을 바꾸는 탈착 시험은 이번 범위에서 제외 |
| Mic/speaker routing | PulseAudio 17.0, mic RUNNING, speaker sinks SUSPENDED | **postmarketOS dbus 핀으로 Alpine 1.16.6 보안 패치 미적용** | 공식 v3.24 main `dbus 1.16.6-r0` 존재, 저장소 우선순위 변경 필요 | deferred → **TODO D12** | systemd/mDNS/greetd/PA 호환성 검증 전 변경 금지 |
| AEC/DSP | AEC3 150ms, VISEXPORT 44.1kHz, RNNoise | 오늘 무음이라 reduction 0.0dB, FIFO 오류 0 | webrtc-audio-processing 2.1은 API breaking | keep-current | 2.x 전환은 대규모 네이티브 변경이며 이득 미측정 |
| VAD/recording | dynamic post-duck floor, rolling 20×30s/10분 | ambient 52–55, clip 0 | Silero 6.3, TEN 1.0-ONNX는 전일 실측에서 기각/보류 | keep-current | 기존 회귀 증거를 뒤집을 새 근거 없음 |
| Wake word | Vosk 0.3.50 + 한국어 문법 | 오늘 wake 이벤트 0 | 공식 최신 release 동일 | keep-current | 새 후보 없음 |
| Local STT | SenseVoice 2024-07-17 INT8, sherpa-onnx 2.0.4 | 24h `/transcribe` 2966건, p50 220ms p95 421ms, 오류 0 | sherpa master FireRedVAD/Supertonic 가드 미출시 | keep-current + **TODO V22** | 다음 릴리스 포함 시 paired A/B 검증 |
| ASR correction | Jamo + confirmed learner, pending 2 | 새 결함 없음 | Kiwi 0.25.1 yank 해제, musl 휠 부재 | blocked (기존 V15 보충) | 빌드·버전 문제 해결 전 미적용 |
| Intent/routing | rule 169/169, 4.087ms/cmd | cloud 호출 0 | Gemini 4/Transcribe 1/Live 1 공개 | keep-current | 로컬 우선·텍스트 전용 fallback 제약과 충돌 |
| Execution/verification | LMS 연결, dry-run 100/100, E2E 3/3 | 새 결함 없음 | — | keep-current | 추가 변경 근거 없음 |
| TTS/feedback | edge-tts 7.3.1 + local Supertonic | 새 실패 없음 | sherpa master Supertonic 가드 미출시 | keep-current + **TODO V22** | 동일 릴리스로 평가 |
| Quiz | blind STT 격리 유지 | 새 결함 없음 | — | keep-current | blind 경로 변경 금지 |
| Display/dashboard | Firefox ESR 153.8, cage 0.3.0, kiosk 정상 | 새 결함 없음 | Firefox 153.9는 Alpine v3.24/v3.25 stable에 부재 | blocked (기존 D10) | 공식 패키지 배포 후만 업데이트 |
| Telemetry/diagnostics | `/health`, rolling JSONL, 24h STT 오류 0 | 404/502 31건(YouTube/display), timeout 5, clip 25 | — | keep-current | 관찰 경로 변경 불필요 |
| Testing/deploy | 302건 OK(skip 3), compileall 게이트 | deploy에 client.conf.d 설치가 없었음 | autospawn 차단 이미 반영(`634a83d`) | keep-current | 추가 변경 근거 없음 |
| Security/privacy/supply chain | local-first, text-only cloud, rolling 0600 | **dbus CVE 미적용**, Firefox MFSA 미해소 | Alpine dbus 1.16.6-r0, Firefox 153.9 edge만 | deferred/blocked | 상기 TODO·차단 참조 |

상태는 `adopted`, `rejected`, `deferred`, `blocked`, `keep-current`, `not tested` 중 하나 이상을 사용합니다.

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 비고 |
|---|---|---:|---|---|
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | 변경 전 | 302 | 12.830s, OK (skip 3) | 기준 통과 |
| `python3 tests/run_voice_benchmark.py` | 변경 전 | 169 | 169/169, 690.71ms, 4.087ms/cmd | rule parser 변동 없음 |
| `python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100` | 실기기 dry-run | 100 | 100/100 (100.0%) | 회귀 없음 |
| `POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v` | 실기기 E2E | 3 | 3/3, 8.126s | 통과 |
| `curl /health`, `curl /ready` | 실기기 | 1 | `ok:true`, UI 226, ready 200 | STT/LMS 정상 |
| 서비스/컨테이너/자원 | 실기기 | 1 | voice 246.2MiB, LMS 261.3MiB, STT 702.7MiB, failed unit 0 | 정상 |
| STT 24시간 지연 | 실기기 | 2966 | min=104 p50=220 p95=421 max=1422 mean=248.0ms, 오류 0 | 측정 완료 |
| HTTP 상태 분포 | 실기기 24h | 27498 | 200:27498, 206:76, 404:23, 502:8 | YouTube/display 404/502는 기존 이슈 |
| 타임아웃/클립 | 실기기 24h | — | timeout 5, clip 25 | traceback 0 |

### 3.2 기존 문제와 실험 회귀의 구분

- **기존 문제:** ① postmarketOS dbus 핀으로 Alpine 1.16.6 보안 패치 미적용, ② Firefox ESR 153.8에서 MFSA 2026-116~121 미해소, ③ YouTube/display 404/502 일부 지속(이전 작업에서 부분 완화됨).
- **재현 여부:** dbus 버전 차이·Firefox 버전·HTTP 로그로 확인. STT/voice 파이프라인 자체는 24시간 무오류.
- **이번에 고치지 않은 것:** dbus 저장소 우선순위 변경(호환성 리스크), Firefox edge 백포트 부재(공식 채널 대기), sherpa 미출시 커밋(릴리스 대기).
- **측정 제한:** 오늘 음악 재생·STT 트래픽·wake 이벤트가 없어 AEC reduction, STT 지연, wake TP/FP 실측 불가. 유효 샘플 부족을 0으로 취급하지 않았다.

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일 2026-12-11) | 우선순위·선정 여부 |
|---|---|---|---|---|---|---|
| C01 | LMS/catalog | LMS 9.2.0 (`sha256:a8176c35…`) | CUESHEET 로그 폭탄 수정 포함 가능성 높음 | stable 미승격, 사용자 stable-only 결정 | Docker Hub tags API, `LMS-Community/slimserver@aa5e0b66` | deferred (stable 승격 대기) |
| C02 | mic/speaker routing | Alpine `dbus 1.16.6-r0` | CVE-2026-143951/143952 수정 | postmarketOS systemd 저장소 핀 충돌, systemd/mDNS/greetd/PA 호환성 리스크 | `https://pkgs.alpinelinux.org/package/v3.24/main/aarch64/dbus`, APKINDEX 확인 | **deferred → TODO D12** |
| C03 | Local STT/TTS | sherpa-onnx master FireRedVAD/Supertonic 가드 | VAD 개선, TTS 비유한 duration 방어 | 미출시, 다음 2.0.x 릴리스 대기 | `k2-fsa/sherpa-onnx@b944a685`(PR #4467), `@cd2b3455`(PR #4258) | **deferred → TODO V22** |
| C04 | ASR correction | Kiwi 0.25.1 (unyanked) | fuzzy 교정, 빌드 시간 단축 | musl 휠 부재 → 소스 빌드 필요, 기존 V15와 중복 | PyPI `kiwipiepy` 0.25.1, `bab2min/Kiwi@v0.25.0` | blocked (기존 V15 보충) |
| C05 | Display/security | Firefox ESR 153.9 | MFSA 2026-116~121 수정 | Alpine v3.24/v3.25 stable 백포트 0건 | aports `443ae081`(edge), `pkgs.alpinelinux.org` v3.24/v3.25 | blocked (기존 D10) |
| C06 | Intent/routing | Gemini 4/Transcribe 1/Live 1 | 최신 모델 정확도 | 클라우드 강제·네트워크 의존·비용/프라이버시, 로컬 우선 위반 | `aistudio.google.com/docs/changelog` 12-10, structured-output | rejected |
| C07 | STT model | SenseVoice GGUF (llama.cpp) | Python 의존성 제거, CPU 20× 실시간 | 한국어 벤치마크 부재, 모델 포맷 교체 대규모 | `huggingface.co/FunAudioLLM/SenseVoiceSmall-GGUF` | rejected |
| C08 | VAD | Silero 6.3 / TEN 1.0-ONNX | 최신 확인 | 전일 실측에서 명령 회귀/false wake 악화 | `snakers4/silero-vad@v6.3`, `TEN-framework/ten-vad@v1.0-ONNX` | keep-current |
| C09 | DSP | RNNoise 0.2 / SpeexDSP 1.2.1 | 최신 확인 | 전일 실측 기각/이득 없음 | `xiph/rnnoise@v0.2`, `xiph/speexdsp@SpeexDSP-1.2.1` | keep-current |
| C10 | AEC | webrtc-audio-processing 2.1 | upstream AEC 개선 | API breaking, 네이티브 재빌드·회귀 큼 | `webrtc-audio-processing NEWS` 2.1 | keep-current |
| C11 | STT model | SenseVoice 2024-07-17 | 한국어+영어 최적 확인 | 2025-09-09 yue fine-tune은 금지 | `huggingface.co/FunAudioLLM/SenseVoiceSmall` | keep-current |
| C12 | TTS | edge-tts 7.4.2 | connector 수정 | 전일 한국어/영어 첫 음성 평균 +11.4/+13.5%로 기각 | `rany2/edge-tts@7.4.2` | keep-current |
| C13 | LMS/TIDAL | stable digest / TIDAL 1.11.1 | 최신 확인 | digest 동일, plugin 최신 | Docker Hub stable, `michaelherger/lms-plugin-tidal@1.11.1` | keep-current |
| C14 | playback | Squeezelite 1613 | 최신 확인 | Windows-only 변경 | `ralph-irving/squeezelite@b02a9ac7` | keep-current |
| C15 | display | cage 0.3.1 | 최신 확인 | Alpine v3.24는 0.3.0-r0, 변경 이득 미확인 | `cage-kiosk/cage@v0.3.1`, Alpine pkg | keep-current |
| C16 | ALSA | v1.2.16.1 | UCM optional include/trace | UCM 미사용 direct ALSA 경로, 무관 | `alsa-project/alsa-lib@v1.2.16.1` | keep-current |
| C17 | postmarketOS | SDM845 device pkgs | 커널/펌웨어 최신 | 12-10 이후 커밋 0건, 커널 major 갱신 위험 동일 | `pmaports device/community/linux-postmarketos-qcom-sdm845` | keep-current |
| C18 | PulseAudio | 17.0-r7 | autospawn 차단 이미 적용 | ABRT 원인 자체 미해결(V19) | `pulseaudio` tags, Alpine pkg | keep-current |
| C19 | dbus | 1.16.6-r0 | CVE 수정 | postmarketOS 핀 충돌 | 상기 C02 | deferred |

## 5. 실험 상세

이번 실행에서는 **코드 변경·실험 미실행**. 모든 후보는 문서·릴리스·이미지 메타데이터·APKINDEX·로그 분석만으로 평가했습니다. 실행 가능한 실험은 TODO로 위임합니다.

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 결과 | 커밋 | Push/배포 | 롤백 |
|---|---|---|---|---|---|---|
| (런타임 변경 없음) | — | — | 302건 OK(skip 3) | — | 생략(문서·TODO만) | — |

- 배포 생략 근거: AGENTS.md “Documentation-only changes do not require device deployment.”
- 최종 오프라인 테스트 재실행: `python3 -m unittest discover -s tests -p "test_*.py" -v` → 302건 OK(skip 3), 12.830s.
- 실기기 dry-run/E2E 재확인: 100/100, 3/3 유지.

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
|---|---|---|---|---|---|
| C01 LMS 9.2.0 | deferred | stable 미승격, 사용자 stable-only 결정 | CUESHEET 로그 폭탄 근절 | stable 승격 확인 → 핀 교체 → CUESHEET fixture 회귀 | upstream stable 태그 이동 |
| C02 dbus 1.16.6 | deferred → **TODO D12** | postmarketOS 저장소 핀 충돌 | CVE-2026-143951/143952 수정 | 저장소 우선순위 변경 후 systemd/mDNS/greetd/PA 복구 검증, 롤백 확인 | 호환성 테스트 환경, rollback digest 확보 |
| C03 sherpa master | deferred → **TODO V22** | 미출시(다음 2.0.x 대기) | FireRedVAD VAD 개선, Supertonic 비유한 duration 방어 | 릴리스 후 격리 컨테이너 paired A/B(STT/TTS 회귀, 지연, RSS) | sherpa-onnx 2.0.5+ 릴리스 |
| C04 Kiwi 0.25.1 | blocked (기존 V15) | musl 휠 부재, 소스 빌드 실패 이력 | fuzzy 교정, 빌드 시간 단축 | `python3-dev` + 단일 코어 빌드 또는 Debian 컨테이너 격리 빌드, 정확도/지연 비교 | 빌드 성공, 5.4GB RAM 상주 비용 측정 |
| C05 Firefox 153.9 | blocked (기존 D10) | Alpine stable 백포트 0건 | MFSA 2026-116~121 수정 | aports 3.24/3.25 community 백포트 PR 또는 v3.25 마이그레이션 검토 | 공식 백포트 또는 OS 업그레이드 결정 |
| C06 Gemini 4/Transcribe | rejected | 로컬 우선·텍스트 전용 폴백·비용/프라이버시 위반 | — | — | — |
| C07 SenseVoice GGUF | rejected | 한국어 벤치마크 부재, 모델 포맷 교체 대규모 | — | — | — |
| C08–C19 나머지 | keep-current | 최신 확인 결과 현행이 이미 최신이거나, 변경 이득 대비 위험/제약이 큼 | — | 새 근거 발생 시 별도 실험 | — |

## 8. 재현 방법

```sh
# 기준 커밋
git -C /Users/jayoung/work/pocobox.worktrees/pocobox-daily-automation-setup checkout c69d9f8a823815398611929fbb7d175c9ad3fc8a

# 전체 회귀
python3 -m unittest discover -s tests -p "test_*.py" -v

# 오프라인 의도 벤치마크
python3 tests/run_voice_benchmark.py

# 실기기 dry-run (기기 연결 시)
python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100

# 실기기 E2E (기기 연결 시)
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v

# 헬스/리디니스
curl -s http://pocobox.local:8765/health | python3 -m json.tool
curl -s http://pocobox.local:8765/ready

# 실기기 상태 스냅샷
ssh pocobox 'systemctl show pocobox-voice pocobox-pulseaudio pocobox-squeezelite pocobox-dac-autoplay -p ActiveState -p SubState -p NRestarts -p MemoryCurrent --no-pager; docker stats --no-stream; free -m; cat /proc/loadavg'
```

- 시크릿, `voice.env`, 개인 음성 원본, 사용자 대화 원문은 저장·출력하지 않았다.
- 임시 실험 파일 없음. 채택된 설정 파일만 커밋·배포했다(이번 실행은 문서·TODO만).

## 9. 출처 (모두 2026-12-11 접속)

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 확인 내용 |
|---|---|---|---|
| Docker Hub LMS tags | `https://hub.docker.com/v2/repositories/lmscommunity/lyrionmusicserver/tags?page_size=15&ordering=last_updated` | 9.2.0 2026-12-11 02:51Z | 9.2.0 신규 발행, stable은 12-04 그대로 |
| LMS CUESHEET 수정 | `https://github.com/LMS-Community/slimserver/commit/aa5e0b66021312a805d9f82a45764fb4216b7506` | 2026-12-10 21:36Z | FLAC 내장 cuesheet 플레이리스트 파싱 회피 |
| sherpa-onnx FireRedVAD | `https://github.com/k2-fsa/sherpa-onnx/commit/b944a685cac33bf6a6c9eed564dfa49b5a4f770b` | 2026-12-10 09:53Z (PR #4467) | VAD export 추가 |
| sherpa-onnx Supertonic 가드 | `https://github.com/k2-fsa/sherpa-onnx/commit/cd2b345542767c6652b01d61a37c2ac4dca1dfc9` | 2026-12-10 02:21Z (PR #4258) | 비유한 duration 거부, 파형 길이 상한 |
| Alpine dbus 1.16.6-r0 | `https://pkgs.alpinelinux.org/package/v3.24/main/aarch64/dbus` | 2026-12-10 02:40Z | CVE-2026-143951/143952 대응 |
| APKINDEX dbus 버전 | `http://dl-cdn.alpinelinux.org/alpine/v3.24/main/x86_64/APKINDEX.tar.gz` | 2026-12-11 | v3.24 main에만 1.16.6-r0, community 없음 |
| postmarketOS dbus 핀 | 기기 `apk policy dbus` | 99991.16.2-r1 | systemd 저장소 우선순위로 인해 Alpine 버전 미적용 |
| Firefox ESR 153.9 edge | `https://gitlab.alpinelinux.org/alpine/aports/-/commit/443ae0812026b71c45b0d48b19bea1aa566cff47` | 2026-12-10 20:52Z | edge에만 153.9.0-r0 |
| Firefox ESR stable | `https://pkgs.alpinelinux.org/package/v3.24/community/aarch64/firefox-esr`, `https://pkgs.alpinelinux.org/package/v3.25/community/aarch64/firefox-esr` | 153.8.0-r0 | v3.24/v3.25 stable 모두 153.8.0 |
| Mozilla 버전 JSON | `https://product-details.mozilla.org/1.0/firefox_versions.json` | 2026-12-11 | FIREFOX_ESR=153.9.0esr |
| Kiwi 0.25.1 | `https://pypi.org/pypi/kiwipiepy/json`, `https://github.com/bab2min/Kiwi/releases/tag/v0.25.0` | 2026-11-20 | 0.25.1 unyanked, 0.25.0 yanked |
| Gemini changelog | `https://aistudio.google.com/docs/changelog` | 2026-12-10 | Gemini 4/Transcribe 1/Live 1 공개 |
| Gemini structured output | `https://aistudio.google.com/docs/structured-output` | 2026-12-11 | JSON Schema 지원, Pydantic/Zod 예시 |
| SenseVoice GGUF | `https://huggingface.co/FunAudioLLM/SenseVoiceSmall-GGUF` | 2026-12-11 | llama.cpp 런타임, Mandarin 8.01% CER |
| webrtc-audio-processing | `https://gitlab.freedesktop.org/pulseaudio/webrtc-audio-processing/-/raw/master/NEWS` | 2.1 | API breaking, 빌드 정리만 |
| postmarketOS 기기 | `https://wiki.nura.eco/wiki/Xiaomi_Poco_F1_(xiaomi-beryllium)` | 2026-12-11 | generic SDM845 포트 특성 |
| pmaports SDM845 | `https://gitlab.nura.eco/nura/pmaports/-/tree/main/device/community/linux-postmarketos-qcom-sdm845` | 2026-12-04 최신 | 12-10 이후 커밋 없음 |
| Vosk | `https://github.com/alphacep/vosk-api/releases/tag/v0.3.50` | 2024-04-22 | 공식 최신 release |
| Silero VAD | `https://github.com/snakers4/silero-vad/releases/tag/v6.3` | 2026-11-23 | 공식 최신 release |
| TEN VAD | `https://github.com/TEN-framework/ten-vad/releases/tag/v1.0-ONNX` | 2025-07-11 | 공식 최신 release |
| RNNoise | `https://github.com/xiph/rnnoise/releases/tag/v0.2` | 2024-04-15 | 공식 최신 release |
| SpeexDSP | `https://github.com/xiph/speexdsp/releases/tag/SpeexDSP-1.2.1` | 2022-06-17 | 공식 최신 release |
| edge-tts | `https://github.com/rany2/edge-tts/releases/tag/7.4.2` | 2026-11-30 | 공식 최신 release |
| TIDAL plugin | `https://github.com/michaelherger/lms-plugin-tidal/releases/tag/1.11.1` | 2026-12-03 | 공식 최신 release |
| Squeezelite | `https://github.com/ralph-irving/squeezelite/commit/b02a9ac77794c9914fa2b70caa98010e9f23cc2d` | 2026-11-20 | Windows PortAudio 전용 |
| cage | `https://github.com/cage-kiosk/cage/releases/tag/v0.3.1` | 2026-06-30 | 공식 최신 release |
| ALSA | `https://www.alsa-project.org/wiki/Changes_v1.2.16_v1.2.16.1` | 2026-06-14 | UCM optional include/trace |