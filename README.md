# SD NAS Backup Appliance

## 주의 사항

코드 및 설정 방법은 GPT-5.6을 이용하여 작성하였습니다.
오류가 있을 수 있으니 잘 살펴 보시고 사용하시기 바랍니다.

## 프로젝트에 대한 설명

Raspberry Pi에 USB SD 카드 리더를 연결하고 SD 카드를 삽입하면, 카드의 사진과
영상을 읽기 전용으로 스캔하여 NFS NAS에 백업하는 독립형 장치입니다.
Waveshare 1.3-inch LCD HAT(ST7789, 240×240)의 화면과 조이스틱을 직접
제어하므로 Xorg, Wayland 또는 데스크톱 환경이 필요하지 않습니다.

이 문서는 새 Raspberry Pi에서 저장소를 내려받아 실제 장치로 설정할 수 있도록
하드웨어, OS, NFS, Python, systemd 설정과 검증 방법을 순서대로 설명합니다.
명령의 `192.0.2.10:/export/media`는 문서용 예시이므로 반드시 실제 NAS 값으로
바꿔야 합니다.

## 주요 기능

- USB SD 카드 삽입·제거 자동 감지
- OS가 설치된 MMC 장치 자동 제외
- 원본 SD를 `ro,nosuid,nodev,noexec`로 마운트
- JPEG/RAW EXIF 및 카드 구조를 이용한 카메라 제조사 판별
- EXIF 촬영일 기준 NAS 디렉터리 자동 분류
- LCD 메뉴, 복사 진행률, 완료·실패 결과 표시
- NAS mount, export, 쓰기 권한, 여유 공간 사전 검사
- 동일 파일 SHA-256 비교 후 건너뛰기
- 충돌 파일 별도 보존 및 기존 파일 덮어쓰기 방지
- 임시 `.part` 파일 복사 후 크기 검증 및 원자적 완료
- 중단 세션 복구, 안전한 SD eject, 시스템 종료
- systemd 부팅 자동 실행과 장애 자동 재시작

## 백업 디렉터리 구조

기본 NAS mount와 백업 root 예시는 다음과 같습니다.

```text
192.0.2.10:/export/media -> /mnt/nas
백업 root               -> /mnt/nas/Photo
```

파일은 제조사와 촬영일에 따라 저장됩니다.

```text
Photo/
└── Pentax/
    └── 2026/
        └── 2026-08-09/
            └── IMGP9091.PEF
```

EXIF 촬영일을 읽을 수 없으면 파일 수정 시각을 사용합니다. 같은 경로에 동일한
파일이 있으면 건너뜁니다. 이름은 같지만 내용이 다르면 다음처럼 보존합니다.

```text
Photo/_Conflicts/<제조사>/<날짜>/<파일명>
```

## 지원 환경

실기기 검증 환경:

- Raspberry Pi 4
- 64-bit Debian 13 계열 Raspberry Pi 이미지
- Python 3.12 이상
- Waveshare 1.3-inch LCD HAT, ST7789, 240×240
- USB SD 카드 리더
- 유선 Ethernet
- NFSv4 NAS

Raspberry Pi OS Bookworm처럼 기본 Python이 3.12보다 낮은 환경에서는 이
프로젝트의 `requires-python` 조건을 만족하는 Python을 먼저 준비해야 합니다.

## 하드웨어 핀맵

모든 번호는 physical pin 번호가 아니라 BCM GPIO 번호입니다.

| 기능 | BCM GPIO |
|---|---:|
| LCD SCLK | 11 |
| LCD MOSI | 10 |
| LCD CS / CE0 | 8 |
| LCD DC | 25 |
| LCD RESET | 27 |
| LCD Backlight | 24 |
| Joystick UP | 6 |
| Joystick DOWN | 19 |
| Joystick LEFT | 5 |
| Joystick RIGHT | 26 |
| Joystick PRESS | 13 |
| KEY1 | 21 |
| KEY2 | 20 |
| KEY3 | 16 |

