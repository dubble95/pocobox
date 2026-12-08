# PocoBox 전체 기술 파이프라인 일일 리서치 — 2026-12-08

- 조사 기준 커밋: `79b635befd0672656a230529d0b10504d89b223e`
- 최종 반영 커밋: `5c4aa11`, `7ee7fc5`, `139969f`
- 조사 범위: 하드웨어/OS, 네트워크, LMS/TIDAL, 재생, USB DAC, 마이크·스피커, AEC/DSP, VAD, wake word, 로컬 STT, ASR 교정, intent, executor, TTS, quiz, display, telemetry, 테스트·배포, 보안·프라이버시
- 조사 방식: 공식 저장소·릴리스·문서와 실기기 읽기 전용 상태를 대조한 뒤, 명백히 안전한 개선만 control/candidate로 측정했다. 개인 음성 원본은 리포트에 포함하지 않고 메타데이터 집계만 사용했다.
- 실기기: Xiaomi POCO F1, postmarketOS v26.06, Alpine 3.24.4, `7.1.0-rc1-sdm845`, aarch64, 5.4 GiB RAM

## 1. 커밋·테스트·배포 상태

| 시점 | 커밋/버전 | 결과 |
|---|---|---|
| 조사 시작 | `79b635b`, UI 160 | working tree clean, 오프라인 243건 OK(skip 3), 의도 169/169, 라이브 dry-run 100/100, 라이브 E2E 3/3 |
| 채택 1 | `5c4aa11` | 소표본 SNR/confidence 수치 권고 차단 |
| 채택 2 | `7ee7fc5` | 소표본 트리거 제외 권고 차단 |
| 채택 3 | `139969f` | LLM JSON 배열 필드 타입 검증 |
| 최종 | UI 163 | 오프라인 246건 OK(skip 3), 의도 169/169, 실기기 dry-run 100/100, 라이브 E2E 3/3, failed unit 0건, 네 서비스 NRestarts=0 |

## 2. 현행 파이프라인과 실기기 기준선

1. Vosk wake word가 AEC3/밴드필터 오디오에서 `포코야`/`poco ya`를 찾고 LMS를 18%로 덕킹한다.
2. dynamic post-duck VAD가 명령 종료점을 찾는다.
3. SenseVoice-Small INT8 `2024-07-17`, sherpa-onnx 2.0.3, `lang=ko` 로컬 STT를 사용한다.
4. `rule_parser.py`의 재생·볼륨·TIDAL 검색/믹스·시간/날짜·퀴즈 명령은 로컬 fast-path를 실행한다.
5. 일반 Q&A와 미인식 발화만 텍스트 전용 클라우드 fallback으로 올라간다.
6. LMS/TIDAL은 `network_mode: host` Docker, Squeezelite 1612는 USB DAC direct ALSA로 재생한다. VISEXPORT 공유 메모리만 AEC3 참조 신호로 사용한다.
7. PulseAudio 17은 내장 마이크 캡처와 내장 스피커 TTS/차임만 담당하며 USB DAC 프로필은 `off`이다.
8. Firefox ESR 153.8 kiosk, cage 0.3.0, `/display`·`/dashboard`가 실행된다.

실기기 최종 스냅샷: `ok:true`, STT available, LMS connected, continuous listening active, VIS connected/rate 44,100 Hz, ambient RMS 54.5, wake SNR ratio 1.08, AEC3 enabled/현재 무음. 메모리 available 2,383 MiB, voice 264.8 MiB, Squeezelite 31.9 MiB, DAC 17.9 MiB, PulseAudio 23.5 MiB, STT 765 MiB, LMS 201.1 MiB. cluster0/1 37.4°C, battery 29.8°C. `systemctl --failed` 0건, 최근 voice warning 0건.

