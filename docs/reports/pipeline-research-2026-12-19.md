# PocoBox 전체 기술 파이프라인 리서치 리포트 — 2026-12-19 (정각 실행)

## 1. 요약

- **범위:** 전체 파이프라인 정례 조사 + 차단 TODO(L02/M01/V22/D10/D13/D14/D15/D16/V26) 재확인. **실기기 전체 불가**(mDNS `pocobox.local` 해석 실패, SSH `172.30.1.17:22` 타임아웃, `/health` HTTP 000)으로 라이브 지표·배포·라이브 검증은 수행하지 않음.
- **기준:** `3735476` (`agents/pocobox-pocobox-todo-tmp-pocobox-automation-lock`, clean worktree).
- **환경:** 로컬 macOS / `.venv` Python; 대상 기기 미접속(가동 여부 미확인).
- **검증 범위:** 오프라인 단위 테스트 및 오프라인 의도 벤치마크만 수행. 실기기 dry-run·라이브 E2E·배포 없음.
- **결과:** 채택 0건, 기각 0건(측정 실행 없음), 현행 유지 확인 7건, 차단 유지 8건(전부 기기 연결 또는 미출시/미배포 의존).
- **핵심 결론:**
  1. **업스트림 고정 컴포넌트 전수 재확인 결과 신규 릴리스 없음:** sherpa-onnx 2.0.4(PyPI·GitHub v2.0.4/2026-12-09), yt-dlp 2026.12.12, LMS `9.1.2-stable` digest `sha256:260891cf…`(2026-12-04, 실행 중 이미지와 동일 이력), squeezelite 상위 `b02a9ac7`(2026-11-20, Windows PortAudio 전용 수정), Vosk v0.3.50(2024-04-22), Alpine v3.24/aarch64 firefox-esr 153.8.0-r0(153.9 미배포).
  2. **llama.cpp v1.2.0(2026-12-16) 재확인:** TODO-2026-12-18(L02)의 전제(신규 릴리스 존재)는 유효하나, 실기기 b9564 대비 paired A/B·알파인 네이티브 빌드 검증이 필요하고 기기가 오늘 불가 → **blocked 유지**.
  3. **M01(STT RSS) 종결 측정 불가:** 샘플러 데이터(`/srv/pocobox/logs/stt_rss_samples.csv`)는 기기 로컬에 있어 오늘 24시간+ 데이터 확정 측정 못 함 → 다음 기기 접속 시 재시도.
  4. **기준선:** 오프라인 단위 테스트 359건 OK(skip 3), 오프라인 의도 벤치마크 187/187(100%, 1.368ms/cmd) — 모두 정상.
- **남은 최우선 기회:** ① 기기 복구 후 M01 24시간+ 데이터 종결 및 L02 llama.cpp v1.2.0 평가. ② sherpa-onnx 2.0.5 릴리스 감시(V22). ③ Alpine v3.24 firefox-esr 153.9 배포 감시(D10/D14).