조이스틱 입력은 pull-up, active-low 방식입니다. HAT 장착 방향에 따라 논리
방향이 달라질 수 있으며 `config.toml`의 `rotation`, `invert_up_down`,
`invert_left_right`로 보정합니다.

## 1. OS 패키지 설치

저장소를 내려받고 Python 가상환경과 NFS 도구를 준비합니다.

```bash
sudo apt update
sudo apt install -y git python3-venv python3-dev build-essential nfs-common

git clone https://github.com/goguma/auto-sd-copier.git
cd auto-sd-copier

python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
```

설치되는 주요 Python 패키지:

- `Pillow`: 240×240 UI 렌더링
- `spidev`: ST7789 SPI 전송
- `gpiod`: 조이스틱과 버튼 GPIO 처리
- `pyudev`: USB block device 이벤트 감지
- `exifread`: JPEG 및 RAW 촬영 metadata 읽기

검증:

```bash
.venv/bin/python --version
.venv/bin/python -m pip check
.venv/bin/python -m unittest discover -s tests -v
```

모든 테스트가 `OK`로 끝나야 합니다.

## 2. SPI 활성화

LCD는 SPI0 CE0를 사용합니다.

```bash
sudo raspi-config nonint do_spi 0
sudo reboot
```

재접속한 뒤 확인합니다.

```bash
ls -l /dev/spidev0.0 /dev/gpiochip0
```

`/dev/spidev0.0`이 없다면 `/boot/firmware/config.txt`에 다음 설정이 있는지
확인하고 재부팅합니다.

```ini
dtparam=spi=on
```

장치를 수동 실행할 사용자에게 권한이 필요하면 해당 배포판의 `spi`, `gpio`
그룹을 사용합니다.

```bash
sudo usermod -aG spi,gpio "$USER"
```

그룹 변경은 로그아웃 후 다시 로그인해야 적용됩니다. systemd 서비스는 root로
실행되므로 이 그룹 설정은 주로 수동 진단에 필요합니다.

## 3. NAS의 NFS export 설정

NAS에서 백업 공유 폴더에 NFS를 활성화합니다. 제품마다 UI는 다르지만 다음
정책을 권장합니다.

- client: Raspberry Pi의 고정 IP 하나만 허용
- 권한: 읽기/쓰기
- security flavor: `sys`
- 원격 root/user mapping: NAS 정책에 맞게 설정
- Raspberry Pi에서 생성·조회·삭제할 수 있는 폴더 권한 부여
- 전체 NAS root가 아닌 백업 공유 폴더만 export

일반 NFS `sec=sys`는 사용자명과 비밀번호를 전송하는 방식이 아닙니다. client
IP, UID/GID, NAS ACL이 접근을 결정합니다. 신뢰할 수 있는 내부 LAN에서만
사용하고 인터넷에 NFS 포트를 노출하지 마십시오.

Raspberry Pi에서 export를 확인합니다.

```bash
showmount -e 192.0.2.10
```

예상 출력:

```text
Export list for 192.0.2.10:
/export/media  <RASPBERRY_PI_IP>
```

`access denied by server`가 나오면 다음을 확인합니다.

- NAS 규칙에 등록한 IP가 NAS로 나가는 실제 Pi 주소인지
- NAS NFS 서비스와 NFSv4가 활성화됐는지
- export 경로가 정확한지
- NAS 방화벽이 Pi를 허용하는지

Pi가 NAS에 사용할 실제 source IP는 다음 명령으로 확인할 수 있습니다.

```bash
ip route get 192.0.2.10
```

## 4. Raspberry Pi의 NFS mount 설정

mount point를 만들고 먼저 수동으로 시험합니다.

```bash
sudo mkdir -p /mnt/nas
sudo mount -t nfs4 192.0.2.10:/export/media /mnt/nas
findmnt /mnt/nas
ls -la /mnt/nas/Photo
```

