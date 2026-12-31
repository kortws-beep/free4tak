"""
재해 복구(restore.sh) · 배포판 빌드(build_release.sh) · 듀얼 서버 전환(failover.sh) ·
Standby 안전장치(bot.sh / heartbeat.sh) 자동 검증 테스트 (2026-12-31)
"""
import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _make_sqlite(path: str, table: str, value: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.execute(f"CREATE TABLE IF NOT EXISTS {table} (v TEXT)")
    con.execute(f"INSERT INTO {table} VALUES (?)", (value,))
    con.commit()
    con.close()


def _read_sqlite(path: str, table: str) -> list:
    con = sqlite3.connect(path)
    rows = [r[0] for r in con.execute(f"SELECT v FROM {table}").fetchall()]
    con.close()
    return rows


class TestDeployKitSyntax(unittest.TestCase):
    """배포·복구·듀얼 스크립트 전체 bash 문법 검증."""

    def test_bash_syntax_all(self):
        scripts = [
            "bot.sh",
            "deploy/restore.sh",
            "deploy/build_release.sh",
            "deploy/failover.sh",
            "deploy/heartbeat.sh",
            "deploy/backup.sh",
        ]
        for rel in scripts:
            full = os.path.join(REPO, rel)
            if not os.path.exists(full):
                continue
            res = subprocess.run(["bash", "-n", full], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"bash -n 실패 ({rel}): {res.stderr}")


class TestRestoreLatest(unittest.TestCase):
    """restore.sh 최신화 검증 — 다운로드/아라·대장, _다운로드_대장 DB, VBT+M.2 자료, STANDBY 모드."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="test_restore_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _build_fake_archives(self):
        src = os.path.join(self.tmp, "src_home")
        full_snap = os.path.join(self.tmp, "full_work", "yeongam9_full_2026-12-31_0317")
        os.makedirs(os.path.join(src, "k-bot", "stock_bot", "deploy"), exist_ok=True)
        os.makedirs(os.path.join(src, "다운로드", "아라"), exist_ok=True)
        os.makedirs(os.path.join(src, "다운로드", "대장", "생활"), exist_ok=True)
        os.makedirs(os.path.join(full_snap, "db_snapshots", "stock_bot"), exist_ok=True)
        os.makedirs(os.path.join(full_snap, "db_snapshots", "_다운로드_대장", "생활"), exist_ok=True)
        os.makedirs(os.path.join(full_snap, "system"), exist_ok=True)

        # 원본 파일(낡은 DB) vs 스냅샷 DB(최신 DB) 차이로 덮어쓰기 검증
        with open(os.path.join(src, "k-bot", "stock_bot", ".env"), "w") as f:
            f.write("KIS_CANO=DUMMY\n")
        with open(os.path.join(src, "다운로드", "아라", "00_협업판.md"), "w") as f:
            f.write("# 협업판 테스트\n")
        with open(os.path.join(src, "다운로드", "대장", "생활", "note.txt"), "w") as f:
            f.write("시골집 메모\n")
        _make_sqlite(os.path.join(src, "k-bot", "stock_bot", "master_trades.db"), "t", "old_val")
        _make_sqlite(os.path.join(full_snap, "db_snapshots", "stock_bot", "master_trades.db"), "t", "snap_val")
        _make_sqlite(os.path.join(src, "다운로드", "대장", "생활", "daejang_life.db"), "t", "old_life")
        _make_sqlite(os.path.join(full_snap, "db_snapshots", "_다운로드_대장", "생활", "daejang_life.db"), "t", "snap_life")
        with open(os.path.join(full_snap, "system", "crontab.txt"), "w") as f:
            f.write("# backup cron\n")

        full_tar = os.path.join(self.tmp, "yeongam9_full_2026-12-31_0317.tar.gz")
        with tarfile.open(full_tar, "w:gz") as tf:
            tf.add(os.path.join(src, "k-bot"), arcname="k-bot")
            tf.add(os.path.join(src, "다운로드", "아라"), arcname="다운로드/아라")
            tf.add(os.path.join(src, "다운로드", "대장"), arcname="다운로드/대장")
            tf.add(full_snap, arcname="yeongam9_full_2026-12-31_0317")

        # backup_data.sh 형식의 자료 아카이브
        vbt_src = os.path.join(src, "virtual_bt")
        os.makedirs(os.path.join(vbt_src, "vbt"), exist_ok=True)
        with open(os.path.join(vbt_src, "README.md"), "w") as f:
            f.write("# VBT\n")
        data_snap = os.path.join(self.tmp, "data_work", "yeongam9_data_2026-12-31_0330")
        _make_sqlite(os.path.join(data_snap, "db_snapshots", "vbt_data", "vbt_clean.db"), "bars", "2026-12-30")
        _make_sqlite(os.path.join(data_snap, "db_snapshots", "m2_data", "minute", "vbt_minute_5m.db"), "bars", "5m_ok")

        data_tar = os.path.join(self.tmp, "yeongam9_data_2026-12-31_0330.tar.gz")
        with tarfile.open(data_tar, "w:gz") as tf:
            tf.add(vbt_src, arcname="virtual_bt")
            tf.add(data_snap, arcname="yeongam9_data_2026-12-31_0330")

        return full_tar, data_tar

    def test_extract_full_and_data_standby(self):
        full_tar, data_tar = self._build_fake_archives()
        dst_home = os.path.join(self.tmp, "restored_home")
        dst_m2 = os.path.join(self.tmp, "restored_m2")

        res = subprocess.run(
            [
                "bash",
                os.path.join(REPO, "deploy", "restore.sh"),
                "--archive", full_tar,
                "--data-archive", data_tar,
                "--mode", "standby",
                "--primary", "100.81.218.118",
                "--home", dst_home,
                "--m2-dir", dst_m2,
                "--extract-only",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"restore.sh 실패:\n{res.stdout}\n{res.stderr}")

        # 1) 다운로드/아라 & 다운로드/대장 복원 확인
        self.assertTrue(os.path.isfile(os.path.join(dst_home, "다운로드", "아라", "00_협업판.md")))
        self.assertTrue(os.path.isfile(os.path.join(dst_home, "다운로드", "대장", "생활", "note.txt")))

        # 2) DB 일관사본 정밀 덮어쓰기 (_다운로드_대장 분기 포함!)
        self.assertEqual(
            _read_sqlite(os.path.join(dst_home, "k-bot", "stock_bot", "master_trades.db"), "t"),
            ["snap_val"],
        )
        self.assertEqual(
            _read_sqlite(os.path.join(dst_home, "다운로드", "대장", "생활", "daejang_life.db"), "t"),
            ["snap_life"],
        )
        # 엉뚱한 경로($KBOT/_다운로드_대장)에 복사되지 않았는지 확인
        self.assertFalse(os.path.exists(os.path.join(dst_home, "k-bot", "_다운로드_대장")))

        # 3) VBT + M.2 분봉 복원 확인
        self.assertTrue(os.path.isfile(os.path.join(dst_home, "virtual_bt", "README.md")))
        self.assertEqual(
            _read_sqlite(os.path.join(dst_home, "virtual_bt", "data", "vbt_clean.db"), "bars"),
            ["2026-12-30"],
        )
        self.assertEqual(
            _read_sqlite(os.path.join(dst_m2, "minute", "vbt_minute_5m.db"), "bars"),
            ["5m_ok"],
        )

        # 4) .env 권한 600 및 .standby_lock 생성 확인
        env_mode = oct(os.stat(os.path.join(dst_home, "k-bot", "stock_bot", ".env")).st_mode & 0o777)
        self.assertEqual(env_mode, "0o600")
        lock_path = os.path.join(dst_home, "k-bot", "stock_bot", ".standby_lock")
        self.assertTrue(os.path.isfile(lock_path))
        with open(lock_path, encoding="utf-8") as f:
            self.assertIn("PRIMARY=100.81.218.118", f.read())


class TestBuildReleaseLeakGuard(unittest.TestCase):
    """build_release.sh 배포판 빌드 — 비밀키·개인 DB 0건 보장 & 누출 게이트 검증."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="test_release_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_fake_live_bot(self, inject_secret_in_code: bool = False) -> str:
        bot = os.path.join(self.tmp, "fake_bot")
        os.makedirs(os.path.join(bot, "deploy"), exist_ok=True)
        os.makedirs(os.path.join(bot, "core"), exist_ok=True)
        os.makedirs(os.path.join(bot, "logs"), exist_ok=True)

        # 정상 코드 + env.example
        shutil.copy2(os.path.join(REPO, "deploy", "env.example"), os.path.join(bot, "deploy", "env.example"))
        with open(os.path.join(bot, "requirements.txt"), "w") as f:
            f.write("Flask==3.1.3\n")
        with open(os.path.join(bot, "core", "sample.py"), "w") as f:
            if inject_secret_in_code:
                # 테스트용 가짜 패턴 문자열 (실제 키 아님)
                f.write("KEY = 'sk-ant-api" + "0" * 30 + "'\n")
            else:
                f.write("X = 1\n")

        # 배포판에 절대 들어가면 안 되는 민감파일·개인 DB·상태파일
        with open(os.path.join(bot, ".env"), "w") as f:
            f.write("ANTHROPIC_API_KEY=dummy\n")
        with open(os.path.join(bot, "sbot_state.json"), "w") as f:
            f.write("{}\n")
        with open(os.path.join(bot, "guest_ips.txt"), "w") as f:
            f.write("1.2.3.4\n")
        with open(os.path.join(bot, "telethon.session"), "w") as f:
            f.write("secret\n")
        _make_sqlite(os.path.join(bot, "master_trades.db"), "t", "private_trade")
        _make_sqlite(os.path.join(bot, "kr_theme_finance.db"), "t", "public_market")
        return bot

    def test_build_release_clean_and_market_seed(self):
        bot = self._make_fake_live_bot(inject_secret_in_code=False)
        out_dir = os.path.join(self.tmp, "out")
        res = subprocess.run(
            [
                "bash",
                os.path.join(REPO, "deploy", "build_release.sh"),
                "--from-live",
                "--stock-bot", bot,
                "--out-dir", out_dir,
                "--version", "vtest",
                "--with-market-data",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"build_release.sh 실패:\n{res.stdout}\n{res.stderr}")

        tars = [f for f in os.listdir(out_dir) if f.endswith(".tar.gz")]
        self.assertEqual(len(tars), 1)
        tar_path = os.path.join(out_dir, tars[0])

        # sha256 검증
        chk = subprocess.run(["sha256sum", "-c", tars[0] + ".sha256"], cwd=out_dir, capture_output=True, text=True)
        self.assertEqual(chk.returncode, 0, chk.stderr)

        with tarfile.open(tar_path, "r:gz") as tf:
            names = tf.getnames()
            joined = "\n".join(names)
            # 포함되어야 할 것
            self.assertIn("stock_bot/core/sample.py", joined)
            self.assertIn("stock_bot/deploy/env.example", joined)
            self.assertIn("INSTALL_RELEASE.sh", joined)
            self.assertIn("RELEASE_MANIFEST.json", joined)
            self.assertIn("market_seed/stock_bot/kr_theme_finance.db", joined)
            # 절대 포함되면 안 되는 것
            for bad in [".env", "sbot_state.json", "guest_ips.txt", "telethon.session", "master_trades.db"]:
                self.assertNotIn(bad, joined, f"민감파일 유출 감지: {bad}")

            # manifest JSON 검증
            m_member = next(m for m in tf.getmembers() if m.name.endswith("RELEASE_MANIFEST.json"))
            manifest = json.loads(tf.extractfile(m_member).read().decode("utf-8"))
            self.assertFalse(manifest["secrets_included"])
            self.assertEqual(manifest["market_seed_dbs"], 1)

    def test_leak_guard_blocks_hardcoded_secret(self):
        bot = self._make_fake_live_bot(inject_secret_in_code=True)
        out_dir = os.path.join(self.tmp, "out_bad")
        res = subprocess.run(
            [
                "bash",
                os.path.join(REPO, "deploy", "build_release.sh"),
                "--from-live",
                "--stock-bot", bot,
                "--out-dir", out_dir,
                "--version", "vbad",
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(res.returncode, 0, "하드코딩된 API 키 패턴을 누출 게이트가 막아야 합니다!")
        self.assertIn("민감정보 누출 검증 실패", res.stdout + res.stderr)
        # 실패 시 tar.gz가 남아 있지 않아야 함
        self.assertEqual([f for f in os.listdir(out_dir) if f.endswith(".tar.gz")], [])

    def test_build_release_from_backup_with_vbt(self):
        # 백업본(full + data)에서 VBT 포함 깨끗한 배포판 생성 검증
        full_src = os.path.join(self.tmp, "bk_src")
        bot = os.path.join(full_src, "k-bot", "stock_bot")
        os.makedirs(os.path.join(bot, "deploy"), exist_ok=True)
        os.makedirs(os.path.join(bot, "bots"), exist_ok=True)
        shutil.copy2(os.path.join(REPO, "deploy", "env.example"), os.path.join(bot, "deploy", "env.example"))
        with open(os.path.join(bot, "bots", "dummy.py"), "w") as f:
            f.write("OK = True\n")
        with open(os.path.join(bot, ".env"), "w") as f:
            f.write("LS_APPSECRET=should_not_leak\n")
        full_tar = os.path.join(self.tmp, "yeongam9_full_test.tar.gz")
        with tarfile.open(full_tar, "w:gz") as tf:
            tf.add(os.path.join(full_src, "k-bot"), arcname="k-bot")

        vbt = os.path.join(full_src, "virtual_bt")
        os.makedirs(os.path.join(vbt, "vbt"), exist_ok=True)
        with open(os.path.join(vbt, "vbt", "mod.py"), "w") as f:
            f.write("VBT = 1\n")
        data_tar = os.path.join(self.tmp, "yeongam9_data_test.tar.gz")
        with tarfile.open(data_tar, "w:gz") as tf:
            tf.add(vbt, arcname="virtual_bt")

        out_dir = os.path.join(self.tmp, "out_from_bk")
        res = subprocess.run(
            [
                "bash",
                os.path.join(REPO, "deploy", "build_release.sh"),
                "--from-backup", full_tar,
                "--data-backup", data_tar,
                "--include-vbt",
                "--out-dir", out_dir,
                "--version", "vbk",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"백업 기반 빌드 실패:\n{res.stdout}\n{res.stderr}")
        tars = [f for f in os.listdir(out_dir) if f.endswith(".tar.gz")]
        self.assertEqual(len(tars), 1)
        with tarfile.open(os.path.join(out_dir, tars[0]), "r:gz") as tf:
            joined = "\n".join(tf.getnames())
            self.assertIn("stock_bot/bots/dummy.py", joined)
            self.assertIn("virtual_bt/vbt/mod.py", joined)
            self.assertNotIn(".env", joined)
            # 동봉된 INSTALL_RELEASE.sh 구문 검증
            inst_m = next(m for m in tf.getmembers() if m.name.endswith("INSTALL_RELEASE.sh"))
            inst_path = os.path.join(self.tmp, "INSTALL_RELEASE.sh")
            with open(inst_path, "wb") as out_f:
                out_f.write(tf.extractfile(inst_m).read())
            chk = subprocess.run(["bash", "-n", inst_path], capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stderr)


class TestStandbyGuardAndFailover(unittest.TestCase):
    """Standby 잠금 시 bot.sh · heartbeat.sh · failover.sh 이중 매매 차단 검증."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="test_standby_")
        os.makedirs(os.path.join(self.tmp, "deploy"), exist_ok=True)
        shutil.copy2(os.path.join(REPO, "bot.sh"), os.path.join(self.tmp, "bot.sh"))
        shutil.copy2(os.path.join(REPO, "deploy", "heartbeat.sh"), os.path.join(self.tmp, "deploy", "heartbeat.sh"))
        shutil.copy2(os.path.join(REPO, "deploy", "failover.sh"), os.path.join(self.tmp, "deploy", "failover.sh"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_bot_sh_blocks_trading_in_standby(self):
        with open(os.path.join(self.tmp, ".standby_lock"), "w") as f:
            f.write("MODE=standby\nPRIMARY=127.0.0.1\n")

        for args in [["start"], ["start", "sbot"], ["start", "daybot"], ["restart", "lina"], ["enable"], ["watchdog", "start"]]:
            res = subprocess.run(["bash", os.path.join(self.tmp, "bot.sh"), *args], capture_output=True, text=True)
            self.assertEqual(res.returncode, 2, f"STANDBY에서 {' '.join(args)} 가 차단(exit 2)돼야 함: {res.stdout}")
            self.assertIn("STANDBY", res.stdout)

    def test_heartbeat_skips_in_standby(self):
        with open(os.path.join(self.tmp, ".standby_lock"), "w") as f:
            f.write("MODE=standby\n")
        # .env에 가짜 URL이 있어도 .standby_lock 때문에 curl 없이 즉시 종료(0)
        with open(os.path.join(self.tmp, ".env"), "w") as f:
            f.write("HC_PING_URL=http://127.0.0.1:9/should-not-call\n")
        res = subprocess.run(["bash", os.path.join(self.tmp, "deploy", "heartbeat.sh")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0)

    def test_failover_split_brain_and_sync_guard(self):
        failover = os.path.join(self.tmp, "deploy", "failover.sh")
        # 1) ACTIVE 상태(.standby_lock 없음)에서는 sync-from 거부
        res = subprocess.run(["bash", failover, "sync-from", "user@127.0.0.1", "--bot-dir", self.tmp, "--dry-run"],
                             capture_output=True, text=True)
        self.assertEqual(res.returncode, 2)
        self.assertIn("STANDBY", res.stdout)

        # 2) STANDBY + 주 서버(127.0.0.1) 살아 있으면 promote-active 거부 (Split-Brain 방지!)
        with open(os.path.join(self.tmp, ".standby_lock"), "w") as f:
            f.write("MODE=standby\nPRIMARY=127.0.0.1\n")
        with open(os.path.join(self.tmp, ".env"), "w") as f:
            f.write("KIS_CANO=TEST\n")
        res2 = subprocess.run(["bash", failover, "promote-active", "--bot-dir", self.tmp, "--dry-run"],
                              capture_output=True, text=True)
        self.assertEqual(res2.returncode, 2, f"살아있는 주 서버 앞에서 승격이 막혀야 함: {res2.stdout}")
        self.assertIn("아직 응답하고 있습니다", res2.stdout)

    def test_set_standby_confirm_before_any_stop(self):
        """★ 12-31 누리: set-standby는 --bot-dir과 상관없이 진짜 서비스를 끄므로 '실행하는' 시험은 금지 —
        코드 순서만 본다: SET-STANDBY 입력 확인이 systemctl stop·crontab -r 보다 앞에 있어야 함."""
        src = open(os.path.join(REPO, "deploy", "failover.sh"), encoding="utf-8").read()
        body = src[src.index("cmd_set_standby() {"):src.index("cmd_promote_active() {")]
        i_confirm = body.index('"$confirm" != "SET-STANDBY"')
        self.assertLess(i_confirm, body.index("systemctl stop"))
        self.assertLess(i_confirm, body.index("crontab -r"))
        self.assertIn('ASSUME_YES', body)

    def test_gitignore_has_standby_lock(self):
        self.assertIn(".standby_lock", open(os.path.join(REPO, ".gitignore"), encoding="utf-8").read())


if __name__ == "__main__":
    unittest.main()
