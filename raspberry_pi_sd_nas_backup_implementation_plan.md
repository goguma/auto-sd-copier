# Raspberry Pi SD → NAS 백업 장치 구현 계획

## 1. 목표

Raspberry Pi 4를 이용해 **SD 카드를 삽입하면 내용을 확인하고, 사용자가 LCD HAT의 조이스틱/버튼으로 백업을 시작하여 NAS로 안전하게 복사하는 독립형 장치**를 구현한다.

이 장치는 일반 데스크톱 환경을 사용하지 않는다.

- Raspberry Pi OS Lite 64-bit 기반
- Xorg / Wayland / Desktop 환경 미사용
- Waveshare 1.3" LCD HAT(ST7789, 240×240 IPS)을 SPI로 직접 제어
- 조이스틱 + 3개 버튼을 GPIO 입력으로 사용
- systemd 서비스로 부팅 시 자동 실행
- SD 카드 삽입/제거 자동 감지
- NAS 전송
- 진행률 및 오류를 LCD에 표시
- 사용자가 메뉴에서 안전 종료 가능

최종 목표는 전원을 켜면 곧바로 전용 백업 장비처럼 동작하는 것이다.

---

## 2. 하드웨어 구성

### 기본 하드웨어

- Raspberry Pi 4
- Raspberry Pi OS Lite 64-bit
- USB SD 카드 리더
- Waveshare 1.3inch LCD HAT
  - ST7789
  - 240×240
  - SPI
  - IPS
  - 5-way joystick
  - KEY1 / KEY2 / KEY3
- 유선 Ethernet 우선 사용
- NAS

### LCD HAT GPIO 할당

Waveshare 공식 핀맵 기준 BCM 번호를 사용한다.

| 기능 | BCM GPIO |
|---|---:|
| LCD SCLK | GPIO11 |
| LCD MOSI | GPIO10 |
| LCD CS / CE0 | GPIO8 |
| LCD DC | GPIO25 |
| LCD RST | GPIO27 |
| LCD Backlight | GPIO24 |
| Joystick UP | GPIO6 |
| Joystick DOWN | GPIO19 |
| Joystick LEFT | GPIO5 |
| Joystick RIGHT | GPIO26 |
| Joystick PRESS | GPIO13 |
| KEY1 | GPIO21 |
| KEY2 | GPIO20 |
| KEY3 | GPIO16 |

버튼/조이스틱 입력은 pull-up 방식으로 처리하며 **pressed = LOW** 로 간주한다.

> 참고: Waveshare 공식 1.3inch LCD HAT 문서의 현재 핀맵과 일치하는지 실기기 bring-up 시 다시 확인할 것.

---

## 3. 개발 원칙

### 3.1 GUI 스택을 올리지 않는다

사용하지 않을 것:

- Xorg
- Wayland
- GTK
- Qt
- Electron
- Chromium kiosk
- framebuffer 복제용 fbcp

LCD는 애플리케이션이 직접 ST7789에 그림을 전송한다.

```text
Application State
      ↓
UI Renderer
      ↓
Pillow Image (240×240 RGB)
      ↓
ST7789 Driver
      ↓
SPI
      ↓
LCD
```

Framebuffer 콘솔을 LCD로 mirror하는 구조를 기본 설계로 사용하지 않는다.

### 3.2 Headless appliance로 설계한다

프로그램은 GUI 앱이 아니라 장치 daemon/service로 동작한다.

```text
systemd
  └── sd-backup.service
        ├── Device Monitor
        ├── Backup Engine
        ├── UI State Machine
        ├── LCD Renderer
        └── GPIO Input Handler
```

SSH를 통한 관리/디버깅은 가능해야 한다.

---

## 4. 권장 언어 및 라이브러리

초기 구현은 **Python 3**로 한다.

이유:

- 파일/디바이스 처리 구현 속도가 빠름
- subprocess / asyncio / pathlib 사용 편리
- Pillow 기반 LCD 렌더링 편리
- GPIO 및 SPI 접근 용이
- 성능 요구가 낮음

권장 라이브러리:

```text
Pillow
spidev
gpiozero 또는 lgpio
pyudev
psutil
```