쓰기 권한도 반드시 확인합니다.

```bash
touch /mnt/nas/Photo/.sdbackup-write-test
ls -l /mnt/nas/Photo/.sdbackup-write-test
rm /mnt/nas/Photo/.sdbackup-write-test
```

성공하면 `/etc/fstab`에 영구 mount를 추가합니다.

```fstab
192.0.2.10:/export/media /mnt/nas nfs4 _netdev,nofail,x-systemd.automount,x-systemd.mount-timeout=10s,hard,timeo=100,retrans=2 0 0
```

`hard`는 NAS가 일시적으로 응답하지 않을 때 쓰기를 실패로 확정하지 않고 재연결을
기다려 데이터 안전성을 우선합니다. 애플리케이션은 진행이 30초 이상 멈추면 LCD를
`WAITING FOR NAS`로 전환하고, NAS I/O가 회복되면 진행 중이던 파일부터 자동으로
계속합니다. `soft` mount는 쓰기 오류나 데이터 손상 가능성이 있으므로 사용하지
않습니다.

설정을 시험합니다.

```bash
sudo umount /mnt/nas
sudo systemctl daemon-reload
sudo mount -a
ls /mnt/nas/Photo
findmnt /mnt/nas
```

애플리케이션은 단순히 `/mnt/nas` 디렉터리가 존재하는지만 보지 않습니다.
실제 filesystem이 NFS인지, 기대한 export인지, `Photo`에 임시 파일을 생성하고
삭제할 수 있는지 확인합니다. 이는 NFS가 풀렸을 때 Raspberry Pi의 로컬 SD에
백업 파일을 잘못 쓰는 사고를 방지합니다.

## 5. 애플리케이션 설정

실제 설정 파일은 공개 저장소에 커밋하지 않습니다. 예제 파일을 복사합니다.

```bash
cp config/config.example.toml config/config.toml
chmod 600 config/config.toml
```

`config/config.toml`에서 최소한 다음 값을 실제 환경에 맞게 바꿉니다.

```toml
[destination]
path = "/mnt/nas/Photo"
mount_point = "/mnt/nas"
expected_source = "192.0.2.10:/export/media"
allowed_filesystems = ["nfs", "nfs4"]
write_probe = true

[backup]
verification = "sha256"
stall_timeout_seconds = 30
auto_resume = true
```

- `path`: 파일이 실제 저장될 NAS 하위 디렉터리
- `mount_point`: NFS가 mount되는 로컬 경로
- `expected_source`: `findmnt`에 표시되는 NFS server/export와 정확히 일치
- `write_probe`: 시작 및 백업 전 실제 임시 파일 생성·삭제 검사
- `verification`: 새 파일을 공개하기 전 원본과 `sha256`으로 전수 비교
- `stall_timeout_seconds`: 진행 정지 후 NAS 대기 화면으로 바뀌는 시간
- `auto_resume`: 재부팅 후 같은 카드가 확인되면 중단 세션 자동 재개

LCD 방향이나 버튼 방향이 맞지 않으면 다음 값을 조정합니다.

```toml
[display]
rotation = 0

[buttons]
rotation = 90
invert_up_down = true
invert_left_right = true
```

LCD 없이 상태 로직만 확인하려면 다음처럼 실행할 수 있습니다.

```bash
sudo .venv/bin/sd-backup --config config/config.toml --console --once
```

실제 LCD/GPIO/SD mount를 사용하는 수동 실행:

```bash
sudo .venv/bin/sd-backup --config config/config.toml
```

이미 systemd 서비스가 실행 중이면 LCD/GPIO를 동시에 점유할 수 있으므로 먼저
서비스를 중지해야 합니다.

```bash
sudo systemctl stop sd-backup.service
```

## 6. systemd 서비스 설치

