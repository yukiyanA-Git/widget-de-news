import os
import sys
import subprocess
import zipfile
import shutil

def build():
    app_dir = os.path.dirname(os.path.abspath(__file__))
    main_py = os.path.join(app_dir, "main.py")
    dist_dir = os.path.join(app_dir, "dist")
    build_dir = os.path.join(app_dir, "build")
    icon_ico = os.path.join(app_dir, "assets", "app_icon.ico")

    # 1. 既存プロセス停止
    print("[1/4] 既存のプロセスを停止中...")
    try:
        subprocess.run(["taskkill", "/F", "/IM", "widgetでnews.exe"], capture_output=True)
    except Exception:
        pass

    # 2. PyInstaller ビルド実行
    print(f"[2/4] PyInstaller による単一EXEビルドを開始: {main_py}")
    cmd = [
        sys.executable,
        "-m", "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name=widgetでnews",
        f"--distpath={dist_dir}",
        f"--workpath={build_dir}",
        f"--icon={icon_ico}",
        "--add-data=assets;assets",
        "--add-data=config.json;." if os.path.exists(os.path.join(app_dir, "config.json")) else "--add-data=config.sample.json;.",
        "--add-data=config.sample.json;." if os.path.exists(os.path.join(app_dir, "config.sample.json")) else "",
        "--hidden-import=PySide6",
        "--hidden-import=PySide6.QtCore",
        "--hidden-import=PySide6.QtGui",
        "--hidden-import=PySide6.QtWidgets",
        "--hidden-import=PySide6.QtNetwork",
        "--hidden-import=requests",
        "--hidden-import=PIL",
        "--hidden-import=PIL.Image",
        "--hidden-import=psutil",
        "--hidden-import=feedparser",
        "--hidden-import=cards.clock_calendar_card",
        "--hidden-import=cards.transparent_clock_window",
        "--hidden-import=cards.transparent_schedule_window",
        "--hidden-import=cards.clock_orb_switch",
        "--hidden-import=overlay_utils",
        main_py
    ]
    cmd = [c for c in cmd if c]


    res = subprocess.run(cmd, cwd=app_dir, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        print(f"[BUILD ERROR] PyInstaller 実行失敗:\n{res.stderr}")
        return False

    exe_name = "widgetでnews.exe"
    exe_path = os.path.join(dist_dir, exe_name)
    if not os.path.exists(exe_path):
        print(f"[ERROR] 出力ファイルが見つかりません: {exe_path}")
        return False

    size_mb = os.path.getsize(exe_path) / (1024 * 1024)
    print(f"[3/4] EXE生成成功: {exe_path} ({size_mb:.1f} MB)")

    # 3. 配布用ポータブルZIPの作成
    print("[4/4] 配布用ZIPパッケージを作成中...")
    zip_name = "widgetでnews_v1.0.0_portable.zip"
    zip_path = os.path.join(dist_dir, zip_name)

    readme_content = """======================================================================
  widgetでnews (Ver 1.5.0 ポータブル版)
  Developed by yukiyanArt
======================================================================

【重要：起動前に必ずZIPを展開（解凍）してください】
※ZIPファイルをダブルクリックで開いた状態のまま直接 exe を実行しないでください。
  必ず右クリック「すべて展開」等で好きなフォルダへ解凍してから起動してください。
  （設定データは %APPDATA%\\widget_de_news\\config.json に自動保存されます）

【概要】
デスクトップ上に常駐し、時計＆カレンダー予定カウントダウン（Chronos/Google連携）・
最新ニュース・気象警報＆地震速報・アメダス雨雲レーダー・最寄り鉄道路線の運行情報・
PCモニターをリアルタイム表示する多機能生活情報ウィジェットです。


【起動方法】
1. このZIPファイルを好きなフォルダ（デスクトップやドキュメント等）に展開（解凍）します。
2. 展開された「widgetでnews.exe」をダブルクリックして起動します。
※すでに起動中の状態で再度 exe を開くと、二重起動せずに既存の設定画面が前面に表示されます。
※Pythonのインストールは不要です。管理者権限も不要で動作します。

【主な機能・操作】
・設定画面の開き方:
  各カード右上の「⚙」ボタン、またはタスクトレイ（画面右下）のアイコンをクリック／右クリックして「⚙️ 設定を開く」を選択します。
  郵便番号（例: 160-0022）や駅名、市区町村名を入力するだけで、
  近隣のアメダス・雨雲レーダー・最寄りの鉄道路線を自動特定します。
・カードの移動:
  カード上部のヘッダーバーをマウスドラッグしてデスクトップの好きな場所に配置できます。
・リサイズ＆文字サイズ変更:
  右下の斜線グリップでカードを自由リサイズ、「A-」「A+」ボタンで文字サイズを変更できます。
・ピン留め / 折りたたみ:
  「📌」で最前面固定 / 通常表示の切替、「▲」で一時的に折りたたみ可能です。

【サポート＆ご意見・ご要望窓口】
ご要望・改善提案・不具合報告は、yukiyanArt 統合窓口（Feedback Hub）にて受付しております。
https://yukiyanart-feedback-hub.web.app/?app_id=widget_de_news

(C) 2026 yukiyanArt. All rights reserved.
"""
    readme_path = os.path.join(dist_dir, "README.txt")
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write(readme_content)

    # 1. 日本語名ポータブルZIP
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(exe_path, arcname=exe_name)
        zf.write(readme_path, arcname="README.txt")

    # 2. Feedback & Release Hub 登録用ZIP (widget_de_news_v1.5_Setup.zip)
    hub_zip_name = "widget_de_news_v1.5_Setup.zip"
    hub_zip_path = os.path.join(dist_dir, hub_zip_name)
    shutil.copyfile(zip_path, hub_zip_path)

    zip_size_mb = os.path.getsize(zip_path) / (1024 * 1024)
    print(f"\n========================================================")
    print(f"  [BUILD COMPLETED SUCCESSFUL]")
    print(f"  EXE: {exe_path} ({size_mb:.1f} MB)")
    print(f"  ZIP (通常配布用): {zip_path} ({zip_size_mb:.1f} MB)")
    print(f"  ZIP (Feedback Hub用): {hub_zip_path}")
    print(f"========================================================\n")
    return True

if __name__ == "__main__":
    build()
