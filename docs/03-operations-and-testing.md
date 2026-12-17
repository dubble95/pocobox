# 03. PocoBox 운영 · 음성명령 · 테스트 매뉴얼

이 문서는 Phase 1~4 구현 완료 후 **PocoBox**의 일상 운영, USB DAC 사용, 하이브리드 음성명령(Gemini / OpenAI) 활성화, 그리고 자동화 테스트 실행 방법을 정리합니다.

---

## 1. 주요 접속 및 서비스 구성

`pocobox` 부팅 시 화면 잠금을 해제하지 않아도 아래 6개 서비스가 자동 기동되며, Wi-Fi 절전 방지(`99-pocobox-no-powersave.conf`) 및 자동 슬립 방지(`99-pocobox-nosuspend.conf`)가 적용되어 24시간 상시 대기합니다.

| 서비스 | 역할 | 포트 / 인터페이스 |
| --- | --- | --- |
| `docker` (`pocobox-lms`) | Lyrion Music Server 9.1.2 (TIDAL, MaterialSkin, YouTube, Favorites) | `http://pocobox.local:9000/material/` |
| `pocobox-pulseaudio.service` | 헤드리스 PulseAudio (내장 마이크 캡처 + 내장 스피커/3.5mm 폴백) | `/run/user/10000/pulse/native` |
| `pocobox-squeezelite.service` | Squeezelite `2.0.0-1612` 플레이어 (`pocobox`, 고정 MAC `02:70:6f:63:6f:01`) | ALSA `plughw:CARD=<DAC>` / `pulse` |
| `pocobox-dac-autoplay.service` | USB DAC 핫플러그 감시 → 출력 자동 전환 → 이어재생 / 분리 시 일시정지 | `udevadm monitor` + `/sys/class/sound` |
| `pocobox-voice.service` | 상시 핸즈프리 음성명령 데몬 (24시간 마이크 감시 + Gemini 3.1 Flash-Lite + Now Playing 웹 UI) | `http://pocobox.local:8765/display` |
| `greetd` (`cage` + `firefox-esr`) | 항상 켜지는 풀스크린 Now Playing 키오스크 (잠금 화면 없음, 2.5x HiDPI) | POCO F1 디스플레이 (VT7) |
| `pocobox-backlight.service` | 스마트 백라이트 제어 (재생/음성·퀴즈/터치 시 ON, 유휴 시 자동 OFF, `DISPLAY_BRIGHTNESS=1800/4095`) | `/sys/class/backlight/backlight` |
| `avahi-daemon` | mDNS 브로드캐스트 (`pocobox.local`) | UDP 5353 |

PulseAudio는 `pocobox-pulseaudio.service`만 데몬 수명을 관리합니다. `/etc/pulse/client.conf.d/99-pocobox-no-autospawn.conf`에서 클라이언트 autospawn을 끄므로, 데몬 크래시 직후 Firefox나 다른 클라이언트가 별도 PulseAudio를 띄워 systemd 재시작과 충돌하지 않습니다. 같은 drop-in의 `enable-shm = no`는 PulseAudio 17.0의 ALSA source 스레드와 pstream SHM export 간 memblock race(`pa_memexport_put()` assertion)를 우회하며, mic/speaker 데이터는 Unix 소켓으로 복사합니다. Squeezelite의 USB DAC direct ALSA 경로는 변경하지 않습니다.

방화벽 규칙은 `/etc/nftables.d/55_pocobox.nft`에 등록되어 있어 `3483`, `8765`, `9000`, `9090` 포트가 재부팅 후에도 유지됩니다. `tailscale0` 인터페이스도 기존 `8765/TCP` 허용 규칙을 그대로 사용하므로 LAN 접근을 바꾸지 않고 Muse의 tailnet Voice API 접근을 허용합니다.

---

## 2. USB DAC 연결 및 자동 재생 사용법

