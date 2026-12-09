# PocoBox 자동 ASR 평가 루프 리서치 — 2026-12-09

## 1. 요약

- **범위:** 로컬 STT · ASR 교정 · 백그라운드 검증 · STT 모델 측정. 하드웨어/AEC/VAD/wake/TIDAL 재생 경로는 이번 실험에서 변경하지 않았다.
- **기준:** `4f6d1a913d3eee486a1f991b996d3394d849f225` (`main`), 작업 트리 clean.
- **환경:** Mac x86_64 / Python 3.15.2(회귀), 3.11.15(faster-whisper 실험); POCO F1 aarch64 / kernel `7.1.0-rc1-sdm845` / Python 3.14.10; SenseVoice `2024-07-17` INT8, sherpa-onnx `2.0.3`, Qwen3-ASR `0.6B INT8 2026-03-25`.
- **검증 범위:** 오프라인 전체 회귀, 의도 벤치마크, 실기기 배포·헬스, 라이브 E2E, 재시작 중복 처리, 실제 클립·라벨이 있는 fixture에 대한 다중 STT 측정.
- **결과:** 채택 2건(`6a42d2a`, `515cc0b`), 상시 채택 기각 1건, 보류 2건, 나머지는 현행 유지 또는 이번 범위 밖.
- **핵심 결론:**
  - 수동 라벨 없이 클립을 영구 축적하는 자동 평가 데이터셋과 leave-one-out 기준 벤치마크를 도입했다. 실기기 102클립을 저장·재시작 후 0건 재처리했다.
  - 실시간 SenseVoice는 라벨 fixture 8개에서 exact 87.5%, CER 2.08%, 의도 정확도 100%, p50 226.7ms로 현재 실시간 최적이었다.
  - 기기 Qwen3-ASR 0.6B는 fixture exact 62.5%, CER 26.52%, 의도 87.5%, p50 8,656.85ms였고, 1.16GiB RSS를 사용해 상시 검증기로 채택하지 않았다.
  - Mac Whisper large-v3-turbo는 fixture에서 100%·CER 0%였으나 p50 10,478.25ms였고, 실제 불명료한 `버전 몇이냐` 클립에서도 오인식해 정답 라벨러로 단정할 수 없다.
  - 이번 변경으로 인식률이 개선됐다고 주장하지 않는다. 활성 교정 규칙은 계속 0건이며, 독립 검증 엔진이 상시 연결되지 않았다.
- **남은 최우선 기회:** 정확하면서 기기에서 상시 실행 가능한 독립 검증 모델 확보, 실제 명령 클립 수집, 다중 클립 합의가 쌓였을 때 shadow 승격 평가.

> 실행하지 않은 측정은 성공으로 집계하지 않고, 채택/기각/보류/미실험으로 구분한다.

## 2. 전체 파이프라인 커버리지

