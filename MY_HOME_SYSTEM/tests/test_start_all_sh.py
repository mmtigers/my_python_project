# MY_HOME_SYSTEM/tests/test_start_all_sh.py
"""
start_all.sh (サーバー再起動運用スクリプト) の静的な内容検証。

bashスクリプトを実際に実行するテストインフラ(bats等)は本リポジトリに
無いため、H-9の回帰防止として「pkillの対象パターンが実ファイル名と
一致していること」「存在しないファイルへの言及が無いこと」「force kill
(-9)がwait(段階化)より後に置かれ、全対象に適用されること」を
テキストベースで検証する。
"""
import os
import re

START_ALL_SH_PATH = os.path.join(os.path.dirname(__file__), "..", "start_all.sh")


def _read_script() -> str:
    with open(START_ALL_SH_PATH, "r", encoding="utf-8") as f:
        return f.read()


def _cleanup_targets() -> list:
    """CLEANUP_TARGETS=(...) 配列の要素(実際にpkill/pgrepへ渡されるパターン)を抽出する"""
    script = _read_script()
    # 配列要素(正規表現)自体に括弧を含みうるため、行頭の ")" までを配列本体とみなす
    m = re.search(r"CLEANUP_TARGETS=\((.*?)\n\)", script, flags=re.DOTALL)
    assert m, "CLEANUP_TARGETS配列が見つかりません"
    return re.findall(r'"([^"]+)"', m.group(1))


class TestStartAllShCleanupTargets:
    def test_targets_actual_scheduler_boot_filename_not_bare_scheduler(self):
        """H-9: 実体は scheduler_boot.py であり、旧 'scheduler.py' という
        パターンはマッチしないため、pkillの対象は scheduler_boot.py であること。"""
        targets = _cleanup_targets()
        assert "scheduler_boot.py" in targets
        assert "scheduler.py" not in targets

    def test_no_reference_to_nonexistent_bluetooth_monitor(self):
        """H-9: リポジトリに存在しない bluetooth_monitor.py が
        pkill/pgrepの対象に含まれていないこと。"""
        targets = _cleanup_targets()
        assert "bluetooth_monitor.py" not in targets

    def test_force_kill_is_staged_after_a_wait_loop(self):
        """H-9: pkill -9 (SIGKILL)は、TERM送信後の待機ループより後に置かれ、
        いきなり強制終了しない段階的な構成になっていること。"""
        script = _read_script()
        wait_loop_idx = script.index("Waiting for shutdown")
        force_kill_idx = script.index("pkill -9")
        assert wait_loop_idx < force_kill_idx

    def test_all_cleanup_targets_are_force_killed_not_only_unified_server(self):
        """H-9: unified_serverだけでなく、scheduler_boot/camera_monitorも
        生き残っていれば強制終了(-9)の対象になること(孤児化の再発防止)。
        force-kill段階も同じ CLEANUP_TARGETS 配列をループする実装になっているため、
        force-killセクション内で配列がループされていることを確認する。"""
        script = _read_script()
        force_kill_section = script[script.index("pkill -9"):]
        assert "for target in \"${CLEANUP_TARGETS[@]}\"" in script[: script.index("pkill -9")]
        assert 'pkill -9 -f "$target"' in force_kill_section

    def test_cleanup_targets_cover_all_four_known_processes(self):
        targets = _cleanup_targets()
        # #360: scheduler 配下の監視スクリプトと HLS 用 ffmpeg も停止対象に含める
        # #829: streamlit(Streamlit版ダッシュボード)は廃止したため停止対象から除いた
        assert set(targets) == {
            "unified_server.py",
            "camera_monitor.py",
            "scheduler_boot.py",
            # Issue #738 (AUDIT-008): routine_deadline_job.py を TASKS に追加したため停止対象にも追加
            # 気温の取得(weather_monitor.py)を TASKS に追加したため停止対象にも追加
            # #1116: 駐車場の在否判定(parking_occupancy_monitor.py)を TASKS に追加したため停止対象にも追加
            (
                "python.*monitors/(switchbot_power_monitor|nature_remo_monitor|switchbot_hub_monitor"
                "|server_watchdog|tv_lock_monitor|memory_monitor|nas_monitor|routine_deadline_job"
                # わが家の研究所: 先週の研究速報を作る lab_weekly_report_job.py を TASKS に追加したため停止対象にも追加
                "|weather_monitor|parking_occupancy_monitor|dashboard_push_monitor|lab_weekly_report_job)\\.py"
            ),
            "ffmpeg.*hls_streams",
        }

    def test_monitors_pattern_only_matches_scheduler_children(self):
        """監視スクリプトの停止パターンは scheduler_boot.TASKS が起動するものだけに一致し、
        systemd(network_logger.service)や cron(health_watch/daily_timelapse_job/log_analyzer)
        で独立に動くスクリプトを巻き添えで SIGTERM しないこと。"""
        import re
        import scheduler_boot

        pattern = next(t for t in _cleanup_targets() if t.startswith("python.*monitors/"))
        regex = re.compile(pattern)
        for task in scheduler_boot.TASKS:
            cmdline = f"/home/masahiro/develop/MY_HOME_SYSTEM/.venv/bin/python3 {task['script']}"
            assert regex.search(cmdline), f"scheduler child not covered: {task['script']}"
        for independent in ("network_logger", "health_watch", "daily_timelapse_job", "log_analyzer", "smart_timelapse_generator", "camera_monitor"):
            cmdline = f"/home/masahiro/develop/MY_HOME_SYSTEM/.venv/bin/python3 monitors/{independent}.py"
            assert not regex.search(cmdline), f"independent process would be killed: {independent}"