> 이번 실행은 채택된 코드 변경이 없으므로 **"이번 실행에서는 적용할 명백한 개선이 없음"**이 결과이다. 기기 미접속으로 라이브 지표·배포·검증은 수행하지 않았으며, 실행하지 않은 실험은 성공/실패로 집계하지 않았다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 문제·병목 | 조사한 대안과 근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot/kernel | pmi v26.06(문서 기준) | **기기 미접속 — 상태 미확인** | pmOS v26.12 경로는 D14(blocked) | blocked | 기기 복구 전 관측 불가 |
| Network/always-on | Wi-Fi no-powersave, nftables, Tailscale | 미접속 원인이 기기 전원/네트워크인지 미확인 | 신규 대안 없음 | blocked | 기기 복구 후 확인 |
| LMS/catalog | lyrionmusicserver 9.1.2-stable | 없음(12-18 확인) | hub.docker.com stable 태그: `sha256:260891cf…`, 2026-12-04 — 변화 없음 | keep-current | 태그 digest 동일 |
| Playback/Squeezelite | ralph-irving @cc7ee7c0 고정 | 없음 | github.com/ralph-irving/squeezelite commits: 상위 `b02a9ac7`(2026-11-20) Windows 전용 수정뿐 | keep-current | ARM64/ALSA 경로 무관 |
| USB DAC automation | pocobox-dac-autoplay | 미접속으로 로그 확인 불가 | 신규 대안 없음 | not tested | 기기 복구 후 확인 |
| Mic/speaker routing | PulseAudio + 내장 스피커 분리 | 확인 불가 | 신규 없음 | keep-current | 기존 결론 유지 |
| AEC/DSP | libpocobox_aec3.so + RNNoise | 확인 불가 | 신규 없음(A15/A16 기각 이력) | keep-current | 기존 결론 유지 |
| VAD/recording | dynamic wake_cmd_floor | 확인 불가 | FireRedVAD는 sherpa-onnx 2.0.5 대기(V22) | blocked | 미출시 릴리스 의존 |
| Wake word | Vosk small-en-us-0.15 | V26 재실험 TODO 유지 | Vosk 최신 릴리스 v0.3.50(2024-04-22) — 변화 없음 | keep-current | 미검증 모델 교체 금지 |
| Local STT | sherpa-onnx 2.0.4 + SenseVoice 2024-07-17 INT8 고정 | M01 데이터 측정 불가(기기 오프라인) | pypi.org/sherpa-onnx 2.0.4, GitHub v2.0.4(2026-12-09) — 2.0.5 미출시 | keep-current/blocked | V22·M01 대기 |
| ASR correction/context | adaptive_learning, aliases, context | 확인 불가 | 신규 대안 없음 | keep-current | — |
| Intent/routing | rule_parser + local SLM + 텍스트 fallback | 확인 불가 | D15/D16 paired 실험은 실기기 필요 | deferred | 기기 복구 후 |
| Execution/verification | background_verifier(로컬 전용) | V27 WARNING 격하안 승인 대기 | 신규 없음 | deferred | 사용자 승인 필요 |
| TTS/feedback | Edge/Google + Supertonic | 확인 불가 | edge-tts PyPI 7.4.2(호스트 선택 의존성, 고정 버전 아님) — 변경 근거 없음 | keep-current | 미검증 업그레이드 금지 |
| Quiz | english_quiz, blind STT 격리 | 없음 | — | keep-current | — |
| Display/dashboard | Firefox ESR 153.8.0-r0 kiosk | ESR 153.9 미배포 | pkgs.alpinelinux.org v3.24/aarch64 재확인 = 153.8.0-r0만 존재 | blocked | D10/D14: 공식 패키지 대기 |
| Telemetry/diagnostics | /health, stt_rss_samples.csv 샘플러 | 기기 오프라인으로 수집 불가 | — | blocked | M01 종결 대기는 기기 복구 후 |
| Testing/deployment | 359 unittest, dry-run/live E2E 도구 | 없음 | — | keep-current | 오프라인 기준선 전부 통과 |
| Security/privacy/supply chain | 이미지 digest 고정, 로컬 우선 정책 | 신규 없음 | 신규 없음 | keep-current | — |

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | --- | --- | --- |
| `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | macOS `.venv` | 359건 | OK (skipped=3), 11.5s | 없음 |
| `.venv/bin/python tests/run_voice_benchmark.py` | 동일 | 187건 | 187/187 (100.0%), 1.368ms/cmd | 없음 |
| `curl http://pocobox.local:8765/health` | 로컬 | 3회 시도 | 실패(HTTP 000/mDNS 해석 실패) | 기기 미접속 |
| `ssh pocobox` / `ping pocobox.local` | 로컬 | 2회 시도 | 타임아웃/해석 실패(172.30.1.17:22) | 기기 미접속 |

### 3.2 기존 문제와 실험 회귀의 구분

