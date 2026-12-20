# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-20 (정각 자동 실행)

## 1. 요약

- **범위:** 전체 파이프라인 정례 조사 + 기존 TODO(M01) 24시간+ 샘플러 데이터 종결 분석.
- **기준:** `3735476` (`agents/pocobox-audio-pipeline-improvements`, clean worktree, `main`과 동일 SHA).
- **환경:** 로컬 macOS / `.venv` Python 3.14; 실기기 postmarketOS v26.06(aarch64, musl, 가동 6일), pocobox-stt Docker(sherpa-onnx 2.0.4, SenseVoice 2024-07-17 INT8, `lang=ko`, `cpuset=4-7`, 기동 2일, RSS 660MiB/CPU 0.02%), pocobox-lms(실행 중 digest `260891cf…` = Docker Hub stable 매니페스트 digest와 일치), pocobox-llama(Qwen2.5-0.5B, :8767 available).
- **검증 범위:** 오프라인 단위 테스트 / 실기기 read-only 지표·로그·샘플러 CSV 분석 / Docker Hub·GitHub·PyPI·Alpine 공식 릴리스 확인. 코드 변경이 없어 배포·라이브 E2E 재실행 불필요(문서 커밋만).
- **결과:** 채택 0건, 신규 기각 0건(측정 실행 없음), **M01 종결(측정 완료)**, 현행 유지 8건, 차단 3건(기존 TODO 유지), 사용자 승인 대기 1건(V27).
- **핵심 결론:**
  1. **M01 종결(측정 완료):** 15분 주기 샘플러 58.1시간 데이터(233샘플, 2026-12-17T13:43Z→2026-12-19T23:51Z)에서 일별 평균 RSS 872MB(12-17, 초기 피크 포함)→521MB(12-18)→646MB(12-19), 전체 OLS 기울기 **-72.1MB/일(음의 증가)**, 최근 24시간 604–659MB(스프레드 55MB). 단조 증가·무한 누수 정황 없음, 일별 변동이 CPU 활동량(일별 코어-분 127/61/115)과 함께 등락하는 **활동 연동 변동**으로 결론. 사전 등록 종결 조건(무한 증가 시에만 `MALLOC_ARENA_MAX=2`/주기 재시작 검토) 미충족 → 운영 조치 없음. 측정 완료된 `pocobox-stt-rss-sampler.timer`는 비활성화하고 CSV는 기록으로 보존.
  2. **업스트림 전원 현행과 동일 또는 이미 평가됨:** sherpa-onnx 2.0.4(2.0.5 미출시, V22 blocked), yt-dlp 2026.12.12(기기가 이미 사용 중, D19 업그레이드 기각 이력), edge-tts 7.4.2(12-10/11 지연 악화 +11.4/+13.5% 기각 이력), LMS digest 최신, squeezelite HEAD `b02a9ac7`(2026-11-20 이후 변동 없음, 상위는 Windows 전용 수정), Vosk v0.3.50·RNNoise v0.2(2024년 이후 무변화), Alpine v3.24 firefox-esr 153.8.0-r0(153.9 미배포, D10/D14 blocked).
  3. **실기기 상태 이상 없음:** 24시간 journal 신규 오류 패턴 0건(알려진 V27 mismatch WARNING은 ambient 오탐으로 결론 난 기존 항목, YouTube MSE 경고는 기존 재시도 경로로 복구, 로컬 TTS timeout 3건은 edge 정상 fallback 3건과 1:1 대응), `/health` ok, STT/SLM available, 서비스 4종 active, 메모리 available 1.3GB, 디스크 22%.
  4. **기준선:** 오프라인 359건 OK(skip 3), 11.5s.
- **남은 최우선 기회:** ① V27 ignored→cmd WARNING→DEBUG 격하안(사용자 승인 대기). ② D16 Gemini 3.5 Flash-Lite 30건+ paired 재평가. ③ L02 llama.cpp v1.2.0 업그레이드 평가. ④ sherpa-onnx 2.0.5 릴리스 감시(V22).

