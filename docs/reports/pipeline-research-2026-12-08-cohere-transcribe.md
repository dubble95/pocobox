# PocoBox 파이프라인 리서치 — Cohere Transcribe 2.0 / Nano — 2026-12-08

- 조사 범위: 로컬 STT 한정(SenseVoice-Small INT8 대체 후보)
- 기준 커밋: `68a041c` (`main`, 조사 시작 시 working tree clean)
- 실기기: POCO F1 (`postmarketOS` Alpine 3.24.4, aarch64, SD845, 5.4GiB RAM), `pocobox-stt` cpuset 4-7
- 최종 결정: **기각(드롭인 교체)** — SenseVoice 유지. 정확도는 Nano가 소폭 우수했으나 지연 2.7–3.2배로 상호작용 명령의 실용성을 넘지 못함
- 배포: 문서만 변경(코드/설정 무변경), 재배포 불필요

## 1. 공식 주장 검증 (모두 1차 출처, 2026-12-08 확인)

| 주장 | 검증 결과 | 출처 |
|---|---|---|
| 2B / Nano 450M 파라미터 | 확인. HF API `safetensors.parameters` 각각 BF16 2,147,302,279 / 456,018,823 | [HF API 2.0], [HF API Nano] |
| Apache-2.0 라이선스 | 확인. 두 모델 카드 `license: apache-2.0` | [HF 카드 2.0], [HF 카드 Nano] |
| 한국어 포함 14개 언어 | 확인. ar/de/el/en/es/fr/it/ja/ko/nl/pl/pt/vi/zh | [HF 카드 Nano] |
| 자동 언어 감지 | 확인. 단, 감지된 언어 라벨을 반환하지 않음. 4초 미만에서는 명시 언어 사용 권장(3초 미만 Common Voice 기준 Nano +2.29pp) | [HF 카드 Nano], [기술보고서] |
| 단어별 타임스탬프(10ms) | 확인. `boundary_head`가 10ms, CTC만 80ms. zh/ja는 토큰 단위 | [HF 카드 Nano] |
| Open ASR Leaderboard 공개 모델 1위 | 확인. Open ASR 7공개셋 WER 2B 4.39% / Nano 5.22%(공개 최저). 전체 3위(2개 상용 API 뒤). Far-field 리더보드 1위 | [HF 카드 2.0] |
| FLEURS 한국어 CER | 2B 2.28% / Nano 2.67%. 단, 자체 평가로 정규화 규칙 미공개 | [HF 카드 2.0], [기술보고서] |
| HushBench(비발화 hallucination) | 2B 0.00% / Nano 0.61%(클립 출력률, 낮을수록 좋음). 659클립, 음악은 instrumental만 포함 | [HF 카드 2.0] |
| 네이티브 스트리밍 | **미지원**. 오프라인 전사만. >35초는 에너지 기준 분할. vLLM WebSocket은 VAD 세그먼트 응답일 뿐 토큰 스트리밍 아님 | [기술보고서], [HF 카드 Nano] |
| Pixel 8a CPU 실시간 사례 | **공식 자료에서 미확인.** 공식 런처 포스트·모델 카드·기술보고서는 H100/H200/B200 측정만 기록. `transcribe.cpp` 문서는 M1/Ryzen 4750U만 실측. 신뢰 가능한 1차 출처를 찾지 못해 미검증 | [Cohere 블로그], [기술보고서], [transcribe.cpp Nano doc] |

> 결론: 핵심 주장(파라미터·라이선스·언어·타임스탬프·리더보드 1위)은 대체로 사실. 단, "Open ASR 1위"는 영어 단문 벤치마크 기준이고, "Pixel 8a 실시간"은 공식으로 확인 불가. 자동 언어 감지는 단문에서 명시 언어 대비 성능 저하.

## 2. 사전 등록 실험 계획 (측정 전 기록)

- 가설: Nano Q8_0이 SD845 CPU에서 현행 SenseVoice를 대체해도 지연·정확도·메모리·비발화 안전 가드레일을 만족한다.
- Control: SenseVoice-Small INT8 `2024-07-17` + sherpa-onnx 2.0.3, `STT_LANG=ko`, threads=4, cpuset 4-7, HTTP `127.0.0.1:8766`.
- Candidate: `cohere-transcribe-2.0-nano` Q8_0 GGUF + `transcribe.cpp` v0.6.0(`fcdf11ce393741db1bf7a84c9d3b6d74c6684866`), 명시 언어(ko/en), verbatim, timestamps=none, threads=4, cpuset 4-7.
- 1차 지표: 공개 클립 CER/WER + 웜 추론 지연.
- 채택 임계치: 소공개셋에서 CER/WER 회귀 ≤0.5pp, 짧은 명령(3s) 지연 중앙값 ≤1000ms·p95 ≤1500ms, peak RSS ≤1.2GiB. 정확도가 우수해도 지연을 +1000ms 이상 악화시키면 미채택(사전 선언).
- 가드레일: 무음/노이즈 3초 클립에서 명령어 hallucination 금지, 서비스 중단 없음, blind-quiz STT 분리 유지, 개인 음성 미사용, 최종 채택은 실마이크 명령 정확도 별도 요구.
- 데이터: Cohere 공개 FLEURS 한국어 2클립(10.02s/25.8s) + 영어 2클립(10.02s/25.68s), 동일 오디오에서 3s/5s 지연 전용 트림, 3s 디지털 무음/의사난수 노이즈. 실마이크 명령 데이터는 미확보.
- 반복: 각 클립당 웜업 1회 + 5회 paired(라운드 순서 번갈아), 총 8클립 × 2엔진 × 5회 = 80 paired runs.
- 롤백: 실험 디렉터리(`/srv/pocobox/experiments/cohere-nano-20261208`) 삭제, 운영 설정 무변경.