class TestStartAllShBackgroundProcessesSurviveLogout:
    """M-8-4の一部: バックグラウンド起動('&'のみ)がSSHログアウト時にシェルから
    SIGHUPを受けて終了してしまう余地があった問題。nohupでSIGHUPを無視し、
    disownでシェルのジョブ管理からも外していることを検証する。"""

    def _background_launch_lines(self) -> list:
        script = _read_script()
        return [line for line in script.splitlines() if line.rstrip().endswith("&")]

    def test_background_launches_use_nohup(self):
        launch_lines = self._background_launch_lines()
        assert launch_lines, "バックグラウンド起動('&')の行が見つかりません"
        for line in launch_lines:
            assert "nohup" in line, (
                f"バックグラウンド起動にnohupが付いておらず、SSHログアウトで"
                f"SIGHUP終了する余地がある: {line!r}"
            )

    def test_background_launches_are_disowned(self):
        script = _read_script()
        launch_lines = self._background_launch_lines()
        lines = script.splitlines()
        for line in launch_lines:
            idx = lines.index(line)
            following = "\n".join(lines[idx + 1: idx + 3])
            assert "disown" in following, (
                f"バックグラウンド起動の直後にdisownが無く、シェルのジョブ管理から"
                f"外れていない: {line!r}"
            )