> 이번 실행은 채택된 코드 변경이 없으므로 "이번 실행에서는 적용할 명백한 개선이 없음"이 결과이다. M01은 코드·설정 변경 없는 측정 종결이다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | pmi v26.06, 가동 6일, load 1.64(8코어) | 정상 범위 | pmOS v26.12 경로는 D14 TODO(blocked) | keep-current | OS 전체 업그레이드는 대규모 변경 금지 범위 |
| Network/always-on | Wi-Fi no-powersave, nftables, Tailscale | 없음 | 신규 대안 없음 | keep-current | — |
| LMS/catalog | lyrionmusicserver digest `260891cf…` | 없음 | Docker Hub stable 매니페스트 digest 재확인 = 실행 중 이미지와 일치 | keep-current | 최신 |
| Playback/Squeezelite | ralph-irving/squeezelite @cc7ee7c0 고정 빌드 | underrun 로그 없음 | upstream HEAD `b02a9ac7`(2026-11-20) — 12-18 보고 이후 변동 없음 | keep-current | ARM64/ALSA 경로 무관 수정 |
| USB DAC automation | pocobox-dac-autoplay active | detach/pause 이상 없음 | 신규 대안 없음 | keep-current | — |
| Mic/speaker routing | PulseAudio user service + 내장 스피커 분리 | 없음 | A16 기각 이력 유지 | keep-current | — |
| AEC/DSP | libpocobox_aec3.so, RNNoise 활성 | 없음 | xiph/rnnoise latest v0.2(2024-04) 무변화 | keep-current | 업스트림 정지 |
| VAD/recording | dynamic wake_cmd_floor | V24/V25 기각 이력 | FireRedVAD는 sherpa-onnx 2.0.5 대기(V22) | blocked | 미출시 릴리스 의존 |
| Wake word | Vosk small-en-us-0.15 | V26 재실험 TODO 유지 | Vosk latest v0.3.50(2024-04) 무변화 | keep-current | 신규 모델/릴리스 없음 |
| Local STT | sherpa-onnx 2.0.4 + SenseVoice 2024-07-17 INT8 | **M01 종결** | GitHub/PyPI latest = 2.0.4(2.0.5 미출시) | keep-current + **M01 close** | V22: 2.0.5 대기 |
| ASR correction/context | adaptive_learning(pending 2, active 0) | 오탐 색인 없음 | 신규 대안 없음 | keep-current | — |
| Intent/routing | rule_parser + local SLM + Gemini 텍스트 fallback | D16 paired 실험 필요 | 신규 대안 없음 | deferred | 30건+ paired 필요, 이번 범위 아님 |
| Execution/verification | background_verifier 로컬 전용화 | V27 mismatch WARNING(ambient 오탐, 결론済) | WARNING→DEBUG 격하안은 승인 대기 | deferred | 사용자 승인 필요 |
| TTS/feedback | Supertonic(container) + edge-tts 7.3.1 fallback | 로컬 timeout 3건/7일, edge fallback 정상 | edge-tts 7.4.2는 12-10/11 기각 이력(지연 +11.4/+13.5%), 재평가 근거 없음 | keep-current | 기존 결론 유지 |
| Quiz | english_quiz, blind STT 격리 | 없음 | — | keep-current | — |
| Display/dashboard | ui_version 289, Firefox ESR 153.8.0-r0 kiosk | ESR 153.9 미배포 | Alpine pkgs v3.24/aarch64 재확인 = 153.8.0-r0 | blocked | D10/D14: 공식 패키지 대기 |
| Telemetry/diagnostics | /health, voice_telemetry, stt_rss_samples.csv(보존) | 샘플러는 M01 종결로 timer 비활성화 | — | keep-current | 계측 인프라는 필요 시 재-enable |
| Testing/deployment | 359 unittest, dry-run/live E2E 도구 | 없음 | — | keep-current | 기준선 통과 |
| Security/privacy/supply chain | UMask=0077, digest/hash 고정 | 신규 없음 | — | keep-current | — |

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | --- | --- | --- |
| `python -m unittest discover -s tests -p "test_*.py" -v` | macOS `.venv` Python 3.14 | 359건 | OK (skipped=3), 11.5s | 없음 |
| `curl /health` | 실기기 | 1회 | ok, local_stt/local_slm available, adaptive_learning last_write_ok | — |
| `ssh pocobox` systemctl/docker/free/df/uptime | 실기기 read-only | 1회 | 서비스 4종 active, 컨테이너 2개 Up, mem available 1.3GB, disk 22%, load 1.64 | — |
| `docker stats pocobox-stt pocobox-lms` | 실기기 | 1회 | stt 660MiB/CPU 0.02%, lms 315MiB/CPU 9.89% | — |
| journalctl 24h·7d 오류 필터 | 실기기 read-only | — | 신규 오류 패턴 0건(V27 WARNING·YouTube MSE·TTS fallback은 기존 항목) | — |