- 현재 커널 DTB가 **`dr_mode = "host"`**로 패치되어 있어 USB-C 포트가 xHCI 2.0/3.0 호스트 모드로 동작합니다 (`lsusb`로 루트 허브 확인).
- **USB DAC 연결 시 자동 동작**:
  1. `pocobox-dac-autoplay`가 USB 재생 오디오 카드(`/sys/class/sound/cardN`, `pcmC*D*p` 보유)를 감지합니다. *(USB 마이크 전용 장치는 제외)*
  2. `/etc/pocobox/squeezelite.env`를 `SQUEEZELITE_OUTPUT=plughw:CARD=<CARD_ID>,DEV=0`으로 전환하고 `pocobox-squeezelite.service`를 재시작합니다.
  3. LMS에서 `pocobox` 플레이어 재연결을 확인한 뒤 **기존 대기열이 있으면 바로 이어서 재생(`play`)**하고, 대기열이 비어 있으면 **TIDAL My Mix**를 자동 재생합니다.
- **USB DAC 분리 시 자동 동작**:
  1. 즉시 LMS에 `pause`를 전송해 내장 스피커로 소리가 갑자기 튀지 않도록 보호합니다.
  2. Squeezelite를 `pulse` 대기 모드로 복귀합니다.
- **전원 참고**: 자체 전원형 데스크톱 DAC는 USB-C OTG 어댑터로 직결 가능하며, 버스 파워 동글 DAC는 POCO F1 메인라인 PMIC의 VBUS 5V 출력 제한 시 **외부 전원 공급형 USB-C PD 허브 / OTG Y-케이블**을 사용하면 충전과 DAC 구동을 동시에 안정적으로 할 수 있습니다.
- **원본 USB Peripheral 모드 복구** (필요 시):
  ```sh
  ssh pocobox 'sudo /srv/pocobox/bin/restore-usb-peripheral-dtb.sh && sudo reboot'
  ```
  *(또한 원본 `boot.img.orig` 백업이 `pocobox:/srv/pocobox/backup/`과 Mac `images/boot.img.orig` 양쪽에 보관되어 있습니다.)*

---

## 3. 하이브리드 음성 명령 활성화 및 사용법

### 3.1 클라우드 STT/Intent API 키 등록 (최초 1회)
텍스트 명령과 로컬 규칙 파서(84개 패턴)는 API 키 없이도 바로 동작합니다. **실제 마이크 음성 인식(STT)**을 켜려면 `pocobox`의 `/etc/pocobox/voice.env`에 **Gemini API 키**(권장: 단일 호출 ~1초) 또는 **OpenAI API 키** 중 하나만 입력하고 서비스를 재시작하세요.

```sh
ssh pocobox 'nano /etc/pocobox/voice.env'
# GEMINI_API_KEY=your_key_here   (권장)
# 또는 OPENAI_API_KEY=your_key_here

ssh pocobox 'sudo systemctl restart pocobox-voice.service'
```

### 3.2 음성 명령 호출 방법 (4가지)
1. **상시 핸즈프리 음성 대기 (기본 ON)**: 화면을 건드리지 않고 바로 **"포코야 아이유 밤편지 틀어줘"**, **"포코야 다음 곡"**, **"포코야 볼륨 50으로 해줘"** 처럼 호출어(`포코` / `포코야` / `포코박스` / `Hey Poco`)와 함께 말씀하시면 자동 감지(적응형 VAD + 0.5초 프리롤) 후 실행됩니다!
2. **화면 Now Playing 키오스크 터치 버튼**: 항상 켜져 있는 화면 하단의 **🎙 버튼**을 눌러 호출어 없이 바로 명령 가능 (이전/재생·일시정지/다음/볼륨/LMS 이동 버튼도 함께 제공). 진행 표시줄의 **🔂 버튼**을 눌러 현재 곡 무한 반복을 켜거나 끌 수 있으며, YouTube 재생 컨트롤에서도 같은 버튼을 제공합니다.
3. **물리 버튼 트리거**: POCO F1의 **볼륨 업(+) 버튼을 0.7초 이상 길게 누름** → 시작 알림음(차임) 후 호출어 없이 바로 명령 가능
4. **CLI / HTTP API (Mac 또는 `pocobox` 터미널)**:

> **디스플레이 밝기 / Phosh 복구**:
> - 화면 밝기 / 자동 꺼짐 설정: `pocobox:/etc/pocobox/display.env`의 `DISPLAY_BRIGHTNESS` (`0~4095`, 기본 `1800`), `DISPLAY_POWER_MODE` (`auto` | `always_on`), `DISPLAY_IDLE_OFF_SEC` (기본 `10`초), `DISPLAY_TOUCH_WAKE_SEC` (기본 `15`초) 수정 후 `sudo systemctl restart pocobox-backlight.service`
> - 기존 Phosh 모바일 데스크톱 복구: `ssh pocobox 'sudo /srv/pocobox/bin/restore-phosh-display.sh'`
   ```sh
   # 프로세스 liveness 확인 (LMS/STT 장애 중에도 기존처럼 HTTP 200)
   curl -s http://pocobox.local:8765/health

   # 필수 의존성 readiness 확인 (LMS와 로컬 STT가 모두 준비되면 200, 아니면 503)
   curl -s -o /dev/null -w '%{http_code}\n' http://pocobox.local:8765/ready

   # 텍스트 명령 즉시 실행 (예: TIDAL 검색 재생)
   ssh pocobox 'pocobox-voice say "아이유 밤편지 틀어줘"'
   ssh pocobox 'pocobox-voice say "콜드플레이 픽스 유 틀어줘"'
   ssh pocobox 'pocobox-voice say "마이믹스 틀어줘"'
   ssh pocobox 'pocobox-voice say "볼륨 50으로 해줘"'
   ssh pocobox 'pocobox-voice say "다음 곡"'
   ssh pocobox 'pocobox-voice say "한곡 무한 재생"'
   ssh pocobox 'pocobox-voice say "한 곡 반복 해제"'
   ssh pocobox 'pocobox-voice say "잠깐 멈춰줘"'

   # 마이크 1회 녹음 트리거
   ssh pocobox 'pocobox-voice listen'

   # WAV 음성 파일 테스트
   curl -X POST --data-binary @tests/fixtures/audio/ko_iu_through_the_night.wav \
     -H "Content-Type: audio/wav" "http://pocobox.local:8765/voice/audio?dry_run=1"
   ```

### 3.3 Muse를 위한 Tailscale 직접 연동

Muse가 같은 LAN에 없어도 tailnet을 통해 `http://<pocobox-tailnet-address>:8765/voice/text`를 직접 호출하도록 Tailscale을 사용합니다. Voice API의 요청 형식과 동작은 LAN과 동일하며, 별도 인증 토큰은 추가하지 않습니다.

```sh
# 원클릭 배포에 설치·부팅 자동 시작이 포함되어 있습니다.
./scripts/deploy.sh pocobox

# 수동 설치/시작 (postmarketOS · Alpine)
ssh pocobox 'sudo apk add --no-cache tailscale'
ssh pocobox 'sudo systemctl enable --now tailscaled.service'

# 최초 1회만 브라우저 로그인. 출력되는 URL에서 사용자가 직접 승인합니다.
ssh pocobox 'sudo tailscale up --hostname=pocobox'

# Muse에서 사용할 주소 확인
ssh pocobox 'tailscale ip -4'
```

배포 스크립트는 이미 연결된 Tailscale 설정을 다시 초기화하지 않습니다. 미로그인 상태면 인증 URL만 출력하고 핵심 서비스 배포는 계속합니다. subnet router, exit node, Funnel은 설정하지 않습니다.

Muse 연동 예시(`<pocobox-tailnet-address>`는 위에서 확인한 Tailscale IPv4 주소 또는 MagicDNS 이름으로 교체):