Raspberry Pi OS Bookworm 이후 환경을 고려하여 GPIO 접근은 `lgpio` 또는 이를 backend로 사용할 수 있는 `gpiozero`를 우선 고려한다.

Waveshare 샘플 코드 전체를 애플리케이션에 강하게 결합하지 말고, ST7789 제어에 필요한 최소 driver layer만 별도 모듈로 격리한다.

---

## 5. 프로젝트 구조

```text
sd-nas-backup/
├── README.md
├── pyproject.toml
├── config/
│   └── config.toml
├── systemd/
│   └── sd-backup.service
├── scripts/
│   ├── install.sh
│   └── dev-run.sh
├── src/
│   └── sdbackup/
│       ├── __init__.py
│       ├── main.py
│       ├── config.py
│       ├── state.py
│       ├── events.py
│       │
│       ├── hardware/
│       │   ├── lcd.py
│       │   ├── st7789.py
│       │   ├── buttons.py
│       │   └── backlight.py
│       │
│       ├── storage/
│       │   ├── monitor.py
│       │   ├── mount.py
│       │   ├── scanner.py
│       │   └── filesystem.py
│       │
│       ├── backup/
│       │   ├── engine.py
│       │   ├── progress.py
│       │   ├── verifier.py
│       │   └── destination.py
│       │
│       ├── ui/
│       │   ├── renderer.py
│       │   ├── fonts.py
│       │   ├── screens.py
│       │   └── menu.py
│       │
│       └── system/
│           ├── network.py
│           ├── power.py
│           └── status.py
│
└── tests/
    ├── test_state.py
    ├── test_scanner.py
    ├── test_backup.py
    ├── test_progress.py
    └── test_menu.py
```

---

## 6. 전체 상태 머신

UI와 백업 로직을 직접 서로 호출하게 만들지 말고, 명시적인 상태 머신을 둔다.

```text
BOOT
 ↓
INITIALIZING
 ↓
READY_NO_CARD
 ↓ SD insert
CARD_DETECTED
 ↓ scan
CARD_READY
 ↓ user starts backup
BACKUP_PREPARING
 ↓
BACKUP_RUNNING
 ↓
VERIFYING
 ↓
BACKUP_COMPLETE
```

오류 발생 시:

```text
ANY STATE
   ↓
ERROR
```

SD 카드 제거 시:

```text
CARD_READY
   ↓
READY_NO_CARD
```

작업 중 SD 카드가 제거되면:

```text
BACKUP_RUNNING
   ↓
ERROR_MEDIA_REMOVED
```

시스템 종료:

```text
MENU
 ↓
SHUTDOWN_CONFIRM
 ↓
SHUTTING_DOWN
```

---

## 7. 이벤트 모델

각 하위 모듈이 UI를 직접 변경하지 않는다. 공통 이벤트를 publish하고 main controller가 상태를 갱신한다.

```python
CardInserted(device)
CardRemoved(device)

ScanStarted()
ScanProgress(files, bytes_total)
ScanCompleted(files, bytes_total)

BackupStarted()
BackupProgress(
    files_done,
    files_total,
    bytes_done,
    bytes_total,
    current_file,
    speed_bps,
)

BackupCompleted()
BackupFailed(error)

VerifyStarted()
VerifyProgress(...)
VerifyCompleted()

ButtonPressed(key)
ShutdownRequested()
```

초기 구현은 복잡한 event bus 프레임워크 없이 `asyncio.Queue` 하나로 충분하다.

---

## 8. SD 카드 감지

### 목표

USB SD 카드 리더에 SD 카드가 삽입되거나 제거되는 것을 자동 감지한다.

### 권장 방식

Linux udev 이벤트 사용. Python에서는 `pyudev` 사용.

감지 대상:

- `block`
- removable media
- partition 생성 이벤트

예상 디바이스는 `/dev/sda`, `/dev/sda1` 등이지만 **하드코딩하지 않는다.**

식별 기준:

- udev metadata
- removable 여부
- USB parent device
- filesystem UUID

### 카드 삽입 흐름