class TestStartAllShPythonDependencyFreshnessCheck:
    """Issue #483: requirements.txt 変更後に実機の .venv が追従しないと
    ImportError で起動失敗しうる問題への対応(family-quest の deploy.sh
    --if-stale と同じ、ハッシュ比較による冪等チェック)を検証する。"""

    def test_dependency_freshness_check_runs_between_nas_mount_and_frontend_build(self):
        script = _read_script()
        nas_phase_idx = script.index("Check NAS Mount")
        dependency_phase_idx = script.index("Check Python dependencies freshness")
        frontend_phase_idx = script.index("Ensure family-quest dist is fresh")
        assert nas_phase_idx < dependency_phase_idx < frontend_phase_idx

    def test_hash_file_is_stored_under_venv_directory(self):
        script = _read_script()
        m = re.search(r'REQ_HASH_FILE="([^"]+)"', script)
        assert m, "REQ_HASH_FILE の定義が見つかりません"
        assert m.group(1).startswith(".venv/"), (
            ".venv/ は gitignore 済みのため、ハッシュファイルもここに置き "
            "副作用を出さないこと"
        )

    def test_pip_install_uses_python_exec(self):
        script = _read_script()
        assert '"$PYTHON_EXEC" -m pip install -r "$req"' in script

    def test_freshness_check_installs_only_the_single_lock(self):
        """Issue #736 (AUDIT-006) / #1090: deploy/cron/crontab は DDD のスクリプトも
        MY_HOME_SYSTEM/.venv の python で実行する。#736 では DDD/requirements.txt も
        この venv へ追加 install していたが、DDD 側の制約(curl_cffi → certifi/cffi の下限)が
        lock と矛盾して起動のたびに往復インストールが起きた(#1090)。DDD の依存は
        requirements.in に統合したので、install するのは lock 1つだけであること。"""
        script = _read_script()
        m = re.search(r"REQ_FILES=\(([^)]*)\)", script)
        assert m, "REQ_FILES の定義が見つかりません"
        assert m.group(1).strip() == '"requirements.txt"'

    def test_ddd_runtime_deps_are_declared_in_the_single_lock(self):
        """DDD の実行時依存が、鮮度チェックの対象である lock(と元の requirements.in)に
        含まれていること(この2つが揃って初めて venv の再現性が成立する)。
        DDD/requirements.txt が復活すると再び同じ venv へ矛盾する制約が入るので、無いことも固定する。"""
        base = os.path.join(os.path.dirname(__file__), "..")
        for name in ("requirements.in", "requirements.txt"):
            with open(os.path.join(base, name), "r", encoding="utf-8") as f:
                content = f.read().lower().replace("_", "-")
            assert "yt-dlp" in content, name
            assert "curl-cffi" in content, name
        assert not os.path.exists(os.path.join(base, "..", "DDD", "requirements.txt"))

    def test_hash_is_recorded_only_when_every_requirements_file_installs(self):
        """片方だけ成功した状態を「追従済み」として記録しないこと
        (記録してしまうと次回以降リトライされず、欠けた依存が永続する)。"""
        script = _read_script()
        section_start = script.index("Check Python dependencies freshness")
        section_end = script.index("Ensure family-quest dist is fresh")
        section = script[section_start:section_end]
        assert "install_ok=false" in section
        assert 'if [ "$install_ok" = true ]; then' in section
        hash_write_idx = section.index('echo "$current_req" > "$REQ_HASH_FILE"')
        guard_idx = section.index('if [ "$install_ok" = true ]; then')
        assert guard_idx < hash_write_idx, "ハッシュ記録がガードの外にある"

    def test_pip_install_failure_does_not_abort_startup(self):
        """pip install失敗時は警告を出すのみで、スクリプトの実行(サーバー起動)を
        continueすること(旧依存で動かす方が起動失敗より優先される)。"""
        script = _read_script()
        section_start = script.index("Check Python dependencies freshness")
        section_end = script.index("Ensure family-quest dist is fresh")
        section = script[section_start:section_end]
        assert "pip install failed" in section
        assert "exit" not in section


class TestStartAllShGitHooksRegistration:
    """Phase 1.6: post-merge フック(deploy/git-hooks/)の core.hooksPath 登録。

    以前は .git/hooks/post-merge にローカル設置していて git 管理外だったため、
    clone し直すたびに手で再設置が必要だった。リポジトリ管理のフックディレクトリを
    start_all.sh が冪等に登録すること、およびフック本体が実行可能な状態で
    コミットされていることを検証する。
    """

    REPO_ROOT = os.path.join(os.path.dirname(__file__), "..", "..")

    def test_registers_repo_managed_hooks_dir_as_core_hookspath(self):
        script = _read_script()
        assert 'HOOKS_DIR="$DEVELOP_ROOT/deploy/git-hooks"' in script
        assert 'git -C "$DEVELOP_ROOT" config core.hooksPath "$HOOKS_DIR"' in script

    def test_registration_is_idempotent_and_never_aborts_startup(self):
        """既に登録済みなら再設定せず、失敗しても警告のみでサーバー起動へ進むこと。"""
        script = _read_script()
        assert 'config --get core.hooksPath)" != "$HOOKS_DIR"' in script
        phase = script[script.index("Register git hooks"): script.index("Ensure family-quest dist is fresh")]
        assert "exit" not in phase, "フック登録の失敗でサーバー起動を止めてはいけない"

    def test_registration_runs_before_frontend_freshness_check(self):
        script = _read_script()
        assert script.index("Register git hooks") < script.index("Ensure family-quest dist is fresh")

    def test_post_merge_hook_exists_and_is_executable(self):
        hook = os.path.join(self.REPO_ROOT, "deploy", "git-hooks", "post-merge")
        assert os.path.isfile(hook), "deploy/git-hooks/post-merge がリポジトリに無い"
        assert os.access(hook, os.X_OK), "post-merge に実行権限が無い(chmod +x してコミットすること)"
        with open(hook, "r", encoding="utf-8") as f:
            content = f.read()
        assert content.startswith("#!"), "shebang が無い"
        assert "deploy.sh" in content and "--if-stale" in content