설치 스크립트는 현재 저장소의 절대 경로와 `config/config.toml` 경로를
`systemd/sd-backup.service.in`에 주입하여 다음 파일을 만듭니다.

```text
/etc/systemd/system/sd-backup.service
```

설치 및 시작:

```bash
sudo ./scripts/install.sh
sudo systemctl start sd-backup.service
sudo systemctl status sd-backup.service --no-pager
```

정상 상태:

```text
Loaded: loaded (...; enabled; ...)
Active: active (running)
```

서비스는 설치 시 부팅 자동 실행이 활성화되고, 비정상 종료 시 2초 후
재시작합니다.

```bash
systemctl is-enabled sd-backup.service
systemctl is-active sd-backup.service
```

둘 다 각각 `enabled`, `active`여야 합니다.

### systemd가 시스템에 추가하는 항목

- `/etc/systemd/system/sd-backup.service`: 실제 unit
- `/run/sdbackup`: SD 카드의 임시 read-only mount 경로
- `/var/lib/sdbackup/sessions`: 백업 세션 metadata
- `multi-user.target.wants/sd-backup.service`: 부팅 자동 실행 symlink

unit의 주요 동작:

- `network-online.target` 이후 실행
- `Restart=on-failure`, `RestartSec=2`
- `RuntimeDirectory=sdbackup`
- `StateDirectory=sdbackup`
- `SupplementaryGroups=spi gpio`
- 시스템 파일은 `ProtectSystem=strict`로 읽기 전용
- 쓰기는 `/run/sdbackup`, `/var/lib/sdbackup`, `/mnt/nas/Photo`만 허용
- kernel module, tunable, control group 변경 차단

서비스는 SD mount와 `systemctl poweroff` 권한 때문에 현재 root로 실행됩니다.
따라서 `ProtectSystem`, `ReadWritePaths`, `ProtectKernel*` 제한을 임의로 제거하지
마십시오.

중요: `config.toml`의 `destination.path`를 `/mnt/nas/Photo`가 아닌 다른 경로로
바꾼다면 `systemd/sd-backup.service.in`의 `ReadWritePaths`도 동일하게 변경한 뒤
설치 스크립트를 다시 실행해야 합니다. 두 경로가 다르면 서비스 안에서 NAS가
읽기 전용으로 보일 수 있습니다.

다른 설정 파일을 사용하려면 설치할 때 환경변수로 지정합니다.

```bash
sudo SD_BACKUP_CONFIG=/etc/sdbackup/config.toml ./scripts/install.sh
```

변경 후 재설치와 재시작:

```bash
.venv/bin/python -m pip install -e .
sudo ./scripts/install.sh
sudo systemctl restart sd-backup.service
```

## 7. 서비스 로그와 진단

실시간 로그:

```bash
sudo journalctl -u sd-backup.service -f
```

최근 로그:

```bash
sudo journalctl -u sd-backup.service -n 200 --no-pager
```

서비스가 반복 재시작되는 경우:

```bash
sudo systemctl status sd-backup.service --no-pager
sudo journalctl -u sd-backup.service -b --no-pager
```

하드웨어와 mount 진단에 유용한 명령:

```bash
ls /dev/spidev*
ls -l /dev/gpiochip*
lsblk -o NAME,PATH,TYPE,RM,TRAN,FSTYPE,SIZE,LABEL,UUID,MOUNTPOINTS,RO
findmnt
showmount -e 192.0.2.10
```

systemd의 보호된 mount namespace 내부를 확인해야 한다면:

```bash
pid=$(sudo systemctl show -p MainPID --value sd-backup.service)
sudo nsenter -t "$pid" -m findmnt -R /run/sdbackup/source
sudo nsenter -t "$pid" -m findmnt /mnt/nas
```

## 8. LCD 메뉴 조작

LCD 화면은 240×240 해상도를 기준으로 구성되어 있습니다. 기본 조작은 다음과
같습니다.