```text
udev add
 ↓
partition 확인
 ↓
filesystem 확인
 ↓
mount
 ↓
파일 scan
 ↓
CARD_READY
```

### 제거 흐름

```text
udev remove
 ↓
현재 작업 여부 확인
 ↓
idle이면 READY_NO_CARD
작업 중이면 ERROR_MEDIA_REMOVED
```

---

## 9. Mount 정책

udisks desktop stack에 의존하지 않는다.

권장 mount point:

```text
/run/sdbackup/source
```

또는:

```text
/mnt/sdbackup/source
```

### Source는 기본적으로 read-only

이 장치의 목적은 SD → NAS 백업이므로 원본 SD에는 쓰지 않는다.

가능한 파일시스템:

- exFAT
- FAT32
- NTFS
- ext4

카메라 SD 카드 중심이면 MVP는 exFAT/FAT32를 우선 지원한다.

---

## 10. 백업 대상 파일

MVP에서는 기본적으로 SD 전체를 백업한다.

```toml
copy_all_files = true
```

향후 선택적 필터링을 위해 사진/영상 확장자 목록을 설정으로 둘 수 있다.

사진 예:

```text
JPG JPEG HEIF HEIC ARW DNG PEF CR2 CR3 NEF ORF RW2 RAF
```

영상 예:

```text
MP4 MOV MTS AVI INSV LRV
```

---

## 11. NAS 접근

구현은 backend abstraction으로 만든다.

```python
class BackupDestination(Protocol):
    async def prepare(...): ...
    async def copy(...): ...
    async def verify(...): ...
```

초기 backend 우선순위:

1. SMB/CIFS mount
2. 필요하면 이후 SFTP/FTP 추가

가능하면 NAS를 OS에서 mount한 뒤 일반 filesystem copy로 처리한다.

예:

```text
/mnt/nas/photo-backup
```

NAS mount는 systemd mount 또는 `/etc/fstab`로 관리하고, 앱 자체가 mount하지 않는 것을 1차 권장안으로 한다.

---

## 12. NAS 디렉터리 정책

기본 구조 예:

```text
/NAS/PhotoBackup/
└── 2026/
    └── 2026-08-08_203500_SONY_A9/
        ├── DCIM/
        └── ...
```

권장 session directory 형식:

```text
YYYY-MM-DD_HHMMSS_<volume-label>/
```

volume label이 없으면 생략한다.

---

## 13. 파일 복사 전략

### MVP: Python native copy

초기에는 Python native copy를 우선한다.

장점:

- progress 계산 제어가 쉬움
- dependency 적음
- 취소 및 UI 통합이 쉬움

파일을 chunk 단위로 읽는다.

```text
4 MiB ~ 16 MiB chunk
```

각 chunk 완료 후 `bytes_done`을 갱신한다.

### 추후 rsync backend

향후 필요하면 `rsync` backend를 추가한다.

장점:

- 검증된 구현
- 부분 전송/재시도
- metadata 보존
- resume 유리

단점:

- progress parser 필요
- subprocess 관리 필요

예:

```bash
rsync -a --info=progress2 SOURCE/ DEST/
```

---

## 14. 중복 파일 정책

기존 파일을 조용히 덮어쓰지 않는다.

기본 정책:

```text
매 백업마다 새로운 backup session directory 생성
```

MVP에서는 dedup하지 않는다.

향후 옵션:

- filename + size 비교
- mtime 비교
- hash 기반 dedup

---

## 15. 데이터 검증

사진 백업 장치이므로 단순히 copy syscall이 끝났다는 이유만으로 완료 처리하지 않는다.

검증 레벨:

```text
none
size
sha256
```

초기 기본값:

```toml
verification = "size"
```

`size` 검증은 최소한 다음을 확인한다.

- source/destination 파일 수
- source/destination 전체 byte 수

SHA-256은 전체 데이터를 다시 읽기 때문에 선택 기능으로 둔다.

---

## 16. LCD UI

LCD:

```text
240 × 240
RGB
```

Linux console을 그대로 표시하지 않는다. Pillow로 직접 렌더링한다.

### 디자인 원칙