class TestStartAllShPrepareMode:
    """Issue #646: systemd(home_system.service, Type=simple)の ExecStartPre から呼ばれる
    `--prepare` モード。Phase 0〜3(前処理)だけを行い、サーバー本体(unified_server.py)は
    起動しない(systemd の ExecStart が起動する)。

    #829: ダッシュボードはStreamlit版(別プロセス・別ユニット home_dashboard.service)を
    廃止し、unified_server.py 自身が配信するようになったため、この経路での
    個別の起動・掃除は無くなった。"""

    def test_prepare_flag_is_recognized(self):
        script = _read_script()
        assert 'if [ "${1:-}" = "--prepare" ]; then' in script
        assert "PREPARE_ONLY=true" in script

    def test_prepare_mode_exits_after_phase3_before_server_launch(self):
        """--prepare の exit 0 は Phase 3(Webhook修正)の後、Phase 4(サーバー起動)の前にあること。"""
        script = _read_script()
        webhook_idx = script.index("switchbot_webhook_fix.py")
        prepare_exit_idx = script.index("Preparation finished (--prepare)")
        server_launch_idx = script.index("Start Home System Server")
        assert webhook_idx < prepare_exit_idx < server_launch_idx
        exit_block = script[prepare_exit_idx: server_launch_idx]
        assert "exit 0" in exit_block

    def test_systemd_unit_uses_prepare_mode_and_restarts_on_failure(self):
        """home_system.service は --prepare を ExecStartPre に、unified_server.py を ExecStart に置き、
        Type=simple + Restart=on-failure で自動復旧すること(oneshot + nohup/disown からの移行)。"""
        unit_path = os.path.join(os.path.dirname(__file__), "..", "deploy", "systemd", "home_system.service")
        with open(unit_path, "r", encoding="utf-8") as f:
            unit = [line.strip() for line in f if line.strip() and not line.lstrip().startswith("#")]
        assert "Type=simple" in unit
        assert "Restart=on-failure" in unit
        assert any(line.startswith("ExecStartPre=") and line.endswith("start_all.sh --prepare") for line in unit)
        assert any(line.startswith("ExecStart=") and line.endswith("unified_server.py") for line in unit)
        assert not any(line.startswith("RemainAfterExit") for line in unit)

    def test_no_separate_dashboard_systemd_unit_remains(self):
        """#829: ダッシュボードはunified_server.py自身が配信するため、
        Streamlit版の専用ユニット(home_dashboard.service)は撤去済みであること。"""
        unit_path = os.path.join(os.path.dirname(__file__), "..", "deploy", "systemd", "home_dashboard.service")
        assert not os.path.isfile(unit_path), "home_dashboard.service が復活している"


