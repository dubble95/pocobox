# PocoBox 파이프라인 리서치 리포트 — 2026-12-17 (심야, V27·M01 후속 실험)

## 1. 요약

- **범위:** 2026-12-17 야간 자동 실행이 등록한 TODO 2건(V27 ignored_speech→명령 재해석 오탐 조사, M01 pocobox-stt 메모리 증가 조사)에 한정.
- **기준:** `2d8f3c7` (`agents/pocobox-audio-pipeline-improvements`, clean worktree, `origin/main`과 동일). 기기는 `b30d5c7` 이후 코드 변경 없는 문서 커밋만 올려 배포 불필요 상태.
- **환경:** 로컬 macOS / `.venv` Python; 실기기 postmarketOS v26.06(aarch64, musl), pocobox-stt Docker(sherpa-onnx 2.0.4, SenseVoice 2024-07-17 INT8, `lang=ko`, `cpuset=4-7`), pocobox-llama(Qwen2.5-0.5B-Instruct Q4_K_M, `127.0.0.1:8767`, `-t 4 --parallel 1 --temp 0.0`).
- **검증 범위:** 오프라인 단위 테스트 / 실기기 telemetry·eval 데이터 분석 / 실기기 격리 paired 실험 4종(STT arena, TTS retention, shape variety, thread-formation) / 실기기 SLM paired 실험 2종(프롬프트 v1·v2). 라이브 E2E는 커밋 후 재확인.
- **결과:** 코드 채택 0건, 기각 4건(V27 프롬프트 v1·v2, M01 arena workaround, M01 재생성·환경변수 조치 보류), 계측 인프라 1건 설치(RSS/CPU 샘플러), 현행 유지 2건(V27 집계·WARNING·telemetry, M01 컨테이너 설정).
- **핵심 결론:**
  1. **V27:** ignored_speech→명령 재해석 mismatch 1,009건(중복 제거) 전수 검사에서 wake cue 포함 클립 **0건**, 무성→"포코야 …" 명령 망상 **15건** — 실제 무시된 명령(false negative)이 아닌 **ambient 오탐**으로 결론. 단, 로컬 SLM 프롬프트 보강 paired 실험 v1(ambient FP 80%→48%)은 실제 명령 5건 회귀로 기각, v2(64%, 회귀 2건)는 임계치 미달+회귀로 기각 → **현행 프롬프트·게이트·집계·WARNING·telemetry 유지**.
  2. **M01:** pocobox-stt RSS는 단조 증가가 아니라 **활동 연동 변동**(1.29GB 피크 → 무재시작 상태 0.90GB 안정)으로 재측정됨. ORT arena retention 가설(#4138)은 격리 실험(STT 200 shape·TTS 120합성)에서 재현되지 않아 workaround 기각. thread-per-request 기반 파편화는 방향성 증거만 존재(+12.7MB→`MALLOC_ARENA_MAX=2` +3.8MB)하며 live 증가량의 ~1/10 규모 → 원인 확정 전 운영 조치 없음. **24시간 추이 계측용 샘플러 설치**, TODO 유지.
- **남은 최우선 기회:** ① 샘플러 24시간+ 데이터로 M01 증가율 확정(무한 증가 확인 시 `MALLOC_ARENA_MAX=2` 또는 주기 재시작 타이머 후보). ② V27 경고 노이즈 정리 정책(ignored→cmd WARNING 격하안)은 사용자 승인 대기.

## 2. V27 — ignored_speech→명령 재해석 오탐 조사

### 2.1 Clip별 재검토 (전수)

기기 telemetry 2파일(`voice_telemetry.jsonl`, `.1`)의 `command_verification_mismatch` 전체에서 `ignored_speech(ok=False)→명령(ok=True)` 이벤트 1,371건 → **중복 제거 1,009클립**:

| 재해석 provider | 클립 수 |
| --- | ---: |
| sensevoice+local-slm | 699 |
| sensevoice+gemini-text | 193 |
| sensevoice+rule | 103 |
| gemini-audio | 13 |
| sensevoice-local | 1 |

분류( recorded 트랜스크립트 재분석):

- **wake cue 포함 recorded 트랜스크립트: 0/1,009** — 라이브가 무시한 발화 중 호출어 포함된 것 없음 → missed command 증거 부재.
- re-트랜스크립트가 recorded에 없던 "포코야 …"를 생성한 클립 **15건** — 전부 `그.`, `예.`, `は.` 등 무의미 절편을 gemini-audio가 완전한 명령으로 망상(예: `그.`→`포코야 오늘 서울 날씨 어때`→weather).
- recorded 트랜스크립트가 규칙 파서에 명령으로 파싱되는 클립 3건 — 내용 전부 대화 절편(`그거얘능곡 너무 훨씬 더 좋아졌거든.` 등).
- 나머지 900+건은 household 대화·TV 방송·노래 가사(`최근에 이 노래 했는데.`→now_playing, `그리고 음악순이 저한테는 …`→play_search 등). `music_playing` 플래그는 전 건 false, `repeat_after_failure`도 전 건 false.

**판정: ambient 오탐 100%(경계 3클립 포함 false negative ≈ 0%).** live 경로는 wake 게이트로 올바르게 무시했고, mismatch는 백그라운드 검증기의 `enforce_wake_word=False` 재해석에서 SLM/LLM이 ambient를 명령으로 변환해발생한다. 재해석 실행은 발생하지 않으므로 사용자 대기 측정·학습 오염은 없다(`_should_record_correction`이 `ignored_speech`를 차단, 회귀 테스트로 고정).

### 2.2 paired 실험 — 로컬 SLM 프롬프트 보강 (D17 후속)

- **가설:** ambient 거부 규칙·예시를 추가한 system prompt가 ambient FP를 줄이면서 명령 이해를 보존한다.
- **Control:** 배포 현행 prompt(`cloud_stt_intent._local_llm_text_intent`, 기기 코드에서 캡처). **Candidate v1:** `unknown` 규칙에 ambient 거부 문장(노래/음악/곡/가수/날씨 키워드 열거) + ambient unknown 예시 3건. **Candidate v2:** v1의 키워드 열거를 제거한 순화 문장 + 예시 2건.
- **공통 조건:** 동일 llama-server(Qwen2.5-0.5B Q4_K_M), `temperature=0.0`, `max_tokens=50`, GBNF grammar, guard는 운영 `_intent_from_llm_payload` 재사용.
- **데이터:** ambient 150건(mismatch 638건 고유 트랜스크립트 중 seed=17 무작위,길이≥4문자) / 명령 187건(`tests/dataset/voice_commands_ko_en.json` 전체).
- **사전 채택 임계치:** ambient FP **상대 ≥50% 감소** AND 명령 정확도 **회귀 0건**(guardrail).
- **실행:** `ssh pocobox 'python3 /tmp/m01_work/v27_slm_experiment.py'` (+v2), 2026-12-17 22:12~23:59 KST, 기기 부하 5~10 상태에서 실행(타임아웃 오류는 양arm 제외·기록).

| 지표 | Control | v1 | v2 | 임계치 | 판정 |
| --- | ---: | ---: | ---: | --- | --- |
| Ambient FP율 | 120/150 (80%) | 72/150 (48%) | 96/150 (64%) | ≤40% (상대 -50%) | v1 충족, v2 미달 |
| 명령 정확 | 116/187 | 112/187 | 113/187 | 회귀 0 | **v1 회귀 5, v2 회귀 2 → 위반** |
| 오류(타임아웃/파싱) | 5+5 | 16+2 | 5+4 | — | 부하 기인, FP율 계산에서 제외 |

- v1 회귀: `타이달 마이 믹스 재생해줘` play_mix→play_search, `반복 재생` repeat_one→resume, `이 음악 뭐야` now_playing→play_search, `미세먼지 어때` weather→unknown, `사계 중 봄` play_search→unknown. 개선 0건.
- v2 회귀: `음악 꺼줘` pause→play_mix, `이 음악 뭐야` now_playing→play_search.
- **결정: v1·v2 모두 기각.** 0.5B SLM은 ambient 거부 규칙을 줄이면 짧은 실제 명령(특히 음악 도메인 단어 포함 명령)까지 거부하는 트레이드오프에서 자유롭지 않다. 규칙의 키워드(노래/음악)를 제거한 v2도 `음악 꺼줘`·`이 음악 뭐야` 회귀가 남아 도메인 명령과 ambient의 경계를 모델이 신뢰 못 함.
- **게이트 보강 대안 검토(미실행):** `play_cues`/`is_meaningful_cloud_candidate` 게이트를 조이면 D17이 의도적으로 허용한 아티스트·곡·장르 단독 발화(`베토벤 음악`→play_search)와 정면 충돌 → 승인·추가 검증 없이 수정 금지.
- **노이즈 정리 정책(승인 대기안):** 현행 집계·WARNING·telemetry는 `tests/test_background_verifier.py`가 명시적으로 고정(양쪽 실패 DEBUG 격하·telemetry 유지·ignored→cmd WARNING 유지)하므로 변경하지 않았다. 승인 시 후보: ① recorded 트랜스크립트에 wake cue 없고 재해석 provider가 `local-slm`/`gemini`인 ignored→cmd mismatch를 WARNING→DEBUG 격하(telemetry 기록 유지) — 이번 측정으로 이 유형의 클립의 ~99%가 ambient이므로 오탐 아님. ② telemetry에 `slm_hallucination_suspected` 플래그 추가 후 집계 분리. 둘 다 기존 테스트 수정을 수반하므로 사용자 승인 필요.

## 3. M01 — pocobox-stt 메모리 증가 조사

### 3.1 실기기 측정 (컨테이너 가동 2026-12-17T05:01:56Z, RestartCount=0)

| 시점(KST) | VmRSS(PID1) | 비고 |
| --- | ---: | --- |
| 22:15 (가동 8.2h) | 1,291 MB | docker stats 1.221GiB, TODO 등록 측정치 |
| 22:43 | 1,019 MB | |
| 22:58~23:58 | 895 MB (고정) | 무재시작 상태 -396MB |
| 23:58 ( Sampler 2차) | 904 MB | v2 실험 기간 소폭 반등 |

- 요청량(컨테이너 기동 이후): STT 2,142건, TTS 79건. D20 재빌드 직후 672MB → 현재 안정값 ~895MB (+223MB/10h)이나 **단조 증가 아님** — 22:23~22:24 quiz TTS 장합성(21~28s, 377~424KB WAV) 활동 구간의 피크가 1.3GB로 관측된 것으로 추정.
- `memory.current`(cgroup)는 페이지캐시를 포함해 1.2~1.8GB로 변동 — RSS와 혼동 금지.
- 시스템: 총 5.4GB, 가용 ~1.2GB, swap 사용 674MB. 컨테이너 memory limit 미설정, OOM 이력 없음.

### 3.2 가설 검증 실험 (격리, 컨테이너 내 별도 프로세스)

| 실험 | 구성 | 결과 | 판정 |
| --- | --- | --- | --- |
| E1 arena retention (#4138) | SenseVoice, 24clip×5round, default vs `EnableCpuMemArena=0`+`EnableMemPattern=0` | RSS 양쪽 ~350MB 고정. noarena 지연 오히려 악화(p50 380→1,863ms 가장 나쁜 round) | **기각** — 단기 클립 workload에서 재현 안 됨, workaround 역효과 |
| E2 TTS retention | Supertonic-3, 5텍스트×30합성 | RSS 350.9MB 4round 연속 고정 | retention 없음 |
| E3 shape variety | SenseVoice, 200건 고유 길이(0.4~7.9s)×4round | 377→413MB 후 600decode 연속 고정(±16KB) | shape 다양성으로도 재현 안 됨 |
| E4 thread-formation | request별 스레드 생성 400건, default vs `MALLOC_ARENA_MAX=2` | 증가 +12.7MB vs +3.8MB (1/3.4) | **방향성 증거** —.live 증가(~280KB/request)의 ~1/10 규모로 원인 확정 부족 |

- 업스트림 조사: k2-fsa/sherpa-onnx#4138(2026-10-30 closed) — ORT CPU memory arena·memory pattern이 decode 작업세트를 보존. 공식 workaround는 `provider="cpu:<cfg>"`(E1에서 역효과 확인) 및 VAD 분할. Our workload(≤8s 클립)에서는 재현되지 않음(#4138 재현 조건: 180s 장곡 decode). sherpa-onnx 2.0.4 고정 유지.
- **결론:** "8시간 1.30GB"는 누수가 아니라 activity 피크로 재해석됨. 안정 baseline(~895MB)과 D20 직후(672MB) 차이는 thread 파편화+ working set으로 추정되나 E4가 확정적이지 않음. **컨테이너 재생성·환경변수·재시작 타이머 등 운영 조치는원인 확정 전까지 하지 않는다**(TODO 규칙).

### 3.3 계측 인프라 (유일한 기기 변경)

- `/srv/pocobox/bin/stt_rss_sampler.sh` + `pocobox-stt-rss-sampler.service/.timer`(15분 주기, sudo 설치) → `/srv/pocobox/logs/stt_rss_samples.csv`에 `utc,VmRSS_kB,cgroup_memory_bytes,cpu_usage_usec` 적재. measurement-only, 페이지~수 KB/일. 24시간+ 데이터로 증가율·변동 범위 확정 후 M01 TODO를 종결한다.
- 저장소 코드는 변경하지 않았으므로 배포 불필요. 샘플러는 기기 로컬 자산이며 M01 종결 시 저장소 이전 또는 제거를 결정한다.

## 4. 적용 변경

코드 변경 없음 → 배포 불필이. 문서(본 리포트·todos.md·changelog.md)만 커밋한다.

## 5. 한계

- V27 SLM 실험은 기기 부하 5~10 상태에서 실행해 타임아웃 오류가 양arm에 불균등(5~16건)했으나, `temperature=0` 결정론과 오류 제외 처리로 비교는 유효하다. ambient 집단은 mismatch 발생 트랜스크립트이라 historical bias가 있을 수 있으나, 전수 분류(2.1)가 독립적뒷받침け.
- M01 24시간 추이는 이번 실행 범위를 초과 — 샘플러 설치 시점부터 후속 실행에서 확인한다.
- E4 thread 실험은 live 서버의 HTTP/WAV 파싱 allocation을 재현하지 않아 증가 규모가 live보다 작다.

## 6. 출처 (2026-12-17 확인)

- k2-fsa/sherpa-onnx#4138 (closed 2026-10-30): https://github.com/k2-fsa/sherpa-onnx/issues/4138 — arena/memory pattern retention, `EnableCpuMemArena=0` workaround, FAQ k2-fsa/sherpa#853
- sherpa-onnx PyPI/GitHub latest 2.0.4 (변경 없음 확인)

## 7. 재현 명령

```sh
# V27 mismatch 전수 분류 (기기 telemetry → 로컬 분석)
ssh pocobox 'python3 - <<EOF ... EOF'  # command_verification_mismatch 필터, wake-cue/ 규칙파서 재검사
.venv/bin/python - <<'EOF'  # rule_parser 재분석 + provider 집계 (본 리포트 2.1 표)
EOF

# V27 SLM paired 실험 (기기)
scp /tmp/v27_ambient_set.json /tmp/v27_cmd_set.json pocobox:/tmp/
ssh pocobox 'python3 /tmp/m01_work/v27_slm_experiment.py'      # v1
ssh pocobox 'python3 /tmp/m01_work/v27_slm_experiment_v2.py'   # v2

# M01 실험 (기기 컨테이너 내)
ssh pocobox 'docker exec pocobox-stt python3 /tmp/m01_arena_experiment.py arena|noarena'
ssh pocobox 'docker exec pocobox-stt python3 /tmp/m01_shape_experiment.py arena 200'
ssh pocobox 'docker exec pocobox-stt python3 /tmp/m01_thread_experiment.py'
ssh pocobox 'docker exec -e MALLOC_ARENA_MAX=2 pocobox-stt python3 /tmp/m01_thread_experiment.py'

# M01 샘플러 데이터
ssh pocobox 'cat /srv/pocobox/logs/stt_rss_samples.csv'
```

- 원시 데이터: 실험 스크립트·result JSON은 기기 `/tmp`(임시)에 두었다가 정리함. 샘플러 CSV는 `/srv/pocobox/logs/stt_rss_samples.csv`에 지속 적재.
- 임시 파일 정리: 컨테이너 `/tmp/m01_*`, 기기 `/tmp/m01_work`, `/tmp/v27_*.json` 실행 종료 후 삭제.
- 시크릿·개인 음성 클립은 리포트·커밋에 포함하지 않음(트랜스크립트 인용은 ambient 오분류 증빙 최소 범위).