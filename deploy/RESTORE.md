# 영암9 재해 복구 · 배포판 빌드 · 듀얼 서버 장애 대응 안내서 (v2)

> **기준일:** 2026-12-31 (3중 백업 + VBT 연구소 + M.2 분봉 + LS API + 듀얼 서버 기준 전면 개편)  
> **현재 운영 서비스:** 매매 봇 `sbot`·`daybot` · 관제/데이터 `kiki`·`lina`·`sector`·`youtube-live` · 대시보드 `dashboard(:5000 / 손님 :5100)` · VBT 연구소 `vbt-web(:5200)`  
> (은퇴한 `sbo2`·`cbot`·`nbot`은 `docs/RETIRED.md` 참고)

---

## 1. 한눈에 보는 3중 백업 구조 (현재 자동화)

매주 토요일 `03:17` (`backup.sh`)에 두 갈래 아카이브가 자동으로 만들어집니다.

| 백업 종류 | 파일명 | 담기는 것 | 저장 위치 (3중) | 비밀키 포함 |
|---|---|---|---|---|
| **① 전체 운영 백업** (`backup.sh`) | `yeongam9_full_YYYY-MM-DD_HHMM.tar.gz` | `~/k-bot` 전체(`.env`·토큰·세션·코드·상태·운영 DB 일관사본) + `~/다운로드/아라` + `~/다운로드/대장`(`daejang_life.db`·`farm_photos/`) + 시스템 설정(`crontab`·`systemd`·`pip`·`apt`·공인IP) | 1) M.2 `/mnt/old/home/free4tak/bk_bot` (최근 5개)<br>2) 외장 SSD `/run/media/free4tak/SSD0/bk_bot` (최근 6개)<br>3) 구글 드라이브 암호화 `gcrypt:yeongam9` (최근 4개) | **포함** (1급 비밀 — 암호화 없이 공유 금지) |
| **② 연구·분봉 자료 백업** (`backup_data.sh`) | `yeongam9_data_YYYY-MM-DD_HHMM.tar.gz` | `~/virtual_bt` 코드·문서 + `virtual_bt/data/**.db`(12년 일봉·3년 수급 `vbt_clean.db` 등) + `/mnt/old/data/**.db`(LS 1분봉·5분봉) | 1) M.2 `/mnt/old/home/free4tak/bk_bot/data` (최근 2개)<br>2) 구글 드라이브 암호화 `gcrypt:yeongam9_data` (최근 4개)<br>※ USB SSD(112GB)는 용량상 제외 | 없음 (연구·시세 자료) |

---

## 2. 시나리오 A — 주 서버 하드웨어 고장 → 새 서버 OS 설치 후 30분 완전 복구

> **전제:** 대장이 새 서버에 Ubuntu(사용자명 `free4tak`)를 막 설치한 상태.

### 1단계: 기본 도구 설치 & 시간대 맞추기 (2분)
```bash
sudo timedatectl set-timezone Asia/Seoul
sudo apt-get update && sudo apt-get install -y rclone curl git
```

### 2단계: 백업 파일 가져오기 (3곳 중 살아 있는 곳에서)

- **방법 ① 외장 SSD(`SSD0`)가 살아 있을 때 (제일 빠름):**
  ```bash
  cp /run/media/free4tak/SSD0/bk_bot/yeongam9_full_*.tar.gz* ~/
  ```
- **방법 ② 예전 M.2 디스크를 새 서버에 꽂아 마운트했을 때 (`/mnt/old`):**
  ```bash
  # 새 서버에 /mnt/old 마운트 후
  ls -lt /mnt/old/home/free4tak/bk_bot/yeongam9_full_*.tar.gz | head -3
  ls -lt /mnt/old/home/free4tak/bk_bot/data/yeongam9_data_*.tar.gz | head -3
  ```
- **방법 ③ 서버가 통째로 소실돼 구글 드라이브(`gcrypt`)에서만 받을 때:**
  1. 종이에 적어 둔 `rclone` 암호 2개(password · salt)로 `rclone config` 재설정 (아래 6장 참고)
  2. 최신 파일 목록 확인 후 다운로드:
     ```bash
     rclone lsf gcrypt:yeongam9 | sort -r | head -5
     rclone lsf gcrypt:yeongam9_data | sort -r | head -5
     rclone copy gcrypt:yeongam9/<최신_full>.tar.gz ~/
     rclone copy gcrypt:yeongam9/<최신_full>.tar.gz.sha256 ~/
     rclone copy gcrypt:yeongam9_data/<최신_data>.tar.gz ~/
     rclone copy gcrypt:yeongam9_data/<최신_data>.tar.gz.sha256 ~/
     ```

