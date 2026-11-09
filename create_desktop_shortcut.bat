@echo off
setlocal
set SCRIPT_DIR=%~dp0
set TARGET=%SCRIPT_DIR%run.bat
set ICON=%SCRIPT_DIR%assets\app_icon.ico
set SHORTCUT_NAME=widgetでnews.lnk

powershell -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([System.IO.Path]::Combine([Environment]::GetFolderPath('Desktop'), '%SHORTCUT_NAME%')); $s.TargetPath = '%TARGET%'; $s.WorkingDirectory = '%SCRIPT_DIR%'; $s.IconLocation = '%ICON%'; $s.Save()"

echo デスクトップにショートカット「widgetでnews」を作成しました！
pause