```sh
curl -sS -X POST 'http://<pocobox-tailnet-address>:8765/voice/text?dry_run=1' \
  -H 'Content-Type: application/json' \
  -d '{"text":"다음 곡"}'
```

**ACL 권고**: tailnet 전체에 API를 열지 말고 Muse 기기(또는 Muse 전용 태그)에서 `pocobox:8765/TCP`로의 연결만 허용하세요. LMS·SSH 등 다른 포트는 Muse에 필요한 경우에만 별도로 허용합니다.

**끄는 방법**:

```sh
# 일시적으로 tailnet 연결만 해제 (서비스 자동 시작은 유지)
ssh pocobox 'sudo tailscale down'

# Tailscale 서비스 자동 시작과 실행을 모두 중지 (패키지와 기존 LAN 접근은 유지)
ssh pocobox 'sudo systemctl disable --now tailscaled.service'
```

이후 `deploy.sh`를 실행하면 Tailscale이 다시 활성화됩니다.

---

## 4. 배포 및 자동화 테스트 셋 실행

### 원클릭 배포 (Mac → `pocobox`)
```sh
./scripts/deploy.sh pocobox
```

배포 스크립트는 설치 파일 교체나 서비스 재시작보다 먼저 실기기 Python 3.14로 staged Python 파일을 `compileall` 검사합니다. 구문 오류가 있으면 배포를 중단하며 기존 실행 서비스는 그대로 유지합니다.

현재 실행 모델의 SHA-256은 `/srv/pocobox/stt/SHA256SUMS`에 기록되며, `cd /srv/pocobox && sha256sum -c stt/SHA256SUMS`로 수동 대조할 수 있습니다. STT 컨테이너는 검증된 `python:3.12-slim` manifest-list digest와 CPython 3.12 Linux/aarch64용 NumPy 2.5.5 wheel SHA-256을 고정하고, 호스트의 edge-tts 7.3.1 pure-Python wheel도 `--require-hashes`로 설치합니다. 호스트 NumPy는 별도 Alpine 패키지(`py3-numpy-2.4.6-r0`)이므로 이 pip lock에 포함하지 않습니다. sherpa-onnx와 edge-tts의 전이 의존성은 아직 모두 hash로 고정한 것은 아닙니다.

**의존성 갱신 절차:** 보안 패치나 정기 검토 때만 `docker buildx imagetools inspect python:3.12-slim`와 PyPI 릴리스 JSON의 `urls[].digests.sha256`을 확인합니다. 임의의 최신 버전으로 올리지 말고, 새 base digest·정확한 wheel 버전/hash를 별도 커밋으로 변경한 뒤 컨테이너를 재빌드합니다. 갱신 전후 같은 WAV로 SenseVoice dry-run, 같은 한국어 문장으로 Supertonic 합성, STT/TTS p50·p95·RSS·`/health`를 비교하고 전체 오프라인 및 라이브 E2E를 통과해야 합니다. base digest는 보안 수정이 포함된 새 공식 digest로 검토·검증 후 교체하면 되므로, 갱신 절차를 생략하고 오래된 digest를 무기한 유지해서는 안 됩니다.

### 테스트 셋 구성 및 실행
1. **전체 단위 테스트 + 84개 한국어/영어 혼합 음성명령 데이터셋 회귀 테스트**:
   ```sh
   python3 -m unittest discover -s tests -p "test_*.py" -v
   ```
   - `tests/dataset/voice_commands_ko_en.json`: 10개 카테고리, 84개 실전 한국어/영어/혼합/ASR 오타/호출어/부정(비명령) 케이스
   - `tests/test_voice_intent_dataset.py`: 84개 케이스 정확도 및 지연시간(<5ms/건) 검증
   - `tests/test_voice_executor_and_cloud.py`: TIDAL 다중 쿼리 폴백, 노래방(Karaoke) 트랙 감점, 아티스트 Top Tracks 드릴다운, Gemini/OpenAI 모킹, VAD/무음 트리밍, 차임 WAV 생성 검증
   - `tests/test_usb_dac_autoplay.py`: USB DAC vs USB 마이크 vs 내장 오디오 필터링, 연결 시 이어재생, 분리 시 일시정지 검증