class TestStartAllShQuestMasterSyncFreshnessCheck:
    """Issue #700: quest_data.py の編集がDBへ反映されず、退役済みクエストが
    quest_master に残って二重報酬になっていた事故への恒久対策。サーバー起動前に
    `sync_strict.py --if-stale`(差分があるときだけ同期する冪等モード)を通し、
    git pull 以外の経路で更新された場合の同期漏れをここで回収する。"""

    REPO_ROOT = os.path.join(os.path.dirname(__file__), "..", "..")

    def _sync_phase(self) -> str:
        script = _read_script()
        start = script.index("Ensure quest master data is in sync")
        end = script.index("Phase 3")
        return script[start:end]

    def test_sync_runs_after_frontend_build_and_before_webhook_phase(self):
        script = _read_script()
        assert (
            script.index("Ensure family-quest dist is fresh")
            < script.index("Ensure quest master data is in sync")
            < script.index("switchbot_webhook_fix.py")
        )

    def test_sync_uses_the_idempotent_if_stale_mode(self):
        """毎起動で DELETE を含む破壊的同期が走らないよう、必ず --if-stale で呼ぶこと。"""
        phase = self._sync_phase()
        assert "sync_strict.py --if-stale" in phase
        assert "$PYTHON_EXEC sync_strict.py" in phase

    def test_sync_failure_does_not_abort_startup(self):
        phase = self._sync_phase()
        assert "exit" not in phase, "マスタ同期の失敗でサーバー起動を止めてはいけない"
        assert "quest master sync failed" in phase

    def test_post_merge_hook_also_runs_the_master_sync(self):
        """git pull 経路(post-merge)でも同じ冪等コマンドを呼ぶこと。"""
        hook = os.path.join(self.REPO_ROOT, "deploy", "git-hooks", "post-merge")
        with open(hook, "r", encoding="utf-8") as f:
            content = f.read()
        assert "sync_strict.py --if-stale" in content
        assert "exit 1" not in content, "フックの失敗で git pull を失敗させてはいけない"

    def test_post_merge_hook_prefers_the_project_venv_python(self):
        """実機の依存は .venv にしか入っていないため、あればそれを使うこと。"""
        hook = os.path.join(self.REPO_ROOT, "deploy", "git-hooks", "post-merge")
        with open(hook, "r", encoding="utf-8") as f:
            content = f.read()
        assert '.venv/bin/python3' in content
        assert 'python_exec="python3"' in content


class TestFamilyQuestDeployShNpmCiFreshnessCheck:
    """Issue #757 (AUDIT-028): deploy.sh が毎回 npm ci するのをやめる。

    npm ci は仕様上 node_modules を**削除してから**入れ直すため、ネットワークが
    無いときに実行すると「node_modules を失ったままビルド不能」になる。旧 dist/ は
    アトミック差し替え(#650)で無傷なので配信は継続するが、ネットワークが回復する
    まで新しいフロントを一切デプロイできない。package-lock.json のハッシュが
    変わっていなければ npm ci をスキップする(#489 の「lockfile を厳密に守る」意図は
    lockfile 変更時に npm ci する限り損なわれない)。
    """

    DEPLOY_SH = os.path.join(os.path.dirname(__file__), "..", "..", "family-quest", "deploy.sh")

    def _read(self) -> str:
        with open(self.DEPLOY_SH, "r", encoding="utf-8") as f:
            return f.read()

    def test_npm_ci_is_guarded_by_a_lockfile_hash_check(self):
        script = self._read()
        m = re.search(r'LOCK_HASH_FILE="([^"]+)"', script)
        assert m, "LOCK_HASH_FILE の定義が見つかりません"
        assert m.group(1).startswith("node_modules/"), (
            "ハッシュファイルは node_modules 内に置くこと"
            "(npm ci が node_modules ごと消すため、整合が自動的に保たれる。"
            "gitignore 済みでもある)"
        )
        assert '[[ ! -d node_modules || "$current_lock" != "$recorded_lock" ]]' in script

    def test_npm_ci_still_uses_the_lockfile_strictly(self):
        """#489 の意図(npm install へ戻さない)が維持されていること。"""
        script = self._read()
        assert "npm ci --no-audit --no-fund" in script
        # コメント中の「npm installだと〜」という経緯の記述は除いて、実行行だけを見る
        code_lines = [ln for ln in script.splitlines() if not ln.lstrip().startswith("#")]
        assert not any("npm install" in ln for ln in code_lines), (
            "npm install へ戻すと package.json の範囲指定を再解決して lockfile を"
            "書き換えてしまう(Issue #489)"
        )

    def test_hash_is_recorded_only_after_a_successful_npm_ci(self):
        """npm ci は node_modules を作り直すため、ハッシュ記録はその後でなければ消える。"""
        script = self._read()
        ci_idx = script.index("npm ci --no-audit --no-fund")
        record_idx = script.index('echo "$current_lock" > "$LOCK_HASH_FILE"')
        assert ci_idx < record_idx

    def test_skip_path_reports_what_it_did(self):
        """スキップしたことがログから分かること(ビルド漏れの誤診断を避ける)。"""
        script = self._read()
        assert "npm ci をスキップします" in script
