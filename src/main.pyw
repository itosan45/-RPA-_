import sys
import os

# srcディレクトリをパスに追加
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.append(current_dir)

# PySide6(Shiboken)のバグを回避するため先に six 関連をロード
try:
    import pynput
    import six
except ImportError:
    pass

from PySide6.QtWidgets import QApplication
from gui.main_window import MainWindow


def get_resource_path(relative_path):
    """
    PyInstallerでビルドされた際のパス解決
    """
    if hasattr(sys, '_MEIPASS'):
        # PyInstallerの一時展開先
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)

def main():
    # アプリケーションのインスタンス作成
    app = QApplication(sys.argv)
    
    # アプリケーション全体のスタイル設定
    app.setStyle("Fusion")
    
    # メインウィンドウの表示
    window = MainWindow()
    window.show()
    
    # イベントループの開始
    sys.exit(app.exec())

if __name__ == "__main__":
    # カレントディレクトリをスクリプトの場所に設定（パス解決のため）
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    main()