### 3단계: `restore.sh` 꺼내서 한 번에 복구 (15~20분)
```bash
cd ~
tar -xzf yeongam9_full_XXXX.tar.gz k-bot/stock_bot/deploy/restore.sh

# 전체 운영 백업 + VBT·M.2 분봉 자료 백업까지 한 번에 복구:
bash k-bot/stock_bot/deploy/restore.sh ~/yeongam9_full_XXXX.tar.gz \
  --data-archive ~/yeongam9_data_XXXX.tar.gz
```
- `restore.sh`가 자동으로 처리하는 일:
  1. `sha256sum -c` 무결성 검증
  2. `apt` 필수 패키지(`python3-venv`, `ffmpeg`, `sqlite3`, `rclone`, `rsync`, `tmux`, `jq` 등) 설치
  3. `~/k-bot`, `~/다운로드/아라`, `~/다운로드/대장` 복원 + **DB 일관사본 정밀 덮어쓰기** (`daejang_life.db` 포함!)
  4. `~/virtual_bt` + `virtual_bt/data/*.db` + `/mnt/old/data/*.db` 복원
  5. `stock_bot/venv` 및 `virtual_bt/venv` 새로 생성·패키지 설치
  6. `systemd` 유닛(`yeongam9-*`, `vbt-web.service`)·`watchdog`·`sudoers` 설치 (`vbt-web`은 새 서버의 Tailscale IP 자동 반영!)
  7. **백업 시점 실제 `crontab`**(`deploy/last_restore_system/crontab.txt`) 우선 복원
  8. `tests/run_all.py` 자동 검증 + 공인 IP 출력

### 4단계: 복구 직후 수동 확인 7가지 (5분)
1. **원격접속 & 방화벽:** `sudo ~/k-bot/stock_bot/deploy/remote_access_setup.sh`
   - 방화벽(`ufw`) 먼저 잠금 → Tailscale 로그인(예전 M.2가 있으면 같은 IP 유지, 없으면 새 IP) → SSH 켜기
   - Tailscale IP가 바뀌었으면 `vbt-web.service` 주소도 맞춰 재시작: `sudo systemctl restart vbt-web`
2. **키움 REST API 허용 IP:** `restore.sh` 끝에 찍힌 **새 서버 공인 IP**를 키움 Open API 관리 화면에 등록
   - 한투(KIS)는 IP 제한 없음 · LS증권은 계정 설정 확인 · 업비트(`cbot`)는 은퇴로 불필요
3. **M.2 마운트(`/mnt/old`):** 새 서버에 보조 M.2를 달았다면 `/etc/fstab`에 `nofail` 옵션으로 등록하고 `/mnt/old/data/minute` 쓰기 권한 확인
4. **git 설정:**
   ```bash
   git config --global user.name "탁원석"
   git config --global user.email kortws@gmail.com
   git config --global credential.helper store
   ```
5. **데이터 건강 점검:** `~/k-bot/stock_bot/venv/bin/python3 ~/k-bot/stock_bot/scripts/data_check.py`
   - 복구하는 사이 놓친 저녁 배치(`20:10 collect_daily_data.py` 등)가 있으면 1회 수동 실행
6. **관제 먼저 띄우고 잔고 대조 → 매매 봇 시작:**
   ```bash
   cd ~/k-bot/stock_bot
   ./bot.sh start dashboard && ./bot.sh start kiki && ./bot.sh start lina
   # 대시보드(:5000)에서 보유 종목·실제 계좌 잔고 눈으로 확인 후:
   ./bot.sh start
   ./bot.sh status
   ```
7. **마와리 노드 (필요 시 주 서버에서만 단독 실행):** `sudo deploy/mawari_up.sh`

---

## 3. 시나리오 B — 깨끗한 배포판(비밀키 0%) 만들기

운영 서버나 백업본에서 **`.env`·토큰·세션·개인 가계부(`daejang_life.db`)·실전 매매 DB·상태파일을 100% 도려낸 배포판**을 만듭니다.  
빌드 끝에서 **민감정보 누출 검증 게이트(Leak Guard)**가 자동 실행되어, 금지 파일이나 API 키 패턴이 1건이라도 잡히면 빌드를 즉시 중단합니다.

```bash
cd ~/k-bot/stock_bot

# 1) 현재 운영 시스템에서 코드 배포판(VBT 포함) 만들기 → ~/releases/yeongam9_release_<버전>_<날짜>.tar.gz
deploy/build_release.sh --from-live --include-vbt

# 2) 시장 공용 DB 씨앗(종목·일봉·날씨·수급)까지 포함한 배포판 만들기 (계좌·개인 DB는 여전히 0개!)
deploy/build_release.sh --from-live --include-vbt --with-market-data

# 3) 주 서버가 죽어 있어도, 기존 백업본에서 깨끗한 배포판 뽑아내기
deploy/build_release.sh \
  --from-backup ~/yeongam9_full_XXXX.tar.gz \
  --data-backup ~/yeongam9_data_XXXX.tar.gz \
  --include-vbt
```

