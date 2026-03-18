import tkinter as tk
from tkinter import scrolledtext, messagebox, Toplevel, Entry, Button, Text
import threading
import time
import json
import pygetwindow
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from datetime import datetime
from urllib.parse import unquote
import google.generativeai as genai

from dummy_crm import CUSTOMER_DATA as crm_customer_data

class AiCrmAssistant:
    def __init__(self, root):
        self.root = root
        self.root.title("AI CRM Assistant v3 (Gemini)")
        self.root.attributes('-topmost', True)
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # --- Modern UI Settings ---
        self.colors = {
            "bg": "#2E2E2E",
            "fg": "#EAEAEA",
            "input_bg": "#3C3C3C",
            "button_bg": "#5C5C5C",
            "accent": "#007ACC",
            "label_fg": "#B0B0B0",
            "user_fg": "#87CEEB" # Sky blue for user text
        }
        self.fonts = {
            "main": ("Segoe UI", 10),
            "label": ("Segoe UI", 11, "bold"),
            "chat": ("Segoe UI", 10)
        }
        # -------------------------

        self.config_path = "config.json"
        self.load_config()
        
        try:
            with open("events.json", "r", encoding='utf-8') as f: self.events_data = json.load(f)
        except FileNotFoundError as e:
            messagebox.showerror("Error", f"File not found: {e.filename}")
            self.root.quit()
            return

        self.customer_data = crm_customer_data
        self.model = None
        self.configure_ai_model()
        
        self.setup_ui()

        self.current_customer = None
        self.current_context = None
        self.notified_events = set()
        self.todo_items = []
        self.pending_action = None
        self.driver = None
        self.is_checking = False
        self.is_running = True

        self.start_selenium_session()
        self.monitor_thread = threading.Thread(target=self.main_monitor_loop, daemon=True)
        self.monitor_thread.start()

        self.add_to_chat_history("こんにちは！内部コマンド、またはGoogle AIへの質問が可能です。", sender="ai")

    def load_config(self):
        try:
            with open(self.config_path, "r", encoding='utf-8') as f: self.config = json.load(f)
        except FileNotFoundError:
            self.config = {"crm_window_keywords": ["Home", "Customer", "Billing", "Login", "Dummy CRM"]}

    def configure_ai_model(self):
        api_key = self.config.get("google_api_key")
        if api_key:
            try:
                genai.configure(api_key=api_key)
                self.model = genai.GenerativeModel('gemini-1.5-flash')
                print("Google AI Model configured successfully.")
            except Exception as e:
                self.model = None
                messagebox.showerror("AI Config Error", f"Failed to configure Google AI: {e}")
        else:
            self.model = None
            print("Google AI API key not found in config.")

    def setup_ui(self):
        self.root.configure(bg=self.colors["bg"])
        
        screen_width = self.root.winfo_screenwidth()
        window_width = 450
        window_height = 750
        x_pos = screen_width - window_width
        self.root.geometry(f'{window_width}x{window_height}+{x_pos}+0')

        main_frame = tk.Frame(self.root, bg=self.colors["bg"])
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        top_frame = tk.Frame(main_frame, bg=self.colors["bg"])
        top_frame.pack(fill=tk.BOTH, expand=True)
        bottom_frame = tk.Frame(main_frame, bg=self.colors["bg"])
        bottom_frame.pack(fill=tk.BOTH, expand=True, pady=(10,0))

        notification_frame = tk.LabelFrame(top_frame, text="コンテキスト通知", padx=10, pady=10, 
                                           bg=self.colors["bg"], fg=self.colors["label_fg"], 
                                           font=self.fonts["label"], relief=tk.FLAT)
        notification_frame.pack(fill=tk.BOTH, expand=True, side=tk.LEFT, padx=(0, 5))
        
        self.notification_canvas = tk.Canvas(notification_frame, bg=self.colors["bg"], highlightthickness=0)
        self.notification_scrollbar = tk.Scrollbar(notification_frame, orient="vertical", command=self.notification_canvas.yview,
                                                   bg=self.colors["bg"], troughcolor=self.colors["input_bg"], relief=tk.FLAT, activebackground=self.colors["button_bg"])
        self.scrollable_frame = tk.Frame(self.notification_canvas, bg=self.colors["bg"])
        self.scrollable_frame.bind("<Configure>", lambda e: self.notification_canvas.configure(scrollregion=self.notification_canvas.bbox("all")))
        self.notification_canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.notification_canvas.configure(yscrollcommand=self.notification_scrollbar.set)
        self.notification_canvas.pack(side="left", fill="both", expand=True)
        self.notification_scrollbar.pack(side="right", fill="y")

        todo_frame = tk.LabelFrame(top_frame, text="TODOリスト", padx=10, pady=10,
                                   bg=self.colors["bg"], fg=self.colors["label_fg"],
                                   font=self.fonts["label"], relief=tk.FLAT)
        todo_frame.pack(fill=tk.BOTH, expand=True, side=tk.RIGHT, padx=(5, 0))
        
        self.todo_list_text = scrolledtext.ScrolledText(todo_frame, wrap=tk.WORD, state=tk.DISABLED, height=10,
                                                        bg=self.colors["input_bg"], fg=self.colors["fg"],
                                                        font=self.fonts["main"], relief=tk.FLAT,
                                                        bd=0, highlightthickness=1, highlightbackground=self.colors["button_bg"])
        self.todo_list_text.pack(fill=tk.BOTH, expand=True)

        chat_frame = tk.LabelFrame(bottom_frame, text="AIチャット (Gemini)", padx=10, pady=10,
                                   bg=self.colors["bg"], fg=self.colors["label_fg"],
                                   font=self.fonts["label"], relief=tk.FLAT)
        chat_frame.pack(fill=tk.BOTH, expand=True)

        self.chat_history_text = scrolledtext.ScrolledText(chat_frame, wrap=tk.WORD, state=tk.DISABLED,
                                                           bg=self.colors["input_bg"], fg=self.colors["fg"],
                                                           font=self.fonts["chat"], relief=tk.FLAT,
                                                           bd=0, highlightthickness=1, highlightbackground=self.colors["button_bg"])
        self.chat_history_text.pack(fill=tk.BOTH, expand=True)

        input_frame = tk.Frame(chat_frame, bg=self.colors["bg"])
        input_frame.pack(fill=tk.X, pady=(10,0))

        # self.send_button = Button(input_frame, text="送信", command=lambda: self.handle_chat_input(None),
        #                           bg=self.colors["accent"], fg=self.colors["fg"], relief=tk.FLAT,
        #                           font=self.fonts["main"], activebackground="#005f9e", activeforeground=self.colors["fg"])
        # self.send_button.pack(side=tk.RIGHT)

        # self.settings_button = Button(input_frame, text="設定", command=self.open_settings_window,
        #                               bg=self.colors["button_bg"], fg=self.colors["fg"], relief=tk.FLAT,
        #                               font=self.fonts["main"], activebackground=self.colors["accent"], activeforeground=self.colors["fg"])
        # self.settings_button.pack(side=tk.LEFT, padx=(0, 5))

        self.chat_input_text = Text(input_frame, height=3, wrap=tk.WORD,
                                       bg=self.colors["input_bg"], fg=self.colors["fg"],
                                       font=self.fonts["chat"], relief=tk.FLAT, insertbackground=self.colors["fg"],
                                       bd=0, highlightthickness=1, highlightbackground=self.colors["button_bg"])
        self.chat_input_text.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)
        self.chat_input_text.bind("<Return>", self.handle_chat_input)
        self.chat_input_text.bind("<Shift-Return>", self.insert_newline)

    def insert_newline(self, event=None):
        self.chat_input_text.insert(tk.CURRENT, "\n")
        return "break"

    def open_settings_window(self):
        self.settings_win = Toplevel(self.root)
        self.settings_win.title("設定")
        self.settings_win.geometry("400x120")
        self.settings_win.configure(bg=self.colors["bg"])
        self.settings_win.attributes('-topmost', True)

        tk.Label(self.settings_win, text="Google AI API Key:", bg=self.colors["bg"], fg=self.colors["label_fg"], font=self.fonts["main"]).pack(pady=(10,0))
        self.api_key_entry = Entry(self.settings_win, width=50, bg=self.colors["input_bg"], fg=self.colors["fg"], relief=tk.FLAT, insertbackground=self.colors["fg"])
        self.api_key_entry.pack(padx=10, pady=5)
        self.api_key_entry.insert(0, self.config.get("google_api_key", ""))

        save_btn = Button(self.settings_win, text="保存して適用", command=self.save_api_key,
                          bg=self.colors["accent"], fg=self.colors["fg"], relief=tk.FLAT, font=self.fonts["main"])
        save_btn.pack(pady=10)

    def save_api_key(self):
        api_key = self.api_key_entry.get().strip()
        if not api_key:
            messagebox.showwarning("キーがありません", "APIキーが入力されていません。", parent=self.settings_win)
            return

        self.config["google_api_key"] = api_key
        try:
            with open(self.config_path, "w", encoding='utf-8') as f:
                json.dump(self.config, f, indent=2)
            
            self.configure_ai_model()
            messagebox.showinfo("成功", "APIキーを保存し、AIモデルを再設定しました。", parent=self.settings_win)
            self.settings_win.destroy()
        except Exception as e:
            messagebox.showerror("保存エラー", f"設定の保存に失敗しました: {e}", parent=self.settings_win)

    def parse_action_from_text(self, user_input):
        """ユーザーのテキストから実行可能なアクションを解析する"""
        if not self.model:
            return None

        system_prompt = f'''
あなたは、ユーザーからの自然言語の指示を解析し、CRMの更新アクションを特定する専門のパーサーです。
指示から「顧客名」「更新項目」「新しい値」を抽出し、以下のJSON形式で出力してください。
もし指示がCRMの更新に関するものではない場合、空のJSONオブジェクト `{{}}` を返してください。

利用可能な「更新項目」は以下の通りです:
- 氏名
- メールアドレス
- 電話番号
- 住所
- 会社名
- 役職
- ステータス

---
入力例1: 「山田太郎さんの電話番号を090-1234-5678に変更して」
出力例1: {{"customer_name": "山田太郎", "field": "電話番号", "value": "090-1234-5678"}}

入力例2: 「株式会社ABCの田中圭さんのステータスを「交渉中」に更新」
出力例2: {{"customer_name": "田中圭", "field": "ステータス", "value": "交渉中"}}

入力例3: 「今日の天気は？」
出力例3: {{}}
---
'''
        final_prompt = f"{system_prompt}\nユーザーの指示: 「{user_input}」"

        try:
            response = self.model.generate_content(final_prompt)
            json_text = response.text.strip().replace("```json", "").replace("```", "")
            parsed_json = json.loads(json_text)

            if "customer_name" in parsed_json and "field" in parsed_json and "value" in parsed_json:
                return parsed_json
            else:
                return None
        except (json.JSONDecodeError, Exception):
            return None

    def process_chat_command(self, command):
        command_lower = command.lower().strip()

        # Step 1: Check for confirmation of a pending action
        if self.pending_action:
            if command_lower in ["はい", "yes"]:
                self.root.after(0, self.add_to_chat_history, "承認されました。CRMの更新を実行します...", "ai")
                self.execute_action(self.pending_action)
            else:
                self.root.after(0, self.add_to_chat_history, "操作はキャンセルされました。", "ai")
            self.pending_action = None
            return

        # Step 2: Check for local commands
        parts = command.strip().split()
        main_command = parts[0].lower() if parts else ""
        
        try:
            if main_command == "ヘルプ":
                response = """
利用可能なローカルコマンド:
- 状況 <顧客名>: 顧客の関連イベントを表示
- 情報 <顧客名>: 顧客の基本情報を表示
- todo: 現在のTODOリストを表示
- クリア: チャット履歴を消去
上記以外はGoogle AIに送信されます。"""
                self.root.after(0, self.add_to_chat_history, response, "ai")
                return

            elif main_command == "状況" and len(parts) > 1:
                customer_name = parts[1]
                events = self.events_data.get(customer_name, [])
                if not events:
                    response = f"顧客「{customer_name}」のイベント情報は見つかりませんでした。"
                else:
                    response_lines = [f"顧客「{customer_name}」の関連イベント:"]
                    for event in events:
                        response_lines.append(f"- [{event.get('context', 'N/A')}] {event.get('event', 'N/A')}: {event.get('details', 'N/A')}")
                    response = "\n".join(response_lines)
                self.root.after(0, self.add_to_chat_history, response, "ai")
                return

            elif main_command == "情報" and len(parts) > 1:
                customer_name = parts[1]
                info = self.customer_data.get(customer_name)
                if not info:
                    response = f"顧客「{customer_name}」の基本情報は見つかりませんでした。"
                else:
                    response = f"顧客「{customer_name}」の基本情報:\n{json.dumps(info.get('info', {}), ensure_ascii=False, indent=2)}"
                self.root.after(0, self.add_to_chat_history, response, "ai")
                return

            elif main_command == "todo":
                if not self.todo_items:
                    response = "現在のTODOはありません。"
                else:
                    response = "現在のTODOリスト:\n" + "\n".join(self.todo_items)
                self.root.after(0, self.add_to_chat_history, response, "ai")
                return

            elif main_command == "クリア":
                self.root.after(0, self.clear_chat_history)
                return
            
            # Step 3: Try to parse as an action command
            action = self.parse_action_from_text(command)
            if action:
                self.pending_action = action
                confirmation_message = (
                    f"以下の内容でCRMを更新します。よろしいですか？\n"
                    f"  - 顧客名: {action['customer_name']}\n"
                    f"  - 更新項目: {action['field']}\n"
                    f"  - 新しい値: {action['value']}\n\n"
                    "実行する場合は「はい」と入力してください。"
                )
                self.root.after(0, self.add_to_chat_history, confirmation_message, "ai")
                return

            # Step 4: If not a local command and not an action, treat as a general question
            self.get_gemini_response(command)

        except Exception as e:
            response = f"コマンド処理中にエラーが発生しました: {e}"
            self.root.after(0, self.add_to_chat_history, response, "ai")

    def get_gemini_response(self, prompt):
        if not self.model:
            response = "Google AIモデルが設定されていません。「設定」からAPIキーを入力してください。"
            self.root.after(0, self.add_to_chat_history, response, "ai")
            return

        system_prompt = '''
あなたはプロフェッショナルで有能なCRMアシスタントです。
ユーザーのCRM業務をサポートする役割を担っています。
提供された顧客のコンテキスト情報に基づいて、簡潔かつ的確に回答してください。
'''

        context_str = "現在、特定の顧客情報は表示されていません。"
        if self.current_customer and self.current_customer in self.customer_data:
            customer_details = self.customer_data[self.current_customer]
            context_str = f'''
--- 顧客コンテキスト: {self.current_customer} ---
- **基本情報**: {json.dumps(customer_details.get('info', {}), ensure_ascii=False, indent=2)}
- **商談情報**: {json.dumps(customer_details.get('deals', []), ensure_ascii=False, indent=2)}
- **契約情報**: {json.dumps(customer_details.get('contracts', []), ensure_ascii=False, indent=2)}
--- コンテキスト終了 ---
'''

        final_prompt = f"{system_prompt}\n{context_str}\nユーザーの質問: 「{prompt}」"

        try:
            self.root.after(0, self.add_to_chat_history, "(考え中...)", "ai_status")
            response = self.model.generate_content(final_prompt)
            self.root.after(0, self.remove_last_ai_message)
            self.root.after(0, self.add_to_chat_history, response.text, "ai")
        except Exception as e:
            self.root.after(0, self.remove_last_ai_message)
            error_message = f"Google AI APIエラー: {e}"
            self.root.after(0, self.add_to_chat_history, error_message, "ai")

    def execute_action(self, action):
        """Parses the action and uses Selenium to update the CRM."""
        
        field_to_input_name = {
            "会社名": "name",
            "name": "name",
            "住所": "address",
            "address": "address",
            "電話番号": "phone",
            "phone": "phone",
            "担当者": "担当者",
            "contact": "担当者"
        }

        customer_name = action.get("customer_name")
        field = action.get("field")
        new_value = action.get("value")

        if not all([customer_name, field, new_value]):
            self.root.after(0, self.add_to_chat_history, "アクションの実行に必要な情報が不足しています。", "ai")
            return

        input_name = field_to_input_name.get(field)
        if not input_name:
            self.root.after(0, self.add_to_chat_history, f"エラー: 不明な更新項目です - 「{field}」", "ai")
            return

        try:
            edit_url = f"http://127.0.0.1:5000/customer/{customer_name}/edit"
            self.driver.get(edit_url)
            
            WebDriverWait(self.driver, 5).until(
                EC.presence_of_element_located((By.NAME, input_name))
            )

            element = self.driver.find_element(By.NAME, input_name)
            element.clear()
            element.send_keys(new_value)

            self.driver.find_element(By.CSS_SELECTOR, "input[type='submit']").click()

            # If the name was changed, the URL will change
            redirect_customer_name = new_value if input_name == 'name' else customer_name
            WebDriverWait(self.driver, 5).until(
                EC.url_contains(f"/customer/{redirect_customer_name}/info")
            )
            
            success_message = f"CRMの更新が完了しました。「{customer_name}」の「{field}」を「{new_value}」に更新しました。"
            self.root.after(0, self.add_to_chat_history, success_message, "ai")

        except Exception as e:
            error_message = f"CRMの更新中にエラーが発生しました: {e}"
            self.root.after(0, self.add_to_chat_history, error_message, "ai")

    def remove_last_ai_message(self):
        self.chat_history_text.config(state=tk.NORMAL)
        self.chat_history_text.delete("end-2l", "end-1l")
        self.chat_history_text.config(state=tk.DISABLED)

    def handle_chat_input(self, event=None):
        if event and event.state & 0x0001: # Shift key is pressed
            return self.insert_newline()
            
        user_input = self.chat_input_text.get("1.0", tk.END).strip()
        if not user_input: return "break"
        
        self.add_to_chat_history(user_input, sender="user")
        self.chat_input_text.delete("1.0", tk.END)
        threading.Thread(target=self.process_chat_command, args=(user_input,)).start()
        return "break"

    def clear_chat_history(self):
        self.chat_history_text.config(state=tk.NORMAL)
        self.chat_history_text.delete("1.0", tk.END)
        self.chat_history_text.config(state=tk.DISABLED)
        self.add_to_chat_history("チャット履歴をクリアしました。", sender="ai")

    def add_to_chat_history(self, message, sender="user"):
        self.chat_history_text.config(state=tk.NORMAL)
        
        sender_tag = f"sender_{sender}"
        font_bold = (self.fonts["chat"][0], self.fonts["chat"][1], "bold")
        
        if sender == "user":
            self.chat_history_text.tag_configure(sender_tag, font=font_bold, foreground=self.colors["user_fg"])
        elif sender == "ai_status":
             self.chat_history_text.tag_configure(sender_tag, font=self.fonts["chat"], foreground=self.colors["label_fg"])
        else: # AI
            self.chat_history_text.tag_configure(sender_tag, font=font_bold, foreground=self.colors["fg"])

        self.chat_history_text.insert(tk.END, f"{sender.upper()}: ", sender_tag)
        self.chat_history_text.insert(tk.END, f"{message}\n\n")
        
        self.chat_history_text.config(state=tk.DISABLED)
        self.chat_history_text.see(tk.END)

    def on_closing(self):
        self.is_running = False
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
        self.root.destroy()

    def clear_notifications_and_log(self, message):
        """通知エリアをクリアしてメッセージを表示する"""
        self.notified_events.clear()
        for widget in self.scrollable_frame.winfo_children():
            widget.destroy()
        self.log_notification(message)

    def main_monitor_loop(self):
        """アクティブウィンドウを監視し、CRMコンテキストを管理するループ"""
        while self.is_running:
            try:
                active_window = pygetwindow.getActiveWindow()
                is_crm_window = active_window and any(keyword in active_window.title for keyword in self.config.get('crm_window_keywords', []))

                if self.driver and is_crm_window:
                    current_url = self.driver.current_url
                    # GUIの更新はメインスレッドで行う
                    self.root.after(0, self.check_for_customer_updates, current_url)
                else:
                    # CRMからフォーカスが外れたらコンテキストをクリア
                    if self.current_customer is not None:
                        self.current_customer = None
                        self.current_context = None
                        self.root.after(0, self.clear_notifications_and_log, "CRMからフォーカスが外れました。")
            except Exception:
                # pygetwindowやseleniumがアクティブウィンドウを取得できない場合のエラーを無視
                pass
            time.sleep(2)

    def check_for_customer_updates(self, active_url):
        self.is_checking = True
        try:
            customer_name = self.extract_customer_from_url(active_url)
            context = self.extract_context_from_url(active_url)
            if not customer_name or not context: return
            if customer_name != self.current_customer or context != self.current_context:
                self.current_customer = customer_name
                self.current_context = context
                self.notified_events.clear()
                for widget in self.scrollable_frame.winfo_children(): widget.destroy()
                self.log_notification(f"顧客「{customer_name}」の「{context}」情報を表示中...")
                self.trigger_customer_events(customer_name, context)
        finally:
            self.is_checking = False

    def extract_customer_from_url(self, url):
        parts = url.split('/')
        if len(parts) > 4 and parts[3] == 'customer': return unquote(parts[4])
        return None

    def extract_context_from_url(self, url):
        parts = url.split('/')
        if len(parts) > 5: return parts[5].split('?')[0]
        return None

    def trigger_customer_events(self, customer_name, context):
        events = self.events_data.get(customer_name, [])
        for event in events:
            if event.get('context') == context and event['id'] not in self.notified_events:
                self.notified_events.add(event['id'])
                self.add_notification(event)

    def add_notification(self, event):
        timestamp = datetime.now().strftime("%H:%M:%S")
        notification_text = f"[{timestamp}] {event['event']}: {event['details']}"
        frame = tk.Frame(self.scrollable_frame, bg=self.colors["bg"])
        frame.pack(fill=tk.X, pady=2)
        label = tk.Label(frame, text=notification_text, wraplength=200, justify=tk.LEFT, 
                         bg=self.colors["bg"], fg=self.colors["fg"], font=self.fonts["main"])
        label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        button = tk.Button(frame, text="TODOに追加", command=lambda e=event: self.add_to_todo(e),
                           bg=self.colors["button_bg"], fg=self.colors["fg"], relief=tk.FLAT, font=self.fonts["main"])
        button.pack(side=tk.RIGHT, padx=5)

    def add_to_todo(self, event):
        customer = self.current_customer or "不明"
        todo_text = f"- {event['event']}: {event['details']} (顧客: {customer})"
        if todo_text not in self.todo_items:
            self.todo_items.append(todo_text)
            self.update_todo_display()
            self.add_to_chat_history(f"TODOに「{event['event']}」を追加しました。", sender="ai")

    def update_todo_display(self):
        self.todo_list_text.config(state=tk.NORMAL)
        self.todo_list_text.delete('1.0', tk.END)
        self.todo_list_text.insert('1.0', "\n".join(self.todo_items))
        self.todo_list_text.config(state=tk.DISABLED)

    def log_notification(self, message):
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_text = f"[{timestamp}] {message}"
        frame = tk.Frame(self.scrollable_frame, bg=self.colors["bg"])
        frame.pack(fill=tk.X, pady=2)
        label = tk.Label(frame, text=log_text, wraplength=350, justify=tk.LEFT, fg="grey", 
                         bg=self.colors["bg"], font=self.fonts["main"])
        label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

    def start_selenium_session(self):
        if self.driver: return
        try:
            service = Service(ChromeDriverManager().install())
            options = webdriver.ChromeOptions()
            self.driver = webdriver.Chrome(service=service, options=options)
            self.driver.get(self.config.get('login_url', 'http://127.0.0.1:5000/login'))
            self.driver.find_element(By.NAME, "username").send_keys("user")
            self.driver.find_element(By.NAME, "password").send_keys("password")
            self.driver.find_element(By.CSS_SELECTOR, "input[type='submit']").click()
            WebDriverWait(self.driver, 5).until(EC.url_contains("/home"))
        except Exception as e:
            self.log_notification(f"Selenium Error: {e}")
            self.driver = None

if __name__ == "__main__":
    root = tk.Tk()
    app = AiCrmAssistant(root)
    root.mainloop()