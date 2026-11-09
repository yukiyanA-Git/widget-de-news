"""
デスクトップにショートカットを作成するスクリプト
"""
import os
import sys

def create_shortcut():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    target_path = os.path.join(script_dir, "run.bat")
    icon_path = os.path.join(script_dir, "assets", "app_icon.ico")
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    shortcut_path = os.path.join(desktop, "widgetでnews.lnk")

    import subprocess
    cmd = [
        "powershell", "-NoProfile", "-Command",
        f'$ws = New-Object -ComObject WScript.Shell; '
        f'$s = $ws.CreateShortcut("{shortcut_path}"); '
        f'$s.TargetPath = "{target_path}"; '
        f'$s.WorkingDirectory = "{script_dir}"; '
        f'$s.IconLocation = "{icon_path}"; '
        f'$s.WindowStyle = 7; '
        f'$s.Save()'
    ]
    subprocess.run(cmd, check=True)
    print(f"デスクトップにショートカットを作成しました: {shortcut_path}")

if __name__ == "__main__":
    create_shortcut()
