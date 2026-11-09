"""
Windows OSレベルでのクリック透過（Click-through）ユーティリティ (overlay_utils.py)
Win32 API (GetWindowLongW / SetWindowLongW) により、
ウィンドウを完全にマウスクリック透過にし、裏画面の他アプリやデスクトップを直接操作可能にします。
"""

import sys
import ctypes

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000


def set_window_click_through(hwnd: int, enable: bool = True) -> bool:
    """
    指定されたウィンドウハンドル(HWND)のマウスクリック透過を設定/解除する。
    enable=True: クリック・ドラッグ等のマウス入力を100%裏画面へ貫通させる。
    enable=False: マウス入力を受け取り、移動や操作を可能にする。
    """
    if sys.platform != "win32" or not hwnd:
        return False

    try:
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if enable:
            new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            new_style = style & ~WS_EX_TRANSPARENT

        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
        return True
    except Exception as e:
        print(f"Error setting click-through on HWND {hwnd}: {e}")
        return False
