from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class ScreenProfile:
    profile_id: str
    display_name: str
    menu_text: str
    url_config_key: str
    assignee_config_key: str
    assignee_mode: str
    priority_label: str
    notes: str = ""


SCHEDULE_PROFILE = ScreenProfile(
    profile_id="schedule_weekly",
    display_name="工事予定表（週間）",
    menu_text="工事予定表（週間）",
    url_config_key="target_page_url",
    assignee_config_key="primary_assignee_name",
    assignee_mode="short_name",
    priority_label="一次情報",
    notes="担当者名は週間表で見えている3文字側を使う",
)


ACTION_PROFILE = ScreenProfile(
    profile_id="action_schedule",
    display_name="行動予定",
    menu_text="行動予定",
    url_config_key="action_schedule_url",
    assignee_config_key="inspection_assignee_name",
    assignee_mode="full_name",
    priority_label="点検TODO一次情報",
    notes="年月と担当を指定して条件指定を押し、月内の行動予定を抽出する",
)


CONTRACT_PROFILE = ScreenProfile(
    profile_id="contract_check",
    display_name="工事一覧（確認用）",
    menu_text="工事一覧（確認用）",
    url_config_key="secondary_page_url",
    assignee_config_key="secondary_assignee_name",
    assignee_mode="full_name",
    priority_label="二次情報",
    notes="対象日と点検担当を入れて表示ボタンで照合する",
)


DEFAULT_SCREEN_PROFILES: Dict[str, ScreenProfile] = {
    SCHEDULE_PROFILE.profile_id: SCHEDULE_PROFILE,
    ACTION_PROFILE.profile_id: ACTION_PROFILE,
    CONTRACT_PROFILE.profile_id: CONTRACT_PROFILE,
}