- 기존 실패: 없음(오프라인 기준선 전부 통과). 시스템 Python으로 실행 시 `requests` 미설치 import error가 났으나 `.venv`로 해결(환경 문제, 코드 문제 아님).
- 이번 작업에서 변경하지 않은 문제: V27 mismatch WARNING(사용자 승인 대기), M01 원인 미확정(측정 계속).
- 측정을 제한한 누락 데이터/장비/권한: **실기기 전체 미접속** — 라이브 지표·M01 샘플러 데이터·dry-run·배포·라이브 E2E 모두오늘 수행하지 않음. OpenAI API 키 부재(D13)는 기존 차단 유지.

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 우선순위·선정 여부 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | Local STT/VAD | sherpa-onnx 2.0.5+ (PR #4258/#4467/#4476) | STT/TTS 안정성·FireRedVAD | 미출시 — 빌드 금지(V22 규칙) | pypi.org/pypi/sherpa-onnx, github.com/k2-fsa/sherpa-onnx/releases (2026-12-19): latest 2.0.4 | blocked, 실행 안 함 |
| C02 | Local LLM | llama.cpp v1.2.0(2026-12-16) | LFM3 등 신규 아키텍처 활성화 전제 | 실기기 paired A/B·알파인 네이티브 빌드 필요, 기기 오프라인 | github.com/ggml-org/llama.cpp/releases/tag/v1.2.0 (2026-12-19 재확인) | blocked (L02), 실행 안 함 |
| C03 | YouTube | yt-dlp 2026.12.12(현행 고정) | — | 12-17 paired 검증 후 업그레이드 기각 이력 | github.com/yt-dlp/yt-dlp/releases (2026-12-19): latest 2026.12.12 | 현행 유지, 신규 버전 없음 |
| C04 | Display | Alpine v3.24 firefox-esr 153.9 | 보안 패치(ESR 153.9 high impact) | 미배포 | pkgs.alpinelinux.org/packages?name=firefox-esr&branch=v3.24&arch=aarch64 (2026-12-19): 153.8.0-r0만 존재 | blocked (D10/D14) |
| C05 | LMS | lyrionmusicserver stable 태그 | — | digest `sha256:260891cf…` 동일, 태그 갱신일 2026-12-04 | hub.docker.com/v2/repositories/lmscommunity/lyrionmusicserver/tags (2026-12-19) | 현행 유지 |
| C06 | Playback | squeezelite 상위 b02a9ac7 | Windows PortAudio 스레드 수정만 | ARM64/ALSA 무관 | github.com/ralph-irving/squeezelite/commits (2026-12-19) | 현행 유지(cc7ee7c0) |
| C07 | Wake word | Vosk 신규 릴리스/모델 | — | latest v0.3.50(2024-04-22), 프로젝트 비활성 | github.com/alphacep/vosk-api/releases (2026-12-19) | 현행 유지 |
| C08 | STT 메모리 | M01 RSS 샘플러 24h+ 데이터 분석 | 증가율·변동 범위 확정 | 기기 로컬 CSV 필요, 기기 오프라인 | 기기 `/srv/pocobox/logs/stt_rss_samples.csv` | blocked — 기기 복구 후 재시도 |
| C09 | Cloud fallback | Gemini 3.5 Flash-Lite / OpenAI gpt-6-luna | 지연·폐지 일정 대응 | 30건+ paired 필요 / API 키 부재 | 기존 실험 기록(pipeline-research-2026-12-15*, -18-llm) | deferred/blocked (D13/D15/D16) |

## 5. 실험 상세

실행한 실험 없음. 전 후보가 기기 미접속·미출시 릴리스·미배포 패키지·사용자 승인 대기로 차단되어 paired 측정을 수행할 수 없었으며, 측정 결과를 추정하거나 생성하지 않았다.

## 6. 채택 및 검증 결과

없음 — 채택 0건. 코드 변경이 없어 배포·라이브 E2E 재실행 불필요(문서 커밋만).

## 7. 기각·보류·차단·현행 유지 및 향후 기회

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| C01 | blocked | sherpa-onnx 2.0.5 미출시(2026-12-19 재확인) | Supertonic 가드·FireRedVAD | 2.0.5+ 릴리스 후 paired A/B | 안정 릴리스 |
| C02 | blocked | 기기 오프라인으로 빌드·A/B 불가 | LFM3 등 신규 아키텍처 활성화 전제 | 알파인 네이티브 빌드 + 의도 파싱 paired A/B | 기기 복구 |
| C04 | blocked | Alpine 공식 저장소에 153.9 미배포 | ESR 153.9 보안 패치 | v3.24에 153.9+-r0 배포 감시 | 공식 패키지 |
| C08 | blocked | 샘플러 데이터 기기에만 존재 | M01 종결(무한 증가 여부 확정) | 24시간+ 데이터 분석 | 기기 복구 |
| C09 | blocked/deferred | API 키 부재 / paired 30건+ 필요 | 폐지 일정 대응·지연 개선 | 운영 조건 paired 반복 | 기기 복구(+D13은 API 키) |
| C03/C05/C06/C07 | keep-current | 업스트림 변화 없음 또는 무관 수정 | — | — | — |

## 8. 재현 방법과 증거

```sh
# 오프라인 기준선
.venv/bin/python -m unittest discover -s tests -p "test_*.py" -v   # 359건 OK(skip 3)
.venv/bin/python tests/run_voice_benchmark.py                        # 187/187, 1.368ms/cmd

# 기기 접속 확인(오늘 실패)
curl -s -m 10 http://pocobox.local:8765/health
ssh -o ConnectTimeout=10 pocobox 'echo SSH_OK'

# 업스트림 버전 확인
curl -s https://pypi.org/pypi/sherpa-onnx/json | python3 -c "import json,sys;print(json.load(sys.stdin)['info']['version'])"
curl -s https://api.github.com/repos/ggml-org/llama.cpp/releases/latest | python3 -c "import json,sys;d=json.load(sys.stdin);print(d['tag_name'],d['published_at'])"
```

- 원시 로그: 별도 저장 없음(이번 실행은 버전 조회와 오프라인 테스트만 수행).
- 임시 파일 및 실험 코드 정리: 정리할 항목 없음.
- 시크릿·개인 음성·민감 로그 미포함 확인: voice.env·API 키 어느 것도 출력하거나 커밋하지 않음.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| sherpa-onnx 최신 버전 | https://pypi.org/pypi/sherpa-onnx/json · https://github.com/k2-fsa/sherpa-onnx/releases/latest | 2.0.4 / v2.0.4 (2026-12-09) | 2026-12-19 | 2.0.5 미출시 |
| llama.cpp 최신 릴리스 | https://github.com/ggml-org/llama.cpp/releases/tag/v1.2.0 | v1.2.0 (2026-12-16) | 2026-12-19 | L02 전제 릴리스 존재 확인, 기기 필요 |
| yt-dlp 최신 릴리스 | https://github.com/yt-dlp/yt-dlp/releases/latest | 2026.12.12 | 2026-12-19 | 현행 고정과 동일 |
| squeezelite 상위 커밋 | https://github.com/ralph-irving/squeezelite/commits/master | b02a9ac7 (2026-11-20) | 2026-12-19 | Windows 전용 수정뿐 |
| Vosk 최신 릴리스 | https://github.com/alphacep/vosk-api/releases/latest | v0.3.50 (2024-04-22) | 2026-12-19 | 변화 없음 |
| Alpine firefox-esr | https://pkgs.alpinelinux.org/packages?name=firefox-esr&branch=v3.24&arch=aarch64 | 153.8.0-r0 | 2026-12-19 | 153.9 미배포 |
| LMS stable 태그 | https://hub.docker.com/v2/repositories/lmscommunity/lyrionmusicserver/tags/ | 9.1.2-stable, sha256:260891cf…, 2026-12-04 | 2026-12-19 | 실행 중 digest와 동일 이력 |
| edge-tts | https://pypi.org/pypi/edge-tts/json | 7.4.2 | 2026-12-19 | 호스트 선택 의존성, 변경 근거 없음 |

## 10. 동일 후속 (22:40 KST, 기기 복구)

사용자 요청으로 동일 실행에서 기기가 복구되어 라이브 측정을 추가 수행했다.

### 10.1 기기 상태 (read-only)

- `ping pocobox.local` 0% 손실(4.6ms), SSH 정상, `/health` ok — voice/STT/LMS/Squeezelite/DAC 전부 정상.
- pocobox-stt: Up 2 days, 648MiB(총 5.4GiB 중), pocobox-lms: Up 6 days, 310MiB. voice 저널 24h 오류 클러스터링 결과 신규 패턴 0건 — YouTube MSE 재시도 WARNING(12:02, 12:13)만 존재하며 기존 재시도 경로로 복구됨(`retry-playback-resumed`).
- AEC3 active(8.3dB 감소, delay 100ms vis), false_wake_rejected 0, adaptive_learning pending 2(기존과 동일).

### 10.2 라이브 검증

| 명령 | 결과 |
| --- | --- |
| `run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100` | **100/100 (100.0%)** |
| 오프라인 의도 벤치마크 | 187/187 (100.0%, 1.368ms/cmd) |

### 10.3 C08/M01 — STT RSS 24시간+ 종결 측정 (측정 완료)

샘플러 CSV 192샘플(4-field), 2026-12-17T13:43Z→2026-12-19T13:35Z(47.9시간) 분석:

- **프로파일:** 12-18 12:00→23:47 UTC 약 12시간 452MB ±1MB 완전 평탄 → 12-19 00:02 활동 시작 시 452→604MB step → 00:47→10:03 약 9.3시간 636MB ±4MB 평탄 → 12:05 635→650MB step → 13:35까지 648~650MB 평탄.
- **판정:** 최근 24h 선형 기울기 +11.4MB/h로 보이나, 이는 활동 시작 시점의 두 번의 step 점프(452→604, 635→650)에서만 비롯되고 각 평탄 구간 내에서는 수 시간 연속 ±4MB 이내로 평탄 — **단조 증가·무한 증가 없음**. 사전 등록 임계(24시간+ 데이터) 도달로 M01 **종결**: `MALLOC_ARENA_MAX=2`·주기 재시작 타이머는 "무한 증가가 확인된 경우에만" 적용 조건이므로 설치하지 않음. 12-17의 1.30GB 관측은 활동 피크로 재확인되는 패턴과 일치.
- 1차 출처: 기기 로컬 `/srv/pocobox/logs/stt_rss_samples.csv` (2026-12-19T13:35Z 샘플 기준). 사본은 로컬 `/tmp`에만 존재(세션 종료 시 정리).

### 10.4 후속 상태

- **M01: 종결** — changelog.md로 이동, todos.md에서 제거.
- **L02(llama.cpp v1.2.0):** 기기 복구로 실행 조건 충족 — 알파인 네이티브 빌드 + paired A/B는 별도 실험 단위(TODO 유지).
- 코드 변경 없음 → 배포·라이브 E2E 재실행 불필요.