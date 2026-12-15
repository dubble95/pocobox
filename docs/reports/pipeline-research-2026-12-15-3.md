# PocoBox 광범위 개선 탐색 리포트 — 2026-12-15 (3차)

## 1. 요약

- **범위:** 직전 리서치(호출부호·문맥·곡 매칭) 이후 코드·실기기 운영 상태·로그·telemetry를 넓게 재점검했다. `AGENTS.md` 제약(SenseVoice 2024-07-17 고정, `lang=ko`, `cpuset=4-7`, Docker host networking, direct ALSA/USB DAC, dynamic `wake_cmd_floor`, blind quiz STT, 시크릿 비노출)은 변경하지 않았다.
- **기준:** `d81bcc0` (`main`, `origin/main` 동기화), 작업 트리 clean. 배포 후 UI 263.
- **환경:** 실기기 postmarketOS v26.06 (Alpine 3.24.4, systemd 261), kernel `7.1.0-rc1-sdm845`, aarch64, Python 3.14.11, sherpa-onnx 2.0.4, SenseVoice INT8 2024-07-17, Vosk `vosk-model-small-en-us-0.15`, llama-server `qwen2.5-0.5b-instruct-q4_k_m`, LMS `stable`, native Squeezelite 2.0.0-1612, provider `gemini` (`gemini-3.1-flash-lite`).
- **결과:** 채택 3건(자동 덕킹 워치독, journald 상한, Vosk 디코이 정리) + 기기 `/tmp` 정리 1건. 보류 1건(D17 로컬 SLM), 관찰·현행 유지 다수.
- **검증:** 오프라인 전체 테스트 332건 OK(skip 3), 라이브 E2E 3/3, 배포 후 `/health` ok·`/ready` 200·주요 서비스 active·failed unit 0.

> `측정 완료`, `미검증`, `실기기 검증 필요`를 구분했다.

## 2. 탐색 결과와 판정

| 영역 | 관찰 | 조치 | 상태 |
| --- | --- | --- | --- |
| Auto-duck 워치독 | 24시간 로그에 10초 워치독이 느린 TIDAL 검색(약 16초)과 로컬 SLM(4초)+ACK TTS 중간에 음량을 100%로 되돌리는 경고 2회 | 기본 10→20초, 실행 직전 갱신, TTS 길이 기반 `max(20, 6+글자수×0.25)` 연장 + 회귀 2건 | **채택·측정 완료** |
| journald 용량 | 영구 journal이 666.8MB까지 무제한 누적(`SystemMaxUse` 미설정) | `infra/system/99-pocobox-journald.conf`(`SystemMaxUse=200M`, `SystemKeepFree=1G`, `MaxRetentionSec=30day`) + `deploy.sh` 설치/재시작/vacuum | **채택·실기기 666.8M→198.3M** |
| Vosk 디코이 문법 | 기동마다 OOV 경고 4줄(`poka`, `menos`, `poquito`), 디코이 중복(`poco a poco`×5, `hey baby`×2, `poco`×2) | OOV 4개·중복 제거, 고유 디코이 80→76 | **채택·기동 경고 0건** |
| 기기 `/tmp` | 이전 VAD/SLM 실험 산출물이 tmpfs에 115MB+ 잔존 | `ten-vad`, `vad_eval*`, `slm_ab*` 등 제거(런타임 `pocobox_audio_history` 유지) | **정리·153.4M→약 37M** |
| Background verifier mismatch | 전체 telemetry mismatch 17,573건 중 16,236건이 `ignored_speech(ok=False)→unknown(ok=False)`, 나머지 대부분 `ignored_speech→명령(ok=True)` | `ignored_speech` 재분류 관측 지표는 기존 테스트가 명시적으로 요구하므로 유지 | 현행 유지(의도된 지표) |
| 로컬 SLM | `포코야 베토벤 음악.`이 `play_mix`로 오분류(규칙 파서 `베토벤 음악 틀어줘`는 `play_search Beethoven`), SLM에 호출어 포함 원문 전달 | 호출어 제거 텍스트·프롬프트 보강 후보를 paired 검증하도록 D17 등록 | **미검증·보류 D17** |
| 미사용 모델 파일 | `/srv/pocobox/models`에 `qwen3.5-0.8b`(553MB), `qwen3-asr`(954MB) 실험 모델 잔존 | 디스크 여유 충분(사용률 21%)하고 향후 실험 가능성 있어 삭제하지 않음 | 관찰 |
| adaptive learning | `pending_rules=2`(`너야 응`, `오 먹`), `active_rules=0` | 2회 독립 확인 전이라 정상 대기 상태, 개입 없음 | 현행 유지 |
| 최근 명령 실패 | `백토바 음악 틀어줘`(TIDAL 실패, 베토벤 오인식 추정), `튜브에서 레인 댄스`(ASR 오인식), `한곡 무한 재생` LMS 응답 종료 오류 1건 | 단발 사례·단일 원인 특정 불가로 규칙/별칭 추가 보류 | 미검증 |
| 서비스/자원 | voice ~290MiB, llama ~478MiB, STT 컨테이너 ~507MiB, LMS ~184MiB; RAM 5.5GB 중 여유 ~2.2GB, disk 21%, failed unit 0 | 변경 없음 | 정상 |

