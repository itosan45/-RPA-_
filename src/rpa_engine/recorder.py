import time
import threading
from pynput import mouse, keyboard
from typing import List, Dict, Any

class RPARecorder:
    def __init__(self):
        self.actions: List[Dict[str, Any]] = []
        self.is_recording = False
        self.start_time = 0
        self.mouse_listener = None
        self.keyboard_listener = None

    def _get_elapsed_time(self) -> float:
        return time.time() - self.start_time

    def _on_click(self, x, y, button, pressed):
        if pressed and self.is_recording:
            self.actions.append({
                "action": "click",
                "x": x,
                "y": y,
                "button": str(button),
                "timestamp": self._get_elapsed_time()
            })

    def _on_move(self, x, y):
        # マウス移動はデータ量が多くなるため、一定間隔または重要なポイントのみ記録する設計も検討可能
        # ここではシンプルに全ての移動を記録（再生時にスムーズにするため）
        if self.is_recording:
            # 最後の移動から一定時間経過しているか、距離が離れている場合のみ記録するなどの最適化が可能
            if not self.actions or self.actions[-1]["action"] != "move" or \
               (time.time() - self.actions[-1]["real_time"] > 0.1):
                self.actions.append({
                    "action": "move",
                    "x": x,
                    "y": y,
                    "timestamp": self._get_elapsed_time(),
                    "real_time": time.time() # 最適化用の一時データ
                })

    def _on_press(self, key):
        if self.is_recording:
            try:
                k = key.char  # 普通の文字
            except AttributeError:
                k = str(key)  # 特殊キー (Key.enter など)
            
            self.actions.append({
                "action": "keypress",
                "key": k,
                "timestamp": self._get_elapsed_time()
            })

    def start(self):
        self.actions = []
        self.is_recording = True
        self.start_time = time.time()
        
        self.mouse_listener = mouse.Listener(on_click=self._on_click, on_move=self._on_move)
        self.keyboard_listener = keyboard.Listener(on_press=self._on_press)
        
        self.mouse_listener.start()
        self.keyboard_listener.start()
        print("Recording started...")

    def stop(self) -> List[Dict[str, Any]]:
        self.is_recording = False
        if self.mouse_listener:
            self.mouse_listener.stop()
        if self.keyboard_listener:
            self.keyboard_listener.stop()
        
        # 一時的なデータを削除
        for action in self.actions:
            if "real_time" in action:
                del action["real_time"]
                
        print(f"Recording stopped. Captured {len(self.actions)} actions.")
        return self.actions

    def save_to_json(self, filename: str):
        import json
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.actions, f, ensure_ascii=False, indent=4)