### 3.2 기존 문제와 실험 회귀의 구분

- 기존 실패: 없음(기준선 전부 통과). 시스템 Python에 `requests` 미설치로 1건 import error가 났으나 `.venv`로 해결(환경 문제, 코드 문제 아님).
- 이번 작업에서 변경하지 않은 문제: V27 mismatch WARNING(사용자 승인 대기), D16/D13/V26/L02 TODO 유지.
- 측정을 제한한 누락 데이터: OpenAI API 키 부재(D13 blocked), wake 클립 회귀는 로컬 모델/클립 한계(기존 기록 유지).

## 4. M01 종결 분석 (측정 완료)

- **데이터:** `/srv/pocobox/logs/stt_rss_samples.csv` 234행 중 정상 233샘플(첫 행은 시작 레이스 malformed 1행 제외), 2026-12-17T13:43:30Z→2026-12-19T23:51:33Z(58.1시간), 15분 주기. 컬럼: UTC timestamp, VmRSS(KB), cgroup memory.current(bytes), cpu.stat usage_usec.
- **일별 요약:**

| 날짜 (UTC) | 샘플 | RSS 평균 | RSS min | RSS max | CPU 델타 합 |
| --- | --- | --- | --- | --- | --- |
| 2026-12-17 | 42 | 872MB | 779MB | 995MB | 126.9분 |
| 2026-12-18 | 95 | 521MB | 451MB | 783MB | 60.6분 |
| 2026-12-19 | 96 | 646MB | 604MB | 659MB | 114.8분 |

- **전체 OLS 기울기:** -769.2KB/15분 샘플 = **-72.1MB/일**(음의 값 → 증가 없음).
- **최근 24시간:** 604–659MB, 스프레드 55MB — 평탄.
- **해석:** 일별 RSS 변동(521↔646MB)이 CPU 활동량(61↔115코어-분/일)과 같은 방향으로 등락하고 단조 증가가 없으므로 12-17/12-18의 '활동 연동 변동' 결론 재확인. 12-17의 995MB 피키는 초기 상태(재시작 직후 아레나 할림)로 기존 기록과 일치.
- **종결 판단:** 사전 등록 조건("무한 증가가 확인된 경우에만 `MALLOC_ARENA_MAX=2` 또는 주기 재시작 타이머를 paired 검증 후 검토") 미충족 → 컨테이너 설정·재생성·환경변수 변경 없음. 측정 완료된 `pocobox-stt-rss-sampler.timer`를 `sudo systemctl disable --now`로 비활성화(`disabled` 확인), CSV와 스크립트는 기록/재개용으로 보존.

## 5. 리서치 후보 전체 목록

