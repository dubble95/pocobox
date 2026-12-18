# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-18 (아침 정각 실행)

## 1. 요약

- **범위:** 전체 파이프라인 정례 조사 + 기존 TODO(M01) 샘플러 중간 데이터 분석. 코드 변경candidate는 모두 기존 실험 이력(V15~V27, D04~D20, A15~A16, M01)과 중첩되지 않는 신규 업스트림 릴리스 확인에 집중.
- **기준:** `7ea76e1` (`agents/pocobox-audio-pipeline-improvements-1bbc04d4`, clean worktree, `origin/main`과 동일).
- **환경:** 로컬 macOS / `.venv` Python 3.14; 실기기 postmarketOS v26.06(aarch64, musl, 가동 4일), pocobox-stt Docker(sherpa-onnx 2.0.4, SenseVoice 2024-07-17 INT8, `lang=ko`, `cpuset=4-7`, 기동 2026-12-17T05:01:56Z, RestartCount=0), pocobox-lms(`lmscommunity/lyrionmusicserver:stable@sha256:260891cf…`), pocobox-llama(Qwen2.5-0.5B, :8767).
- **검증 범위:** 오프라인 단위 테스트 / 오프라인 의도 벤치마크 / 실기기 dry-run 100건 / 실기기 telemetry·journal·샘플러 데이터 read-only 분석. 코드 변경이 없어 배포·라이브 E2E 재실행 불필요(문서 커밋만).
- **결과:** 채택 0건, 신규 기각 0건(측정 실행 없음), 중간 측정 1건(M01 샘플러), 현행 유지 6건, 차단 3건(기존 TODO 유지), 사용자 승인 대기 1건(V27).
- **핵심 결론:**
  1. **M01 중간 측정(측정 완료):** 샘플러 10.3시간 데이터(42샘플)에서 STT 부하 중 RSS가 8.5시간 연속 882MB ±4KB로 완전 평탄 후 779MB로 하락 — 단조 증가 없음. 24시간+ 임계 도달 전이나 무한 증가 정황은 없어 운영 조치 대상 아님. TODO에 결과 기록, 다음 실행에서 종결 예정.
  2. **업스트림 모두 현행과 동일하거나 고정 제약 대상:** sherpa-onnx 2.0.4(2.0.5 미출시), yt-dlp 2026.12.12(12-17에 이미 paired 검증 후 고정 업그레이드 기각), Alpine v3.24 firefox-esr 153.8.0-r0(153.9 미배포), LMS 이미 실행 중 digest가 최신 stable 태그와 일치, squeezelite 상위는 Windows 전용 수정뿐, SenseVoice/Vosk 모델은 AGENTS.md 고정.
  3. **실기기 상태 이상 없음:** 24시간 journal에서 신규 오류 패턴 0건(알려진 V27 mismatch WARNING ~25건은 ambient 오탐으로 결론 난 기존 항목, STT read timeout 4건은 정상 fallback, YouTube MSE는 기존 재시도 경로로 복구). `/health` ok, AEC3 active(9.4dB 감소, delay 90ms), false_wake_rejected 0, 서비스 4종 active.
  4. **기준선:** 오프라인 359건 OK(skip 3), 의도 187/187(100%, 1.5ms/cmd), 실기기 dry-run 100/100.
- **남은 최우선 기회:** ① M01 24시간+ 데이터 종결(12-18 14:00 UTC 이후 실행). ② V27 ignored→cmd WARNING→DEBUG 격하안(사용자 승인 대기). ③ sherpa-onnx 2.0.5 릴리스 감시(V22).