| 영역 | 현재 구현/버전 | 관찰된 병목/위험 | 조사한 대안/근거 | 상태 | 결정·이유 |
| --- | --- | --- | --- | --- | --- |
| Hardware/OS/boot | postmarketOS/Alpine 3.24.4, `7.1.0-rc1-sdm845` | 이번 범위 아님 | [2026-12-09 리포트](pipeline-research-2026-12-09.md) | not tested | 커널·OS 변경은 검증된 롤백 필요 |
| Network/always-on | NetworkManager, mDNS, 방화벽 | 이번 범위 아님 | 동일 리포트 | not tested | 실기기 접속은 정상 |
| LMS/catalog | LMS stable, TIDAL 1.11.1 | 이번 범위 아님 | 동일 리포트 | not tested | E2E dry-run은 통과 |
| Playback/Squeezelite | Squeezelite 2.0.0-1612, direct ALSA | 이번 범위 아님 | 동일 리포트 | not tested | 재생 경로 변경 금지 |
| USB DAC automation | DAC autoplay active | 이번 범위 아님 | 동일 리포트 | not tested | DAC 핫플러그 실험 미실행 |
| Mic/speaker routing | PulseAudio 17, 내장 mic/spk 격리 | 이번 범위 아님 | 동일 리포트 | not tested | 오디오 라우팅 변경 없음 |
| AEC/DSP | AEC3 + RNNoise + bandpass | 이번 범위 아님 | 동일 리포트 | not tested | 검증 클립은 기존 STT 입력 채널 사용 |
| VAD/recording | dynamic floor + command clips | 명령 클립이 배경 대화 위주로 축적됨 | command dataset + quality metric 도입 | adopted | 클립 상한 1000, 품질 필드 저장 |
| Wake word | Vosk 0.3.50 | 이번 범위 아님 | 동일 리포트 | not tested | wake 회귀는 별도 데이터 필요 |
| Local STT | SenseVoice 2024-07-17 INT8, sherpa 2.0.3 | 불명료 클립 오인식, 독립 참조 부재 | SenseVoice/Qwen3/Whisper 측정 | adopted + keep-current | 실시간 SenseVoice 유지, 평가 데이터셋 도입 |
| ASR correction/context | Jamo learner + aliases | 저유사도 쌍 자동 거부, 규칙이 재시작 전에만 공유되는 구조 | 합의 기반 저유사도 승격 경로 | adopted | 합의+2클립 조건에서만 저유사도 허용, live learner 공유 |
| Intent/routing | rule fast-path + text-only cloud | 이번 범위 아님 | 동일 리포트 | not tested | `parse_command`로 합의 의도만 검증 |
| Execution/verification | `background_verifier` | 같은 엔진 재해석으로 개선 효과 없음 | 다중 엔진 자동 평가 | adopted | mismatch 100건, 자동 교정 0건 유지 |
| TTS/feedback | edge-tts + Supertonic | 이번 범위 아님 | 동일 리포트 | not tested | TTS 변경 없음 |
| Quiz | blind STT 격리 | 학습이 quiz에 유입되면 안 됨 | learner가 quiz 경로에 없음 확인 | keep-current | blind quiz 격리 유지 |
| Display/dashboard | UI 199 | 이번 범위 아님 | 동일 리포트 | not tested | `/verifier/stats`만 확장 |
| Telemetry/diagnostics | JSONL + command clips | 측정 데이터가 클립 prune과 함께 사라짐 | append-only eval JSONL + 해시 인덱스 | adopted | records 0600, 102클립 영구화 |
| Testing/deploy | unittest, intent benchmark, deploy.sh | STT 모델 비교 기준 부재 | `run_stt_benchmark.py` | adopted | leave-one-out + pairwise 측정 |
| Security/privacy | local-first, text-only cloud | 오디오가 외부 엔진으로 새는 위험 | loopback/private/.local URL만 허용, 프록시 비활성 | adopted | 기기 내 검증만 실행, 외부 전송 없음 |

## 3. 기준선과 제약

### 3.1 기준선 명령 및 결과

| 명령/측정 | 환경 | 샘플/반복 | 결과 | 기존 실패·비고 |
| --- | --- | --- | --- | --- |
| `python3 -m unittest discover -s tests -p "test_*.py" -v` | Mac Python 3.15.2, baseline `4f6d1a9` | 264 | OK(skip 3), 12.008s | 없음 |
| `python3 tests/run_voice_benchmark.py` | Mac, baseline | 169 | 169/169, 100%, 4.658ms/cmd | 없음 |
| 배포 후 `./scripts/deploy.sh pocobox` | POCO F1 | 1회 | UI 199, `/ready` 200 | 없음 |
| `POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v` | POCO F1 | 3 | 3/3 OK, 8.552s | 없음 |
| 기존 verifier | POCO F1, 배포 직전 관찰 | 100 clips | mismatch 100, correction 0 | 모두 자동 학습 실패 상태 |
| stored benchmark | Mac, 최초 101 records | 101 | coverage 0.901, empty 10, p50 396.4ms, p95 7,866.5ms | silver 0건(단일 엔진) |

### 3.2 기존 문제와 실험 회귀 구분

- 기존 실패: `background_verifier`가 같은 SenseVoice를 재판정해 개선이 없었고, `ignored_speech → unknown` mismatch가 관측 노이즈로 남아 있었다.
- 재현 여부: 배포 후 102 records 중 mismatch 100건으로 재현. `corrections_recorded` 0건.
- 이번 작업에서 변경하지 않은 문제: `ignored_speech` 경고 수준, cloud text fallback 지연, 불명료 마이크 입력 자체.
- 측정을 제한한 요인: 실제 명령 클립은 102건 중 2건뿐이고 나머지는 `ignored_speech`였다. 정답이 있는 명령은 fixture 8개를 별도로 사용했다.
- 동시 작업: 리포트 작성 중 `daemon.py`, `youtube.py` 등에 이번 작업과 무관한 사용자 변경이 진입했다. `515cc0b`는 해당 파일을 커밋하지 않았고, 별도 worktree에서 본 작업 파일만 278건 회귀를 통과시켰다. 두 번째 런타임 배포는 사용자 변경을 함께 반영하는 것을 막기 위해 실행하지 않았다.

## 4. 리서치 후보 전체 목록

