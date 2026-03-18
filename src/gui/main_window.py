import sys
import os
import time
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QListWidget, QLabel, 
                             QTabWidget, QMessageBox, QLineEdit, 
                             QFormLayout, QSpinBox, QScrollArea, QGroupBox,
                             QGridLayout, QSystemTrayIcon, QStyle,
                             QListWidgetItem, QCheckBox, QTextEdit,
                             QComboBox,
                             QTreeWidget, QTreeWidgetItem)
from PySide6.QtCore import QThread, Signal, QTimer, QTime, Qt, QDate
from PySide6.QtGui import QColor
from rpa_engine.recorder import RPARecorder
from rpa_engine.player import RPAPlayer
from task_manager.storage import Storage
from internal_task_extractor.extractor import InternalTaskExtractor

class PlayThread(QThread):
    """再生を別スレッドで実行するためのクラス"""
    finished = Signal()
    error = Signal(str)

    def __init__(self, player, actions):
        super().__init__()
        self.player = player
        self.actions = actions

    def run(self):
        try:
            self.player.play(self.actions)
            self.finished.emit()
        except Exception as e:
            self.error.emit(str(e))

class WorkflowThread(QThread):
    """ワークフローを別スレッドで実行するためのクラス"""
    finished = Signal()
    error = Signal(str)

    def __init__(self, player, workflow_tasks, all_tasks):
        super().__init__()
        self.player = player
        self.workflow_tasks = workflow_tasks
        self.all_tasks = all_tasks

    def run(self):
        try:
            self.player.run_workflow(self.workflow_tasks, self.all_tasks)
            self.finished.emit()
        except Exception as e:
            self.error.emit(str(e))


class DashboardRefreshThread(QThread):
    finished = Signal(list)
    error = Signal(str)

    def __init__(self, extractor, config):
        super().__init__()
        self.extractor = extractor
        self.config = config

    def run(self):
        try:
            tasks = self.extractor.fetch_tasks(self.config)
            self.finished.emit(tasks)
        except Exception as e:
            self.error.emit(str(e))