- 검은 배경 기본
- 큰 글씨
- 정보 과다 표시 금지
- 버튼 역할을 화면 하단에 표시
- 고정 레이아웃
- 불필요한 애니메이션 금지

### 화면 갱신

```text
idle: 변경 시에만
progress: 최대 4~10 fps
```

UI refresh가 파일 I/O 성능을 방해하지 않도록 한다.

---

## 17. UI 화면 정의

### Boot

```text
SD BACKUP

Starting...
```

### Ready / SD 없음

```text
SD BACKUP

Insert SD Card

NAS: Connected
IP : 192.168.x.x
```

### SD 감지 완료

```text
SD CARD READY

Files   1,284
Size    126.4 GB

> Start Backup
  Details
  Shutdown
```

### Backup 진행

```text
BACKING UP

IMG_3821.ARW

████████████░░
72%

91.2 / 126.4 GB
84 MB/s
18 min left
```

ETA는 충분한 샘플을 얻은 후 표시하며 초기에는 `calculating...`로 표시한다.

### Verification

```text
VERIFYING

Files 1284 / 1284

██████████████
Checking...
```

### Complete

```text
BACKUP COMPLETE

1284 files
126.4 GB

Safe to remove SD

[OK]
```

### Error

```text
ERROR

NAS disconnected

Retry?
> Yes
  No
```

### Shutdown

```text
SHUTDOWN?

> Cancel
  Power Off
```

선택 후:

```text
SHUTTING DOWN

Please wait...
```

---

## 18. 입력 매핑

### Joystick

```text
UP       메뉴 위
DOWN     메뉴 아래
LEFT     Back / Cancel
RIGHT    Details / Next
PRESS    Select / OK
```

### KEY 버튼

권장 기본:

```text
KEY1 = Home
KEY2 = Backup shortcut
KEY3 = Shutdown menu
```

설정 파일로 변경 가능하게 한다.

### Long press

MVP에서는 넣지 않는다.

추후 필요하면 예를 들어:

```text
KEY3 2초 유지 → shutdown confirm
```

추가 가능.

---

## 19. 버튼 debounce

하드웨어 입력은 debounce한다.

권장:

```text
30~60 ms
```

button driver가 event를 생성할 때 처리하며 UI는 raw GPIO를 읽지 않는다.

---

## 20. Backlight

GPIO24를 통해 backlight를 제어 가능하게 만든다.

초기 정책:

```text
boot     on
active   on
5분 idle dim/off 고려
```

MVP에서는 우선 ON/OFF만 지원해도 된다.

---

## 21. 네트워크 상태

유선 Ethernet 사용을 기본으로 한다.

UI에서 최소:

```text
NAS Connected / Disconnected
IP address
```

확인 가능하게 한다.

NAS 연결 검사는 단순 ping만 사용하지 않는다. 실제 destination path에 대해 `exists`, `writable`, `stat` 등을 확인한다.

---

## 22. 저장 공간 사전 검사

백업 시작 전에 NAS free space를 반드시 확인한다.

```text
source total size <= destination free space - safety margin
```

safety margin 기본값:

```text
1 GiB 또는 5%
```

공간 부족 시 백업을 시작하지 않는다.

---

## 23. 전원 종료 처리

Shutdown 메뉴 선택 시:

1. 실행 중인 백업 여부 확인
2. 실행 중이면 취소/종료 경고
3. 모든 file descriptor close
4. filesystem sync
5. SD unmount
6. log flush
7. LCD에 `Powering off...`
8. `systemctl poweroff`

프로그램 전체를 root로 실행하기보다 필요한 권한만 제한적으로 부여한다.

---

## 24. 백업 중 취소

취소 요청 시 즉시 프로세스를 hard kill하지 않는다.

```text
Cancel requested
 ↓
현재 chunk/file을 안전한 지점에서 중단
 ↓
sync
 ↓
worker 종료
 ↓
incomplete marker 유지
```

destination directory에 다음 marker를 둔다.

```text
.backup-incomplete
```

정상 완료 후 삭제한다.

---

## 25. 세션 metadata

각 backup directory에 `backup.json`을 저장한다.

예:

```json
{
  "started_at": "2026-08-08T20:35:00+09:00",
  "completed_at": "2026-08-08T20:58:12+09:00",
  "source_label": "SONY_A9",
  "source_uuid": "...",
  "files": 1284,
  "bytes": 135720493312,
  "verification": "size",
  "status": "complete"
}
```

향후 백업 이력 조회나 중복 판단의 기반으로 활용한다.

---

## 26. Logging

초기에는 Python logging → stdout/stderr로 기록하고 systemd journal이 수집하도록 한다.

```bash
journalctl -u sd-backup.service
```

기록 대상:

- SD insert/remove
- mount/unmount
- NAS 상태
- backup start/end
- file count
- transferred bytes
- error
- shutdown

전체 파일명은 INFO에 과도하게 남기지 않고 DEBUG에서만 상세 기록한다.

---

## 27. 설정 파일

예:

```toml
[app]
name = "SD Backup"
log_level = "INFO"

[lcd]
rotation = 0
idle_dim_seconds = 300
idle_off_seconds = 1800
max_refresh_fps = 5

[source]
mount_point = "/run/sdbackup/source"
read_only = true
copy_all_files = true

[destination]
path = "/mnt/nas/photo-backup"
directory_template = "{date}_{time}_{label}"
minimum_free_space_gib = 1

[backup]
backend = "native"
verification = "size"
chunk_size_mib = 8

[buttons]
key1 = "home"
key2 = "backup"
key3 = "shutdown"
```

---

## 28. systemd 서비스

예상 unit:

```ini
[Unit]
Description=SD to NAS Backup Appliance
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=sdbackup
Group=sdbackup
ExecStart=/opt/sdbackup/.venv/bin/python -m sdbackup.main
Restart=on-failure
RestartSec=2

[Install]
WantedBy=multi-user.target
```

실제 권한은 mount/GPIO/SPI 접근 방식에 맞춰 조정한다.

가능하면 root 상시 실행은 피한다.

필요 group 예:

```text
spi
gpio
```

---

## 29. SPI 설정

Raspberry Pi에서 SPI를 활성화해야 한다.

확인:

```bash
ls /dev/spidev*
```

예상:

```text
/dev/spidev0.0
/dev/spidev0.1
```

LCD는 SPI0 CE0를 사용한다.

---

## 30. 개발 단계

### Phase 1 — LCD bring-up

목표:

- SPI 활성화
- ST7789 init
- 화면 clear
- text 출력
- color rectangle 출력
- orientation 확인

완료 기준: `Hello / 240x240`가 안정적으로 표시된다.

### Phase 2 — GPIO 입력

목표:

- joystick 5방향
- KEY1~3
- debounce

완료 기준: 각 버튼 입력 시 log에 정확한 key event가 한 번씩 발생한다.

### Phase 3 — UI framework

목표:

- renderer
- fonts
- menu
- state transition

하드웨어 없이도 테스트할 수 있도록 renderer가 Pillow `Image`를 반환하게 만든다.

### Phase 4 — SD detection

목표:

- USB reader insert/remove 감지
- partition 발견
- read-only mount
- 파일 수/크기 scan

### Phase 5 — NAS detection

목표:

- destination availability
- free space
- write permission 검사

### Phase 6 — Backup engine

목표:

- 파일 복사
- progress
- cancel
- error handling

### Phase 7 — Verification

목표:

- file count
- byte count
- optional SHA-256

### Phase 8 — systemd integration

목표:

- boot 자동 시작
- crash 자동 restart
- journal logging
- 안전 종료

### Phase 9 — appliance hardening

목표:

- SD 제거 예외
- NAS disconnect
- network reconnect
- disk full
- corrupt filesystem
- unexpected reboot
- incomplete backup recovery

---

## 31. 테스트 전략

하드웨어와 business logic을 분리한다.

Mock 가능한 interface:

```text
Display
InputDevice
SourceDevice
BackupDestination
PowerController
```

PC에서도 대부분 unit test 가능하도록 한다.

반드시 테스트할 경우:

1. SD 없음
2. 정상 SD 삽입
3. 빈 SD
4. 256GB SD
5. 파일 수 수만 개
6. NAS offline
7. NAS 연결 중 끊김
8. NAS 용량 부족
9. 백업 중 SD 제거
10. 백업 중 cancel
11. 동일 SD 반복 삽입
12. 파일명 Unicode/한글/일본어
13. 매우 긴 path
14. read error
15. program crash 후 재시작
16. system shutdown

---

## 32. 안전 관련 요구사항

### MUST

- SD 원본은 read-only mount
- source 파일 삭제 금지
- 백업 완료 전 "완료" 표시 금지
- destination 공간 사전 검사
- 오류 발생 시 실패 상태 명확히 표시
- 불완전 백업과 완료 백업 구분
- SIGTERM 처리
- shutdown 전 sync/unmount
- GPIO는 BCM/physical 번호 혼용 금지

### MUST NOT

- source SD 자동 format
- source SD 파일 자동 delete
- 오류 무시 후 성공 처리
- mount 실패 상태에서 copy 실행
- NAS disconnected 상태에서 로컬 root filesystem에 잘못 복사

특히 마지막 항목이 중요하다.

NAS mount point가 실제 mount되지 않았는데 단순 디렉터리만 존재하면 Raspberry Pi의 로컬 SD 카드에 파일을 써버릴 수 있다.

따라서 백업 전 반드시 destination이 **실제 mount point인지 확인**한다.

---

## 33. 장애 상황 처리

### NAS disconnected

```text
ERROR
NAS OFFLINE

[Retry]
[Cancel]
```

### SD read error

```text
ERROR
SD READ FAILED

File:
IMG_xxxx.ARW
```

### Destination full

```text
ERROR
NAS FULL

Free: 812 MB
```

### Unexpected media removal

```text
ERROR
SD REMOVED

Backup incomplete
```

### LCD failure

LCD 초기화 실패가 전체 백업 daemon을 무조건 죽이지 않도록 고려한다. 최소한 journal에는 오류를 남기고 SSH로 확인할 수 있어야 한다.

---

## 34. 성능 목표

Raspberry Pi 4 USB3 + Gigabit Ethernet 수준에서 애플리케이션이 I/O 병목을 불필요하게 만들지 않도록 한다.

구조적 목표:

```text
100 MB/s 근처 처리량을 방해하지 않을 것
```

실제 속도는 다음에 의해 제한될 수 있다.

- SD 카드
- SD reader
- USB bus
- NAS HDD/SSD
- SMB 설정
- Ethernet
- 파일 개수

UI refresh나 checksum이 backup throughput을 심하게 떨어뜨리지 않도록 한다.

---

## 35. UI와 worker 분리

백업 작업을 UI event loop에서 직접 blocking 방식으로 수행하지 않는다.

권장:

```text
async main loop
    +
background worker / asyncio.to_thread
```

UI는 backup 중에도 계속 반응해야 한다.

---

## 36. 진행률 계산

scan 단계에서 미리:

```text
total_files
total_bytes
```

를 계산한다.

backup 중:

```text
done_files
done_bytes
current_file
instant_speed
average_speed
ETA
```

를 유지한다.

속도는 순간값 대신 EMA 등으로 smoothing한다.

예:

```text
EMA alpha ≈ 0.2
```

---

## 37. 폰트

한글 표시를 고려한다.

폰트 경로는 config에서 지정 가능하게 한다.

애플리케이션에 시스템 폰트 파일을 임의 복제해서 포함하지 않는다.

예:

```text
/usr/share/fonts/truetype/nanum/NanumGothic.ttf
```

또는 설치된 Noto Sans CJK 사용.

240×240 화면에서는 대략:

```text
title     22~26 px
normal    15~18 px
small     12~14 px
```

부터 실기기에서 조정한다.

---

## 38. MVP 범위

첫 버전에서 반드시 필요한 기능:

- LCD 출력
- joystick/button 입력
- SD 자동 감지
- SD read-only mount
- NAS 상태 검사
- 파일 scan
- 수동 Backup 시작
- progress
- size/count verification
- 정상 완료
- 오류 표시
- shutdown 메뉴
- systemd autostart

### MVP에서 제외