기준선 주의점: 마지막 24시간 STT 로그에는 호출 0건이 있어 STT p50/p95는 산출하지 않았다. 텔레메트리는 wake TP 2/FP 10(precision 16.7%)을 보였고, 이는 보존 오디오 메타데이터 TP 40/FP 98과 별개 표본이다. 두 표본을 하나로 합치지 않았다.

## 3. 전체 영역 커버리지

| 영역 | 현행 | 조사 결과 | 결정 |
|---|---|---|---|
| 하드웨어/OS | POCO F1, Alpine 3.24.4, 7.1-rc1 커널 | Alpine 3.25/7.3.x는 boot/DTB/모듈 단일점 위험 | 보류 V18 |
| 네트워크 | NetworkManager, Wi-Fi powersave global disable, mDNS/SSH 정상 | 별도 개선 근거 없음 | 현행 유지 |
| LMS | 9.1.2, stable digest `260891cf…` | official stable digest와 일치 | 현행 유지 |
| TIDAL | 1.11.1 | 9.2 native DASH는 통합 검증 부족 | 보류 V17 |
| 재생 | Squeezelite 1612 direct ALSA + VISEXPORT | 1613 차이는 Windows PortAudio만 변경 | 1613 기각, 1612 유지 |
| USB DAC | udev 감시, 1.5초 debounce, detach pause/resume | 공식 API상 현행 방식이 단순·안정적 | 현행 유지 |
| 마이크·스피커 | PA 내장 마이크/스피커, USB DAC direct ALSA | PipeWire 전환은 POCO F1 기기 문서의 음질·softlock 위험 | 기각/현행 유지 |
| AEC/DSP | AEC3 150ms, 상태형 48k→16k decimator | delay 실측과 SpeexDSP 대역제한 비교 필요 | 보류 V10/V12 |
| VAD | dynamic post-duck floor | Silero는 static 대체가 아니라 shadow만 가능 | 보류 V13 |
| wake word | Vosk small en-us 0.15, 문법 기반 | partial 신뢰도 shadow A/B 필요. 한국어 모델은 로컬 오디오 픽스처 부재 | 보류 V09, 모델 비교 차단 |
| 로컬 STT | SenseVoice 2024-07-17 INT8 | 2025-09-09 Cantonese 모델은 한국어 저하. batch decode는 A/B 필요 | 현행 유지, V11 보류 |
| ASR 교정 | confirmed correction + Jamo learner | Kiwi 0.25 fuzzy는 shadow만 | 보류 V15 |
| intent | 로컬 rule fast-path, 허용 action/enum 검증 | structured output은 A/B 후 판단 | 현행 유지, D04 보류 |
| executor | LMS/TIDAL 검색·재생 | 신규 개선 없음 | 현행 유지 |
| TTS | local Supertonic + Edge/Google fallback | edge-tts 7.4.2는 connector 동작 변경·실측 없음 | 현행 유지, D03 보류 |
| quiz | bilingual listening quiz, blind STT | LLM scalar array 결함은 수정 | 채택 `139969f` |
| display | Firefox ESR 153.8, cage 0.3.0 | cage 0.3.1은 현행 장애 미재현. Firefox는 최신 ESR | 현행 유지 |
| telemetry | 24시간 wake/호출 통계와 자동 권고 | 소표본에서 위험한 임계값/트리거 제외 권고 | 채택 `5c4aa11`/`7ee7fc5` |
| 테스트·배포 | 246 오프라인, 169 의도, 100 live dry-run, 3 live E2E | compileall·hash pinning 후보는 별도 실험 | D07/D08 보류 |
| 보안·프라이버시 | local-first, secret env 0600, Gemini key query 전달 | header 전환은 키 종류·권한 확인 필요 | D09 보류 |

## 4. 채택한 개선

### A01 — 소표본 wake 튜닝 권고 차단