- 조이스틱 위/아래: 항목 이동
- 조이스틱 가운데: 선택
- 조이스틱 왼쪽: 이전 화면
- `KEY1`: Home/Back
- `KEY3`: 백업 중 취소 확인 또는 종료 관련 동작

### 메뉴 트리

```text
BOOTING / INITIALIZING
├── NAS 연결 실패 ───────────────> NAS OFFLINE
└── NAS 연결 성공 ───────────────> READY (SD 카드 없음)
    ├── Shutdown ────────────────> SHUTDOWN?
    │   ├── Cancel ──────────────> READY
    │   └── Power Off ───────────> SHUTTING DOWN -> 전원 종료
    └── SD 카드 삽입
        └── SCANNING ────────────> CARD READY
            ├── Backup
            │   ├── Start Backup -> BACKING UP
            │   │   ├── 성공 ───> COMPLETE
            │   │   │   ├── Eject SD -> SD EJECTED -> 카드 제거
            │   │   │   └── Back ────> BACKUP
            │   │   ├── 실패 ───> BACKUP FAILED
            │   │   │   ├── Retry ───> BACKING UP
            │   │   │   └── Back ────> BACKUP
            │   │   └── 왼쪽/KEY3 -> CANCEL BACKUP?
            │   │       ├── Continue ─> BACKING UP
            │   │       └── Cancel Backup -> CANCELLED
            │   │           ├── Eject SD -> SD EJECTED
            │   │           └── Back ────> BACKUP
            │   ├── Details ───────────> 카드 정보 (왼쪽/KEY1로 복귀)
            │   └── Eject SD ──────────> SD EJECTED -> 카드 제거
            └── Shutdown ──────────────> SHUTDOWN?
```

`READY` 상태에서는 SD 카드가 없어도 `Shutdown`을 선택할 수 있습니다. 카드를
삽입하면 자동으로 감지·마운트·스캔한 뒤 `CARD READY`로 전환됩니다. `Backup`을
선택하면 2단계 메뉴로 들어가며, 왼쪽 또는 `KEY1`을 누르면 상위 메뉴로
돌아갑니다.

### 동작 흐름

```mermaid
flowchart TD
    A[Booting] --> B{NAS is writable?}
    B -- No --> C[NAS Offline]
    B -- Yes --> D[Ready / no SD card]
    D -- Insert SD --> E[Scan and recognize card]
    D -- Shutdown --> P[Shutdown confirmation]
    E --> F[Card Ready]
    F -- Backup --> G[Backup menu]
    F -- Shutdown --> P
    G -- Details --> H[Card details]
    H -- Left / KEY1 --> G
    G -- Eject SD --> I[Unmount safely]
    G -- Start Backup --> J[Copy and verify files]
    J -- NFS stalled --> R[Waiting for NAS]
    R -- NFS recovered --> J
    J -- Success --> K[Complete]
    J -- Error --> L[Failed / retry or back]
    J -- Left / KEY3 --> M[Cancel confirmation]
    M -- Continue --> J
    M -- Cancel Backup --> N[Cancelled]
    K -- Eject SD --> I
    N -- Eject SD --> I
    I --> O[Safe to remove SD]
    P -- Power Off --> Q[System poweroff]
```

복사 중에는 현재 파일, 처리한 파일 수, 백분율이 갱신됩니다. 완료·실패·취소
화면은 자동으로 사라지지 않으며, 위/아래로 후속 동작을 고르고 가운데 버튼으로
선택합니다. 카드는 반드시 `Eject SD` 후 `SD EJECTED` 화면을 확인하고 제거해야
합니다. NAS 응답이 멈추면 백업은 실패로 확정되지 않고 대기 상태로 전환되며,
연결이 회복되면 자동으로 계속됩니다. 카드를 제거하거나 시스템이 종료되어 작업이
중단된 경우 불완전한 `.part` 파일은 다음 백업 시작 시 정리됩니다.

