import json
import os
import sqlite3
from typing import Any, Dict, List


class Storage:
    CONSTRUCTION_TODO_TEMPLATES = [
        "日報アップロード",
        "工事カルテ作成",
        "工事完了",
        "金額確定",
        "確定済タスク",
    ]
    INSPECTION_TODO_TEMPLATES = [
        "日報入力",
        "資料添付",
    ]
    INSPECTION_EXTRA_SEND_TEMPLATES = [
        "報告書送信",
        "見積り送信",
    ]
    INSPECTION_HOME_CENTER_TEMPLATES = [
        "見積もりFAX",
    ]
    INSPECTION_BASE_TYPES = {
        "再施工",
        "ホームセンター",
        "申込",
        "中間点検",
    }

    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.tasks_file = os.path.join(data_dir, "tasks.json")
        self.workflows_file = os.path.join(data_dir, "workflows.json")
        self.settings_file = os.path.join(data_dir, "settings.json")
        self.db_file = os.path.join(data_dir, "database.sqlite")

        if not os.path.exists(data_dir):
            os.makedirs(data_dir)

        self._init_db()

    def _init_db(self):
        conn = sqlite3.connect(self.db_file)
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS internal_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_key TEXT UNIQUE,
                parent_key TEXT,
                name TEXT NOT NULL,
                priority TEXT,
                deadline TEXT,
                start_time TEXT,
                status TEXT,
                category TEXT,
                assignee TEXT,
                customer_name TEXT,
                area_name TEXT,
                task_subtype TEXT,
                detail TEXT,
                source TEXT,
                task_group TEXT,
                secondary_date TEXT,
                alert_message TEXT,
                is_checked INTEGER DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS task_metadata (
                task_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self._ensure_internal_task_columns(cursor)
        conn.commit()
        conn.close()

    def _ensure_internal_task_columns(self, cursor):
        cursor.execute("PRAGMA table_info(internal_tasks)")
        existing_columns = {row[1] for row in cursor.fetchall()}
        additional_columns = {
            "task_key": "TEXT",
            "parent_key": "TEXT",
            "category": "TEXT",
            "assignee": "TEXT",
            "customer_name": "TEXT",
            "area_name": "TEXT",
            "task_subtype": "TEXT",
            "start_time": "TEXT",
            "detail": "TEXT",
            "source": "TEXT",
            "task_group": "TEXT",
            "secondary_date": "TEXT",
            "alert_message": "TEXT",
            "is_checked": "INTEGER DEFAULT 0",
        }
        for column_name, column_type in additional_columns.items():
            if column_name not in existing_columns:
                cursor.execute(f"ALTER TABLE internal_tasks ADD COLUMN {column_name} {column_type}")

    def save_tasks(self, tasks: List[Dict[str, Any]]):
        try:
            with open(self.tasks_file, "w", encoding="utf-8") as f:
                json.dump(tasks, f, ensure_ascii=False, indent=4)
        except Exception as e:
            print(f"Error saving tasks: {e}")

    def load_tasks(self) -> List[Dict[str, Any]]:
        if not os.path.exists(self.tasks_file):
            return []
        try:
            with open(self.tasks_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading tasks: {e}")
            return []

    def save_workflows(self, workflows: List[Dict[str, Any]]):
        try:
            with open(self.workflows_file, "w", encoding="utf-8") as f:
                json.dump(workflows, f, ensure_ascii=False, indent=4)
        except Exception as e:
            print(f"Error saving workflows: {e}")

    def load_workflows(self) -> List[Dict[str, Any]]:
        if not os.path.exists(self.workflows_file):
            return []
        try:
            with open(self.workflows_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading workflows: {e}")
            return []

    def save_settings(self, settings: Dict[str, Any]):
        try:
            with open(self.settings_file, "w", encoding="utf-8") as f:
                json.dump(settings, f, ensure_ascii=False, indent=4)
        except Exception as e:
            print(f"Error saving settings: {e}")

    def load_settings(self) -> Dict[str, Any]:
        if not os.path.exists(self.settings_file):
            return {}
        try:
            with open(self.settings_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading settings: {e}")
            return {}

    def update_internal_tasks(self, schedule_tasks: List[Dict[str, Any]]):
        try:
            conn = sqlite3.connect(self.db_file, timeout=20)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            cursor.execute("SELECT task_key, is_checked FROM internal_tasks WHERE category = 'TODO'")
            checked_map = {row["task_key"]: row["is_checked"] for row in cursor.fetchall() if row["task_key"]}

            cursor.execute("DELETE FROM internal_tasks")
            for task in schedule_tasks:
                schedule_row = self._normalize_schedule_task(task)
                self._insert_task(cursor, schedule_row, checked_map.get(schedule_row["task_key"], 0))
                for todo_name in self._todo_templates_for_task(schedule_row):
                    todo_row = self._build_todo_row(schedule_row, todo_name)
                    self._insert_task(cursor, todo_row, checked_map.get(todo_row["task_key"], 0))

            conn.commit()
            conn.close()
        except sqlite3.Error as e:
            print(f"Database error: {e}")

    def _insert_task(self, cursor, task: Dict[str, Any], is_checked: int):
        cursor.execute(
            """
            INSERT INTO internal_tasks (
                task_key, parent_key, name, priority, deadline, start_time, status,
                category, assignee, customer_name, area_name, task_subtype, detail, source,
                task_group, secondary_date, alert_message, is_checked
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                task.get("task_key"),
                task.get("parent_key"),
                task.get("name"),
                task.get("priority"),
                task.get("deadline"),
                task.get("start_time"),
                task.get("status"),
                task.get("category"),
                task.get("assignee"),
                task.get("customer_name"),
                task.get("area_name"),
                task.get("task_subtype"),
                task.get("detail"),
                task.get("source"),
                task.get("task_group"),
                task.get("secondary_date"),
                task.get("alert_message"),
                is_checked,
            ),
        )

    def _normalize_schedule_task(self, task: Dict[str, Any]) -> Dict[str, Any]:
        task_key = task.get("task_key") or self._build_schedule_key(task)
        return {
            "task_key": task_key,
            "parent_key": "",
            "name": task.get("name"),
            "priority": task.get("priority", "中"),
            "deadline": task.get("deadline", ""),
            "start_time": task.get("start_time", ""),
            "status": task.get("status", "予定"),
            "category": "TASK",
            "assignee": task.get("assignee", ""),
            "customer_name": task.get("customer_name", ""),
            "area_name": task.get("area_name", ""),
            "task_subtype": task.get("task_subtype", ""),
            "detail": task.get("detail", ""),
            "source": task.get("source", ""),
            "task_group": task.get("task_group", "construction"),
            "secondary_date": task.get("secondary_date", ""),
            "alert_message": task.get("alert_message", ""),
        }

    def _build_todo_row(self, schedule_row: Dict[str, Any], todo_name: str) -> Dict[str, Any]:
        return {
            "task_key": f"{schedule_row['task_key']}::{todo_name}",
            "parent_key": schedule_row["task_key"],
            "name": todo_name,
            "priority": schedule_row.get("priority", "中"),
            "deadline": schedule_row.get("deadline", ""),
            "start_time": schedule_row.get("start_time", ""),
            "status": "未対応",
            "category": "TODO",
            "assignee": schedule_row.get("assignee", ""),
            "customer_name": schedule_row.get("customer_name", ""),
            "area_name": schedule_row.get("area_name", ""),
            "task_subtype": schedule_row.get("task_subtype", ""),
            "detail": schedule_row.get("detail", ""),
            "source": schedule_row.get("source", ""),
            "task_group": schedule_row.get("task_group", "construction"),
            "secondary_date": schedule_row.get("secondary_date", ""),
            "alert_message": schedule_row.get("alert_message", ""),
        }

    def _build_schedule_key(self, task: Dict[str, Any]) -> str:
        parts = [
            task.get("task_group", "construction"),
            task.get("deadline", ""),
            task.get("start_time", ""),
            task.get("name", ""),
            task.get("customer_name", ""),
            task.get("assignee", ""),
            task.get("detail", ""),
        ]
        return "|".join(parts)

    def _todo_templates_for_task(self, schedule_row: Dict[str, Any]) -> List[str]:
        task_group = (schedule_row.get("task_group") or "").lower()
        if task_group == "inspection":
            templates = list(self.INSPECTION_TODO_TEMPLATES)
            inspection_type = self._extract_inspection_type(schedule_row)
            if inspection_type == "ホームセンター":
                templates.extend(self.INSPECTION_HOME_CENTER_TEMPLATES)
            if inspection_type and inspection_type not in self.INSPECTION_BASE_TYPES:
                templates.extend(self.INSPECTION_EXTRA_SEND_TEMPLATES)
            return templates
        return self.CONSTRUCTION_TODO_TEMPLATES

    def _extract_inspection_type(self, schedule_row: Dict[str, Any]) -> str:
        detail = schedule_row.get("detail") or ""
        for part in detail.split(" / "):
            if part.startswith("区分: "):
                return part.replace("区分: ", "", 1).strip()
        return ""

    def get_internal_tasks(self) -> List[Dict[str, Any]]:
        try:
            conn = sqlite3.connect(self.db_file, timeout=20)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM internal_tasks
                ORDER BY
                    CASE task_group WHEN 'construction' THEN 0 WHEN 'inspection' THEN 1 ELSE 2 END,
                    CASE category WHEN 'TASK' THEN 0 ELSE 1 END,
                    deadline ASC,
                    start_time ASC,
                    priority DESC,
                    name ASC
                """
            )
            rows = cursor.fetchall()
            tasks = [dict(row) for row in rows]
            conn.close()
            return tasks
        except sqlite3.Error as e:
            print(f"Database error: {e}")
            return []

    def set_todo_checked(self, task_key: str, checked: bool):
        try:
            conn = sqlite3.connect(self.db_file, timeout=20)
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE internal_tasks SET is_checked = ? WHERE task_key = ?",
                (1 if checked else 0, task_key),
            )
            conn.commit()
            conn.close()
        except sqlite3.Error as e:
            print(f"Database error: {e}")