- **가설:** 24시간 표본이 충분하지 않으면 SNR/confidence 임계값을 확정하거나 기본 호출어를 제거하라는 권고가 실제 오해를 유발한다.
- **변경 변수 하나:** 자동 권고에 필요한 최소 클래스별 표본 수를 5건으로 두었다.
- **Control / Candidate:** 기존 수치 권고 / 충분 표본에서만 수치·제외 권고.
- **1차 지표와 임계치:** TP 2/FP 10 표본에서 SNR 수치 권고 0건, 트리거 제외 권고 0건. 합성 TP 5/FP 5 표본에서는 기존 수치 권고가 유지되어야 한다.
- **Guardrail:** 오프라인 전체 OK, 의도 169/169, live dry-run 100/100, live E2E 3/3, 기기 서비스 active/failed 0.
- **결과:** baseline은 `VOICE_WAKE_SNR_RATIO=4.56`과 기본 `poco ya` 제거를 권고했다. candidate는 “정탐/오탐 각 5건 이상 수집 후 조정 검토”만 냈다. 채택·배포했다.
- **롤백:** `git revert 5c4aa11 7ee7fc5` 후 재배포.

### A02 — LLM JSON 배열 필드 타입 검증

- **가설:** JSON 배열이 아닌 문자열을 반복하면 한 글자 fallback과 문자 단위 퀴즈 정답이 된다.
- **변경 변수 하나:** `fallback_queries`와 `accepted_answers`의 배열 타입·문자열 원소 검증.
- **Control / Candidate:** 기존 무검증 반복 / 잘못된 타입 거부 및 정상 배열 보존.
- **1차 지표와 임계치:** 문자열·객체 payload에서 문자 단위 분해 0건, 정상·혼합 배열의 유효 문자열 보존, 잘못된 quiz payload는 로컬 문제은행 fallback.
- **Guardrail:** blind quiz STT 비침투, 전체 246건 OK, 의도 169/169, live dry-run 100/100, live E2E 3/3.
- **결과:** `"밤편지"`가 `['밤','편','지']`로, `"elephant"`가 문자 튜플로 분해되던 결함을 제거했다. quiz scalar는 `None`으로 거부하고 누락 `accepted_answers`는 기존처럼 한국어 뜻으로 fallback한다.
- **커밋·배포:** `139969f`, push·deploy 후 `/health` 정상.

## 5. 기각·보류·차단

| ID | 상태 | 이유·다음 실험 |
|---|---|---|
| R01 | 기각 | wake SNR 4.5는 보존 표본 TP 40/FP 98에 적용 시 TP 22/40, FP 9/98이었다. TP 재현율 55%로 비용이 크고, exact runtime gate가 아닌 메타데이터 근사치이므로 운영 임계값으로 채택하지 않았다. |
| R02 | 기각 | Squeezelite 1613의 1612 이후 변경은 Windows PortAudio와 버전 표기뿐이며 aarch64 ALSA/VISEXPORT 경로와 무관하다. |
| R03 | 기각 | PipeWire 통합은 POCO F1 공식 기기 문서의 마이크 저음량·왜곡·softlock 위험 대비 실측 이득이 없다. |
| R04 | 기각 | SenseVoice 2025-09-09은 Cantonese fine-tune이며 프로젝트의 한국어 제약을 위반한다. |
| D03–D09 | 보류 | edge-tts, JSON Schema, readiness, hidden polling, hash pinning, compileall, API key header. 각각 `todos.md`의 독립 paired A/B와 guardrail을 따른다. |
| V09–V15 | 보류 | Vosk partial confidence, AEC delay, SenseVoice batch, SpeexDSP, Silero, RNNoise little, Kiwi fuzzy. 모두 shadow/paired 실험이며 운영 경로 직접 교체를 금지한다. |
| V17–V18 | 보류 | LMS 9.2 native DASH, Alpine 3.25/7.3.x. 안정 이미지·boot/DTB·fastboot 롤백·통합 실기기 검증 전 금지. |
| B01 | 차단 | 로컬 한국어 Vosk 모델 비교 오디오 픽스처가 없다. 실기기 클립 메타데이터는 있으나 개인정보·파일 크기 때문에 리포트에 포함하지 않았다. |

