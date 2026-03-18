import pyautogui
from typing import Optional, Tuple

class ImageOCR:
    def __init__(self):
        # 画像認識の信頼度設定
        self.confidence = 0.8

    def find_image(self, image_path: str) -> Optional[Tuple[int, int]]:
        """画面上から画像を検索し、中心座標を返す"""
        try:
            location = pyautogui.locateCenterOnScreen(image_path, confidence=self.confidence)
            return location
        except Exception as e:
            print(f"Image not found: {image_path}, Error: {e}")
            return None

    def click_image(self, image_path: str) -> bool:
        """画像を見つけてクリック"""
        location = self.find_image(image_path)
        if location:
            pyautogui.click(location)
            return True
        return False

    def get_text_from_region(self, x: int, y: int, width: int, height: int) -> str:
        """
        指定領域からOCRでテキストを抽出する。
        実際には pytesseract などのライブラリが必要。
        ここではインターフェースのみ提供。
        """
        # 1. 指定領域のスクリーンショットを撮る
        # screenshot = pyautogui.screenshot(region=(x, y, width, height))
        
        # 2. OCRエンジン（Tesseract等）でテキスト抽出
        # text = pytesseract.image_to_string(screenshot)
        
        return "OCR機能を利用するには Tesseract OCR のインストールが必要です。"