### 배포판 설치 (새 서버 / 예비 서버)
```bash
sha256sum -c yeongam9_release_XXXX.tar.gz.sha256
tar -xzf yeongam9_release_XXXX.tar.gz
# 기본 설치 모드는 안전한 STANDBY (매매 봇 잠금 상태)
bash yeongam9_release_XXXX/INSTALL_RELEASE.sh --mode standby

# 비밀키 세팅 (배포판에는 deploy/env.example 템플릿만 들어 있음)
cp ~/k-bot/stock_bot/deploy/env.example ~/k-bot/stock_bot/.env
chmod 600 ~/k-bot/stock_bot/.env
nano ~/k-bot/stock_bot/.env
```

---

## 4. 시나리오 C — 듀얼 서버(Active / Standby) 구축 및 장애 전환

> **⚠️ 듀얼 운영 절대 철칙 (이중 매매·토큰 충돌 원천 차단):**  
> 주 서버(ACTIVE)와 예비 서버(STANDBY)에서 `sbot`·`daybot`·`lina`가 **절대 동시에 돌아가면 안 됩니다.**  
> 동시 실행 시 ① 같은 종목 2배 중복 주문 ② 키움 `8005` 토큰 상호 무효화 ③ 디스코드 봇 중복 응답 ④ Healthchecks 생존신고 오탐이 발생합니다.

### 역할 비교표

| 구분 | 주 서버 (ACTIVE) | 예비 서버 (STANDBY) |
|---|---|---|
| **잠금 파일** | `.standby_lock` 없음 | `~/k-bot/stock_bot/.standby_lock` 존재 |
| **매매·관제 봇** (`sbot`·`daybot`·`lina`·`kiki`·`sector`·`youtube-live`) | 정상 실행 + 워치독 ON | **전부 정지·비활성화** (`bot.sh start` 쳐도 자동 차단!) |
| **대시보드 (`:5000`) · VBT (`:5200`)** | 정상 실행 | **실행 가능** (읽기 확인 · VBT 연구소 분산 활용!) |
| **생존신고 (`heartbeat.sh`)** | 5분마다 Healthchecks.io 핑 | **자동 차단** (주 서버 장애 알림 방해 X) |
| **데이터 동기화** | 토요일 자동 백업 (`backup.sh`) | `failover.sh sync-from`으로 주 서버 백업을 주기적으로 끌어와 스테이징 |

### 1) 예비 서버 처음 세팅 (백업본으로 웜 스탠바이 구축)
```bash
# 방법 A: 백업본으로 데이터까지 맞춰서 예비 서버 세팅 (추천)
bash k-bot/stock_bot/deploy/restore.sh ~/yeongam9_full_XXXX.tar.gz \
  --data-archive ~/yeongam9_data_XXXX.tar.gz \
  --mode standby --primary 100.81.218.118

# 상태 확인
~/k-bot/stock_bot/deploy/failover.sh status

# 예비 서버에서 VBT 연구소(:5200) + 읽기용 대시보드(:5000)만 켜기
cd ~/k-bot/stock_bot && ./bot.sh start dashboard
sudo systemctl start vbt-web
```

### 2) 평시 백업 동기화 (예비 서버에서 실행)
주 서버의 최신 토요일 백업을 Tailscale SSH로 끌어와 예비 서버에 미리 반영해 둡니다(매매 봇 잠금은 그대로 유지).
```bash
# 예비 서버에서 수동 실행 (또는 예비 서버 crontab에 매주 토요일 05:00 등록)
~/k-bot/stock_bot/deploy/failover.sh sync-from free4tak@100.81.218.118 --include-data --apply-standby
```

### 3) 주 서버 장애 발생 시 → 예비 서버를 주 서버(ACTIVE)로 승격!
```bash
cd ~/k-bot/stock_bot

# 1단계: 현재 상태 확인
deploy/failover.sh status

# 2단계: ACTIVE 승격 (주 서버가 살아 있으면 Split-Brain 방지로 자동 거부됨!)
#        주 서버가 진짜 꺼진 걸 확인한 뒤 PROMOTE-ACTIVE 입력
deploy/failover.sh promote-active --primary 100.81.218.118

# 3단계: 공인 IP가 바뀌었다면 키움 REST API 허용 IP 등록!
#        (같은 집 공유기/회선이면 공인 IP가 같아 그대로 통과)

# 4단계: 관제 먼저 켜고 보유 종목 대조 후 매매 봇 가동
./bot.sh start dashboard && ./bot.sh start kiki && ./bot.sh start lina
# 대시보드(:5000)에서 실제 잔고·포지션 확인 뒤:
./bot.sh start
```