2. **카테고리별 벤치마크 리포트 (오프라인 + 라이브 `pocobox` TIDAL 검색 검증)**:
   ```sh
   # 오프라인 84개 벤치마크
   python3 tests/run_voice_benchmark.py

   # 실제 pocobox LMS/TIDAL 대상 78개 전수 dry-run 검증
   python3 tests/run_voice_benchmark.py --live http://pocobox.local:8765 --live-limit 100
   ```
3. **라이브 E2E 통합 테스트**:
   ```sh
   POCOBOX_LIVE=1 POCOBOX_HOST=pocobox.local python3 -m unittest tests/test_live_pocobox_e2e.py -v
   ```
4. **실제 한국어/영어 TTS 음성 WAV 픽스처 생성 및 VAD 검증 (macOS)**:
   ```sh
   ./tests/generate_audio_samples.sh
   ```

---

## 5. 자동 ASR 평가 데이터와 STT 모델 벤치마크

`background_verifier`는 저장된 명령 클립을 실시간 엔진과 선택적 독립 검증 엔진으로 재인식하고, 모든 결과를 `/srv/pocobox/logs/asr_eval/records.jsonl`에 영구 보관합니다. 수동 라벨은 사용하지 않습니다.

- **측정용 실버 라벨**: 서로 다른 모델 계열 2개 이상이 정규화된 전사에 동의할 때 생성합니다. 2/3 다수결도 측정 데이터로는 남습니다.
- **자동 교정 후보**: 독립 검증 엔진들이 전원 동의하고 로컬 의도가 명확한 경우에만 등록합니다. 같은 쌍이 서로 다른 클립 2개에서 확인돼야 활성화됩니다.
- `ignored_speech`, 단일 모델 추측, 의견이 갈리는 클립은 학습하지 않습니다. blind quiz에는 적응형 교정을 적용하지 않습니다.
- 검증 오디오는 loopback·사설 IP·`.local` 엔드포인트로만 전송되며 프록시를 사용하지 않습니다.

```sh
# 실기기 누적 현황
curl -s http://pocobox.local:8765/verifier/stats | python3 -m json.tool

# Mac에서 저장된 엔진 결과를 leave-one-out 합의 기준으로 평가
scp pocobox:/srv/pocobox/logs/asr_eval/records.jsonl /tmp/pocobox-asr-records.jsonl
python3 tests/run_stt_benchmark.py --records /tmp/pocobox-asr-records.jsonl

# 같은 클립을 추가 STT 엔진으로 다시 인식해 지연·CER·의도 일치율 비교
# (기기 STT는 loopback만 listen하므로 기기 내부 엔진은 아래처럼 기기에서 실행)
scp tests/run_stt_benchmark.py pocobox:/tmp/run_stt_benchmark.py
ssh pocobox 'PYTHONPATH=/srv/pocobox/bin:/srv/pocobox/bin/lms_client \
  python3 /tmp/run_stt_benchmark.py \
  --records /srv/pocobox/logs/asr_eval/records.jsonl \
  --clips-dir /srv/pocobox/logs/command_clips \
  --category command \
  --engine "qwen=http://127.0.0.1:8777|qwen3|qwen"'
```

`--category command|ignored_speech|all`로 실제 명령과 배경 대화를 분리해야 합니다. 배경 대화의 `unknown` 일치는 명령 인식률로 해석하지 않습니다.

정확도 지표는 `exact_match`, `mean_cer`, `intent_accuracy`이며, 합의 기준이 부족한 모델은 `reference_samples=0`으로 표시합니다. 이 경우 정확도를 주장하지 않고 `pairwise_exact_agreement`와 `pairwise_intent_agreement`만 해석합니다. 독립 엔진은 `VOICE_ASR_EVAL_ENGINES`에 `name=url|engine|family` 형식으로 등록합니다.