| ID | 영역 | 후보/버전 | 가설·기대 효과 | 호환성·비용·위험 | 1차 출처(접속일) | 우선순위·선정 |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | ASR eval | 다중 엔진 자동 실버 라벨 | 수동 라벨 없이 반복 오인식 데이터를 쌓는다 | 클립/전사 저장량 증가, 잘못된 합의 위험 | 본 리포트·구현 (2026-12-09) | **adopted** |
| C02 | STT | SenseVoice 2024-07-17 INT8 | 실시간 기준 유지 | 정확하지만 불명료 클립에 한계 | [SenseVoiceSmall](https://huggingface.co/FunAudioLLM/SenseVoiceSmall), [sherpa-onnx 2.0.3](https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3) (2026-12-09) | keep-current |
| C03 | STT reviewer | Qwen3-ASR 0.6B INT8 | 독립 재인식 후보 | 기기 RAM·지연 부담, 핫워드 편향 | [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR) (2026-12-09) | 상시 채택 기각 |
| C04 | STT reviewer | faster-whisper small 1.2.1 | 저비용 독립 참조 | Mac 2.3초+, 실제 명령 2개에서 SenseVoice와 전사 불일치 | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (2026-12-09) | 보류 |
| C05 | STT reviewer | faster-whisper large-v3-turbo | fixture에서 최고 정확도 | Mac p50 10.48s, 기기 비현실적 | [whisper-large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) (2026-12-09) | 보류 |
| C06 | STT reviewer | 클라우드 음성 인식 | 잠재 정확도 | 개인 음성 외부 전송, 사용자 명시 승인 없음 | 미실행 (2026-12-09) | not tested |

## 5. 실험 상세

### A01 — 자동 ASR 평가 데이터셋과 안전한 학습 루프

- **가설:** 실시간 엔진을 바꾸지 않고, 클립별 다중 엔진 결과·품질·암묵적 반복 증거를 영구 저장하면 이후 모델을 같은 오디오로 재측정할 수 있다.
- **변경 변수 하나:** `background_verifier`의 재판정 결과 저장 방식만 교체. 실시간 STT 모델·파라미터·AEC/VAD는 유지했다.
- **Control / Candidate:** control은 기존 same-engine verifier; candidate는 자동 데이터셋 + 2계열 독립 합의 + 2클립 확인 후 학습.
- **1차 지표 및 사전 채택 임계치:** 데이터 영구화 재시작 중복 0건, 오류 0건, 라이브 E2E 3/3, 전체 회귀 100%. 인식률 개선은 요구하지 않았다.
- **Guardrail:** 단일 모델 추측 학습 금지, `ignored_speech` 학습 금지, 합의에 의하지 않은 저유사도 교정 금지, blind quiz 격리, 실시간 경로 불변.
- **데이터/환경:** 배포된 실기기 `/srv/pocobox/logs/command_clips`, `/srv/pocobox/logs/asr_eval/records.jsonl`; scan interval 60s, max 20 clips/scan.
- **명령:** `./scripts/deploy.sh pocobox`, `curl /verifier/stats`, `sudo -n systemctl restart pocobox-voice`.
- **롤백:** `git revert 6a42d2a` 후 재배포. JSONL은 수동 보관 후 삭제 가능.

| 지표 | Baseline | Candidate | Delta | 임계치/Guardrail | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| 저장된 평가 records | 0 | 102 | +102 | 오류 0 | 통과 |
| 재시작 후 재처리 | 0(인덱스 없음) | 0 | 유지 | 재처리 0 | 통과 |
| 실제 교정 | 0 | 0 | 0 | 과학습 방지 | 통과(개선 아님) |
| 전체 회귀 | 264 OK | 277 OK | +13 | 실패 0 | 통과 |
| 라이브 E2E | 3/3 | 3/3 | 0 | 실패 0 | 통과 |

- **원시 결과:** records 0600, silver 0건(독립 엔진 미설정), mismatch 100건은 기존 `ignored_speech/unknown` 관측 노이즈.
- **결정:** 채택 `6a42d2a`.
- **근거:** 측정 데이터는 축적되지만 운영 인식·재생 경로에 영향이 없었다.

### A02 — STT 모델 측정 기준

- **가설:** 같은 오디오와 정규화 기준으로 exact/CER/의도/지연을 비교하면 실시간 모델 교체 여부를 판단할 수 있다.
- **변경 변수 하나:** 평가 실행기 추가. 실시간 모델은 유지했다.
- **Control / Candidate:** 실시간 SenseVoice vs Qwen3(기기) vs Whisper small/turbo(Mac).
- **1차 지표:** exact match, mean CER, local intent accuracy, coverage, latency p50/p95.
- **Guardrail:** 음성 외부 전송 금지, leave-one-out 기준에서 자기 참조 금지, 명령과 배경 대화 분리.
- **데이터:** 실제 데이터셋 101 records(명령 2건, 배경 99건)와 fixture 8건.
- **명령:** 저장 기준은 Mac `run_stt_benchmark.py --records ...`; 기기 2엔진은 `PYTHONPATH=/srv/pocobox/bin python3 /tmp/run_stt_benchmark.py --category command --engine ...`; Whisper는 `faster-whisper` 1.2.1 CPU int8 beam 5.
- **롤백:** benchmark 전용이므로 `git revert 515cc0b`.

#### 실제 클립(명령 2건)

| 모델/엔진 | samples | errors | p50 | p95 | realtime exact agreement | realtime intent agreement |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SenseVoice HTTP(기기) | 2 | 0 | 339.55ms | 339.955ms | 1.000 | 1.000 |
| Qwen3 HTTP(기기) | 2 | 0 | 11,853.4ms | 12,215.83ms | 0.000 | 0.500 |
| Whisper small(Mac) | 2 | 0 | 6,167.85ms | 9,301.695ms | 0.000 | 1.000 |
| Whisper large-v3-turbo(Mac) | 2 | 0 | 14,567.9ms | 15,116.9ms | 0.000 | 1.000 |

- 실제 `버전 몇이냐` 클립은 SenseVoice `어떤 몇야?`, Whisper small `어떤 멸치야`, turbo `어떤 며칠야`, Qwen3는 이전 단일 실험에서 `我到你这。`였다. 어떤 모델도 정답 합의를 만들지 못했으므로 자동 학습 후보로 채택하지 않는 것이 올바른 동작이다.
- Mac과 기기 지연은 같은 환경이 아니므로 직접 비교해 성능 우위를 주장하지 않는다.

#### 라벨이 있는 fixture 8건

| 모델/엔진 | exact | mean CER | intent accuracy | coverage | p50 | p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SenseVoice(기기) | 0.875 | 0.0208 | 1.000 | 1.000 | 226.7ms | 307.325ms |
| Qwen3(기기) | 0.625 | 0.2652 | 0.875 | 1.000 | 8,656.85ms | 11,257.035ms |
| Whisper small(Mac) | 0.875 | 0.0312 | 1.000 | 1.000 | 2,362.25ms | 3,772.3ms |
| Whisper large-v3-turbo(Mac) | 1.000 | 0.000 | 1.000 | 1.000 | 10,478.25ms | 17,322.47ms |

- 첫 원격 HTTP 시도는 SSH TCP forwarding이 차단돼 12건 전부 오류로 종료됐다. 이 결과는 0으로 변환하지 않고 무효 시도로 제외했고, 기기 내부 실행으로 재측정했다.
- Whisper turbo가 fixture에서 가장 정확했지만 실제 불명료 명령 2건에서 완전 일치하지 않았다. 따라서 상시 참조 모델 채택 기준(실제 클립에서 합의·기기 실행 가능성)을 충족하지 못했다.

## 6. 채택 및 검증 결과

| 변경 | 측정된 개선 | 추가/수정 테스트 | 전체 회귀 | 커밋 | Push/배포 | 롤백 |
| --- | --- | --- | --- | --- | --- | --- |
| 자동 ASR 평가 데이터셋·합의 학습 | 영구 데이터 102건, 재시작 재처리 0건, 오류 0건 | 13건 신규/갱신 | 277 OK(skip 3) | `6a42d2a` | push + 배포, UI 199 | `git revert 6a42d2a` |
| STT benchmark 카테고리 분리 | 명령/배경 대화 분리, pairwise 지표 | benchmark 2건 신규 | 별도 worktree 278 OK(skip 3) | `515cc0b` | push, 런타임 변경 없어 미배포 | `git revert 515cc0b` |

- 채택 후 실기기: `/ready` 200, voice 재시작 후 `clips_verified=0`, `records=102`, `processed_hashes=102`, errors 0.
- 배포 후 임시 Qwen3 컨테이너 삭제, `pocobox-stt`만 유지, available RAM 2,152MB로 회복.
- 남은 위험: 실제 명령 데이터가 적고, 독립 검증 엔진이 상시 연결되지 않아 silver 라벨이 아직 0건이다.

## 7. 기각·보류·차단·현행 유지

| ID | 상태 | 결과/미검증 이유 | 기대 가치 | 부족한 증거·다음 실험 | 필요한 조건 |
| --- | --- | --- | --- | --- | --- |
| C03 Qwen3 상시 reviewer | rejected | 기기 RSS 1.16GiB, 명령 2건에서 realtime exact 0/2, fixture CER 26.52%, p50 8.66s | 독립 재인식 | 저자원·정확한 모델 대체 | available RAM와 paired 정확도 기준 충족 |
| C04 Whisper small reviewer | deferred | fixture exact 87.5%·의도 100%이나 Mac 전용, 실제 명령 전사 불일치 | 저비용 독립 참조 | Mac/LAN 상시 서화 + 실제 명령 30건 이상 | LAN Whisper HTTP 서버와 개인정보 동의 |
| C05 Whisper turbo reviewer | deferred | fixture 100%·CER 0%이나 실제 클립 오인식, Mac p50 10.48s | 최고 정확 참조 | 상시 서버화 paired 실측 | LAN 서버, 배치 실행 전략 |
| C06 클라우드 음성 reviewer | not tested | 개인 오디오 외부 전송 승인 없음 | 잠재 정확도 | 사용자 승인 시 opt-in paired 실험 | 명시적 동의·전송 경로 |
| 실시간 STT 교체 | rejected | SenseVoice가 정확도/지연 균형 유지, 후보 모두 열등 또는 미충족 | 사용자 지연 유지 | 실제 명령 30건 이상 참조 데이터 | 정확한 독립 참조 확보 |
| 나머지 파이프라인 | keep-current/not tested | [2026-12-09 리포트](pipeline-research-2026-12-09.md)에서 유지 판정 반복 | 해당 없음 | 별도 범위 실험 | 후속 세션 |

## 8. 재현 방법과 증거

```sh
# 1. 오프라인 회귀
python3 -m unittest discover -s tests -p "test_*.py" -v

# 2. 의도 벤치마크
python3 tests/run_voice_benchmark.py

# 3. 배포와 실기기 확인
./scripts/deploy.sh pocobox
curl -s http://pocobox.local:8765/ready
curl -s http://pocobox.local:8765/verifier/stats | python3 -m json.tool

# 4. 저장된 데이터 기준 모델 평가
scp pocobox:/srv/pocobox/logs/asr_eval/records.jsonl /tmp/pocobox-asr-records.jsonl
python3 tests/run_stt_benchmark.py --records /tmp/pocobox-asr-records.jsonl

# 5. 기기 내부 엔진 재측정
scp tests/run_stt_benchmark.py pocobox:/tmp/run_stt_benchmark.py
ssh pocobox 'PYTHONPATH=/srv/pocobox/bin:/srv/pocobox/bin/lms_client \
  python3 /tmp/run_stt_benchmark.py \
  --records /srv/pocobox/logs/asr_eval/records.jsonl \
  --clips-dir /srv/pocobox/logs/command_clips \
  --category command \
  --engine "qwen=http://127.0.0.1:8777|qwen3|qwen"'
```

- 원시 데이터 위치: 기기 `/srv/pocobox/logs/asr_eval/records.jsonl` (0600), 오디오 `/srv/pocobox/logs/command_clips`. 개인 음성과 전사는 Git에 넣지 않았다.
- 임시 정리: 기기 `/tmp/run_stt_benchmark.py`, `/tmp/fixture_eval.py`, `/tmp/pocobox-fixtures`, `pocobox-stt-verify` 컨테이너 삭제 완료. Mac 실험 스크립트는 세션 임시 경로에만 존재하고 커밋하지 않았다.
- 시크릿·개인 음성 미포함: `git show 6a42d2a --stat`, `git show 515cc0b --stat`에는 오디오·환경값·API 키가 없다.

## 9. 출처

| 주장/후보 | 1차 출처 URL | 문서/릴리스 버전 | 접속일 | 확인 내용 |
| --- | --- | --- | --- | --- |
| SenseVoiceSmall | <https://huggingface.co/FunAudioLLM/SenseVoiceSmall> | 모델 카드 | 2026-12-09 | 한국어·영어 ASR 지원, edge용 모델 |
| sherpa-onnx runtime | <https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3> | 2.0.3 | 2026-12-09 | 기기 컨테이너 pin과 동일 |
| Qwen3-ASR | <https://github.com/QwenLM/Qwen3-ASR> | 오픈소스 시리즈, Apache-2.0 | 2026-12-09 | 다국어 ASR, 언어 감지 지원 |
| faster-whisper | <https://github.com/SYSTRAN/faster-whisper> | MIT, CTranslate2 | 2026-12-09 | Whisper CPU/INT8 실행 경로 |
| Whisper large-v3-turbo | <https://huggingface.co/openai/whisper-large-v3-turbo> | large-v3 축소 디코더 | 2026-12-09 | 품질 소폭 하락 대비 속도 개선 모델 |
