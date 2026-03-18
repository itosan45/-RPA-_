import time
from pywinauto import Application, Desktop
from typing import Optional, Any

class UIREcognizer:
    def __init__(self):
        self.desktop = Desktop(backend="uia")

    def find_window(self, title: str, timeout: int = 10) -> Optional[Any]:
        """ウィンドウタイトルでウィンドウを検索"""
        try:
            app = Application(backend="uia").connect(title_re=f".*{title}.*", timeout=timeout)
            return app.window(title_re=f".*{title}.*")
        except Exception as e:
            print(f"Window not found: {title}, Error: {e}")
            return None

    def click_button(self, window_title: str, button_name: str):
        """指定したウィンドウ内のボタンをクリック"""
        window = self.find_window(window_title)
        if window:
            try:
                button = window.child_window(title=button_name, control_type="Button")
                button.click_input()
                return True
            except Exception as e:
                print(f"Button not found: {button_name} in {window_title}, Error: {e}")
        return False

    def set_text(self, window_title: str, edit_name: str, text: str):
        """指定したウィンドウ内のテキストボックスに値を入力"""
        window = self.find_window(window_title)
        if window:
            try:
                edit = window.child_window(title=edit_name, control_type="Edit")
                edit.set_edit_text(text)
                return True
            except Exception as e:
                print(f"Edit field not found: {edit_name} in {window_title}, Error: {e}")
        return False

    def get_element_text(self, window_title: str, element_name: str) -> Optional[str]:
        """要素のテキストを取得"""
        window = self.find_window(window_title)
        if window:
            try:
                element = window.child_window(title=element_name)
                return element.window_text()
            except Exception as e:
                print(f"Element not found: {element_name} in {window_title}, Error: {e}")
        return None