### 런타임 버전 시행착오

`transcribe.cpp`의 `4a4e08f9` 문서가 validation 기준 커밋으로 기재돼 있으나 **해당 트리에는 `cohere_v2`가 없어** `unsupported architecture`로 로드 실패. `cohere_v2` 지원은 **v0.6.0, `fcdf11ce393741db1bf7a84c9d3b6d74c6684866`**(PR #318, 2026-12-07)부터. 이 때문에 1차 시도를 무효로 기록하고 같은 모델·같은 임계치로 0.6.0으로 재측정했다.

## 3. 실기기 paired 측정 결과 (POCO F1, cpu4-7, 각 5회)

| 클립 | 길이 | SenseVoice median (ms) | SenseVoice p95 (ms) | Nano Q8 median (ms) | Nano Q8 p95 (ms) | 지연 배율 | Nano peak RSS median (KiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| ko3(지연 전용) | 3s | 436 | 445 | 1,194 | 1,208 | 2.74× | 502,736 |
| ko5(지연 전용) | 5s | 716 | 718 | 2,079 | 2,146 | 2.90× | 517,148 |
| ko10 | 10.02s | 1,371 | 1,523 | 3,902 | 4,565 | 2.85× | 553,428 |
| ko26 | 25.8s | 3,989 | 4,232 | 11,906 | 12,411 | 2.99× | 667,848 |
| en10 | 10.02s | 1,556 | 1,763 | 4,941 | 4,957 | 3.17× | 555,480 |
| en26 | 25.68s | 4,146 | 9,343 | 11,251 | 12,641 | 2.71× | 669,200 |

> 지연은 모든 길이·언어에서 일관되게 2.7–3.2배 증가. 짧은 명령(3s)에서도 +758ms로 사전 채택 임계치(≤1000ms) 위반. 2B는 모델 자체가 더 크므로 별도 측정 없이 배제.

### 정확도(공개 레퍼런스 대비 정규화 CER/WER, 라운드 1 전사)

| 클립 | 지표 | SenseVoice | Nano Q8 | 판정 |
|---|---|---:|---:|---|
| ko10 | CER | 4.00% | 4.00% | 동일 |
| ko26 | CER | 30.37% | 28.89% | Nano 우수 |
| en10 | WER | 4.76% | 0.00% | Nano 우수("Ini"→"Obscenity Initiative" 교정) |
| en26 | WER | 11.90% | 11.90% | 동일 |
| 4클립 평균 | CER/WER | 12.76% | 11.20% | Nano 우수(−1.56pp, 표본 4건이라 유의성 단정 금지) |

### 비발화(무음/노이즈) 가드레일

| 클립 | SenseVoice 출력 | Nano Q8 출력 | 평가 |
|---|---|---|---|
| 3s 디지털 무음 ×5 | `그.` | `삼십일일이 삼십일일이 …` | **둘 다 hallucination**. Nano는 무음에서도 반복 텍스트를 생성 |
| 3s 저진폭 노이즈 ×5 | `그.` | 빈 문자열 | Nano가 소음 노이즈는 억제하나 무음은 실패 |

> Nano의 공식 HushBench 수치(0.61%)는 자체 정규화·instrumental 음악 중심 평가이며, 이번 3초 무음 클립과 다른 조건이다. 사전 가드레일 "무음 hallucination 금지"를 기준으로 하면 **두 엔진 모두 실패**. 이 실험만으로 Nano의 hallucination 저항성을 일반화할 수 없다.

## 4. 최종 판정

| 항목 | 판정 | 근거 |
|---|---|---|
| Nano Q8_0 드롭인 교체 | **기각** | 짧은 명령 지연 중앙값 1,194ms로 사전 임계치 1,000ms 위반, SenseVoice 대비 일관 2.7–3.2배. 정확도는 우수하나 지연이 상호작용 UX를 악화 |
| 2B 모델 | 기각(측정 없이 배제) | Nano보다 4.7× 파라미터이며 공식 CPU 메모리 요구량도 초과. Nano가 이미 지연 임계치 미달이므로 2B는 자동 실패 |
| 정확도 단독 평가 | 보류 | 4클립 표본은 방향성(정확도 우수) 시사하지만 채택 증거로는 부족. 실마이크 명령·BGM/가사 포함 조건 별도 측정 필요 |
| 무음 hallucination | 유지 과제 | SenseVoice도 `그.`를 출력. 두 엔진 모두 `is_music_only`/nospeech 경로 이외에 짧은 무음 필터가 필요 |
| Pixel 8a 실시간 주장 | 미검증 | 공식 자료·런타임 문서에서 확인 불가. 이후 1차 출처 확보 시 재평가 |

### 남은 기회

1. `crispasr` Q4_K (284MB) 또는 `transcribe.cpp` Q4_K_M은 x86에서 Q8보다 빠른 수치가 공개돼 있으나 **ARM/SD845 검증은 없음**. 지연 1.0× 이하로 단축 가능성이 있으면 재실험 가능.
2. `transcribe.cpp`의 `--style clean`, `--timestamps word` 등 Nano 고유 기능이 별도 오프라인 전사(자막, 미팅 메모)로 활용 가치가 있으면 운영 STT와 분리된 secondary 서비스로 검토.
3. FLEURS 한국어 CER 2B 2.28% / Nano 2.67%는 자체 정규화 기준이며 실마이크 명령과 다름. 실제 명령 데이터가 확보되면 정확도 우위를 다시 확인할 것.

## 5. 전체 영역 커버리지(이번 리서치 한정)

| 영역 | 상태 |
|---|---|
| 로컬 STT | 조사·측정 완료 — Nano 기각, SenseVoice 유지 |
| 하드웨어/OS, 네트워크, LMS/TIDAL, 재생, USB DAC, 마이크/스피커, AEC/DSP, VAD, wake word, ASR 교정, intent, executor, TTS, quiz, display, telemetry, 테스트/배포, 보안/프라이버시 | 이번 요청 범위 외 → not tested |

## 6. 재현 방법

```sh
# 1. 런타임·모델 준비(기기, 별도 디렉터리)
git clone https://github.com/handy-computer/transcribe.cpp
cd transcribe.cpp && git checkout fcdf11ce393741db1bf7a84c9d3b6d74c6684866
cmake -B build -DTRANSCRIBE_BUILD_TESTS=OFF -DTRANSCRIBE_BUILD_EXAMPLES=ON -DTRANSCRIBE_BUILD_TOOLS=OFF
cmake --build build --target transcribe-cli -j4
curl -fL "https://huggingface.co/handy-computer/cohere-transcribe-2.0-nano-gguf/resolve/e964315c3683c5c767418452ccce0819f455ac11/cohere-transcribe-2.0-nano-Q8_0.gguf" -o model.gguf
echo '2afb16bce03e75f2c25aefc3dbc0eaba8734a98a6ddb3bba50147d6b6fcbcd89  model.gguf' | sha256sum -c -

# 2. 단일 클립 확인
build/bin/transcribe-cli -m model.gguf -l ko --threads 4 --timestamps none --repeat 1 audio.wav

# 3. paired 벤치마크(세션 스크립트)
python3 run_paired_poco.py   # 8클립 × 2엔진 × 5회, paired-results.json 생성
```

- 원시 결과·스크립트·공개 클립·기술보고서 텍스트: 세션 파일 `~/.copilot/session-state/5806791b-a9d9-4173-9025-12aab0c72ec4/files/cohere-transcribe-research/`
- 기기 내 실험 산출물: 측정 종료 후 `/srv/pocobox/experiments/cohere-nano-20261208` 삭제 확인
- 시크릿·개인 음성·민감 로그: 미포함 확인

## 7. 출처 (모두 2026-12-08 접속)

| 출처 | URL |
|---|---|
| HF API 2.0 | <https://huggingface.co/api/models/CohereLabs/cohere-transcribe-2.0> |
| HF API Nano | <https://huggingface.co/api/models/CohereLabs/cohere-transcribe-2.0-nano> |
| HF 카드 2.0 | <https://huggingface.co/CohereLabs/cohere-transcribe-2.0> |
| HF 카드 Nano | <https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano> |
| 기술보고서 | <https://cohere.com/research/papers/cohere-transcribe-2-0-robust-speech-recognition-with-timestamps-2026-12-07> / <https://github.com/Cohere-Labs/cohere-transcribe-2.0-tech-report> |
| Cohere 블로그 | <https://cohere.com/blog/transcribe-2> |
| transcribe.cpp v0.6.0 | <https://github.com/handy-computer/transcribe.cpp/commit/fcdf11ce393741db1bf7a84c9d3b6d74c6684866> |
| transcribe.cpp Nano doc | <https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/cohere-transcribe-2.0-nano.md> |
| Nano Q8_0 GGUF | <https://huggingface.co/handy-computer/cohere-transcribe-2.0-nano-gguf/resolve/e964315c3683c5c767418452ccce0819f455ac11/cohere-transcribe-2.0-nano-Q8_0.gguf> |
| CrispASR Nano GGUF | <https://huggingface.co/cstr/cohere-transcribe-2.0-nano-GGUF> |
| Open ASR Leaderboard | <https://huggingface.co/spaces/hf-audio/open_asr_leaderboard> |