## 3. 기준선과 검증

| 명령/측정 | 환경 | 결과 |
| --- | --- | --- |
| 오프라인 단위 테스트(변경 전 기준선) | 로컬 `.venv/bin/python` | 329건 OK(skip 3) → 최종 332건 OK(skip 3) |
| `journalctl --disk-usage` | 실기기 배포 전 | 666.8M |
| `journalctl --disk-usage` | 실기기 배포 후 | 198.3M |
| `df -h /tmp` / `du -sh /tmp` | 실기기 정리 전 | tmpfs 153.4M 사용 |
| `df -h /tmp` / `du -sh /tmp` | 실기기 정리 후 | tmpfs 약 37–39M 사용 |
| Vosk 기동 로그 | 실기기 배포 전 | `decoys=80`, `Ignoring word missing in vocabulary` 4줄 |
| Vosk 기동 로그 | 실기기 배포 후 | `decoys=76`, 경고 0줄 |
| `/health`, `/ready` | 실기기 배포 후 | ok, UI 263, ready 200 |
| 라이브 E2E | 실기기 배포 후 | 3/3 OK |

## 4. 변경 파일

- `services/voice_control/daemon.py`: `DUCK_WATCHDOG_TIMEOUT_SEC=20.0`, `_speech_watchdog_timeout()`, `_refresh_duck_watchdog()`, `_speak_answer`/`_execute_intent_with_ack` 갱신, 워치독 로그에 실제 timeout 표시.
- `tests/test_voice_dsp_and_ducking.py`: 장기 TTS 워치독 연장·기본 20초 회귀 2건.
- `infra/system/99-pocobox-journald.conf`: journald 크기/보존 상한.
- `scripts/deploy.sh`: journald 드롭인 배포(변경 시 재시작)와 `journalctl --vacuum-size=200M`.
- `services/voice_control/wakeword.py`: OOV·중복 디코이 정리.
- `tests/test_voice_qa_and_tts.py`: 디코이 중복/OOV 금지 회귀 1건.

## 5. 재현 명령

```sh
.venv/bin/python -m unittest discover -s tests -p "test_*.py"
ssh pocobox 'journalctl --disk-usage; cat /etc/systemd/journald.conf.d/99-pocobox-journald.conf'
ssh pocobox 'journalctl -u pocobox-voice --since "-5 min" --no-pager | grep -E "Loaded Vosk|Ignoring word"'
POCOBOX_LIVE=1 .venv/bin/python -m unittest tests.test_live_pocobox_e2e -v
```

## 6. 한계

- 워치독 수정은 단위 테스트와 로그 기반 원인 분석으로 검증했으며, 실기기에서 20초 초과 TTS를 의도적으로 재현한 라이브 타이밍 측정은 수행하지 않았다(실사용 로그에서 워치독 오작동 2회 확인).
- 로컬 SLM 오분류는 단발 실기기 로그 관찰이며 paired 개선 실험은 D17로 남겼다.
- TIDAL/ASR 오인식 단발 사례(`백토바`, `튜브에서`)는 재현 표본이 부족해 규칙을 추가하지 않았다.