## 6. 전후 지표

| 지표 | Baseline | 최종 | 판정 |
|---|---:|---:|---|
| 오프라인 테스트 | 243 OK(skip 3), 8.792s | 246 OK(skip 3), 9.605s | 회귀 없음, 신규 3건 |
| 오프라인 의도 | 169/169, 3.932ms/cmd | 169/169, 100% | 유지 |
| 실기기 dry-run | 100/100 | 100/100 | 유지 |
| 라이브 E2E | 3/3, 26.668s | 3/3, 8.734s | 유지 |
| wake TP/FP | 2/10 | 2/10 | 표본 동일 |
| 자동 권고 | SNR 4.56 + 호출어 제거 | 추가 표본 수집 권고 | 안전성 개선 |
| LLM scalar 배열 | 문자 단위 분해 | 거부 후 로컬 fallback | 결함 제거 |
| 서비스 상태 | 4개 active, failed 0 | 4개 active, failed 0, NRestarts 0 | 유지 |
| 기기 memory available | 2,016 MiB | 2,383 MiB | 실측 완료. 차이는 단일 snapshot이므로 인과 주장 없음 |
| STT 메모리 | 776.9 MiB | 765 MiB | 실측 완료. 차이는 단일 snapshot |
| 경고 로그 | voice warning 0 | voice warning 0 | 유지 |
| STT 24h latency | 호출 0건 | 산출 불가 | 추정 금지 |

## 7. 재현 방법과 증거

```sh
# baseline
git checkout 79b635b
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 tests/run_voice_benchmark.py

# candidate/final
git checkout 139969f
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 tests/run_voice_benchmark.py
POCOBOX_LIVE=1 python3 -m unittest tests/test_live_pocobox_e2e.py -v
python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100

# health/services
curl -s http://pocobox.local:8765/health | python3 -m json.tool
ssh pocobox 'systemctl is-active pocobox-voice pocobox-squeezelite pocobox-dac-autoplay pocobox-pulseaudio; systemctl --failed --no-pager'
```

원시 로그는 세션 산출물 디렉터리 `~/.copilot/session-state/ee90d895-4482-4263-bc59-53ff014a837c/files/pipeline-2026-12-08/`에 저장했다. 비밀키·API 응답·개인 음성 원본·전사 텍스트는 저장·출력하지 않았다.

## 8. 공식 출처

아래 출처는 2026-12-08에 확인했다.