### 화면 예시

아래 이미지는 실제 LCD와 동일한 `render_view()` 코드로 생성한 240×240 JPG이며,
문서용 예시 데이터만 사용합니다.

| 시작 및 카드 인식 | 기본 메뉴 |
|---|---|
| <img src="docs/screenshots/01-booting.jpg" width="240" alt="부팅 화면"> | <img src="docs/screenshots/02-ready-no-card.jpg" width="240" alt="SD 카드가 없는 준비 화면"> |
| <img src="docs/screenshots/03-card-ready.jpg" width="240" alt="카드 인식 완료 화면"> | <img src="docs/screenshots/04-backup-menu.jpg" width="240" alt="백업 하위 메뉴"> |

| 카드 정보 및 백업 | 취소 확인 |
|---|---|
| <img src="docs/screenshots/05-details.jpg" width="240" alt="SD 카드 상세 정보"> | <img src="docs/screenshots/06-backup-running.jpg" width="240" alt="백업 진행 화면"> |
| <img src="docs/screenshots/07-cancel-confirm.jpg" width="240" alt="백업 취소 확인 화면"> | <img src="docs/screenshots/10-backup-cancelled.jpg" width="240" alt="백업 취소 결과 화면"> |

| 백업 결과 | 카드 제거 |
|---|---|
| <img src="docs/screenshots/08-backup-complete.jpg" width="240" alt="백업 완료 화면"> | <img src="docs/screenshots/09-backup-failed.jpg" width="240" alt="백업 실패 화면"> |
| <img src="docs/screenshots/11-safe-to-remove.jpg" width="240" alt="SD 카드 제거 가능 화면"> | <img src="docs/screenshots/14-nas-offline.jpg" width="240" alt="NAS 연결 실패 화면"> |

| 시스템 종료 확인 | 시스템 종료 중 |
|---|---|
| <img src="docs/screenshots/12-shutdown-confirm.jpg" width="240" alt="시스템 종료 확인 화면"> | <img src="docs/screenshots/13-shutting-down.jpg" width="240" alt="시스템 종료 중 화면"> |

화면을 다시 생성하려면 개발 의존성을 설치한 가상환경에서 실행합니다.

```bash
source .venv/bin/activate
python scripts/render-screenshots.py
```

## 9. 세션과 복구

로컬 세션 metadata:

```text
/var/lib/sdbackup/sessions/<session-id>.json
```

NAS 세션 metadata와 실행 중 marker:

```text
/mnt/nas/Photo/.sdbackup-sessions/<session-id>.json
/mnt/nas/Photo/.sdbackup-sessions/<session-id>.incomplete
```

세션에는 카드 파일 목록의 fingerprint, 완료 파일·바이트 수, 현재 파일과 마지막
진행 시각을 파일 단위로 기록합니다. 정상 완료 시 `.incomplete` marker를
삭제합니다.

실행 중 전원이 끊기면 다음 시작 때 로컬 `running` 세션을 `interrupted`로
변경합니다. 같은 fingerprint의 카드가 다시 감지되고 NAS가 준비되면 다음 순서로
자동 복구합니다.

1. 본 프로그램이 생성한 불완전한 `.part` 파일 정리
2. 이미 존재하는 목적지 파일을 원본과 SHA-256으로 비교하여 건너뛰기
3. 누락 파일만 다시 복사하고 SHA-256 검증
4. 세션을 `complete`로 변경하고 `.incomplete` marker 삭제

NAS 상태 확인과 세션 metadata mirror는 별도 thread에서 실행되므로 `hard` NFS가
대기 중이어도 LCD와 버튼 event loop는 계속 동작합니다.

## 10. 자주 발생하는 문제

### `mount.nfs4: access denied by server`