### 4) 주 서버 수리 후 원복 (예비 서버 강등)
예비 서버에서 먼저 `demote-standby`를 실행해 매매 봇을 완전히 내린 뒤, 최신 DB를 백업해 주 서버로 옮깁니다.
```bash
# 예비 서버에서 실행:
cd ~/k-bot/stock_bot
deploy/backup.sh ~/backups
deploy/failover.sh demote-standby --primary 100.81.218.118
```

---

## 5. 클라우드 암호화 백업 (`rclone` + 구글 드라이브) 재설정 안내

`~/.config/rclone/rclone.conf`는 보안상 백업 파일에 들어 있지 않습니다. 새 서버에서는 종이에 적어 둔 암호 2개로 다시 연결합니다.

1. `sudo apt-get install -y rclone`
2. `rclone config` 실행 → 구글 드라이브 원격 생성:
   - `n` → 이름 `gdrive` → 종류 `drive` → `client_id`·`client_secret` 엔터 → `scope` = **`drive.file`** → `auto config` = `y` (구글 로그인)
3. 암호화 원격 생성:
   - `n` → 이름 **`gcrypt`** → 종류 `crypt` → remote `gdrive:yeongam9_crypt`
   - `filename_encryption` = `standard`, `directory_name_encryption` = `true`
   - `password` = 종이에 적은 1번 암호 / `password2`(salt) = 2번 암호
4. 연결 확인:
   ```bash
   rclone lsf gcrypt:yeongam9
   rclone lsf gcrypt:yeongam9_data
   ```

---

## 6. 과거 복구 실전 교훈 (2026-11-09 & 2026-12-31 점검)

| 과거 이슈 | 원인 | 현재 조치 |
|---|---|---|
| 리나·봇 무한 재시작 (`yfinance`, `websocket-client` 누락) | 수동 설치 패키지 누락 | `requirements.txt` 고정 + `restore.sh` 자동 설치 |
| `youtube-live` 실패 | `ffmpeg` 미설치 | `restore.sh` apt 목록에 포함 |
| `다운로드/아라`·`다운로드/대장` 복구 누락 & `_다운로드_대장/*.db` 에러 | `backup.sh(12-22)` 변경이 `restore.sh(11-17)`에 미반영 | **`restore.sh(12-31)`에서 경로 분기 복원 + 자동 테스트(`test_deploy_kit.py`)로 고정** |
| VBT(`~/virtual_bt`) & M.2 분봉(`/mnt/old/data`) 미복원 | `backup_data.sh(12-31)` 신설 전 스크립트 | `restore.sh --data-archive`로 일괄 복원 + `vbt-web` Tailscale IP 자동 치환 |
| `crontab` 구버전(은퇴 코인 크론 포함) 덮어쓰기 | 정적 `deploy/crontab.txt`만 참조 | 백업본 `system/crontab.txt` 우선 복원 + STANDBY 모드 크론 차단 |

---

## 부록 — 연구·분봉 자료 백업 세부 (누리 12-31)
- **왜:** 전체 백업(`~/k-bot`)엔 `~/virtual_bt`와 M.2 `/mnt/old/data`가 없었음 → 분봉(1년만 남음)·LS 수급(750일) 등 **다시 못 받는 자료**
- **무엇:** `deploy/backup_data.sh` — `~/virtual_bt` 코드·문서(venv·data 원본 빼고) + 두 곳 DB의 sqlite 일관 사본(`db_snapshots/vbt_data`, `db_snapshots/m2_data`)
- **언제·어디:** 토요일 `backup.sh` 끝(7번)에 자동 · 로컬 `/mnt/old/home/free4tak/bk_bot/data` 최근 2개 · 구글 드라이브 `gcrypt:yeongam9_data` 최근 4개 · **USB SSD엔 안 넣음**(용량)
- **복구:** `rclone copy gcrypt:yeongam9_data/<파일> ~/` → `sha256sum -c` → `tar xzf` → `db_snapshots/vbt_data/*` → `~/virtual_bt/data/`, `db_snapshots/m2_data/*` → `/mnt/old/data/` (M.2 폴더는 `sudo mkdir -p /mnt/old/data && sudo chown free4tak: /mnt/old/data` 먼저) · VBT 코드는 tar 안 `virtual_bt/`
- 12-31 첫 회: DB 17개 1.7GB → 528MB

- ⚠️ **자료 백업(`yeongam9_data_*`)은 외장 SSD(SSD0)엔 없음** — 외장 SSD로 전체 복구한 뒤 자료는 M.2 `/mnt/old/home/free4tak/bk_bot/data` 또는 구글 드라이브 `gcrypt:yeongam9_data`에서 받기
