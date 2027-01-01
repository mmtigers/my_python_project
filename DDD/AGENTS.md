# DDD 作業するAI向けの指示書

このフォルダを触るときに、ルートの [AGENTS.md](../AGENTS.md) と合わせて読む。どのAIでも同じ。

## コマンド

`DDD/` から実行する。DDD は専用の venv・requirements を持たず、実機と同じく `MY_HOME_SYSTEM/.venv` を共用する（DDD の直接依存 `yt-dlp`・`curl_cffi` も `MY_HOME_SYSTEM/requirements.in` に統合し、1つの lock で解決している。Issue #1090。以前は `DDD/requirements.txt` を同じ venv へ後から入れており、lock と矛盾する制約で起動のたびに往復インストールが起きていた）。`MY_HOME_SYSTEM/requirements.txt` を入れた環境でスクリプトを直接呼び出す（例: `python batch_download_discord.py`）。DDD の依存を追加・変更するときも `requirements.in` を編集して pip-compile する。テストは `python -m pytest -v --cov=. --cov-fail-under=74`（`DDD/.coveragerc` がテスト自身と `conftest.py` を集計から外す。Issue #665）。Ruff/Bandit はMY_HOME_SYSTEMと同様の方式（[docs/ci.md](../docs/ci.md) 参照）で、このディレクトリを対象に実行される。

## 構成と MY_HOME_SYSTEM への依存

NASマウントを共有している（ただし `nas_monitor.py` はNASの死活・容量を監視して通知するだけで、DDDのバッチを止める・絞る機構は実装されていない。DDD側は `batch_download_discord.py` の `check_disk_space` で自前に空き容量を判定する。Issue #656）だけでなく、`sys.path` に `MY_HOME_SYSTEM/` を追加して `core.*` を直接importする実依存もある（Issue #553）。ルート解決は `DDD/file_utils.py` の `resolve_my_home_system_root()` に集約されている。

| ファイル | import 内容 |
| --- | --- |
| `extract_youtube_urls.py` | `core.logger.get_logger`、`core.nas_utils.get_managed_target_directory` |
| `batch_download_discord.py` | `services.notification_service._send_discord_webhook`（`_standalone_send_discord_webhook` フォールバックあり） |

各スクリプトに `try/except ImportError` のフォールバックはあるが、本番（ラズパイ）経路では MY_HOME_SYSTEM が存在する前提で `core` を使うため、CI・単体テストだけでは気づけない実依存になっている。`core.logger` は import 時に `config` をロードするため、**`MY_HOME_SYSTEM/core/logger.py`・`nas_utils.py`・`utils.py` のシグネチャを変更した場合は、DDD のテスト（`DDD/conftest.py` が同じ `core.*` を import する前提で書かれている）も必ず実行すること**。

`batch_download_discord.py` は `DownloadStrategy` を軸としたストラテジーパターン（`UniversalYtDlpStrategy` vs `ScrapingStrategy`）を採用し、同時実行を防ぐために `fcntl.flock` によるロックファイルを使用している — この領域に新しい長時間稼働のcron的スクリプトを追加する際は、同じロック方式に従うこと。