- NAS에 등록한 client IP와 `ip route get <NAS_IP>`의 `src`가 같은지 확인
- export 경로와 `showmount -e` 결과 비교
- NAS NFSv4 및 방화벽 설정 확인

### mount는 성공하지만 `Permission denied`

- NAS 공유 폴더 ACL과 NFS squash/user mapping 확인
- `touch /mnt/nas/Photo/.sdbackup-write-test`로 실제 쓰기 확인
- NAS의 UID/GID 정책 확인

### `WAITING FOR NAS`가 오래 지속됨

- Ethernet cable, switch port와 NAS 전원을 확인
- `journalctl -u sd-backup.service`와 `journalctl -k`에서 NFS 메시지를 확인
- NAS가 회복되면 카드나 전원을 건드리지 않아도 백업이 자동으로 계속됨
- 설치 스크립트는 장애 분석을 위해 journal을 최대 200MB/14일간 영구 보관

### LCD 상단 노이즈 또는 화면 잘림

- 이 HAT은 240×240 window offset `(0, 0)`을 사용
- 다른 ST7789 보드용 80px offset을 적용하지 않았는지 확인
- `display.rotation` 확인

### 조이스틱 방향이 반대

- `buttons.rotation`을 0/90/180/270 중 하나로 조정
- `invert_up_down`, `invert_left_right`를 각각 변경
- 변경 후 `sudo systemctl restart sd-backup.service`

### SD 카드가 감지되지 않음

- `lsblk`에서 USB disk와 partition이 보이는지 확인
- 지원 filesystem인지 확인: FAT32, exFAT, NTFS, ext4
- OS용 `mmcblk0`는 안전을 위해 의도적으로 제외됨
- `journalctl -u sd-backup.service`에서 udev/mount 오류 확인

### NAS가 연결됐는데 LCD에 `NAS OFFLINE`

- `findmnt /mnt/nas`의 source가 `expected_source`와 정확히 같은지 확인
- `destination.path`가 실제 디렉터리인지 확인
- systemd `ReadWritePaths`와 `destination.path`가 같은지 확인
- NAS에서 임시 파일 생성·삭제가 가능한지 확인

## 11. 제거 또는 비활성화

서비스만 중지하고 부팅 자동 실행을 끕니다.

```bash
sudo systemctl disable --now sd-backup.service
```

unit까지 제거하려면:

```bash
sudo systemctl disable --now sd-backup.service
sudo rm /etc/systemd/system/sd-backup.service
sudo systemctl daemon-reload
```

`/var/lib/sdbackup/sessions`에는 백업 이력이 있으므로 필요 여부를 확인한 후
별도로 보관하거나 삭제합니다.

## 개발 구조

```text
src/sdbackup/
├── backup/    # metadata, 목적지 정책, 복사·검증, session
├── hardware/  # ST7789, GPIO, 버튼, display adapter
├── storage/   # USB 감지, read-only mount, scan, 제조사 판별
├── system/    # NFS 상태와 poweroff
├── ui/        # LCD ViewModel
├── runtime.py # 이벤트 루프와 상태 전환
└── main.py    # CLI entry point
```

상세 설계와 단계별 구현 원칙은
`raspberry_pi_sd_nas_backup_implementation_plan.md`를 참고하십시오.

## 공개 저장소 보안

- `config/config.toml`, `.env`, 개인키, 인증서, screenshot은 `.gitignore` 대상입니다.
- 실제 NAS IP, export, 사용자명, 비밀번호를 example이나 unit template에 넣지 마십시오.
- NFS export는 Raspberry Pi의 고정 IP만 허용하십시오.
- 인터넷에 NFS를 직접 공개하지 마십시오.
- service의 root 권한과 filesystem 격리 설정을 함께 검토하십시오.
- 공개 전 `git diff --cached`, `git diff --cached --check`, secret scanner 결과를
  확인하십시오.

## 라이선스

MIT License. 자세한 내용은 `LICENSE`를 참고하십시오.