> 이번 실행은 채택된 코드 변경이 없으므로 "이번 실행에서는 적용할 명백한 개선이 없음"이 결과이다. 모든 지표는 실기기 read-only 관측 기준이며, 실행하지 않은 실험은 성공/실패로 집계하지 않았다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | pmi v26.06, kernel 5.4系, 가동 4일, load ~4.5(8코어) | 부하 수치는 STT/kiosk 정상 범위 | pmOS v26.12 경로는 D14 TODO(blocked) | keep-current | OS 전체 업그레이드는 대규모 변경 금지 범위 |
| Network/always-on | Wi-Fi no-powersave, nftables, Tailscale(12-17 설치) | 신규 없음 | N01은 12-17에 보류 결론 | keep-current | 변경candidate 없음 |
| LMS/catalog | lyrionmusicserver:stable@sha256:260891cf…(2026-12-04) | 없음 | Docker Hub stable 태그 digest 확인 — 실행 중 이미지와 일치 | keep-current | 최신 |
| Playback/Squeezelite | ralph-irving/squeezelite @cc7ee7c0 고정 빌드 | underrun 로그 없음 | upstream 최신 b02a9ac7(2026-11-20)은 Windows PortAudio 전용 수정 | keep-current | ARM64/ALSA 경로 무관 수정 |
| USB DAC automation | pocobox-dac-autoplay active |detach/pause 이상 로그 없음 | 신규 대안 없음 | keep-current | — |
| Mic/speaker routing | PulseAudio user service + 내장 스피커 분리 | 없음 | A16(WebAudioProcessing 2.1)은 12-17 기각 | keep-current | 기존 결론 유지 |
| AEC/DSP | libpocobox_aec3.so, active, 9.4dB 감소, delay 90ms(vis) | A15 sweep에서 150ms 유지 결론 | 신규 없음 | keep-current | — |
| VAD/recording | dynamic wake_cmd_floor, RNNoise | V24/V25 기각 이력 | FireRedVAD는 sherpa-onnx 2.0.5 대기(V22) | blocked | 미출시 릴리스 의존 |
| Wake word | Vosk small-en-us-0.15 + 한국어 변형 문법 | V26 재실험 TODO 유지 | Vosk 신규 모델/릴리스 확인 없음(업데이트가 활발하지 않음) | keep-current | 모델 교체는 미검증 교체 금지 |
| Local STT | sherpa-onnx 2.0.4 + SenseVoice 2024-07-17 INT8 | M01 메모리 조사 진행 중 | GitHub/PyPI 최신 = 2.0.4(2.0.5 미출시) | keep-current/blocked | V22: 2.0.5 대기 |
| ASR correction/context | adaptive_learning(pending 2), aliases, context | 오탐 색인 없음 | 신규 대안 없음 | keep-current | — |
| Intent/routing | rule_parser + local SLM + Gemini 텍스트 fallback | D15/D16(Gemini 모델) paired 실험 필요 | 신규 대안 없음 | deferred | 30건+ paired 필요, 이번 범위 아님 |
| Execution/verification | background_verifier 로컬 전용화(12-17) | V27 mismatch WARNING ~25건/24h(ambient) | WARNING→DEBUG 격하안은 승인 대기 | deferred | 기존 테스트 수정 수반, 사용자 승인 필요 |
| TTS/feedback | Edge/Google + Supertonic(container) | T01(Chirp 3) 12-17 보류 | 신규 없음 | deferred | 기존 TODO 유지 |
| Quiz | english_quiz, blind STT 격리 | 없음 | — | keep-current | — |
| Display/dashboard | ui_version 289, Firefox ESR 153.8.0-r0 kiosk | ESR 153.9 미배포 | Alpine pkgs v3.24/aarch64 재확인 = 153.8.0-r0 | blocked | D10/D14: 공식 패키지 대기 |
| Telemetry/diagnostics | /health, voice_telemetry, stt_rss_samples.csv(신설) | 샘플러 정상 작동(15분 주기) | — | keep-current | M01 계측 인프라 정상 |
| Testing/deployment | 359 unittest, dry-run/live E2E 도구 | 없음 | — | keep-current | 기준선 전부 통과 |
| Security/privacy/supply chain | UMask=0077(12-17), 정책 JSON, 이미지 digest 고정 | 신규 없음 | — | keep-current | — |

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | --- | --- | --- |
| `python -m unittest discover -s tests -p "test_*.py" -v` | macOS `.venv` Python | 359건 | OK (skipped=3), 11.5s | 없음 |
| `python tests/run_voice_benchmark.py` | 동일 | 187건 | 187/187 (100.0%), 1.507ms/cmd | 없음 |
| `python tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100` | 실기기 dry-run | 100건 | 100/100 (100.0%) | 없음 |
| `curl /health` | 실기기 | 1회 | ok, STT/SLM available, AEC3 active | — |

### 3.2 기존 문제와 실험 회귀의 구분

