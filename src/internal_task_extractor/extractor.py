import re
from datetime import date
from typing import Any, Dict, List
from urllib.parse import quote, urlparse

from rpa_engine.web_automation import WebAutomation
from internal_task_extractor.screen_profiles import ACTION_PROFILE, CONTRACT_PROFILE, SCHEDULE_PROFILE


class InternalTaskExtractor:
    DEBUG_VERSION = "2026-03-18-s"

    def __init__(self, storage):
        self.storage = storage
        self.web = WebAutomation()
        self.last_debug_lines: List[str] = []
        self.secondary_result_cache: Dict[str, List[Dict[str, str]]] = {}

    def fetch_tasks(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        schedule_tasks: List[Dict[str, Any]] = []
        existing_tasks = self.storage.get_internal_tasks()
        self.last_debug_lines = []
        self.secondary_result_cache = {}
        self._debug(f"抽出器バージョン: {self.DEBUG_VERSION}")
        self._debug(
            f"画面プロファイル: {SCHEDULE_PROFILE.display_name}={SCHEDULE_PROFILE.priority_label}, "
            f"{ACTION_PROFILE.display_name}={ACTION_PROFILE.priority_label}, "
            f"{CONTRACT_PROFILE.display_name}={CONTRACT_PROFILE.priority_label}"
        )
        if not config or not config.get("crm_url"):
            self.storage.update_internal_tasks([])
            return schedule_tasks

        try:
            self._open_browser(config)
            self._debug(f"接続URL: {self.web.driver.current_url if self.web.driver else '未接続'}")
            self._ensure_crm_context(config)
            self._login_if_needed(config)
            self._open_schedule_page(config)
            self._debug(f"週間ページURL: {self.web.driver.current_url if self.web.driver else '不明'}")
            construction_tasks = self._collect_monthly_schedule(config)
            self._debug(f"工事一次情報抽出件数: {len(construction_tasks)}")
            try:
                inspection_tasks = self._collect_action_schedule(config)
            except Exception as inspection_error:
                inspection_tasks = []
                self._debug(f"{ACTION_PROFILE.display_name}エラー: {inspection_error}")
            self._debug(f"点検TODO一次情報抽出件数: {len(inspection_tasks)}")
            if not construction_tasks and not inspection_tasks:
                self._debug("一次情報が0件のため既存データを保持")
                return existing_tasks
            validated_construction_tasks = self._validate_schedule_tasks(construction_tasks, config)
            schedule_tasks = validated_construction_tasks + inspection_tasks
            self.storage.update_internal_tasks(schedule_tasks)
        except Exception as e:
            print(f"Error fetching tasks: {e}")
            self._debug(f"エラー: {e}")
            raise
        finally:
            if not config.get("keep_browser_open", True):
                self.web.stop_browser()

        return self.storage.get_internal_tasks()

    def _open_browser(self, config: Dict[str, Any]):
        debugger_port = self._safe_int(config.get("debugger_port"), 9222)
        use_existing = bool(config.get("use_debug_port"))
        self.web.start_browser(
            url=None if use_existing else config.get("crm_url"),
            debugger_port=debugger_port if use_existing else None,
        )
        self._debug("既存Chromeへ接続" if use_existing else "新しいChromeを起動")

    def _ensure_crm_context(self, config: Dict[str, Any]):
        if not self.web.driver:
            return
        current_url = (self.web.driver.current_url or "").strip()
        crm_url = (config.get("crm_url") or "").strip()
        if not current_url:
            return
        if "nuc.k-system2.com" in current_url:
            return
        self._debug("RPA用Chromeではないページへ接続されたため中止")
        raise Exception(
            "CRMではないページに接続されています。"
            " RPA用のChromeでログインし、`nuc.k-system2.com` が開いている状態で再実行してください。"
        )

    def _login_if_needed(self, config: Dict[str, Any]):
        # ログイン画面は手動対応に固定し、以降の画面遷移のみ自動化する
        return

    def _open_schedule_page(self, config: Dict[str, Any]):
        target_url = config.get(SCHEDULE_PROFILE.url_config_key, "").strip()
        if target_url and self.web.driver:
            self.web.driver.get(target_url)
            self.web.wait_for_ready()
            self._debug(f"{SCHEDULE_PROFILE.display_name}をURL指定で表示")
            return
        self.web.click_link_by_text(SCHEDULE_PROFILE.menu_text)
        self.web.wait_for_ready()
        self._debug(f"{SCHEDULE_PROFILE.display_name}をメニュー遷移で表示")

    def _collect_monthly_schedule(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        assignee = config.get(SCHEDULE_PROFILE.assignee_config_key, "").strip() or config.get("assignee_name", "").strip()
        next_selector = config.get("next_week_selector", "").strip() or "partial_link=1週間後"
        max_weeks = self._safe_int(config.get("weeks_to_scan"), 4)
        collected: List[Dict[str, Any]] = []
        seen_keys = set()
        self._debug(
            f"{SCHEDULE_PROFILE.display_name}プロファイル: 担当者名='{assignee}' / "
            f"モード={SCHEDULE_PROFILE.assignee_mode} / 最大{max_weeks}週"
        )

        for week_index in range(max_weeks):
            hit_info = self.web.count_schedule_name_hits(assignee)
            self._debug(
                f"{week_index + 1}週目 名前一致セル数: {hit_info.get('matched_cells', 0)} / "
                f"文字要素一致数: {hit_info.get('matched_elements', 0)} / "
                f"葉要素一致数: {hit_info.get('matched_leaf_elements', 0)} / table数: {hit_info.get('tables', 0)}"
            )
            samples = self.web.debug_schedule_name_samples(assignee)
            if samples:
                self._debug(f"{week_index + 1}週目 一致サンプル: {' | '.join(samples[:3])}")
            expected_hits = max(
                hit_info.get("matched_cells", 0),
                hit_info.get("matched_leaf_elements", 0),
                20,
            )
            weekly_rows = self.web.extract_schedule_for_assignee(assignee, expected_hits)
            if not weekly_rows:
                weekly_rows = self.web.extract_schedule_loose_for_assignee(assignee)
                if weekly_rows:
                    self._debug(f"{week_index + 1}週目 緩い抽出に切替")
            self._debug(f"{week_index + 1}週目 抽出件数: {len(weekly_rows)}")
            if weekly_rows:
                self._debug(f"{week_index + 1}週目 先頭: {weekly_rows[0].get('name', '')}")
            for row in weekly_rows:
                task_key = row.get("task_key")
                if task_key and task_key not in seen_keys:
                    collected.append(row)
                    seen_keys.add(task_key)
            if week_index < max_weeks - 1 and not self.web.click_first(next_selector):
                self._debug("翌週リンクが見つからず終了")
                break
            if week_index < max_weeks - 1:
                self.web.wait_for_ready()

        return collected

    def _collect_action_schedule(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        assignee = (
            config.get(ACTION_PROFILE.assignee_config_key, "").strip()
            or config.get(CONTRACT_PROFILE.assignee_config_key, "").strip()
            or config.get(SCHEDULE_PROFILE.assignee_config_key, "").strip()
        )
        if not assignee:
            self._debug(f"{ACTION_PROFILE.display_name}: 担当者名が未設定のためスキップ")
            return []

        self._open_action_schedule_page(config)
        month_offset = self._safe_int(config.get("inspection_month_offset"), 0)
        target_month_value, target_month_label = self._resolve_target_month(month_offset)
        self._debug(
            f"{ACTION_PROFILE.display_name}プロファイル: 年月={target_month_label} / "
            f"担当者名='{assignee}' / モード={ACTION_PROFILE.assignee_mode}"
        )
        filtered_url = self._build_action_schedule_filtered_url(config, target_month_value, assignee)
        self.web.driver.get(filtered_url)
        self.web.wait_for_ready()
        self.web.wait_for_action_schedule_results(target_month_value)
        self._debug(f"{ACTION_PROFILE.display_name}条件URL: {self.web.driver.current_url if self.web.driver else filtered_url}")
        rows = self.web.collect_action_schedule_results(target_month_value)
        self._debug(f"{ACTION_PROFILE.display_name}結果件数: {len(rows)}")
        if rows:
            self._debug(f"{ACTION_PROFILE.display_name}先頭: {rows[0].get('summary_name', '')} / {rows[0].get('inspection_type', '')}")
        return [self._build_inspection_task(row, assignee) for row in rows]

    def _open_action_schedule_page(self, config: Dict[str, Any]):
        action_url = config.get(ACTION_PROFILE.url_config_key, "").strip()
        if action_url and self.web.driver:
            self.web.driver.get(action_url)
            self.web.wait_for_ready()
            self._debug(f"{ACTION_PROFILE.display_name}をURL指定で表示")
            return
        self.web.click_link_by_text(ACTION_PROFILE.menu_text)
        self.web.wait_for_ready()
        self._debug(f"{ACTION_PROFILE.display_name}をメニュー遷移で表示")

    def _resolve_target_month(self, month_offset: int) -> tuple[str, str]:
        today = date.today()
        year = today.year
        month = today.month + month_offset
        while month > 12:
            month -= 12
            year += 1
        while month <= 0:
            month += 12
            year -= 1
        value = f"{year}{month:02d}"
        label = f"{year}年{month:02d}月"
        return value, label

    def _build_action_schedule_filtered_url(self, config: Dict[str, Any], target_month_value: str, assignee: str) -> str:
        action_url = config.get(ACTION_PROFILE.url_config_key, "").strip()
        base_url = action_url or (self.web.driver.current_url if self.web.driver else "") or config.get("crm_url", "")
        parsed = urlparse(base_url)
        scheme = parsed.scheme or "https"
        netloc = parsed.netloc or "nuc.k-system2.com"
        return (
            f"{scheme}://{netloc}/shain/nippou.php"
            f"?themonth={target_month_value}"
            f"&tantoulist%5B%5D="
            f"&tantoulist%5B%5D={quote(assignee)}#"
        )

    def _build_inspection_task(self, row: Dict[str, str], assignee: str) -> Dict[str, Any]:
        deadline = row.get("deadline", "")
        start_time = row.get("start_time", "")
        customer_name = row.get("summary_name") or row.get("customer_name") or "点検案件"
        address = row.get("address", "")
        inspection_type = row.get("inspection_type", "")
        detail_parts = []
        if deadline:
            detail_parts.append(f"日付: {deadline}")
        if start_time:
            detail_parts.append(f"時間: {start_time}")
        if customer_name:
            detail_parts.append(f"案件: {customer_name}")
        if inspection_type:
            detail_parts.append(f"区分: {inspection_type}")
        if address:
            detail_parts.append(f"住所: {address}")
        return {
            "task_group": "inspection",
            "task_key": "|".join(
                [
                    "inspection",
                    deadline,
                    start_time,
                    customer_name,
                    inspection_type,
                    assignee,
                ]
            ),
            "name": customer_name,
            "priority": "中",
            "deadline": deadline,
            "start_time": start_time,
            "status": "点検予定",
            "assignee": assignee,
            "customer_name": customer_name,
            "area_name": row.get("city_name") or address,
            "task_subtype": inspection_type,
            "detail": " / ".join(detail_parts),
            "source": row.get("source", ""),
            "secondary_date": "",
            "alert_message": "",
        }

    def _safe_int(self, value: Any, default: int) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    def _validate_schedule_tasks(self, schedule_tasks: List[Dict[str, Any]], config: Dict[str, Any]) -> List[Dict[str, Any]]:
        if not self.web.driver:
            return schedule_tasks

        secondary_url = config.get(CONTRACT_PROFILE.url_config_key, "").strip()
        validated_tasks = []
        for task in schedule_tasks:
            secondary_matches = self._get_secondary_matches_for_task(task, config, secondary_url)
            self._debug(f"二次情報件数 [{task.get('name', '')}]: {len(secondary_matches)}")
            primary_date = self._normalize_date(task.get("deadline", ""))
            matched_rows = self._filter_secondary_matches(task, secondary_matches)
            self._debug(f"二次情報候補 [{task.get('name', '')}]: {len(matched_rows)}")

            if not matched_rows:
                task["alert_message"] = self._build_alert_message(task, secondary_matches, matched_rows, False, False)
                task["secondary_date"] = ""
                task["task_subtype"] = ""
            else:
                secondary_dates = [match["secondary_date"] for match in matched_rows]
                task["secondary_date"] = ", ".join(sorted(set(secondary_dates)))
                task["task_subtype"] = self._pick_secondary_subtype(matched_rows)
                matched_date = primary_date in secondary_dates
                matched_time = self._match_secondary_time(task, matched_rows)
                if not matched_date or not matched_time:
                    task["alert_message"] = self._build_alert_message(
                        task,
                        secondary_matches,
                        matched_rows,
                        matched_date,
                        matched_time,
                    )
                else:
                    task["alert_message"] = ""

            if not matched_rows:
                task["alert_message"] = self._build_alert_message(task, secondary_matches, matched_rows, False, False)

            self._refresh_task_summary(task)
            validated_tasks.append(task)
        return validated_tasks

    def _get_secondary_matches_for_task(self, task: Dict[str, Any], config: Dict[str, Any], secondary_url: str) -> List[Dict[str, str]]:
        normalized_date = self._normalize_date(task.get("deadline", ""))
        cache_key = f"{normalized_date}|{config.get(CONTRACT_PROFILE.assignee_config_key, '').strip()}"
        if cache_key not in self.secondary_result_cache:
            self.secondary_result_cache[cache_key] = self._fetch_secondary_matches(task, config, secondary_url)
            self._debug(f"二次情報キャッシュ作成: {cache_key} / {len(self.secondary_result_cache[cache_key])}件")
        return self.secondary_result_cache.get(cache_key, [])

    def _fetch_secondary_matches(self, task: Dict[str, Any], config: Dict[str, Any], secondary_url: str) -> List[Dict[str, str]]:
        if secondary_url:
            self.web.driver.get(secondary_url)
            self._debug(f"{CONTRACT_PROFILE.display_name}をURL指定で表示")
        else:
            self.web.click_link_by_text(CONTRACT_PROFILE.menu_text)
            self._debug(f"{CONTRACT_PROFILE.display_name}をメニュー遷移で表示")
        self.web.wait_for_ready()

        target_date = self._normalize_date(task.get("deadline", "")).replace("/", "")
        assignee = config.get(CONTRACT_PROFILE.assignee_config_key, "").strip() or config.get(
            SCHEDULE_PROFILE.assignee_config_key, ""
        ).strip()
        self._debug(
            f"{CONTRACT_PROFILE.display_name}プロファイル: 対象日={target_date} / "
            f"担当者名='{assignee}' / モード={CONTRACT_PROFILE.assignee_mode}"
        )

        fill_result = self.web.fill_contract_search_form(target_date, assignee)
        form_values = self.web.get_contract_form_values()
        actual_target_date = fill_result.get("actual_target_date") or form_values.get("target_date", "")
        actual_assignee = fill_result.get("actual_assignee") or form_values.get("assignee", "")
        self._debug(
            f"{CONTRACT_PROFILE.display_name}入力確認: 対象日={actual_target_date or '未取得'} / "
            f"点検担当={actual_assignee or '未取得'}"
        )
        if not fill_result.get("target_date_ok") or not fill_result.get("assignee_ok"):
            self._debug(f"{CONTRACT_PROFILE.display_name}入力失敗")
            return []
        if not self.web.submit_contract_search(target_date, assignee):
            self._debug(f"{CONTRACT_PROFILE.display_name}検索送信失敗")
            return []
        self.web.wait_for_ready()
        self.web.wait_for_secondary_results()

        rows = self.web.collect_secondary_results()
        self._debug(f"{CONTRACT_PROFILE.display_name}結果件数: {len(rows)}")
        self._debug(f"契約一覧URL: {self.web.driver.current_url if self.web.driver else '不明'}")
        normalized_rows = []
        for row in rows:
            normalized_rows.append({
                "secondary_date": self._normalize_date(task.get("deadline", "")),
                "start_time": self._normalize_time(row.get("start_time", "")),
                "customer_name": row.get("customer_name", "").strip(),
                "assignee": row.get("assignee", "").strip(),
                "task_subtype": row.get("task_subtype", "").strip(),
            })
        return normalized_rows

    def _debug(self, message: str):
        self.last_debug_lines.append(message)

    def _filter_secondary_matches(self, task: Dict[str, Any], secondary_matches: List[Dict[str, str]]) -> List[Dict[str, str]]:
        if not secondary_matches:
            return []
        customer_name = (task.get("customer_name") or "").strip()
        if not customer_name:
            return secondary_matches
        customer_candidates = [
            match for match in secondary_matches
            if self._customer_names_match(customer_name, match.get("customer_name", ""))
        ]
        return customer_candidates

    def _pick_preferred_secondary_match(self, task: Dict[str, Any], secondary_matches: List[Dict[str, str]]) -> Dict[str, str]:
        if not secondary_matches:
            return {}
        primary_time = self._normalize_time(task.get("start_time", ""))
        if primary_time:
            exact = next((match for match in secondary_matches if match.get("start_time") == primary_time), None)
            if exact:
                return exact
        return secondary_matches[0]

    def _pick_secondary_subtype(self, secondary_matches: List[Dict[str, str]]) -> str:
        for match in secondary_matches:
            subtype = self._normalize_construction_subtype(match.get("task_subtype", ""))
            if subtype:
                return subtype
        return ""

    def _normalize_construction_subtype(self, value: str) -> str:
        text = (value or "").strip()
        text = re.sub(r"^(?:本社|名古屋支店|京都支店|浜松支店)\s*[-－ー]\s*", "", text)
        return text.strip()

    def _build_alert_message(
        self,
        task: Dict[str, Any],
        secondary_matches: List[Dict[str, str]],
        matched_rows: List[Dict[str, str]],
        matched_date: bool,
        matched_time: bool,
    ) -> str:
        reasons = []
        if not secondary_matches:
            reasons.append("契約一覧に対象日・担当の結果なし")
        elif not matched_rows:
            reasons.append("顧客名の候補一致なし")
        else:
            if not matched_date:
                reasons.append("日付不一致")
            if not matched_time:
                reasons.append("時間不一致")
        if not reasons:
            reasons.append("照合条件不一致")
        return " / ".join(reasons) + " / 要確認訂正"

    def _refresh_task_summary(self, task: Dict[str, Any]):
        customer_name = (task.get("customer_name") or "").strip()
        area_name = (task.get("area_name") or "").strip()
        assignee = (task.get("assignee") or "").strip()
        start_time = (task.get("start_time") or "").strip()
        deadline = (task.get("deadline") or "").strip()

        task["name"] = customer_name or area_name or task.get("name") or assignee or "案件名未取得"

        detail_parts = []
        if deadline:
            detail_parts.append(f"日付: {deadline}")
        if start_time:
            detail_parts.append(f"時間: {start_time}")
        if task.get("task_subtype"):
            detail_parts.append(f"区分: {task.get('task_subtype')}")
        if area_name:
            detail_parts.append(f"地域: {area_name}")
        if customer_name:
            detail_parts.append(f"案件: {customer_name}")
        if assignee:
            detail_parts.append(f"担当: {assignee}")
        task["detail"] = " / ".join(detail_parts)

    def _match_secondary_time(self, task: Dict[str, Any], secondary_matches: List[Dict[str, str]]) -> bool:
        primary_time = (task.get("start_time") or "").strip()
        if not primary_time:
            return True
        if primary_time == "続き":
            return True
        normalized_primary = self._normalize_time(primary_time)
        if primary_time == "AM指定":
            return any(self._is_am_time(match.get("start_time", "")) for match in secondary_matches)
        if primary_time == "PM指定":
            return any(self._is_pm_time(match.get("start_time", "")) for match in secondary_matches)
        if normalized_primary:
            return any(normalized_primary == match.get("start_time") for match in secondary_matches)
        return True

    def _customer_names_match(self, primary_customer: str, secondary_customer: str) -> bool:
        primary = self._normalize_customer_name(primary_customer)
        secondary = self._normalize_customer_name(secondary_customer)
        if not primary or not secondary:
            return False
        if primary in secondary or secondary in primary:
            return True

        primary_tokens = self._customer_name_tokens(primary_customer)
        secondary_tokens = self._customer_name_tokens(secondary_customer)
        for token in primary_tokens:
            if len(token) >= 2 and token in secondary:
                return True
        for token in secondary_tokens:
            if len(token) >= 2 and token in primary:
                return True
        return False

    def _normalize_customer_name(self, value: str) -> str:
        text = (value or "").strip()
        text = text.replace("様", "").replace("さま", "")
        text = re.sub(r"[\s\u3000/／・()（）【】\[\]＜＞<>-]", "", text)
        return text

    def _customer_name_tokens(self, value: str) -> List[str]:
        text = (value or "").replace("様", " ").replace("さま", " ")
        parts = re.split(r"[\s\u3000/／・()（）【】\[\]＜＞<>-]+", text)
        return [self._normalize_customer_name(part) for part in parts if self._normalize_customer_name(part)]

    def _is_am_time(self, value: str) -> bool:
        normalized = self._normalize_time(value)
        if not normalized:
            return False
        hour = int(normalized.split(":")[0])
        return hour < 12

    def _is_pm_time(self, value: str) -> bool:
        normalized = self._normalize_time(value)
        if not normalized:
            return False
        hour = int(normalized.split(":")[0])
        return hour >= 12

    def _normalize_date(self, value: str) -> str:
        digits = re.sub(r"\D", "", value or "")
        if len(digits) >= 8:
            digits = digits[:8]
            return f"{digits[0:4]}/{digits[4:6]}/{digits[6:8]}"
        return ""

    def _normalize_time(self, value: str) -> str:
        match = re.search(r"(\d{1,2}):(\d{2})", value or "")
        if not match:
            return ""
        hour = int(match.group(1))
        minute = match.group(2)
        return f"{hour:02d}:{minute}"