class MainWindow(QMainWindow):
    DEFAULT_DEBUG_PORT = 9222
    APP_VERSION = "2026-03-18-s"

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"社内業務RPAツール v{self.APP_VERSION}")
        self.resize(1000, 700)

        # データ保存ディレクトリの設定
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        data_dir = os.path.join(base_dir, "data")
        self.storage = Storage(data_dir)
        
        # RPAエンジンの初期化
        self.recorder = RPARecorder()
        self.player = RPAPlayer()
        self.extractor = InternalTaskExtractor(self.storage)
        self.dashboard_tasks_cache = []
        self.todo_filter_mode = "month_open"
        self.task_filter_mode = "today"
        self.notify_after_refresh = False
        self.pending_notification_action = ""
        self.notification_queue = []
        self._todo_tree_populating = False
        self._todo_refresh_scheduled = False
        self.daily_refresh_timer = QTimer(self)
        self.daily_refresh_timer.setSingleShot(True)
        self.daily_refresh_timer.timeout.connect(self.run_scheduled_refresh)

        # UIの構築
        self.init_ui()
        self.setup_tray_icon()
        
        # 初期データの読み込み
        self.crm_settings = self.storage.load_settings()
        self.refresh_task_list()
        self.refresh_workflow_list()
        self.load_crm_settings()
        self.refresh_dashboard()
        self.schedule_next_refresh()

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs)
        self.tabs.addTab(self._build_dashboard_tab(), "ダッシュボード")
        self.tabs.addTab(self._build_rpa_tab(), "録画・再生")
        self.tabs.addTab(self._build_workflow_tab(), "ワークフロー")
        self.tabs.addTab(self._build_advanced_tab(), "高度な操作")

    def setup_tray_icon(self):
        self.tray_icon = None
        self.notification_timer = QTimer(self)
        self.notification_timer.setSingleShot(True)
        self.notification_timer.timeout.connect(self._show_next_notification)
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray_icon = self.style().standardIcon(QStyle.SP_ComputerIcon)
        self.tray_icon = QSystemTrayIcon(tray_icon, self)
        self.tray_icon.setToolTip("社内業務RPAツール")
        self.tray_icon.messageClicked.connect(self.on_notification_clicked)
        self.tray_icon.show()

    def _build_dashboard_tab(self):
        self.crm_url_input = QLineEdit()
        self.crm_url_input.setPlaceholderText("ログインURL")
        self.target_page_url_input = QLineEdit()
        self.target_page_url_input.setPlaceholderText("未入力時は工事予定表（週間）へ移動")
        self.primary_assignee_name_input = QLineEdit()
        self.primary_assignee_name_input.setPlaceholderText("例: 伊藤泰")
        self.secondary_assignee_name_input = QLineEdit()
        self.secondary_assignee_name_input.setPlaceholderText("例: 伊藤泰文")
        self.action_schedule_url_input = QLineEdit()
        self.action_schedule_url_input.setPlaceholderText("未入力時は行動予定へ移動")
        self.inspection_assignee_name_input = QLineEdit()
        self.inspection_assignee_name_input.setPlaceholderText("例: 伊藤泰文")
        self.user_id_input = QLineEdit()
        self.user_id_input.setPlaceholderText("ログインID")
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText("パスワード")
        self.next_week_selector_input = QLineEdit()
        self.next_week_selector_input.setPlaceholderText("例: partial_link=1週間後")
        self.secondary_page_url_input = QLineEdit()
        self.secondary_page_url_input.setPlaceholderText("未入力時は工事一覧（確認用）へ移動")
        self.debugger_port_input = QSpinBox()
        self.debugger_port_input.setRange(0, 65535)
        self.debugger_port_input.setValue(self.DEFAULT_DEBUG_PORT)
        self.debugger_port_input.setEnabled(False)
        self.debugger_port_input.setToolTip("Chrome接続ポートは 9222 固定です。")
        self.weeks_to_scan_input = QSpinBox()
        self.weeks_to_scan_input.setRange(1, 8)
        self.weeks_to_scan_input.setValue(4)
        self.inspection_month_offset_input = QComboBox()
        for offset, label in enumerate(["今月", "来月", "再来月", "3か月後", "4か月後", "5か月後"]):
            self.inspection_month_offset_input.addItem(label, offset)
        self.auto_refresh_time_input = QTimeEditWrapper("09:00")
        self.use_debug_port_checkbox = QCheckBox("既存のChromeに接続する")
        self.use_debug_port_checkbox.setChecked(True)
        self.use_debug_port_checkbox.setEnabled(False)
        self.keep_browser_open_checkbox = QCheckBox("更新後もブラウザを閉じない")
        self.keep_browser_open_checkbox.setChecked(True)
        self.dashboard_sections = QTabWidget()
        self.home_dashboard_tab = self._build_dashboard_home_panel()
        self.todo_dashboard_tab = self._build_dashboard_todo_panel()
        self.inspection_todo_dashboard_tab = self._build_dashboard_inspection_todo_panel()
        self.tasks_dashboard_tab = self._build_dashboard_tasks_panel()
        self.alerts_dashboard_tab = self._build_dashboard_alerts_panel()
        self.settings_dashboard_tab = self._build_dashboard_settings_panel()
        self.dashboard_sections.addTab(self.home_dashboard_tab, "ホーム")
        self.dashboard_sections.addTab(self.todo_dashboard_tab, "TODO")
        self.dashboard_sections.addTab(self.inspection_todo_dashboard_tab, "点検TODO")
        self.dashboard_sections.addTab(self.tasks_dashboard_tab, "案件一覧")
        self.dashboard_sections.addTab(self.alerts_dashboard_tab, "要確認")
        self.dashboard_sections.addTab(self.settings_dashboard_tab, "CRM設定")
        self.dashboard_sections.setCurrentIndex(0)
        return self.dashboard_sections

    def _create_summary_card(self, title: str, accent: str, callback):
        button = QPushButton()
        button.setMinimumHeight(96)
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(callback)
        button.setStyleSheet(
            f"""
            QPushButton {{
                text-align: left;
                padding: 14px 16px;
                border: 1px solid {accent};
                border-radius: 12px;
                background: #ffffff;
                color: #1f2937;
                font-size: 14px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background: #f8fbff;
            }}
            """
        )
        button.setProperty("card_title", title)
        return button

    def _build_dashboard_home_panel(self):
        home_content = QWidget()
        home_layout = QVBoxLayout(home_content)

        header_layout = QHBoxLayout()
        title = QLabel("本日の状況")
        title.setStyleSheet("font-size: 18px; font-weight: 700;")
        header_layout.addWidget(title)
        header_layout.addStretch()
        self.btn_refresh_dash = QPushButton("CRMから更新")
        self.btn_refresh_dash.clicked.connect(self.refresh_dashboard)
        header_layout.addWidget(self.btn_refresh_dash)
        header_widget = QWidget()
        header_widget.setLayout(header_layout)
        home_layout.addWidget(header_widget)

        guide = QLabel("上の件数カードを押すと、そのまま対象の一覧へ移動します。")
        guide.setStyleSheet("color: #666;")
        home_layout.addWidget(guide)

        cards_layout = QGridLayout()
        cards_layout.setHorizontalSpacing(12)
        cards_layout.setVerticalSpacing(12)
        self.card_today_tasks = self._create_summary_card("本日の案件", "#2563eb", lambda: self.open_task_view("today"))
        self.card_completed_today = self._create_summary_card("本日完了TODO", "#15803d", lambda: self.open_todo_view("done_today"))
        self.card_month_open = self._create_summary_card("月内未完了TODO", "#b45309", lambda: self.open_todo_view("month_open"))
        self.card_inspection_open = self._create_summary_card("点検TODO", "#7c3aed", self.open_inspection_todo_view)
        self.card_alerts = self._create_summary_card("要確認", "#b91c1c", self.open_alert_view)
        cards_layout.addWidget(self.card_today_tasks, 0, 0)
        cards_layout.addWidget(self.card_completed_today, 0, 1)
        cards_layout.addWidget(self.card_month_open, 1, 0)
        cards_layout.addWidget(self.card_inspection_open, 1, 1)
        cards_layout.addWidget(self.card_alerts, 2, 0, 1, 2)
        cards_widget = QWidget()
        cards_widget.setLayout(cards_layout)
        home_layout.addWidget(cards_widget)

        today_box = QGroupBox("本日の案件")
        today_layout = QVBoxLayout(today_box)
        self.home_today_task_list = QListWidget()
        today_layout.addWidget(self.home_today_task_list)
        home_layout.addWidget(today_box)

        pending_box = QGroupBox("月内未完了TODO")
        pending_layout = QVBoxLayout(pending_box)
        self.home_todo_preview_list = QListWidget()
        pending_layout.addWidget(self.home_todo_preview_list)
        home_layout.addWidget(pending_box)

        inspection_box = QGroupBox("点検TODO")
        inspection_layout = QVBoxLayout(inspection_box)
        self.home_inspection_todo_preview_list = QListWidget()
        inspection_layout.addWidget(self.home_inspection_todo_preview_list)
        home_layout.addWidget(inspection_box)

        alert_box = QGroupBox("要確認プレビュー")
        alert_layout = QVBoxLayout(alert_box)
        self.home_alert_preview_list = QListWidget()
        alert_layout.addWidget(self.home_alert_preview_list)
        home_layout.addWidget(alert_box)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(home_content)
        return scroll

    def _build_dashboard_inspection_todo_panel(self):
        todo_content = QWidget()
        todo_layout = QVBoxLayout(todo_content)

        header_layout = QHBoxLayout()
        header_layout.addWidget(QLabel("点検TODO"))
        header_layout.addStretch()
        self.inspection_todo_filter_summary = QLabel("月内未完了を表示")
        self.inspection_todo_filter_summary.setStyleSheet("color: #666;")
        header_layout.addWidget(self.inspection_todo_filter_summary)
        header_widget = QWidget()
        header_widget.setLayout(header_layout)
        todo_layout.addWidget(header_widget)

        self.inspection_todo_tree = QTreeWidget()
        self.inspection_todo_tree.setHeaderHidden(True)
        self.inspection_todo_tree.setIndentation(18)
        self.inspection_todo_tree.setUniformRowHeights(True)
        self.inspection_todo_tree.setRootIsDecorated(True)
        self.inspection_todo_tree.itemChanged.connect(self.on_todo_tree_item_changed)
        self.inspection_todo_tree.itemClicked.connect(self.on_todo_tree_item_clicked)
        todo_layout.addWidget(self.inspection_todo_tree)

        return todo_content

    def _build_dashboard_todo_panel(self):
        todo_content = QWidget()
        todo_layout = QVBoxLayout(todo_content)

        header_layout = QHBoxLayout()
        header_layout.addWidget(QLabel("TODO"))
        header_layout.addStretch()
        self.todo_filter_summary = QLabel("月内未完了を表示")
        self.todo_filter_summary.setStyleSheet("color: #666;")
        header_layout.addWidget(self.todo_filter_summary)
        header_widget = QWidget()
        header_widget.setLayout(header_layout)
        todo_layout.addWidget(header_widget)

        filter_layout = QHBoxLayout()
        btn_all = QPushButton("すべて")
        btn_all.clicked.connect(lambda: self.set_todo_filter("all"))
        btn_month_open = QPushButton("月内未完了")
        btn_month_open.clicked.connect(lambda: self.set_todo_filter("month_open"))
        btn_done_today = QPushButton("本日完了")
        btn_done_today.clicked.connect(lambda: self.set_todo_filter("done_today"))
        filter_layout.addWidget(btn_all)
        filter_layout.addWidget(btn_month_open)
        filter_layout.addWidget(btn_done_today)
        filter_layout.addStretch()
        filter_widget = QWidget()
        filter_widget.setLayout(filter_layout)
        todo_layout.addWidget(filter_widget)

        self.todo_tree = QTreeWidget()
        self.todo_tree.setHeaderHidden(True)
        self.todo_tree.setIndentation(18)
        self.todo_tree.setUniformRowHeights(True)
        self.todo_tree.setRootIsDecorated(True)
        self.todo_tree.itemChanged.connect(self.on_todo_tree_item_changed)
        self.todo_tree.itemClicked.connect(self.on_todo_tree_item_clicked)
        todo_layout.addWidget(self.todo_tree)

        return todo_content

    def _build_dashboard_tasks_panel(self):
        tasks_content = QWidget()
        tasks_layout = QVBoxLayout(tasks_content)

        header_layout = QHBoxLayout()
        header_layout.addWidget(QLabel("案件一覧"))
        header_layout.addStretch()
        self.task_filter_summary = QLabel("本日の案件を表示")
        self.task_filter_summary.setStyleSheet("color: #666;")
        header_layout.addWidget(self.task_filter_summary)
        header_widget = QWidget()
        header_widget.setLayout(header_layout)
        tasks_layout.addWidget(header_widget)

        filter_layout = QHBoxLayout()
        btn_today = QPushButton("今日")
        btn_today.clicked.connect(lambda: self.set_task_filter("today"))
        btn_all = QPushButton("すべて")
        btn_all.clicked.connect(lambda: self.set_task_filter("all"))
        filter_layout.addWidget(btn_today)
        filter_layout.addWidget(btn_all)
        filter_layout.addStretch()
        filter_widget = QWidget()
        filter_widget.setLayout(filter_layout)
        tasks_layout.addWidget(filter_widget)

        self.task_dashboard_list = QListWidget()
        tasks_layout.addWidget(self.task_dashboard_list)

        return tasks_content

    def _build_dashboard_alerts_panel(self):
        alerts_content = QWidget()
        alerts_layout = QVBoxLayout(alerts_content)
        alert_guide = QLabel("契約情報との不一致や未登録だけを表示します。")
        alert_guide.setStyleSheet("color: #666;")
        alerts_layout.addWidget(alert_guide)
        self.alert_list = QListWidget()
        alerts_layout.addWidget(self.alert_list)
        return alerts_content

    def _build_dashboard_settings_panel(self):
        settings_content = QWidget()
        settings_layout_root = QVBoxLayout(settings_content)

        settings_box = QGroupBox("CRM連携設定")
        settings_layout = QFormLayout(settings_box)
        manual_login_note = QLabel("ログインはChromeで手動で行ってください。ログイン後の画面から自動取得します。接続ポートは 9222 固定です。")
        manual_login_note.setWordWrap(True)
        manual_login_note.setStyleSheet("color: #666;")

        settings_layout.addRow("CRMログインURL", self.crm_url_input)
        settings_layout.addRow("対象ページURL", self.target_page_url_input)
        settings_layout.addRow("行動予定URL", self.action_schedule_url_input)
        settings_layout.addRow("契約一覧URL", self.secondary_page_url_input)
        settings_layout.addRow("工事予定表用担当者名", self.primary_assignee_name_input)
        settings_layout.addRow("工事一覧用担当者名", self.secondary_assignee_name_input)
        settings_layout.addRow("行動予定用担当者名", self.inspection_assignee_name_input)
        settings_layout.addRow("ログインID", self.user_id_input)
        settings_layout.addRow("パスワード", self.password_input)
        settings_layout.addRow("", manual_login_note)
        settings_layout.addRow("翌週リンクセレクタ", self.next_week_selector_input)
        settings_layout.addRow("何週間先まで確認", self.weeks_to_scan_input)
        settings_layout.addRow("点検TODO対象月", self.inspection_month_offset_input)
        settings_layout.addRow("毎日自動更新時刻", self.auto_refresh_time_input.widget)
        settings_layout.addRow("デバッグ用ポート", self.debugger_port_input)
        settings_layout.addRow("", self.use_debug_port_checkbox)
        settings_layout.addRow("", self.keep_browser_open_checkbox)

        settings_buttons = QHBoxLayout()
        self.btn_save_crm_settings = QPushButton("CRM設定を保存")
        self.btn_save_crm_settings.clicked.connect(self.save_crm_settings)
        self.btn_refresh_from_settings = QPushButton("CRMから更新")
        self.btn_refresh_from_settings.clicked.connect(self.refresh_dashboard)
        settings_buttons.addWidget(self.btn_save_crm_settings)
        settings_buttons.addWidget(self.btn_refresh_from_settings)
        settings_buttons.addStretch()
        settings_button_widget = QWidget()
        settings_button_widget.setLayout(settings_buttons)
        settings_layout.addRow(settings_button_widget)
        settings_layout_root.addWidget(settings_box)

        log_header = QHBoxLayout()
        log_header.addWidget(QLabel(f"抽出ログ / 版: {self.APP_VERSION}"))
        log_header.addStretch()
        self.copy_log_button = QPushButton("ログをコピー")
        self.copy_log_button.clicked.connect(self.copy_debug_log)
        log_header.addWidget(self.copy_log_button)
        log_header_widget = QWidget()
        log_header_widget.setLayout(log_header)
        settings_layout_root.addWidget(log_header_widget)

        self.debug_log = QTextEdit()
        self.debug_log.setReadOnly(True)
        self.debug_log.setMaximumHeight(180)
        settings_layout_root.addWidget(self.debug_log)
        settings_layout_root.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(settings_content)
        return scroll

    def _build_rpa_tab(self):
        rpa_tab = QWidget()
        rpa_layout = QVBoxLayout(rpa_tab)

        record_box = QGroupBox("操作の録画")
        record_layout = QHBoxLayout(record_box)
        self.btn_record_start = QPushButton("録画を開始")
        self.btn_record_start.clicked.connect(self.start_recording)
        self.btn_record_stop = QPushButton("録画を停止")
        self.btn_record_stop.setEnabled(False)
        self.btn_record_stop.clicked.connect(self.stop_recording)
        record_layout.addWidget(self.btn_record_start)
        record_layout.addWidget(self.btn_record_stop)
        rpa_layout.addWidget(record_box)

        task_box = QGroupBox("保存済みタスク")
        task_layout = QVBoxLayout(task_box)
        task_layout.addWidget(QLabel("記録済みの操作や追加アクションを選択して実行できます。"))
        self.task_list = QListWidget()
        task_layout.addWidget(self.task_list)

        task_ops = QHBoxLayout()
        self.btn_play = QPushButton("選択したタスクを実行")
        self.btn_play.clicked.connect(self.play_selected_task)
        self.btn_delete = QPushButton("選択したタスクを削除")
        self.btn_delete.clicked.connect(self.delete_selected_task)
        task_ops.addWidget(self.btn_play)
        task_ops.addWidget(self.btn_delete)
        task_layout.addLayout(task_ops)
        rpa_layout.addWidget(task_box)
        return rpa_tab

    def _build_workflow_tab(self):
        workflow_tab = QWidget()
        workflow_layout = QVBoxLayout(workflow_tab)
        workflow_layout.addWidget(QLabel("複数のタスクを順番に並べて、まとめて実行できます。"))

        self.workflow_list = QListWidget()
        workflow_layout.addWidget(self.workflow_list)

        wf_ops = QHBoxLayout()
        self.btn_add_to_wf = QPushButton("選択タスクを追加")
        self.btn_add_to_wf.clicked.connect(self.add_task_to_workflow)
        self.btn_clear_wf = QPushButton("一覧をクリア")
        self.btn_clear_wf.clicked.connect(self.clear_workflow)
        self.btn_run_wf = QPushButton("ワークフローを実行")
        self.btn_run_wf.clicked.connect(self.run_workflow)
        wf_ops.addWidget(self.btn_add_to_wf)
        wf_ops.addWidget(self.btn_clear_wf)
        wf_ops.addWidget(self.btn_run_wf)
        workflow_layout.addLayout(wf_ops)
        return workflow_tab

    def _build_advanced_tab(self):
        container = QWidget()
        container_layout = QVBoxLayout(container)
        container_layout.addWidget(QLabel("補助操作を用途ごとに分けて登録できます。"))

        advanced_tabs = QTabWidget()
        advanced_tabs.addTab(self._build_ui_actions_tab(), "画面操作")
        advanced_tabs.addTab(self._build_web_actions_tab(), "Web操作")
        advanced_tabs.addTab(self._build_wait_actions_tab(), "待機")
        container_layout.addWidget(advanced_tabs)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(container)
        return scroll

    def _build_ui_actions_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        click_box = QGroupBox("画面部品のクリック")
        click_form = QFormLayout(click_box)
        self.ui_win_title = QLineEdit()
        self.ui_win_title.setPlaceholderText("例: メモ帳")
        self.ui_elem_name = QLineEdit()
        self.ui_elem_name.setPlaceholderText("例: 保存")
        click_form.addRow("ウィンドウ名", self.ui_win_title)
        click_form.addRow("部品名", self.ui_elem_name)
        btn_ui_click = QPushButton("クリック操作を保存")
        btn_ui_click.clicked.connect(self.add_ui_click_action)
        click_form.addRow(btn_ui_click)
        layout.addWidget(click_box)

        type_box = QGroupBox("画面部品への文字入力")
        type_form = QFormLayout(type_box)
        self.ui_text = QLineEdit()
        self.ui_text.setPlaceholderText("入力したい文字列")
        type_form.addRow("入力文字", self.ui_text)
        btn_ui_type = QPushButton("文字入力操作を保存")
        btn_ui_type.clicked.connect(self.add_ui_type_action)
        type_form.addRow(btn_ui_type)
        layout.addWidget(type_box)
        layout.addStretch()
        return tab

    def _build_web_actions_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        browser_box = QGroupBox("ブラウザの起動・接続")
        browser_form = QFormLayout(browser_box)
        self.web_url = QLineEdit()
        self.web_url.setPlaceholderText("https://example.com")
        self.debugger_port = QSpinBox()
        self.debugger_port.setRange(0, 65535)
        self.debugger_port.setValue(self.DEFAULT_DEBUG_PORT)
        self.debugger_port.setEnabled(False)
        self.debugger_port.setToolTip("Chrome接続ポートは 9222 固定です。")
        browser_form.addRow("URL", self.web_url)
        browser_form.addRow("デバッグ用ポート", self.debugger_port)
        btn_web_open = QPushButton("ブラウザを起動または接続して保存")
        btn_web_open.clicked.connect(self.run_web_open_action)
        browser_form.addRow(btn_web_open)
        layout.addWidget(browser_box)

        popup_box = QGroupBox("別ウィンドウへの切り替え")
        popup_layout = QVBoxLayout(popup_box)
        popup_layout.addWidget(QLabel("ポップアップや新しいタブが開いた後に切り替えるための操作です。"))
        btn_switch_win = QPushButton("切り替え操作を保存")
        btn_switch_win.clicked.connect(self.run_switch_window)
        popup_layout.addWidget(btn_switch_win)
        layout.addWidget(popup_box)
        layout.addStretch()
        return tab

    def _build_wait_actions_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        wait_box = QGroupBox("待機時間の追加")
        wait_form = QFormLayout(wait_box)
        self.wait_seconds = QSpinBox()
        self.wait_seconds.setRange(1, 3600)
        self.wait_seconds.setSuffix(" 秒")
        wait_form.addRow("待機時間", self.wait_seconds)
        btn_add_wait = QPushButton("待機操作を保存")
        btn_add_wait.clicked.connect(self.add_wait_action)
        wait_form.addRow(btn_add_wait)
        layout.addWidget(wait_box)
        layout.addStretch()
        return tab


    # --- RPA Control ---
    def start_recording(self):
        self.btn_record_start.setEnabled(False)
        self.btn_record_stop.setEnabled(True)
        self.recorder.start()
        self.statusBar().showMessage("録画中...")

    def stop_recording(self):
        self.btn_record_start.setEnabled(True)
        self.btn_record_stop.setEnabled(False)
        actions = self.recorder.stop()
        self.statusBar().showMessage(f"録画停止: {len(actions)} アクション記録")
        
        task_name = f"録画タスク_{int(time.time())}"
        tasks = self.storage.load_tasks()
        tasks.append({"name": task_name, "actions": actions})
        self.storage.save_tasks(tasks)
        self.refresh_task_list()

    def refresh_task_list(self):
        self.task_list.clear()
        tasks = self.storage.load_tasks()
        for task in tasks:
            self.task_list.addItem(task["name"])

    def play_selected_task(self):
        current_item = self.task_list.currentItem()
        if not current_item:
            QMessageBox.warning(self, "警告", "タスクを選択してください。")
            return
        
        task_name = current_item.text()
        tasks = self.storage.load_tasks()
        task = next((t for t in tasks if t["name"] == task_name), None)
        
        if task:
            self.statusBar().showMessage(f"実行中: {task_name}")
            self.play_thread = PlayThread(self.player, task["actions"])
            self.play_thread.finished.connect(lambda: self.statusBar().showMessage(f"完了: {task_name}"))
            self.play_thread.error.connect(lambda e: QMessageBox.critical(self, "エラー", f"実行エラー: {e}"))
            self.play_thread.start()

    def delete_selected_task(self):
        current_item = self.task_list.currentItem()
        if not current_item: return
        task_name = current_item.text()
        tasks = self.storage.load_tasks()
        tasks = [t for t in tasks if t["name"] != task_name]
        self.storage.save_tasks(tasks)
        self.refresh_task_list()

    # --- Workflow ---
    def add_task_to_workflow(self):
        current_item = self.task_list.currentItem()
        if not current_item:
            QMessageBox.warning(self, "警告", "追加するタスクを選択してください。")
            return
        
        task_name = current_item.text()
        workflow = self.storage.load_workflows()
        workflow.append({"task_name": task_name})
        self.storage.save_workflows(workflow)
        self.refresh_workflow_list()

    def clear_workflow(self):
        self.storage.save_workflows([])
        self.refresh_workflow_list()

    def refresh_workflow_list(self):
        self.workflow_list.clear()
        workflow = self.storage.load_workflows()
        for item in workflow:
            self.workflow_list.addItem(item["task_name"])

    def run_workflow(self):
        workflow = self.storage.load_workflows()
        if not workflow:
            QMessageBox.warning(self, "警告", "ワークフローが空です。")
            return
        
        all_tasks = self.storage.load_tasks()
        self.statusBar().showMessage("ワークフロー実行中...")
        self.wf_thread = WorkflowThread(self.player, workflow, all_tasks)
        self.wf_thread.finished.connect(lambda: self.statusBar().showMessage("ワークフロー完了"))
        self.wf_thread.error.connect(lambda e: QMessageBox.critical(self, "エラー", f"ワークフローエラー: {e}"))
        self.wf_thread.start()

    # --- Advanced Actions ---
    def add_ui_click_action(self):
        action = {
            "action": "ui_click",
            "window_title": self.ui_win_title.text(),
            "element_name": self.ui_elem_name.text(),
            "timestamp": 0
        }
        self._save_custom_action("画面クリック", action)

    def add_ui_type_action(self):
        action = {
            "action": "ui_type",
            "window_title": self.ui_win_title.text(),
            "element_name": self.ui_elem_name.text(),
            "text": self.ui_text.text(),
            "timestamp": 0
        }
        self._save_custom_action("画面入力", action)

    def run_web_open_action(self):
        port = self.DEFAULT_DEBUG_PORT
        action = {
            "action": "web_open",
            "url": self.web_url.text(),
            "debugger_port": port if port > 0 else None,
            "timestamp": 0
        }
        self.statusBar().showMessage("ブラウザを起動/接続中...")
        try:
            self.player.play([action])
            self._save_custom_action("ブラウザ起動", action)
        except Exception as e:
            QMessageBox.critical(self, "エラー", str(e))

    def run_switch_window(self):
        action = {
            "action": "web_switch",
            "timestamp": 0
        }
        self.statusBar().showMessage("ポップアップに切り替え中...")
        try:
            self.player.play([action])
            self._save_custom_action("画面切替", action)
        except Exception as e:
            QMessageBox.critical(self, "エラー", str(e))

    def add_wait_action(self):

        action = {
            "action": "wait",
            "seconds": self.wait_seconds.value(),
            "timestamp": 0
        }
        self._save_custom_action("待機", action)

    def _save_custom_action(self, prefix, action):
        task_name = f"{prefix}_{int(time.time())}"
        tasks = self.storage.load_tasks()
        tasks.append({"name": task_name, "actions": [action]})
        self.storage.save_tasks(tasks)
        self.refresh_task_list()
        QMessageBox.information(self, "成功", f"アクション '{task_name}' を保存しました。")

    # --- Dashboard ---
    def load_crm_settings(self):
        settings = self.crm_settings or {}
        self.crm_url_input.setText(settings.get("crm_url", ""))
        self.target_page_url_input.setText(settings.get("target_page_url", ""))
        self.action_schedule_url_input.setText(settings.get("action_schedule_url", ""))
        self.primary_assignee_name_input.setText(settings.get("primary_assignee_name", settings.get("assignee_name", "")))
        self.secondary_assignee_name_input.setText(settings.get("secondary_assignee_name", ""))
        self.inspection_assignee_name_input.setText(
            settings.get("inspection_assignee_name", settings.get("secondary_assignee_name", ""))
        )
        self.user_id_input.setText(settings.get("user_id", ""))
        self.password_input.setText(settings.get("password", ""))
        self.secondary_page_url_input.setText(settings.get("secondary_page_url", ""))
        self.next_week_selector_input.setText(settings.get("next_week_selector", "partial_link=1週間後"))
        self.debugger_port_input.setValue(self.DEFAULT_DEBUG_PORT)
        self.weeks_to_scan_input.setValue(int(settings.get("weeks_to_scan", 4) or 4))
        self.inspection_month_offset_input.setCurrentIndex(int(settings.get("inspection_month_offset", 0) or 0))
        self.auto_refresh_time_input.set_value(settings.get("auto_refresh_time", "09:00"))
        self.use_debug_port_checkbox.setChecked(True)
        self.keep_browser_open_checkbox.setChecked(bool(settings.get("keep_browser_open", True)))

    def collect_crm_settings(self):
        return {
            "crm_url": self.crm_url_input.text().strip(),
            "target_page_url": self.target_page_url_input.text().strip(),
            "action_schedule_url": self.action_schedule_url_input.text().strip(),
            "primary_assignee_name": self.primary_assignee_name_input.text().strip(),
            "secondary_assignee_name": self.secondary_assignee_name_input.text().strip(),
            "inspection_assignee_name": self.inspection_assignee_name_input.text().strip(),
            "user_id": self.user_id_input.text().strip(),
            "password": self.password_input.text(),
            "secondary_page_url": self.secondary_page_url_input.text().strip(),
            "next_week_selector": self.next_week_selector_input.text().strip(),
            "debugger_port": self.DEFAULT_DEBUG_PORT,
            "weeks_to_scan": self.weeks_to_scan_input.value(),
            "inspection_month_offset": self.inspection_month_offset_input.currentData(),
            "auto_refresh_time": self.auto_refresh_time_input.value(),
            "use_debug_port": True,
            "keep_browser_open": self.keep_browser_open_checkbox.isChecked(),
        }

    def persist_crm_settings(self, show_message=False):
        self.crm_settings = self.collect_crm_settings()
        self.storage.save_settings(self.crm_settings)
        self.schedule_next_refresh()
        if show_message:
            QMessageBox.information(self, "保存完了", "CRM連携設定を保存しました。")

    def save_crm_settings(self):
        self.persist_crm_settings(show_message=True)

    def run_scheduled_refresh(self):
        self.refresh_dashboard(notify_after_refresh=True)

    def refresh_dashboard(self, notify_after_refresh=False):
        self.notify_after_refresh = bool(notify_after_refresh)
        self.persist_crm_settings(show_message=False)
        self.dashboard_tasks_cache = []
        self._clear_dashboard_views()
        self.debug_log.clear()
        self.statusBar().showMessage("CRMから情報を取得しています...")
        self.btn_refresh_dash.setEnabled(False)
        self.btn_refresh_from_settings.setEnabled(False)
        self.dashboard_thread = DashboardRefreshThread(self.extractor, self.crm_settings)
        self.dashboard_thread.finished.connect(self.on_dashboard_loaded)
        self.dashboard_thread.error.connect(self.on_dashboard_error)
        self.dashboard_thread.start()

    def on_dashboard_loaded(self, tasks):
        self.btn_refresh_dash.setEnabled(True)
        self.btn_refresh_from_settings.setEnabled(True)
        self.debug_log.setPlainText("\n".join(self.extractor.last_debug_lines))
        self.save_debug_log_to_file()
        self.dashboard_tasks_cache = tasks or self.storage.get_internal_tasks()
        self.populate_dashboard(self.dashboard_tasks_cache)
        if self.notify_after_refresh:
            self.show_todo_notifications()
        self.notify_after_refresh = False
        self.statusBar().showMessage("ダッシュボードを更新しました。")

    def on_dashboard_error(self, message):
        self.btn_refresh_dash.setEnabled(True)
        self.btn_refresh_from_settings.setEnabled(True)
        self.debug_log.setPlainText("\n".join(self.extractor.last_debug_lines))
        self.save_debug_log_to_file()
        self.dashboard_tasks_cache = self.storage.get_internal_tasks()
        self.populate_dashboard(self.dashboard_tasks_cache)
        self.notify_after_refresh = False
        QMessageBox.warning(self, "CRM更新エラー", message)

    def copy_debug_log(self):
        QApplication.clipboard().setText(self.debug_log.toPlainText())
        self.statusBar().showMessage("抽出ログをコピーしました。", 3000)

    def save_debug_log_to_file(self):
        log_path = os.path.join(self.storage.data_dir, "last_debug_log.txt")
        try:
            with open(log_path, "w", encoding="utf-8") as f:
                f.write(self.debug_log.toPlainText())
            self.statusBar().showMessage(f"抽出ログを保存しました: {log_path}", 3000)
        except OSError:
            pass

    def open_todo_view(self, mode):
        self.set_todo_filter(mode)
        self.tabs.setCurrentIndex(0)
        self.dashboard_sections.setCurrentWidget(self.todo_dashboard_tab)

    def open_inspection_todo_view(self):
        self.tabs.setCurrentIndex(0)
        self.dashboard_sections.setCurrentWidget(self.inspection_todo_dashboard_tab)

    def open_task_view(self, mode):
        self.set_task_filter(mode)
        self.tabs.setCurrentIndex(0)
        self.dashboard_sections.setCurrentWidget(self.tasks_dashboard_tab)

    def open_alert_view(self):
        self.tabs.setCurrentIndex(0)
        self.dashboard_sections.setCurrentWidget(self.alerts_dashboard_tab)

    def set_todo_filter(self, mode):
        self.todo_filter_mode = mode
        self._refresh_todo_main_list()

    def set_task_filter(self, mode):
        self.task_filter_mode = mode
        self._refresh_task_main_list()

    def populate_dashboard(self, tasks):
        self.dashboard_tasks_cache = tasks or []
        self._refresh_home_view()
        self._refresh_todo_main_list()
        self._refresh_inspection_todo_list()
        self._refresh_task_main_list()
        self._refresh_alert_list()
        self._refresh_dashboard_tab_labels()

    def _clear_dashboard_views(self):
        self.todo_tree.clear()
        self.inspection_todo_tree.clear()
        self.alert_list.clear()
        self.task_dashboard_list.clear()
        self.home_today_task_list.clear()
        self.home_todo_preview_list.clear()
        self.home_inspection_todo_preview_list.clear()
        self.home_alert_preview_list.clear()
        self.card_today_tasks.setText("本日の案件\n0件\nクリックで確認")
        self.card_completed_today.setText("本日完了TODO\n0件\nクリックで確認")
        self.card_month_open.setText("月内未完了TODO\n0件\nクリックで確認")
        self.card_inspection_open.setText("点検TODO\n0件\nクリックで確認")
        self.card_alerts.setText("要確認\n0件\nクリックで確認")

    def _populate_todo_tree(self, tree_widget, rows, empty_message):
        tree_widget.clear()
        if not rows:
            empty_item = QTreeWidgetItem([empty_message])
            empty_item.setFlags(Qt.ItemIsEnabled)
            tree_widget.addTopLevelItem(empty_item)
            return
        self._todo_tree_populating = True
        tree_widget.blockSignals(True)
        try:
            for group in self._group_todo_rows(rows):
                parent_item = QTreeWidgetItem([self._build_todo_group_label(group)])
                parent_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                parent_item.setData(0, Qt.UserRole, {"kind": "group", "parent_key": group["parent_key"]})
                parent_item.setToolTip(0, group["tooltip"])
                if group["has_alert"]:
                    parent_item.setForeground(0, QColor("#b00020"))
                tree_widget.addTopLevelItem(parent_item)
                parent_item.setExpanded(True)

                for task in group["todos"]:
                    child_item = QTreeWidgetItem([self._format_todo_child_line(task)])
                    child_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
                    child_item.setCheckState(0, Qt.Checked if bool(task.get("is_checked")) else Qt.Unchecked)
                    child_item.setData(0, Qt.UserRole, {"kind": "todo", "task_key": task.get("task_key")})
                    child_item.setToolTip(0, task.get("detail") or "")
                    if task.get("alert_message"):
                        child_item.setForeground(0, QColor("#b00020"))
                    parent_item.addChild(child_item)
        finally:
            tree_widget.blockSignals(False)
            self._todo_tree_populating = False

    def _get_today_text(self):
        return QDate.currentDate().toString("yyyy/MM/dd")

    def _get_current_month_prefix(self):
        return QDate.currentDate().toString("yyyy/MM")

    def _task_rows(self, task_group=None):
        rows = [task for task in self.dashboard_tasks_cache if (task.get("category") or "").upper() == "TASK"]
        if task_group:
            rows = [task for task in rows if (task.get("task_group") or "construction") == task_group]
        return rows

    def _todo_rows(self, task_group=None):
        rows = [task for task in self.dashboard_tasks_cache if (task.get("category") or "").upper() == "TODO"]
        if task_group:
            rows = [task for task in rows if (task.get("task_group") or "construction") == task_group]
        return rows

    def _alert_rows(self):
        return [task for task in self._task_rows("construction") if task.get("alert_message")]

    def _filtered_todo_rows(self, task_group="construction"):
        today = self._get_today_text()
        month_prefix = self._get_current_month_prefix()
        todo_rows = self._todo_rows(task_group)
        if self.todo_filter_mode == "done_today":
            return [task for task in todo_rows if bool(task.get("is_checked")) and (task.get("deadline") or "") == today]
        if self.todo_filter_mode == "month_open":
            return [
                task for task in todo_rows
                if not bool(task.get("is_checked")) and (task.get("deadline") or "").startswith(month_prefix)
            ]
        return todo_rows

    def _filtered_task_rows(self):
        today = self._get_today_text()
        task_rows = self._task_rows("construction")
        if self.task_filter_mode == "today":
            return [task for task in task_rows if (task.get("deadline") or "") == today]
        return task_rows

    def _refresh_home_view(self):
        today = self._get_today_text()
        month_prefix = self._get_current_month_prefix()
        task_rows = self._task_rows("construction")
        todo_rows = self._todo_rows("construction")
        inspection_todo_rows = self._todo_rows("inspection")
        alert_rows = self._alert_rows()

        today_tasks = [task for task in task_rows if (task.get("deadline") or "") == today]
        done_today = [task for task in todo_rows if bool(task.get("is_checked")) and (task.get("deadline") or "") == today]
        month_open = [
            task for task in todo_rows
            if not bool(task.get("is_checked")) and (task.get("deadline") or "").startswith(month_prefix)
        ]
        inspection_open = [
            task for task in inspection_todo_rows
            if not bool(task.get("is_checked")) and (task.get("deadline") or "").startswith(month_prefix)
        ]

        self.card_today_tasks.setText(f"本日の案件\n{len(today_tasks)}件\nクリックで案件一覧へ")
        self.card_completed_today.setText(f"本日完了TODO\n{len(done_today)}件\nクリックでTODO内訳へ")
        self.card_month_open.setText(f"月内未完了TODO\n{len(month_open)}件\nクリックでTODO内訳へ")
        self.card_inspection_open.setText(f"点検TODO\n{len(inspection_open)}件\nクリックで内訳へ")
        self.card_alerts.setText(f"要確認\n{len(alert_rows)}件\nクリックで確認へ")

        self._populate_simple_list(
            self.home_today_task_list,
            today_tasks[:6],
            lambda task: self._format_task_line(task, compact=True),
            "本日の案件はありません。",
        )
        self._populate_todo_preview_list(self.home_todo_preview_list, month_open, "月内未完了TODOはありません。")
        self._populate_todo_preview_list(
            self.home_inspection_todo_preview_list,
            inspection_open,
            "点検TODOはありません。",
        )
        self._populate_simple_list(
            self.home_alert_preview_list,
            alert_rows[:6],
            lambda task: self._format_alert_line(task),
            "要確認はありません。",
        )

    def _refresh_todo_main_list(self):
        self.todo_tree.clear()
        label_map = {
            "all": "TODOをすべて表示",
            "month_open": "月内未完了TODOを表示",
            "done_today": "本日完了TODOを表示",
        }
        self.todo_filter_summary.setText(label_map.get(self.todo_filter_mode, "TODOを表示"))
        rows = self._filtered_todo_rows("construction")
        self._populate_todo_tree(self.todo_tree, rows, "対象のTODOはありません。")

    def _refresh_inspection_todo_list(self):
        month_prefix = self._get_current_month_prefix()
        rows = [
            task for task in self._todo_rows("inspection")
            if not bool(task.get("is_checked")) and (task.get("deadline") or "").startswith(month_prefix)
        ]
        self.inspection_todo_filter_summary.setText("月内の点検TODOを表示")
        self._populate_todo_tree(self.inspection_todo_tree, rows, "対象の点検TODOはありません。")

    def _refresh_task_main_list(self):
        self.task_dashboard_list.clear()
        self.task_filter_summary.setText("本日の案件を表示" if self.task_filter_mode == "today" else "すべての案件を表示")
        rows = self._filtered_task_rows()
        if not rows:
            self.task_dashboard_list.addItem("対象の案件はありません。")
            return
        for task in rows:
            item = QListWidgetItem(self._format_task_line(task))
            item.setToolTip(task.get("detail") or "")
            if task.get("alert_message"):
                item.setForeground(QColor("#b00020"))
            self.task_dashboard_list.addItem(item)

    def _refresh_alert_list(self):
        self.alert_list.clear()
        rows = self._alert_rows()
        if not rows:
            self.alert_list.addItem("要確認の案件はありません。")
            return
        for task in rows:
            self._add_alert_item(task)

    def _refresh_dashboard_tab_labels(self):
        today_count = len([task for task in self._task_rows("construction") if (task.get("deadline") or "") == self._get_today_text()])
        month_open_count = len(self._filtered_todo_rows("construction")) if self.todo_filter_mode == "month_open" else len([
            task for task in self._todo_rows("construction")
            if not bool(task.get("is_checked")) and (task.get("deadline") or "").startswith(self._get_current_month_prefix())
        ])
        inspection_open_count = len([
            task for task in self._todo_rows("inspection")
            if not bool(task.get("is_checked")) and (task.get("deadline") or "").startswith(self._get_current_month_prefix())
        ])
        alert_count = len(self._alert_rows())
        self.dashboard_sections.setTabText(0, "ホーム")
        self.dashboard_sections.setTabText(1, f"TODO ({month_open_count})")
        self.dashboard_sections.setTabText(2, f"点検TODO ({inspection_open_count})")
        self.dashboard_sections.setTabText(3, f"案件一覧 ({today_count})")
        self.dashboard_sections.setTabText(4, f"要確認 ({alert_count})")
        self.dashboard_sections.setTabText(5, "CRM設定")

    def show_todo_notifications(self):
        done_today_count = len([
            task for task in self._todo_rows("construction")
            if bool(task.get("is_checked")) and (task.get("deadline") or "") == self._get_today_text()
        ])
        month_open_count = len([
            task for task in self._todo_rows("construction")
            if not bool(task.get("is_checked")) and (task.get("deadline") or "").startswith(self._get_current_month_prefix())
        ])

        notifications = []
        if done_today_count > 0:
            notifications.append({
                "title": "本日完了TODOのお知らせ",
                "message": f"本日の担当完了タスクが {done_today_count} 件あります。クリックで内訳を表示します。",
                "action": "done_today",
            })
        if month_open_count > 0:
            notifications.append({
                "title": "月内未完了TODOのお知らせ",
                "message": f"月内未完了タスクが {month_open_count} 件あります。クリックで内訳を表示します。",
                "action": "month_open",
            })

        self._queue_notifications(notifications)

    def _queue_notifications(self, notifications):
        if not self.tray_icon or not notifications:
            return
        self.notification_queue.extend(notifications)
        if not self.notification_timer.isActive():
            self._show_next_notification()

    def _show_next_notification(self):
        if not self.tray_icon:
            return
        if not self.notification_queue:
            self.pending_notification_action = ""
            return
        notification = self.notification_queue.pop(0)
        self.pending_notification_action = notification.get("action", "")
        self.tray_icon.showMessage(
            notification.get("title", "社内業務RPAツール"),
            notification.get("message", ""),
            QSystemTrayIcon.Information,
            8000,
        )
        self.notification_timer.start(8500)

    def on_notification_clicked(self):
        action = self.pending_notification_action
        self.pending_notification_action = ""
        if self.notification_timer.isActive():
            self.notification_timer.stop()
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if action == "done_today":
            self.open_todo_view("done_today")
        elif action == "month_open":
            self.open_todo_view("month_open")

    def _populate_simple_list(self, widget, rows, formatter, empty_message):
        widget.clear()
        if not rows:
            widget.addItem(empty_message)
            return
        for row in rows:
            item = QListWidgetItem(formatter(row))
            item.setToolTip(row.get("detail") or "")
            if row.get("alert_message"):
                item.setForeground(QColor("#b00020"))
            widget.addItem(item)

    def _format_task_line(self, task, compact=False):
        customer_name = task.get("customer_name") or task.get("name") or "案件名未取得"
        assignee = task.get("assignee") or "未設定"
        deadline = task.get("deadline") or "未設定"
        start_time = task.get("start_time") or "未設定"
        area_name = task.get("area_name") or "未取得"
        task_subtype = task.get("task_subtype") or ""
        if compact:
            compact_parts = [f"{deadline} {start_time}", customer_name]
            if task_subtype:
                compact_parts.append(task_subtype)
            compact_parts.append(area_name)
            return " / ".join(compact_parts)
        return (
            f"[{task.get('priority') or '中'}] 案件: {customer_name} / 担当: {assignee} / "
            f"日付: {deadline} / 時間: {start_time} / "
            f"{'区分: ' + task_subtype + ' / ' if task_subtype else ''}"
            f"地域: {area_name} / 状態: {task.get('status')}"
        )

    def _format_todo_line(self, task):
        customer_name = task.get("customer_name") or task.get("name") or "案件名未取得"
        return f"{task.get('name')} / {customer_name} / {task.get('deadline') or '未設定'} {task.get('start_time') or '未設定'}"

    def _format_alert_line(self, task):
        customer_name = task.get("customer_name") or task.get("name") or "案件名未取得"
        task_subtype = task.get("task_subtype") or ""
        if task_subtype:
            return f"{task.get('deadline') or '未設定'} {task.get('start_time') or '未設定'} / {customer_name} / {task_subtype}"
        return f"{task.get('deadline') or '未設定'} {task.get('start_time') or '未設定'} / {customer_name}"

    def _populate_todo_preview_list(self, widget, rows, empty_message):
        widget.clear()
        groups = self._group_todo_rows(rows)[:6]
        if not groups:
            widget.addItem(empty_message)
            return
        for group in groups:
            item = QListWidgetItem(self._build_todo_group_label(group, include_count=False))
            item.setToolTip(group["tooltip"])
            if group["has_alert"]:
                item.setForeground(QColor("#b00020"))
            widget.addItem(item)

    def _group_todo_rows(self, rows):
        parent_tasks = {task.get("task_key"): task for task in self._task_rows() if task.get("task_key")}
        grouped = {}
        for task in rows:
            parent_key = task.get("parent_key") or task.get("task_key") or ""
            if parent_key not in grouped:
                parent_task = parent_tasks.get(parent_key) or task
                grouped[parent_key] = {
                    "parent_key": parent_key,
                    "parent_task": parent_task,
                    "todos": [],
                    "has_alert": bool(parent_task.get("alert_message")),
                }
            grouped[parent_key]["todos"].append(task)
            if task.get("alert_message"):
                grouped[parent_key]["has_alert"] = True

        groups = list(grouped.values())
        for group in groups:
            group["tooltip"] = self._build_todo_group_tooltip(group)
        return groups

    def _build_todo_group_label(self, group, include_count=True):
        parent_task = group.get("parent_task") or {}
        deadline = self._format_compact_deadline(parent_task.get("deadline"))
        start_time = (parent_task.get("start_time") or "").strip() or "時刻未定"
        task_group = (parent_task.get("task_group") or "construction").lower()
        if task_group == "inspection":
            customer_name = self._format_inspection_customer_label(parent_task)
            inspection_type = self._clean_inspection_text(self._extract_inspection_type(parent_task.get("detail", "")))
        else:
            customer_name = self._short_customer_name(parent_task.get("customer_name") or parent_task.get("name"))
            inspection_type = ""
        open_count = len([task for task in group.get("todos", []) if not bool(task.get("is_checked"))])
        total_count = len(group.get("todos", []))
        label = f"{deadline} {start_time} {customer_name}"
        if inspection_type:
            label = f"{label} / {inspection_type}"
        if include_count:
            if open_count and open_count != total_count:
                return f"{label} ({open_count}/{total_count}件)"
            return f"{label} ({total_count}件)"
        return label

    def _build_todo_group_tooltip(self, group):
        parent_task = group.get("parent_task") or {}
        task_group = (parent_task.get("task_group") or "construction").lower()
        customer_name = parent_task.get("customer_name") or parent_task.get("name") or "案件名未取得"
        if task_group == "inspection":
            customer_name = self._format_inspection_customer_label(parent_task)
        tooltip_parts = [
            f"案件: {customer_name}",
            f"日付: {parent_task.get('deadline') or '未設定'}",
            f"時間: {parent_task.get('start_time') or '未設定'}",
            f"地域: {parent_task.get('area_name') or '未取得'}",
        ]
        if parent_task.get("task_subtype"):
            tooltip_parts.append(f"区分: {parent_task.get('task_subtype')}")
        todo_names = [task.get("name") or "TODO" for task in group.get("todos", [])]
        tooltip_parts.append(f"TODO: {', '.join(todo_names)}")
        if parent_task.get("detail"):
            tooltip_parts.append(parent_task["detail"])
        return "\n".join(tooltip_parts)

    def _format_todo_child_line(self, task):
        return task.get("name") or "TODO"

    def _extract_inspection_type(self, detail):
        for part in (detail or "").split(" / "):
            if part.startswith("区分: "):
                return part.replace("区分: ", "", 1).strip()
        return ""

    def _clean_inspection_text(self, value):
        text = (value or "").replace("地図", "").strip()
        text = text.replace("(2件)", "").replace("(3件)", "").replace("(4件)", "").strip()
        if " / " in text:
            text = text.split(" / ", 1)[0].strip()
        return text

    def _format_inspection_customer_label(self, task):
        area_name = self._clean_inspection_text(task.get("area_name") or "")
        customer_name = self._clean_inspection_text(task.get("customer_name") or task.get("name") or "")
        if "県" in customer_name or "地図" in customer_name:
            customer_name = ""
        label = " ".join([part for part in [area_name, customer_name] if part]).strip()
        if label:
            return label
        return self._short_customer_name(task.get("customer_name") or task.get("name"))

    def _format_compact_deadline(self, value):
        date = QDate.fromString(value or "", "yyyy/MM/dd")
        if date.isValid():
            return date.toString("MM月dd日")
        return value or "日付未設定"

    def _short_customer_name(self, value):
        text = (value or "").replace("様", "").strip()
        for separator in ("　", " "):
            if separator in text:
                first = text.split(separator, 1)[0].strip()
                if first:
                    return first
        if not text:
            return "案件"
        return text[:8]

    def on_todo_tree_item_clicked(self, item, column):
        payload = item.data(0, Qt.UserRole) or {}
        if payload.get("kind") == "group":
            item.setExpanded(not item.isExpanded())

    def on_todo_tree_item_changed(self, item, column):
        if self._todo_tree_populating:
            return
        payload = item.data(0, Qt.UserRole) or {}
        if payload.get("kind") != "todo":
            return
        self.on_todo_checked(payload.get("task_key"), item.checkState(0) == Qt.Checked)

    def on_todo_checked(self, task_key, checked):
        if not task_key:
            return
        self.storage.set_todo_checked(task_key, checked)
        for task in self.dashboard_tasks_cache:
            if task.get("task_key") == task_key:
                task["is_checked"] = 1 if checked else 0
                break
        self.statusBar().showMessage("TODOの完了状態を更新しました。", 3000)
        if not self._todo_refresh_scheduled:
            self._todo_refresh_scheduled = True
            QTimer.singleShot(0, self._refresh_after_todo_toggle)

    def _refresh_after_todo_toggle(self):
        self._todo_refresh_scheduled = False
        self.populate_dashboard(self.dashboard_tasks_cache)

    def _add_alert_item(self, task):
        secondary_date = task.get("secondary_date") or "未登録"
        customer_name = task.get("customer_name") or task.get("name") or "案件名未取得"
        assignee = task.get("assignee") or "未設定"
        deadline = task.get("deadline") or "未設定"
        start_time = task.get("start_time") or "未設定"
        text = (
            f"{deadline} {start_time} / 案件: {customer_name} / 担当: {assignee} / "
            f"契約情報施工日: {secondary_date} / {task.get('alert_message')}"
        )
        item = QListWidgetItem(text)
        item.setForeground(QColor("#b00020"))
        item.setToolTip(task.get("detail") or "")
        self.alert_list.addItem(item)

    def schedule_next_refresh(self):
        time_text = (self.crm_settings or {}).get("auto_refresh_time", "09:00")
        try:
            hour, minute = [int(part) for part in time_text.split(":")]
        except ValueError:
            hour, minute = 9, 0
        now = QTime.currentTime()
        target = QTime(hour, minute)
        msecs = now.msecsTo(target)
        if msecs <= 0:
            msecs += 24 * 60 * 60 * 1000
        self.daily_refresh_timer.start(msecs)


class QTimeEditWrapper:
    def __init__(self, initial_value="09:00"):
        from PySide6.QtWidgets import QTimeEdit
        self.widget = QTimeEdit()
        self.widget.setDisplayFormat("HH:mm")
        self.set_value(initial_value)

    def value(self):
        return self.widget.time().toString("HH:mm")

    def set_value(self, value):
        try:
            hour, minute = [int(part) for part in (value or "09:00").split(":")]
        except ValueError:
            hour, minute = 9, 0
        self.widget.setTime(QTime(hour, minute))

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