| 영역 | 1차 출처 | 확인 내용 |
|---|---|---|
| Vosk 0.3.50 | <https://github.com/alphacep/vosk-api/releases/tag/v0.3.50>, <https://raw.githubusercontent.com/alphacep/vosk-api/v0.3.50/src/vosk_api.h> | partial word confidence API |
| WebRTC APM | <https://webrtc.googlesource.com/src/+/refs/heads/main/api/audio/audio_processing.h> | stream delay 정의 |
| sherpa-onnx 2.0.3 | <https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3>, <https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/v2.0.3/sherpa-onnx/python/sherpa_onnx/offline_recognizer.py> | 최신 안정 버전, batch decode API |
| SpeexDSP 1.2.1 | <https://www.speex.org/docs/manual/speex-manual/node7.html>, <https://github.com/xiph/speexdsp/releases/tag/SpeexDSP-1.2.1> | 상태형 리샘플러 API |
| Silero VAD 6.3 | <https://github.com/snakers4/silero-vad/releases/tag/v6.3> | pause/지연 변경 |
| RNNoise 0.2 | <https://github.com/xiph/rnnoise/releases/tag/v0.2>, <https://raw.githubusercontent.com/xiph/rnnoise/v0.2/README> | little 모델·API |
| Kiwi 0.25.0 | <https://github.com/bab2min/Kiwi/releases/tag/v0.25.0>, <https://bab2min.github.io/kiwipiepy/v0.25.0/kr/> | fuzzy 교정·성능 경고 |
| Alpine 3.25 | <https://alpinelinux.org/posts/alpine-3.25.0-released/> | 3.25·Linux 7.3·Perl 5.44 |
| POCO F1 기기 문서 | <https://wiki.postmarketos.org/wiki/Xiaomi_Poco_F1_(xiaomi-beryllium)> | PipeWire 마이크 문제·커널 경고 |
| LMS 9.2 DASH PR | <https://github.com/LMS-Community/slimserver/pull/1743> | native DASH 병합·통합 검증 부족 고지 |
| TIDAL 1.11.1 | <https://github.com/michaelherger/lms-plugin-tidal/releases/tag/1.11.1> | 최신 plugin·Hi-Res 변경 |
| Squeezelite 1613 | <https://github.com/ralph-irving/squeezelite/commit/b02a9ac77794c9914fa2b70caa98010e9f23cc2d> | Windows PortAudio 변경 |
| cage 0.3.1 | <https://github.com/cage-kiosk/cage/releases/tag/v0.3.1>, <https://github.com/cage-kiosk/cage/commit/450dca3c641af5166094edea2de66c12a2f37b10> | fullscreen 시작 수정 |
| Alpine cage packages | <https://pkgs.alpinelinux.org/package/v3.24/community/aarch64/cage>, <https://pkgs.alpinelinux.org/package/v3.25/community/aarch64/cage> | 3.24=0.3.0, 3.25=0.3.1 |
| Firefox ESR 153.8 | <https://product-details.mozilla.org/1.0/firefox_versions.json>, <https://www.mozilla.org/en-US/firefox/153.8.0/releasenotes/>, <https://www.mozilla.org/security/advisories/mfsa2026-133/> | 현재 ESR·보안 수정 |
| NetworkManager | <https://networkmanager.dev/docs/api/latest/nm-settings-nmcli.html> | powersave 값·Wi-Fi 설정 |
| PulseAudio | <https://www.freedesktop.org/wiki/Software/PulseAudio/Notes/17.0/> | 17.0 변경 |
| ALSA PCM | <https://www.alsa-project.org/alsa-doc/alsa-lib/pcm.html> | direct PCM/XRUN 동작 |
| udevadm monitor | <https://www.freedesktop.org/software/systemd/man/latest/udevadm.html> | 이벤트 감시 API |
| LMS stable tag | <https://registry.hub.docker.com/v2/repositories/lmscommunity/lyrionmusicserver/tags/stable> | stable digest 기준선 |
| Python JSON | <https://docs.python.org/3.14/library/json.html> | array/string 타입 차이 |
| Gemini structured output | <https://aistudio.google.com/docs/structured-output> | JSON Schema 후보 |
| Gemini API key | <https://aistudio.google.com/docs/api-key> | 헤더·키 권한 |
| Kubernetes probes | <https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/> | liveness/readiness 구분 |
| Page Visibility | <https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API> | hidden 문서 이벤트 |
| Python compileall | <https://docs.python.org/3.14/library/compileall.html> | 배포 전 구문 검사 |
| edge-tts 7.4.2 | <https://github.com/rany2/edge-tts/releases/tag/7.4.2> | connector 변경 |
| pip secure installs | <https://pip.pypa.io/en/stable/topics/secure-installs/> | hash-checking·exact pin |
| Docker digest | <https://docs.docker.com/dhi/explore/security-concepts/digests/> | immutable image reference |

## 9. 결론

명백히 채택 가능한 개선 2건을 적용해 3개 커밋으로 push·deploy했고, 최종 246건 오프라인·169/169 의도·100/100 live dry-run·3/3 live E2E와 failed unit 0건을 확인했다. 적용하지 않은 후보는 이유와 측정 방법을 `todos.md`에 보존했으며, 이번 실행에서 완료·검증한 항목은 TODO가 아니라 changelog와 본 리포트에만 남겼다.