| # | 영역 | 후보 | 가설/수정 | 측정/확인 | 출처(접근일 2026-12-20) | 결정 |
| --- | --- | --- | --- | --- | --- | --- |
| R01 | Local STT | sherpa-onnx 2.0.5+ (V22) | Supertonic 가드·FireRedVAD 포함 안정 릴리스 대기 | latest release v2.0.4(2026-12-09), PyPI 2.0.4 | https://github.com/k2-fsa/sherpa-onnx/releases/latest | blocked(유지) |
| R02 | LLM | llama.cpp v1.2.0 (L02) | Alpine aarch64 네이티브 빌드+회귀 검증 필요 | latest release v1.2.0(2026-12-16) 확인 | https://github.com/ggml-org/llama.cpp/releases/tag/v1.2.0 | deferred(TODO 유지) |
| R03 | YouTube | yt-dlp 2026.12.12 | 기기 플러그인 바이너리와 동일 | latest release 2026.12.12 = 기기 버전 | https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.12 | keep-current |
| R04 | TTS | edge-tts 7.4.2 | 7일 내 edge TTS 오류 0건, 12-10/11 지연 악화 기각 이력 | latest 7.4.2, 기기 7.3.1 유지 | https://github.com/rany2/edge-tts/releases | keep-current |
| R05 | LMS | lyrionmusicserver stable | 실행 중 digest 최신 여부 | Registry API stable digest `260891cf…` = 실행 중 이미지 | https://registry-1.docker.io/v2/lmscommunity/lyrionmusicserver/manifests/stable | keep-current |
| R06 | Playback | squeezelite upstream | 신규 수정 유무 | HEAD `b02a9ac7`(2026-11-20) 변동 없음 | https://github.com/ralph-irving/squeezelite | keep-current |
| R07 | Wake word | Vosk | 신규 릴리스/모델 유무 | latest v0.3.50(2024-04-22) 무변화 | https://github.com/alphacep/vosk-api/releases | keep-current |
| R08 | DSP | RNNoise | 신규 릴리스 유무 | latest v0.2(2024-04-15) 무변화 | https://github.com/xiph/rnnoise/releases | keep-current |
| R09 | Display | Firefox ESR 153.9 (D10/D14) | Alpine 공식 패키지 배포 여부 | v3.24/aarch64 = 153.8.0-r0만 존재 | https://pkgs.alpinelinux.org/packages?name=firefox-esr&branch=v3.24&arch=aarch64 | blocked(유지) |
| R10 | STT memory | M01 샘플러 데이터 종결 | 24시간+ RSS 추이로 누수 여부 확정 | 58.1h/233샘플, 기울기 -72.1MB/일, 단조 증가 없음 | 기기 로컬 CSV(read-only) | **adopted(측정 종결, 코드 변경 없음)** |

## 6. 미검증·차단 항목

- D13(OpenAI 마이그레이션): API 키 부재로 blocked — 변경 없음.
- D16(Gemini 3.5 Flash-Lite): 30건+ paired 실험 필요 — 이번 실행 범위 아님, TODO 유지.
- V22/FireRedVAD: sherpa-onnx 2.0.5 미출시 — blocked.
- V26(wake confirm/gate): 연속 스트림 replay 하네스 필요 — TODO 유지.
- V27(WARNING→DEBUG): 사용자 승인 대기 — 변경 없음.

## 7. 재현 명령

```sh
# 기준선
/Users/jayoung/work/pocobox/.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
# M01 데이터
scp pocobox:/srv/pocobox/logs/stt_rss_samples.csv /tmp/  # 컬럼: ts,VmRSS_KB,mem_current_bytes,cpu_usage_usec
# 업스트림 확인
curl -s https://api.github.com/repos/k2-fsa/sherpa-onnx/releases/latest | python3 -c "import json,sys;print(json.load(sys.stdin)['tag_name'])"
curl -s https://pypi.org/pypi/edge-tts/json | python3 -c "import json,sys;print(json.load(sys.stdin)['info']['version'])"
```