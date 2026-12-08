# PocoBox 후속 실험 결과 — 2026-12-08

- 시작 기준: `1a4b69503adf8c40abc34f62a664f76a274aa766`, main, clean worktree
- 환경: macOS Python 3.15.2 / POCO F1 Python 3.14.10, postmarketOS v26.06, `7.1.0-rc1-sdm845`
- 전체 회귀: 최종 257건 OK(skip 3)
- 상세 수치와 커밋은 [changelog.md](../../changelog.md)의 2026-12-08 섹션에 기록했다.

## 결정 요약

| ID | 상태 | 결과 |
|---|---|---|
| D03 | rejected | edge-tts 7.4.2가 한국어·영어 평균 첫 음성 지연을 각각 11.4%·13.5% 늘려 7.3.1 유지 |
| D04 | blocked | Gemini structured output baseline/candidate 각 6쌍 모두 503/timeout; 정상 응답 후 재시험 |
| D05 | adopted | `/health` 200 하위호환 유지, `/ready` 200/503 추가 및 STT/LMS 장애·복구 검증 |
| D06 | adopted | hidden 탭 slow polling 15→0건/30초, visible·SSE·재노출 즉시 갱신 유지 |
| D08 | adopted | 실기기 Python 3.14 staged `compileall` 게이트, 구문 오류 거부·서비스 무중단 확인 |
| D09 | adopted | Gemini 키를 URL query에서 `x-goog-api-key` 헤더로 이동; 비밀값 로그 0건 |
| D07 | adopted (기록만) | 모델 15개 SHA-256·Docker digest 기록; 전체 pin/hash 미확보라 CI는 미추가 |
| V09 | rejected | Vosk partial words candidate가 threshold 0.0에서도 TP 12→0으로 붕괴 |
| V10 | rejected | AEC delay 150ms와 최고 후보 차이 0.041dB; 음향 지연 상관도는 유효 기준 미달 |
| V11 | rejected | SenseVoice batch 전사 불일치 6/13, p50 +88.7%, 평균 +9.9% |
| V12 | rejected | SpeexDSP의 실제 AEC 이득 0, 44.1k CPU +178%로 현행 상태형 리샘플러 유지 |
| V13 | rejected | Silero shadow에서 명령 1/5가 `next`→`unknown`; dynamic VAD 대체 금지 유지 |
| V14 | rejected | little 모델 잡음 CPU -51.8%였지만 무음 이득 0, FP +1, 억제 성능 저하 |
| V15 | blocked | PyPI yanked; `-j3` SIGKILL, `-j1` `Python.h` 부재로 Kiwi 소스 빌드 실패 |
| V17 | keep-current | 사용자 stable-only 결정에 따라 9.2.0 후보 중단·삭제, 현행 stable digest 복구 |
| V18 | deferred | 공식 mainline 부팅·모뎀 경고와 복원 검증 부재로 7.3 커널/DTB 미적용 |

## 채택 변경의 실기기 검증

- D05: STT/LMS 각각 중지 시 `/health` 200·`/ready` 503, 복구 후 200, voice NRestarts=0.
- D06: visible은 두 구현 165건/30초, hidden은 165→150건; 대상 slow request는 15→0건.
- D08: 정상 compileall 통과, 의도적 구문 오류 거부 전후 voice PID·boot ID·readiness 불변.
- D09: 배포 코드 query key 0건, live 로그 실제 키·`?key=` 0건. Gemini 고부하 503은 남아 있어 성공 응답은 미검증.
- D07: 배포 전후 STT/LMS 이미지 digest 불변, `sha256sum -c stt/SHA256SUMS` OK.
- V17 종료 후: LMS `stable@sha256:260891cf…` running, `/ready` 200, failed unit 0.

## 재현과 근거

실험은 각 항목의 control을 보존하고 임시 `/tmp` 후보를 사용했다. 모델·개인 음성·자격증명·대용량 원시 로그는 커밋하지 않았고 임시 후보와 음성은 삭제했다. 공식 출처와 1차 기준선은 [기존 파이프라인 조사](pipeline-research-2026-12-08.md) §8을 사용했다.

- Vosk 0.3.50: <https://github.com/alphacep/vosk-api/releases/tag/v0.3.50>
- sherpa-onnx 2.0.3: <https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3>
- Silero VAD 6.3: <https://github.com/snakers4/silero-vad/releases/tag/v6.3>
- RNNoise 0.2: <https://github.com/xiph/rnnoise/releases/tag/v0.2>
- Kiwi 0.25.0: <https://github.com/bab2min/Kiwi/releases/tag/v0.25.0>
- LMS DASH: <https://github.com/LMS-Community/slimserver/pull/1743>
- TIDAL native DASH: <https://github.com/michaelherger/lms-plugin-tidal/pull/120>
- POCO F1 기기 상태: <https://wiki.postmarketos.org/wiki/Xiaomi_Poco_F1_(xiaomi-beryllium)>

## 남은 항목

- D04: Gemini 3.1 Flash-Lite 정상 응답 복구 후 동일 structured-output A/B.
- V15: yanked 원인 해소 버전과 호환 개발 헤더·안전한 소스 빌드 방법 확보 후 shadow-only 평가.
- V18: 공식 7.3 지원 상태, boot/DTB/모듈 백업 복원 시험, fastboot 복구 및 cold boot 20회 검증 전에는 적용 금지.
