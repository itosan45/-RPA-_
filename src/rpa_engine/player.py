import time
import pyautogui
from typing import List, Dict, Any, Optional
from rpa_engine.ui_recognizer import UIREcognizer
from rpa_engine.web_automation import WebAutomation

class RPAPlayer:
    def __init__(self):
        # フェイルセーフ設定: マウスを画面の隅に移動させると実行を強制停止
        pyautogui.FAILSAFE = True
        self.ui_recognizer = UIREcognizer()
        self.web_automation = WebAutomation()

    def play(self, actions: List[Dict[str, Any]]):
        if not actions:
            print("No actions to play.")
            return

        print(f"Starting playback of {len(actions)} actions...")
        
        # 最初のタイムスタンプを基準にする
        start_time = time.time()
        last_action_time = 0

        for action in actions:
            # 記録時の時間間隔を再現
            current_timestamp = action.get("timestamp", 0)
            wait_time = current_timestamp - last_action_time
            if wait_time > 0:
                time.sleep(wait_time)
            
            last_action_time = current_timestamp
            
            # アクションの実行
            act_type = action.get("action")
            
            # 1. 基本操作
            if act_type == "move":
                pyautogui.moveTo(action["x"], action["y"])
            
            elif act_type == "click":
                btn = action.get("button", "Button.left")
                if "left" in btn.lower():
                    pyautogui.click(button='left')
                elif "right" in btn.lower():
                    pyautogui.click(button='right')
                else:
                    pyautogui.click()
            
            elif act_type == "keypress":
                key = action.get("key")
                if "Key." in key:
                    key = key.replace("Key.", "")
                try:
                    pyautogui.press(key)
                except Exception as e:
                    print(f"Error pressing key {key}: {e}")

            elif act_type == "type":
                text = action.get("text", "")
                pyautogui.write(text)

            # 2. 待機・タイマー
            elif act_type == "wait":
                seconds = action.get("seconds", 0)
                time.sleep(seconds)

            # 3. UI要素認識 (pywinauto)
            elif act_type == "ui_click":
                self.ui_recognizer.click_button(action["window_title"], action["element_name"])
            
            elif act_type == "ui_type":
                self.ui_recognizer.set_text(action["window_title"], action["element_name"], action["text"])

            # 4. Web操作 (Selenium)
            elif act_type == "web_open":
                self.web_automation.start_browser(action.get("url"), action.get("debugger_port"))
            
            elif act_type == "web_switch":
                self.web_automation.switch_to_popup()

            elif act_type == "web_click":
                try:
                    self.web_automation.click_element(action["selector"], action.get("by", "id"))
                except Exception as e:
                    print(f"Web click failed, trying to switch to popup: {e}")
                    if self.web_automation.switch_to_popup():
                         self.web_automation.click_element(action["selector"], action.get("by", "id"))
                    else:
                        raise e
            
            elif act_type == "web_type":
                try:
                    self.web_automation.type_text(action["selector"], action["text"], action.get("by", "id"))
                except Exception as e:
                    print(f"Web type failed, trying to switch to popup: {e}")
                    if self.web_automation.switch_to_popup():
                         self.web_automation.type_text(action["selector"], action["text"], action.get("by", "id"))
                    else:
                        raise e


            elif act_type == "web_upload":
                self.web_automation.upload_file(action["selector"], action["file_path"], action.get("by", "id"))

            # 5. 画像認識・OCR (pyautogui)
            elif act_type == "image_click":
                image_path = action.get("image_path")
                try:
                    location = pyautogui.locateOnScreen(image_path, confidence=0.8)
                    if location:
                        pyautogui.click(location)
                except Exception as e:
                    print(f"Image not found: {image_path}, Error: {e}")

        print("Playback completed.")

    def run_workflow(self, workflow_tasks: List[Dict[str, Any]], all_tasks: List[Dict[str, Any]]):
        """複数のタスクを順番に実行"""
        for item in workflow_tasks:
            task_name = item.get("task_name")
            task = next((t for t in all_tasks if t["name"] == task_name), None)
            if task:
                print(f"Executing task: {task_name}")
                self.play(task["actions"])
            else:
                print(f"Task not found: {task_name}")