- Wi-Fi 설정 UI
- 파일 브라우저
- 사진 preview
- touch UI
- 웹 UI
- 여러 NAS 선택
- cloud upload
- 자동 SD 삭제
- dedup
- database
- remote management UI

---

## 39. 향후 확장

MVP 완료 후 선택적으로:

- 자동 backup mode
- backup 완료 후 SD eject
- SHA-256 verification
- backup history
- 여러 NAS destination
- SFTP backend
- buzzer
- web status page
- Prometheus metrics
- watchdog
- read-only root filesystem
- A/B update
- OTA update

---

## 40. Codex 구현 지침

Codex는 한 번에 전체 코드를 작성하지 말고 아래 순서로 진행한다.

1. 프로젝트 skeleton 생성
2. config 및 dataclass 정의
3. abstract hardware interfaces 생성
4. ST7789 display driver wrapper 구현
5. GPIO input 구현
6. UI renderer와 state machine 구현
7. mock hardware로 UI/state unit tests 작성
8. pyudev SD monitor 구현
9. mount/read-only 확인 구현
10. scanner 구현
11. NAS mount validation/free-space 검사 구현
12. backup engine 구현
13. progress reporter 구현
14. verification 구현
15. controller integration
16. systemd unit/install script 작성
17. fault injection tests 작성
18. Raspberry Pi 실기기 bring-up 문서 작성

각 단계는 가능한 한 독립적인 commit 단위가 되도록 한다.

---

## 41. Codex에 요구할 코딩 스타일

- Python 3.12 기준
- type hint 적극 사용
- dataclass 사용
- pathlib 사용
- `shell=True` 사용 금지
- subprocess 인자는 list 형태 사용
- asyncio 기반 orchestration
- hardware dependency는 interface 뒤로 숨김
- UI renderer에 backup business logic 넣지 않기
- global mutable state 최소화
- exception을 무조건 삼키지 않기
- 로그에 stack trace 유지
- source filesystem에 write 금지
- external command return code 반드시 확인
- 테스트 가능한 구조 우선

---

## 42. Definition of Done

MVP 완료 조건:

1. Raspberry Pi 전원 ON
2. Raspberry Pi OS Lite boot
3. `sd-backup.service` 자동 시작
4. LCD에 `Insert SD Card`
5. SD 카드 삽입
6. 자동 감지 및 read-only mount
7. LCD에 file count / size 표시
8. 조이스틱으로 `Start Backup` 선택
9. NAS 공간 확인
10. 복사 시작
11. 진행률/속도/ETA 표시
12. 복사 완료
13. count/size verification
14. LCD에 `BACKUP COMPLETE`
15. SD 제거 가능 안내
16. Shutdown 메뉴 선택
17. 안전한 unmount 및 system poweroff

이 전체 과정에서 Xorg/Wayland/Desktop 환경은 필요하지 않아야 한다.

---

## 43. 구현 시 가장 먼저 확인할 것

실제 코드 작성 전에 Raspberry Pi에서 아래를 확인한다.

```bash
cat /etc/os-release
uname -a
ls /dev/spidev*
lsblk -o NAME,TYPE,FSTYPE,SIZE,LABEL,UUID,MOUNTPOINTS
findmnt
```

그리고 Waveshare LCD demo는 장기 구조로 가져오지 말고 **LCD와 joystick 실제 동작 확인용**으로만 먼저 실행한다.

---

## 44. 핵심 아키텍처 한 줄 요약

```text
udev + read-only SD mount
        ↓
backup engine
        ↓
NAS filesystem
        ↕
event/state controller
        ↕
240×240 Pillow renderer → ST7789/SPI
        ↕
joystick + buttons/GPIO
```

**Desktop GUI 없이 부팅 직후 실행되는 SD → NAS 전용 백업 appliance를 만든다.**

---

## 45. 공식 하드웨어 참고자료

- Waveshare 1.3inch LCD HAT Wiki: https://www.waveshare.com/wiki/1.3inch_LCD_HAT
- Waveshare 1.3inch LCD HAT product page: https://www.waveshare.com/product/raspberry-pi/displays/1.3inch-lcd-hat.htm