- 기존 실패: 없음(기준선 전부 통과). `requests` 미설치로 시스템 Python 실행 시 1건 import error가 났으나 `.venv`로 해결(환경 문제, 코드 문제 아님).
- 이번 작업에서 변경하지 않은 문제: V27 mismatch WARNING(사용자 승인 대기), M01 원인 미확정(측정 계속).
- 측정을 제한한 누락 데이터: M01 샘플러 24시간+ 미 도달(10.3h), OpenAI API 키 부재(D13 blocked), wake 클립 회귀는 로컬 모델/클립 한계(기존 기록 유지).

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 우선순위·선정 여부 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | Local STT/VAD | sherpa-onnx 2.0.5+ (PR #4258 Supertonic 가드, #4467 FireRedVAD) | STT/TTS 안정성·VAD 개선 | 미출시 — 빌드 금지(V22 규칙) | github.com/k2-fsa/sherpa-onnx/releases (2026-12-18): latest v2.0.4, 2026-12-09 | blocked, 실행 안 함 |
| C02 | YouTube | yt-dlp 2026.12.12 고정(현행) | — | 12-17에 공식 ARM64 바이너리 paired 검증 후 기각 결론 | github.com/yt-dlp/yt-dlp/releases (2026-12-18): latest 2026.12.12 | 현행 유지, 신규 버전 없음 |
| C03 | Display | Alpine v3.24 firefox-esr 153.9 | 보안 패치 | 미배포 | pkgs.alpinelinux.org v3.24/aarch64 (2026-12-18): 153.8.0-r0 | blocked (D10/D14) |
| C04 | LMS | lyrionmusicserver stable 태그 갱신 | — | 실행 중 digest가 태그와 동일 | hub.docker.com lmscommunity/lyrionmusicserver tags/stable (2026-12-18): 2026-12-04, sha256:260891cf… | 현행 유지 |
| C05 | Playback | squeezelite upstream b02a9ac7 | Windows PortAudio 스레드 핸들 수정만 | ARM64/ALSA 무관 | github.com/ralph-irving/squeezelite commits (2026-12-18) | 현행 유지(cc7ee7c0) |
| C06 | STT 메모리 | M01 RSS 샘플러 24h 데이터 분석 | 증가율·변동 범위 확정 | 없음(read-only) | 기기 `/srv/pocobox/logs/stt_rss_samples.csv` (2026-12-18) | 중간 측정 수행(10.3h) |
| C07 | 검증 노이즈 | V27 ignored→cmd WARNING→DEBUG 격하 | journal 노이즈 감소 | 기존 테스트 수정 수반 | docs/reports/pipeline-research-2026-12-17-3.md §2.2 | deferred(사용자 승인) |
| C08 | Cloud fallback | OpenAI `gpt-6-luna`/`gpt-transcribe` 전환 | 폐지 일정 대응 | API 키 부재 | developers.openai.com/api/docs/deprecations (기존 확인 2026-12-15) | blocked (D13) |
| C09 | Cloud fallback | Gemini 3.5 Flash-Lite 재평가 | p50 지연 개선 단서(1차) | 503 오류율 가드 필요 | 기존 실험 기록(pipeline-research-2026-12-15*) | deferred (D15/D16, 30건+ paired) |
| C10 | Local STT 안정성 | STT read timeout 튜닝 | 24h 내 timeout 4건 감소? | paired 측정 없이는 미검증 | 기기 journal 24h 클러스터링 (2026-12-18) | not tested — 빈도 낮고 fallback 정상, 변경 이득 불분명 |

## 5. 실험 상세

### C06 — M01 RSS 샘플러 중간 데이터 분석 (read-only)

- **가설:** pocobox-stt RSS는 활동 연동 변동이며 무한 증가가 아니다(12-17 심야 결론의 24시간 검증).
- **변경 변수 하나:** 없음 — 설치된 샘플러 데이터만 분석.
- **데이터:** `/srv/pocobox/logs/stt_rss_samples.csv` 42샘플, 2026-12-17T13:43Z~2026-12-18T00:00Z(~10.3h), 컨테이너 기동 2026-12-17T05:01:56Z 이후, RestartCount=0.
- **사전 채택 임계치(기존 TODO에서 상속):** 24시간+ 데이터로 증가율·변동 범위 확정.

| 구간(UTC) | RSS | 관찰 |
| --- | ---: | --- |
| 13:43 | ~996MB | 샘플러 시작 시점(12-17 실험 종료 직후) |
| 13:58 | 874MB | -122MB 하락 |
| 14:13~22:44 (약 8.5h) | 882MB (903,556KB) | **±4KB 완전 평탄**, STT 요청 유입 중 |
| 22:59~00:00 | ~779MB | ~100MB 추가 하락 후 안정(quiz TTS 활동 후) |

- **판정:** 단조 증가 0건, 하락 변동 2회 관측 → '활동 연동 변동' 결론 재확인. 무한 증가 아님 → `MALLOC_ARENA_MAX=2`/주기 재시작 검토 대상 아님(TODO 조건 미충족).
- **제약:** 사전 등록 임계는 24시간+인데 10.3h만 확보 → 종결 보류, 다음 실행(12-18 14:00 UTC 이후)에서 확정.
- **결정:** 중간 측정 완료, TODO 갱신(문서), 운영 변경 없음.

## 6. 채택 및 검증 결과

없음 — 이번 실행에서 채택한 코드 변경이 없다. 문서 커밋(todos.md 중간 측정 기록 + 본 리포트)만 push하며, 문서 변경만 있으므로 기기 배포는 불필요하다.

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| C01 | blocked | 2.0.5 미출시(2026-12-18 재확인) | Supertonic 가드·FireRedVAD | 릴리스 감시 | k2-fsa/sherpa-onnx v2.0.5+ |
| C02 | keep-current | 현행 2026.12.12가 최신, 12-17 기각 결론 유지 | — | 신규 릴리스 시 재검토 | yt-dlp 신규 버전 |
| C03 | blocked | v3.24에 153.9 미배포 | ESR 보안 패치 | 공식 패키지 대기 | Alpine v3.24 firefox-esr 153.9+ |
| C04 | keep-current | 실행 중 digest = 최신 stable | — | — | — |
| C05 | keep-current | 상위 커밋이 Windows 전용 | — | — | — |
| C06 | deferred(종결 임박) | 10.3h 측정, 평탄 확인 | M01 종결 | 24h+ 데이터 | 샘플러 14시간 더 |
| C07 | deferred | 사용자 승인 대기 | journal 노이즈 감소 | 승인 | 사용자 결정 |
| C08 | blocked | OPENAI_API_KEY 없음 | 폐지 대응 | 자격 증명 | API 키 |
| C09 | deferred | 30건+ paired 미실행 | p50 개선 가능성 | 오류율 가드 통과 실험 | 실행 예산 |
| C10 | not tested | 변경 이득 불분명(4건/24h) | 미미 | paired 측정 | 필요 시 |

## 8. 재현 방법과 증거

```sh
# 기준선
python -m unittest discover -s tests -p "test_*.py" -v          # 359 OK (skip 3)
python tests/run_voice_benchmark.py                              # 187/187
python tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100  # 100/100

# 실기기 read-only 관측
curl -s http://pocobox.local:8765/health
ssh pocobox 'cat /srv/pocobox/logs/stt_rss_samples.csv'
ssh pocobox 'journalctl -u pocobox-voice --since "24 hours ago" --no-pager | grep -iE "warning|error" | ...'
ssh pocobox 'docker inspect pocobox-stt --format "{{.State.StartedAt}} RestartCount={{.RestartCount}}"'
```

- 원시 데이터: 기기 `/srv/pocobox/logs/stt_rss_samples.csv`(지속 보존, measurement-only).
- 임시 파일: 로컬 `/tmp/baseline_tests.log`, `/tmp/stt_rss_samples.csv`는 세션 종료 시 정리.
- 시크릿·개인 음성·민감 로그 미포함: 관측 출력에 voice.env 내용·원음 없음.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| C01 sherpa-onnx 최신 릴리스 | https://github.com/k2-fsa/sherpa-onnx/releases/latest · https://pypi.org/pypi/sherpa-onnx/json | v2.0.4 (2026-12-09) | 2026-12-18 | 2.0.5 미출시, PyPI도 2.0.4 |
| C02 yt-dlp 최신 릴리스 | https://github.com/yt-dlp/yt-dlp/releases/latest | 2026.12.12 (2026-12-13) | 2026-12-18 | 현행 고정과 동일, 신규 없음 |
| C03 Alpine firefox-esr | https://pkgs.alpinelinux.org/packages?name=firefox-esr&branch=v3.24&arch=aarch64 | 153.8.0-r0 | 2026-12-18 | 153.9 미배포 |
| C04 LMS stable 태그 | https://hub.docker.com/v2/repositories/lmscommunity/lyrionmusicserver/tags/stable | 2026-12-04, sha256:260891cf… | 2026-12-18 | 실행 중 이미지 digest와 일치 |
| C05 squeezelite upstream | https://github.com/ralph-irving/squeezelite/commits/master | b02a9ac7 (2026-11-20) | 2026-12-18 | Windows PortAudio 전용 수정 |
| C06 M01 샘플러 | 기기 `/srv/pocobox/logs/stt_rss_samples.csv` | 42샘플 | 2026-12-18 | 8.5h 평탄 + 2회 하락, 단조 증가 없음 |