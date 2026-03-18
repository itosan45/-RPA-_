from typing import Any, Dict, List, Tuple

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import Select


class WebAutomation:
    def __init__(self, driver_path: str = None):
        self.driver_path = driver_path
        self.driver = None

    def start_browser(self, url: str = None, debugger_port: int = None):
        ports_to_try = []
        if debugger_port:
            ports_to_try.append(debugger_port)
            if debugger_port != 9222:
                ports_to_try.append(9222)

        if not ports_to_try:
            ports_to_try.append(None)

        last_error = None
        for port in ports_to_try:
            try:
                chrome_options = Options()
                if port:
                    chrome_options.add_experimental_option("debuggerAddress", f"127.0.0.1:{port}")

                self.driver = webdriver.Chrome(options=chrome_options)
                if url:
                    self.driver.get(url)
                    self.wait_for_ready()
                return
            except Exception as e:
                last_error = e
                self.driver = None
                continue

        print(f"Failed to start/connect browser: {last_error}")
        if debugger_port and debugger_port != 9222:
            raise Exception(
                f"ブラウザの制御に失敗しました。Debugger Port {debugger_port} と 9222 を試しましたが接続できませんでした。"
                f" Chrome をデバッグモードで起動しているか確認してください。 (Error: {last_error})"
            )
        raise Exception(
            f"ブラウザの制御に失敗しました。Debugger Port {debugger_port or 9222} が有効か確認してください。"
            f" (Error: {last_error})"
        )

    def switch_to_popup(self):
        if not self.driver:
            return False
        try:
            handles = self.driver.window_handles
            if len(handles) > 1:
                self.driver.switch_to.window(handles[-1])
                return True
        except Exception as e:
            print(f"Error switching to popup: {e}")
        return False

    def stop_browser(self):
        if self.driver:
            try:
                if not self.driver.capabilities.get("goog:chromeOptions", {}).get("debuggerAddress"):
                    self.driver.quit()
                else:
                    self.driver.close()
            except Exception:
                pass
            self.driver = None

    def wait_for_element(self, selector: str, by: By = By.ID, timeout: int = 10):
        if not self.driver:
            return None
        return WebDriverWait(self.driver, timeout).until(lambda d: d.find_element(by, selector))

    def wait_for_ready(self, timeout: int = 10):
        if not self.driver:
            return
        try:
            WebDriverWait(self.driver, timeout).until(
                lambda driver: driver.execute_script("return document.readyState") == "complete"
            )
        except TimeoutException:
            pass

    def _safe_click(self, element: Any) -> bool:
        if not self.driver or not element:
            return False
        try:
            self.driver.execute_script(
                """
arguments[0].scrollIntoView({block: "center", inline: "center"});
""",
                element,
            )
        except Exception:
            pass

        try:
            element.click()
            return True
        except Exception:
            pass

        try:
            self.driver.execute_script(
                """
arguments[0].click();
""",
                element,
            )
            return True
        except Exception:
            return False

    def type_text(self, selector: str, text: str, by: By = By.ID):
        element = self.wait_for_element(selector, by)
        if element:
            element.clear()
            element.send_keys(text)

    def click_element(self, selector: str, by: By = By.ID):
        element = self.wait_for_element(selector, by)
        if element:
            self._safe_click(element)

    def upload_file(self, selector: str, file_path: str, by: By = By.ID):
        element = self.wait_for_element(selector, by)
        if element:
            element.send_keys(file_path)

    def get_text(self, selector: str, by: By = By.ID) -> str:
        element = self.wait_for_element(selector, by)
        return element.text if element else ""

    def parse_selector(self, selector: str) -> Tuple[str, str]:
        value = (selector or "").strip()
        if not value:
            return By.CSS_SELECTOR, ""

        mapping = {
            "css=": By.CSS_SELECTOR,
            "id=": By.ID,
            "name=": By.NAME,
            "xpath=": By.XPATH,
            "class=": By.CLASS_NAME,
            "tag=": By.TAG_NAME,
            "link=": By.LINK_TEXT,
            "partial_link=": By.PARTIAL_LINK_TEXT,
        }
        for prefix, by in mapping.items():
            if value.startswith(prefix):
                return by, value[len(prefix):]
        return By.CSS_SELECTOR, value

    def find_elements(self, selector: str):
        if not self.driver or not selector:
            return []
        by, value = self.parse_selector(selector)
        return self.driver.find_elements(by, value)

    def find_first_visible(self, selector: str):
        for element in self.find_elements(selector):
            try:
                if element.is_displayed():
                    return element
            except Exception:
                continue
        return None

    def click_first(self, selector: str) -> bool:
        element = self.find_first_visible(selector)
        if not element:
            return False
        return self._safe_click(element)

    def clear_and_type(self, element: Any, text: str):
        element.clear()
        element.send_keys(text)

    def type_into_first(self, selector: str, text: str, submit_with_enter: bool = False) -> bool:
        element = self.find_first_visible(selector)
        if not element:
            return False
        element.clear()
        element.send_keys(text)
        if submit_with_enter:
            element.send_keys(Keys.ENTER)
        return True

    def extract_schedule_for_assignee(self, assignee: str, expected_hits: int = 50) -> List[Dict[str, str]]:
        if not self.driver or not assignee:
            return []

        by_find = self._extract_schedule_by_find(assignee, expected_hits)
        if by_find:
            return by_find

        script = """
const assignee = arguments[0];

function normalize(text) {
  return (text || "").replace(/\\s+/g, " ").trim();
}

function compact(text) {
  return (text || "").replace(/\\s+/g, "");
}

function overlapsX(rect, centerX) {
  return centerX >= rect.left && centerX <= rect.right;
}

function pickCellByX(cells, centerX) {
  const matched = cells.find(cell => {
    const rect = cell.getBoundingClientRect();
    return overlapsX(rect, centerX);
  });
  return matched || null;
}

function getRowTextByX(row, centerX) {
  if (!row) return "";
  const cells = Array.from(row.cells || []);
  const cell = pickCellByX(cells, centerX);
  return cell ? normalize(cell.innerText) : "";
}

function findDateLabel(table) {
  let node = table.previousElementSibling;
  while (node) {
    const text = normalize(node.innerText);
    if (/\\d{4}年\\d{2}月\\d{2}日/.test(text)) return text;
    node = node.previousElementSibling;
  }
  return "";
}

const results = [];
for (const table of Array.from(document.querySelectorAll("table"))) {
  const dateLabel = findDateLabel(table);
  for (let r = 0; r < table.rows.length; r++) {
    const row = table.rows[r];
    for (let c = 0; c < row.cells.length; c++) {
      const currentCell = row.cells[c];
      const text = normalize(currentCell.innerText);
      const compactText = compact(currentCell.innerText);
      if (!text || !compactText.includes(compact(assignee))) continue;

      const rect = currentCell.getBoundingClientRect();
      const centerX = (rect.left + rect.right) / 2;
      const topCells = [];
      for (let offset = 1; offset <= 4; offset++) {
        const value = getRowTextByX(table.rows[r - offset], centerX);
        if (value) topCells.unshift(value);
      }

      const contextTexts = topCells.filter(v => v && !/\\d{1,2}:\\d{2}|AM指定|PM指定|指定無|続き/.test(v));
      const timeText = topCells.find(v => /\\d{1,2}:\\d{2}|AM指定|PM指定|指定無|続き/.test(v)) || "";
      const customerText = contextTexts.length ? contextTexts[contextTexts.length - 1] : "";
      const areaText = contextTexts.length > 1 ? contextTexts[contextTexts.length - 2] : "";
      const rawName = text;
      const detail = [dateLabel, timeText, areaText, customerText, rawName].filter(Boolean).join(" ");
      const deadline = dateLabel.replace(/年|月/g, "/").replace(/日/g, "");
      const name = customerText || areaText || rawName;
      const taskKey = [deadline, timeText, customerText || areaText, rawName].join("|");

      results.push({
        task_key: taskKey,
        name: name,
        deadline: deadline,
        status: "予定",
        priority: "中",
        assignee: rawName,
        customer_name: customerText,
        area_name: areaText,
        start_time: timeText,
        detail: detail,
        source: window.location.href,
      });
    }
  }
}
return results;
"""
        try:
            return self.driver.execute_script(script, assignee) or []
        except Exception as e:
            print(f"Schedule extraction failed: {e}")
            return []

    def _extract_schedule_by_find(self, assignee: str, expected_hits: int = 50) -> List[Dict[str, str]]:
        if not self.driver:
            return []
        script = """
const assignee = arguments[0];
const maxHits = arguments[1];

function normalize(text) {
  return (text || "").replace(/\\s+/g, " ").trim();
}

function compact(text) {
  return (text || "").replace(/\\s+/g, "");
}

function overlapsX(rect, centerX) {
  return centerX >= rect.left && centerX <= rect.right;
}

function pickCellByX(cells, centerX) {
  return cells.find(cell => {
    const rect = cell.getBoundingClientRect();
    return overlapsX(rect, centerX);
  }) || null;
}

function getRowTextByX(row, centerX) {
  if (!row) return "";
  const cells = Array.from(row.cells || []);
  const cell = pickCellByX(cells, centerX);
  return cell ? normalize(cell.innerText) : "";
}

function findDateLabel(table) {
  let node = table.previousElementSibling;
  while (node) {
    const text = normalize(node.innerText);
    if (/\\d{4}年\\d{2}月\\d{2}日/.test(text)) return text;
    node = node.previousElementSibling;
  }
  return "";
}

function buildFromCurrentSelection() {
  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0) return null;
  let node = selection.anchorNode;
  if (!node) return null;
  let element = node.nodeType === Node.TEXT_NODE ? node.parentElement : node;
  if (!element) return null;
  const cell = element.closest("td, th");
  if (!cell) return null;
  const table = cell.closest("table");
  if (!table) return null;
  cell.scrollIntoView({block: "center", inline: "center"});
  const rect = cell.getBoundingClientRect();
  const centerX = (rect.left + rect.right) / 2;
  const rows = Array.from(table.rows);
  const rowIndex = rows.findIndex(row => row.contains(cell));
  if (rowIndex < 0) return null;
  const topCells = [];
  for (let offset = 1; offset <= 4; offset++) {
    const value = getRowTextByX(rows[rowIndex - offset], centerX);
    if (value) topCells.unshift(value);
  }
  const dateLabel = findDateLabel(table);
  const contextTexts = topCells.filter(v => v && !/\\d{1,2}:\\d{2}|AM指定|PM指定|指定無|続き/.test(v));
  const timeText = topCells.find(v => /\\d{1,2}:\\d{2}|AM指定|PM指定|指定無|続き/.test(v)) || "";
  const customerText = contextTexts.length ? contextTexts[contextTexts.length - 1] : "";
  const areaText = contextTexts.length > 1 ? contextTexts[contextTexts.length - 2] : "";
  const rawName = normalize(cell.innerText);
  if (!compact(rawName).includes(compact(assignee))) return null;
  const detail = [dateLabel, timeText, areaText, customerText, rawName].filter(Boolean).join(" ");
  const deadline = dateLabel.replace(/年|月/g, "/").replace(/日/g, "");
  const name = customerText || areaText || rawName;
  const taskKey = [deadline, timeText, customerText || areaText, rawName].join("|");
  return {
    signature: [dateLabel, rowIndex, Math.round(centerX), rawName].join("|"),
    task_key: taskKey,
    name: name,
    deadline: deadline,
    status: "予定",
    priority: "中",
    assignee: rawName,
    customer_name: customerText,
    area_name: areaText,
    start_time: timeText,
    detail: detail,
    source: window.location.href
  };
}

window.scrollTo(0, 0);
const selection = window.getSelection();
if (selection) selection.removeAllRanges();

const results = [];
const seen = new Set();
let sameSelectionCount = 0;
let lastSignature = "";
for (let i = 0; i < maxHits; i += 1) {
  const found = window.find(assignee, false, false, false, false, false, false);
  if (!found) break;
  const current = buildFromCurrentSelection();
  if (!current) continue;
  const signature = current.signature || current.task_key;
  if (signature === lastSignature) {
    sameSelectionCount += 1;
    if (sameSelectionCount >= 3) break;
    continue;
  }
  lastSignature = signature;
  sameSelectionCount = 0;
  if (seen.has(signature)) continue;
  seen.add(signature);
  delete current.signature;
  results.push(current);
}
return results;
"""
        try:
            max_hits = max(20, expected_hits * 3)
            return self.driver.execute_script(script, assignee, max_hits) or []
        except Exception as e:
            print(f"Find-based extraction failed: {e}")
            return []

    def count_schedule_name_hits(self, assignee: str) -> Dict[str, int]:
        if not self.driver or not assignee:
            return {"matched_cells": 0, "matched_elements": 0, "matched_leaf_elements": 0, "tables": 0}
        script = """
const assignee = arguments[0];
function compact(text) {
  return (text || "").replace(/\\s+/g, "");
}
function normalize(text) {
  return (text || "").replace(/\\s+/g, " ").trim();
}
function isLeafMatch(node, assigneeCompact) {
  const text = normalize(node.innerText);
  if (!text || !compact(text).includes(assigneeCompact)) return false;
  return !Array.from(node.children || []).some(child => compact(child.innerText).includes(assigneeCompact));
}
const assigneeCompact = compact(assignee);
let matched = 0;
let matchedElements = 0;
let matchedLeafElements = 0;
const tables = Array.from(document.querySelectorAll("table"));
for (const table of tables) {
  for (const cell of Array.from(table.querySelectorAll("td, th"))) {
    if (compact(cell.innerText).includes(assigneeCompact)) {
      matched += 1;
    }
  }
}
for (const node of Array.from(document.querySelectorAll("td, th, div, span, a, font"))) {
  if (compact(node.innerText).includes(assigneeCompact)) {
    matchedElements += 1;
  }
  if (isLeafMatch(node, assigneeCompact)) {
    matchedLeafElements += 1;
  }
}
return { matched_cells: matched, matched_elements: matchedElements, matched_leaf_elements: matchedLeafElements, tables: tables.length };
"""
        try:
            return self.driver.execute_script(script, assignee) or {
                "matched_cells": 0,
                "matched_elements": 0,
                "matched_leaf_elements": 0,
                "tables": 0,
            }
        except Exception:
            return {"matched_cells": 0, "matched_elements": 0, "matched_leaf_elements": 0, "tables": 0}

    def debug_schedule_name_samples(self, assignee: str) -> List[str]:
        if not self.driver or not assignee:
            return []
        script = """
const assignee = arguments[0];
function compact(text) {
  return (text || "").replace(/\\s+/g, "");
}
function normalize(text) {
  return (text || "").replace(/\\s+/g, " ").trim();
}
const assigneeCompact = compact(assignee);
const samples = [];
for (const node of Array.from(document.querySelectorAll("td, th, div, span, a, font"))) {
  const text = normalize(node.innerText);
  if (!text) continue;
  if (!compact(text).includes(assigneeCompact)) continue;
  if (Array.from(node.children || []).some(child => compact(child.innerText).includes(assigneeCompact))) continue;
  samples.push(text.slice(0, 120));
  if (samples.length >= 5) break;
}
return samples;
"""
        try:
            return self.driver.execute_script(script, assignee) or []
        except Exception:
            return []

    def extract_schedule_loose_for_assignee(self, assignee: str) -> List[Dict[str, str]]:
        if not self.driver or not assignee:
            return []
        script = """
const assignee = arguments[0];

function normalize(text) {
  return (text || "").replace(/\\s+/g, " ").trim();
}

function compact(text) {
  return (text || "").replace(/\\s+/g, "");
}

function isVisible(node) {
  const style = window.getComputedStyle(node);
  const rect = node.getBoundingClientRect();
  return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0;
}

function isLeafTextNode(node) {
  const text = normalize(node.innerText);
  if (!text || !isVisible(node)) return false;
  return !Array.from(node.children || []).some(child => normalize(child.innerText));
}

function horizontalDistance(rect, centerX) {
  if (centerX < rect.left) return rect.left - centerX;
  if (centerX > rect.right) return centerX - rect.right;
  return 0;
}

function overlapsX(rect, centerX) {
  return centerX >= rect.left && centerX <= rect.right;
}

function isReasonableText(text) {
  if (!text) return false;
  if (text.length > 30) return false;
  return !/工事予定表|拠点別|空き台数|一覧|1週間前|1週間後/.test(text);
}

const allLeafNodes = Array.from(document.querySelectorAll("td, th, div, span, a, font"))
  .filter(isLeafTextNode)
  .map(node => ({ node, text: normalize(node.innerText), rect: node.getBoundingClientRect() }))
  .filter(item => item.text);

const results = [];
const seen = new Set();
for (const item of allLeafNodes) {
  if (!compact(item.text).includes(compact(assignee))) continue;
  const centerX = (item.rect.left + item.rect.right) / 2;
  const sameColumnCandidates = allLeafNodes
    .filter(other => other.rect.bottom <= item.rect.top + 4)
    .filter(other => horizontalDistance(other.rect, centerX) <= Math.max(10, item.rect.width * 0.35))
    .sort((a, b) => {
      const aOverlap = overlapsX(a.rect, centerX) ? 0 : 1;
      const bOverlap = overlapsX(b.rect, centerX) ? 0 : 1;
      if (aOverlap !== bOverlap) return aOverlap - bOverlap;
      const aDist = horizontalDistance(a.rect, centerX);
      const bDist = horizontalDistance(b.rect, centerX);
      if (aDist !== bDist) return aDist - bDist;
      return b.rect.bottom - a.rect.bottom;
    });

  const sameColumnAbove = sameColumnCandidates.slice(0, 8);

  const dateNode = allLeafNodes
    .filter(other => other.rect.bottom <= item.rect.top + 4)
    .filter(other => /\\d{4}年\\d{2}月\\d{2}日/.test(other.text))
    .sort((a, b) => b.rect.bottom - a.rect.bottom)[0];

  const timeNode = sameColumnAbove.find(other => /\\d{1,2}:\\d{2}|AM指定|PM指定|指定無|続き/.test(other.text));
  const contextNodes = sameColumnAbove.filter(other => {
    if (!isReasonableText(other.text)) return false;
    if (/\\d{1,2}:\\d{2}|AM指定|PM指定|指定無|続き/.test(other.text)) return false;
    if (/\\d{4}年\\d{2}月\\d{2}日/.test(other.text)) return false;
    return true;
  });
  const customerNode = contextNodes[0];
  const areaNode = contextNodes[1];

  const dateLabel = dateNode ? dateNode.text : "";
  const timeText = timeNode ? timeNode.text : "";
  const customerText = customerNode ? customerNode.text : "";
  const areaText = areaNode ? areaNode.text : "";
  const rawName = item.text;
  const deadline = dateLabel.replace(/年|月/g, "/").replace(/日/g, "");
  const taskKey = [deadline, timeText, customerText || areaText, rawName].join("|");
  if (seen.has(taskKey)) continue;
  seen.add(taskKey);
  results.push({
    task_key: taskKey,
    name: customerText || areaText || rawName,
    deadline: deadline,
    status: "予定",
    priority: "中",
    assignee: rawName,
    customer_name: customerText,
    area_name: areaText,
    start_time: timeText,
    detail: [dateLabel, timeText, areaText, customerText, rawName].filter(Boolean).join(" "),
    source: window.location.href,
  });
}
return results;
"""
        try:
            return self.driver.execute_script(script, assignee) or []
        except Exception as e:
            print(f"Loose schedule extraction failed: {e}")
            return []

    def login(self, url: str, user_id_selector: str, user_id: str,
              password_selector: str, password: str, submit_selector: str):
        self.start_browser(url)
        self.type_text(user_id_selector, user_id)
        self.type_text(password_selector, password)
        self.click_element(submit_selector)

    def click_link_by_text(self, text: str) -> bool:
        if not self.driver or not text:
            return False
        script = """
const text = arguments[0];
const nodes = Array.from(document.querySelectorAll("a, button"));
const target = nodes.find(node => (node.innerText || "").replace(/\\s+/g, "").includes(text.replace(/\\s+/g, "")));
if (!target) return false;
target.click();
return true;
"""
        try:
            return bool(self.driver.execute_script(script, text))
        except Exception:
            return False

    def set_input_by_label(self, label_text: str, value: str) -> bool:
        element = self.find_input_by_label(label_text)
        if not element:
            return False
        try:
            element.click()
            element.send_keys(Keys.CONTROL, "a")
            element.send_keys(Keys.BACKSPACE)
            element.send_keys(value)
            self.driver.execute_script(
                """
arguments[0].dispatchEvent(new Event("input", { bubbles: true }));
arguments[0].dispatchEvent(new Event("change", { bubbles: true }));
""",
                element,
            )
            current_value = (element.get_attribute("value") or "").strip()
            if current_value == value:
                return True
        except Exception:
            pass

        if not self.driver or not label_text:
            return False
        script = """
const labelText = arguments[0];
const value = arguments[1];
function normalize(text) {
  return (text || "").replace(/\\s+/g, "");
}
const labels = Array.from(document.querySelectorAll("td, th, label, span, div"));
const label = labels.find(node => normalize(node.innerText).includes(normalize(labelText)));
if (!label) return false;
let scope = label.parentElement;
for (let depth = 0; depth < 4 && scope; depth += 1) {
  const input = scope.querySelector("input[type='text'], input:not([type]), textarea");
  if (input) {
    input.focus();
    input.value = value;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }
  scope = scope.parentElement;
}
return false;
"""
        try:
            return bool(self.driver.execute_script(script, label_text, value))
        except Exception:
            return False

    def find_input_by_label(self, label_text: str):
        if not self.driver or not label_text:
            return None
        script = """
const labelText = arguments[0];
function normalize(text) {
  return (text || "").replace(/\\s+/g, "");
}
function isVisible(node) {
  if (!node) return false;
  const style = window.getComputedStyle(node);
  const rect = node.getBoundingClientRect();
  return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0;
}
function visibleInputs(root) {
  return Array.from(root.querySelectorAll("input[type='text'], input:not([type]), textarea"))
    .filter(isVisible);
}
const targetText = normalize(labelText);
const labels = Array.from(document.querySelectorAll("td, th, label, span, div"))
  .filter(node => isVisible(node))
  .filter(node => normalize(node.innerText).includes(targetText))
  .sort((a, b) => normalize(a.innerText).length - normalize(b.innerText).length);

for (const label of labels) {
  const row = label.closest("tr");
  if (row) {
    const cells = Array.from(row.querySelectorAll("td, th"));
    const labelCell = label.closest("td, th");
    if (labelCell && cells.length >= 2) {
      const idx = cells.indexOf(labelCell);
      if (idx >= 0) {
        for (let i = idx + 1; i < cells.length; i += 1) {
          const inputs = visibleInputs(cells[i]);
          if (inputs.length) return inputs[0];
        }
      }
    }
    const rowInputs = visibleInputs(row);
    if (rowInputs.length) return rowInputs[0];
  }

  const labelRect = label.getBoundingClientRect();
  const candidates = Array.from(document.querySelectorAll("input[type='text'], input:not([type]), textarea"))
    .filter(isVisible)
    .map(input => ({ input, rect: input.getBoundingClientRect() }))
    .filter(item => item.rect.top >= labelRect.top - 10)
    .sort((a, b) => {
      const ay = Math.abs(a.rect.top - labelRect.top);
      const by = Math.abs(b.rect.top - labelRect.top);
      if (ay !== by) return ay - by;
      return Math.abs(a.rect.left - labelRect.right) - Math.abs(b.rect.left - labelRect.right);
    });
  if (candidates.length) return candidates[0].input;
}
return null;
"""
        try:
            return self.driver.execute_script(script, label_text)
        except Exception:
            return None

    def get_input_value_by_label(self, label_text: str) -> str:
        try:
            element = self.find_input_by_label(label_text)
            if not element:
                return ""
            return str(element.get_attribute("value") or "")
        except Exception:
            return ""

    def find_select_by_label(self, preferred_name: str, fallback_label: str):
        if self.driver and preferred_name:
            try:
                candidates = self.driver.find_elements(By.NAME, preferred_name)
                for element in candidates:
                    if element.is_displayed():
                        return element
                if candidates:
                    return candidates[0]
            except Exception:
                pass
        if not self.driver:
            return None
        script = """
const labelText = arguments[0];
function normalize(text) {
  return (text || "").replace(/\\s+/g, "");
}
function isVisible(node) {
  if (!node) return false;
  const style = window.getComputedStyle(node);
  const rect = node.getBoundingClientRect();
  return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0;
}
const targetText = normalize(labelText);
const labels = Array.from(document.querySelectorAll("td, th, label, span, div"))
  .filter(node => isVisible(node))
  .filter(node => normalize(node.innerText).includes(targetText));
for (const label of labels) {
  const row = label.closest("tr");
  if (row) {
    const select = row.querySelector("select");
    if (select && isVisible(select)) return select;
  }
  let scope = label.parentElement;
  for (let depth = 0; depth < 4 && scope; depth += 1) {
    const select = scope.querySelector("select");
    if (select && isVisible(select)) return select;
    scope = scope.parentElement;
  }
}
return null;
"""
        try:
            return self.driver.execute_script(script, fallback_label)
        except Exception:
            return None

    def reset_action_schedule_filters(self) -> bool:
        if not self.driver:
            return False
        return self.click_button_by_text("リセット")

    def select_action_month(self, target_month_value: str, target_month_label: str) -> Dict[str, str]:
        select_element = self.find_select_by_label("themonth", "年月")
        result = {"ok": False, "actual_value": "", "actual_text": ""}
        if not select_element:
            return result
        try:
            select = Select(select_element)
            selected = False
            for option in select.options:
                option_value = (option.get_attribute("value") or "").strip()
                option_text = (option.text or "").strip()
                if option_value == target_month_value or target_month_label in option_text:
                    select.select_by_visible_text(option_text)
                    selected = True
                    break
            if not selected:
                try:
                    select.select_by_value(target_month_value)
                    selected = True
                except Exception:
                    selected = False
            if selected:
                result["actual_value"] = (select.first_selected_option.get_attribute("value") or "").strip()
                result["actual_text"] = (select.first_selected_option.text or "").strip()
                result["ok"] = result["actual_value"] == target_month_value or target_month_label in result["actual_text"]
                return result
        except Exception:
            pass

        try:
            self.driver.execute_script(
                """
arguments[0].value = arguments[1];
arguments[0].dispatchEvent(new Event("change", { bubbles: true }));
""",
                select_element,
                target_month_value,
            )
            result["actual_value"] = (select_element.get_attribute("value") or "").strip()
            result["actual_text"] = result["actual_value"]
            result["ok"] = result["actual_value"] == target_month_value
        except Exception:
            pass
        return result

    def set_action_assignee_checkbox(self, assignee: str) -> Dict[str, str]:
        result = {"ok": False, "actual_label": ""}
        if not self.driver or not assignee:
            return result
        script = """
const assignee = arguments[0];
function normalize(text) {
  return (text || "").replace(/\\s+/g, "");
}
function isVisible(node) {
  if (!node) return false;
  const style = window.getComputedStyle(node);
  const rect = node.getBoundingClientRect();
  return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0;
}
function labelTextFor(input) {
  const parentText = (input.parentElement && input.parentElement.innerText) || "";
  return parentText.replace(/\\s+/g, " ").trim();
}
const target = normalize(assignee);
let scope = null;
const labelNodes = Array.from(document.querySelectorAll("td, th, label, span, div"))
  .filter(isVisible)
  .filter(node => normalize(node.innerText).includes("担当"));
for (const node of labelNodes) {
  const row = node.closest("tr");
  if (row) {
    scope = row;
    break;
  }
}
const checkboxRoot = scope || document;
const checkboxes = Array.from(checkboxRoot.querySelectorAll("input[type='checkbox']"))
  .filter(isVisible);
for (const box of checkboxes) {
  if (box.checked) {
    box.click();
  }
}
for (const box of checkboxes) {
  const labelText = labelTextFor(box);
  if (!normalize(labelText).includes(target)) continue;
  box.scrollIntoView({block: "center", inline: "center"});
  if (!box.checked) {
    box.click();
  }
  if (!box.checked) {
    box.checked = true;
    box.dispatchEvent(new Event("input", { bubbles: true }));
    box.dispatchEvent(new Event("change", { bubbles: true }));
  }
  return { ok: box.checked, actual_label: labelText };
}
return { ok: false, actual_label: "" };
"""
        try:
            raw_result = self.driver.execute_script(script, assignee) or {}
            result["ok"] = bool(raw_result.get("ok"))
            result["actual_label"] = raw_result.get("actual_label", "")
        except Exception:
            pass
        return result

    def fill_action_schedule_form(self, target_month_value: str, target_month_label: str, assignee: str) -> Dict[str, str]:
        month_result = self.select_action_month(target_month_value, target_month_label)
        assignee_result = self.set_action_assignee_checkbox(assignee)
        return {
            "month_ok": month_result.get("ok", False),
            "assignee_ok": assignee_result.get("ok", False),
            "actual_month_value": month_result.get("actual_value", ""),
            "actual_month_text": month_result.get("actual_text", ""),
            "actual_assignee": assignee_result.get("actual_label", ""),
        }

    def get_action_schedule_form_values(self) -> Dict[str, str]:
        select_element = self.find_select_by_label("themonth", "年月")
        month_value = ""
        month_text = ""
        if select_element:
            try:
                select = Select(select_element)
                month_value = (select.first_selected_option.get_attribute("value") or "").strip()
                month_text = (select.first_selected_option.text or "").strip()
            except Exception:
                month_value = (select_element.get_attribute("value") or "").strip()
                month_text = month_value
        return {
            "month_value": month_value,
            "month_text": month_text,
        }

    def submit_action_schedule_search(self, target_month_value: str, timeout: int = 10) -> bool:
        if not self.driver:
            return False
        before_url = self.driver.current_url or ""
        before_rows = self.collect_action_schedule_results(target_month_value)
        before_signature = "|".join(
            f"{row.get('deadline','')}::{row.get('start_time','')}::{row.get('customer_name','')}::{row.get('inspection_type','')}"
            for row in before_rows[:10]
        )
        if not self.click_button_by_text("条件指定"):
            return False
        try:
            WebDriverWait(self.driver, timeout).until(
                lambda driver: self._action_schedule_search_submitted(before_url, before_signature, target_month_value)
            )
            return True
        except TimeoutException:
            return False

    def _action_schedule_search_submitted(self, before_url: str, before_signature: str, target_month_value: str) -> bool:
        if not self.driver:
            return False
        current_url = self.driver.current_url or ""
        if target_month_value and f"themonth={target_month_value}" not in current_url and before_url == current_url:
            return False
        rows = self.collect_action_schedule_results(target_month_value)
        current_signature = "|".join(
            f"{row.get('deadline','')}::{row.get('start_time','')}::{row.get('customer_name','')}::{row.get('inspection_type','')}"
            for row in rows[:10]
        )
        return bool(rows) and (current_url != before_url or current_signature != before_signature or f"themonth={target_month_value}" in current_url)

    def wait_for_action_schedule_results(self, target_month_value: str, timeout: int = 8):
        if not self.driver:
            return
        try:
            WebDriverWait(self.driver, timeout).until(
                lambda driver: len(self.collect_action_schedule_results(target_month_value)) > 0
            )
        except TimeoutException:
            pass

    def collect_action_schedule_results(self, target_month_value: str = "") -> List[Dict[str, str]]:
        if not self.driver:
            return []
        script = """
const targetMonth = arguments[0];
const blockedWords = ["休み", "会議"];
function normalize(text) {
  return (text || "").replace(/\\s+/g, " ").trim();
}
function compact(text) {
  return (text || "").replace(/\\s+/g, "");
}
function toDate(text) {
  const match = (text || "").match(/(\\d{2})\\/(\\d{2})/);
  if (!match) return "";
  const year = targetMonth ? targetMonth.slice(0, 4) : "";
  if (!year) return "";
  return year + "/" + match[1] + "/" + match[2];
}
function extractCity(address) {
  if (!address) return "";
  const normalized = address.replace(/地図/g, "").trim();
  const cityMatch = normalized.match(/(?:都|道|府|県)([^\\s\\u3000]+?[市区町村])/);
  if (cityMatch) return cityMatch[1];
  const plainMatch = normalized.match(/([^\\s\\u3000]+?[市区町村])/);
  return plainMatch ? plainMatch[1] : "";
}
function extractNameFromAddress(address) {
  if (!address) return "";
  const normalized = address.replace(/地図/g, "").trim();
  const parts = normalized.split(/[:：]/);
  if (parts.length >= 2) {
    return parts.slice(1).join(" ").trim();
  }
  return "";
}
function cleanAddress(address) {
  return normalize(address).replace(/地図/g, "").trim();
}
function containsBlockedWord(text) {
  return blockedWords.some(word => (text || "").includes(word));
}
const results = [];
const seen = new Set();
for (const table of Array.from(document.querySelectorAll("table"))) {
  let currentDate = "";
  for (const row of Array.from(table.querySelectorAll("tr"))) {
    const cells = Array.from(row.querySelectorAll("td, th"));
    if (!cells.length) continue;
    const texts = cells.map(cell => normalize(cell.innerText)).filter(Boolean);
    if (!texts.length) continue;
    const rowText = texts.join(" ");
    const dateCell = texts.find(text => /^\\d{2}\\/\\d{2}/.test(text));
    if (dateCell) {
      currentDate = toDate(dateCell);
    }
    const timeIndex = texts.findIndex(text => /^(\\d{1,2}:\\d{2}|午前|午後|終日)$/.test(text));
    if (timeIndex < 0 || !currentDate) continue;
    const startTime = texts[timeIndex];
    const trailingTexts = texts.slice(timeIndex + 1).filter(Boolean);
    let customerName = "";
    let inspectionType = "";
    if (trailingTexts.length >= 2) {
      customerName = trailingTexts[0];
      inspectionType = trailingTexts[1];
    } else if (trailingTexts.length === 1) {
      inspectionType = trailingTexts[0];
    }
    if (!inspectionType) continue;
    if (containsBlockedWord(rowText) || containsBlockedWord(customerName) || containsBlockedWord(inspectionType)) continue;
    if (/日報|条件指定|リセット/.test(rowText)) continue;
    let address = "";
    const nextRow = row.nextElementSibling;
    if (nextRow) {
      const nextText = cleanAddress(nextRow.innerText);
      if (nextText && /(?:都|道|府|県)|市|区|町|村/.test(nextText)) {
        address = nextText;
      }
    }
    const cityName = extractCity(address);
    const addressName = extractNameFromAddress(address);
    if (addressName && !customerName) {
      customerName = addressName;
    }
    if (containsBlockedWord(address) || containsBlockedWord(customerName)) continue;
    const summaryName = [cityName, customerName].filter(Boolean).join(" ");
    const taskKey = [currentDate, startTime, summaryName || customerName, inspectionType].join("|");
    if (seen.has(taskKey)) continue;
    seen.add(taskKey);
    results.push({
      deadline: currentDate,
      start_time: startTime,
      customer_name: customerName,
      inspection_type: inspectionType,
      address: address,
      city_name: cityName,
      summary_name: summaryName || customerName,
      source: window.location.href
    });
  }
}
return results;
"""
        try:
            return self.driver.execute_script(script, target_month_value) or []
        except Exception:
            return []

    def fill_contract_search_form(self, target_date: str, assignee: str) -> Dict[str, str]:
        result = {
            "target_date_ok": False,
            "assignee_ok": False,
            "actual_target_date": "",
            "actual_assignee": "",
        }
        target_element = self.find_contract_input("targetdate", "対象日")
        assignee_element = self.find_contract_input("tantou", "点検担当")
        if target_date and target_element:
            result["target_date_ok"] = self._clear_and_type_element(target_element, target_date)
            result["actual_target_date"] = str(target_element.get_attribute("value") or "")
        if assignee and assignee_element:
            result["assignee_ok"] = self._clear_and_type_element(assignee_element, assignee)
            result["actual_assignee"] = str(assignee_element.get_attribute("value") or "")
        return result

    def get_contract_form_values(self) -> Dict[str, str]:
        target_element = self.find_contract_input("targetdate", "対象日")
        assignee_element = self.find_contract_input("tantou", "点検担当")
        return {
            "target_date": str(target_element.get_attribute("value") or "") if target_element else "",
            "assignee": str(assignee_element.get_attribute("value") or "") if assignee_element else "",
        }

    def find_contract_input(self, preferred_name: str, fallback_label: str):
        if self.driver and preferred_name:
            try:
                candidates = self.driver.find_elements(By.NAME, preferred_name)
                for element in candidates:
                    if element.is_displayed():
                        return element
                if candidates:
                    return candidates[0]
            except Exception:
                pass
        return self.find_input_by_label(fallback_label)

    def _clear_and_type_element(self, element: Any, value: str) -> bool:
        if not self.driver or not element:
            return False
        try:
            self.driver.execute_script(
                """
arguments[0].scrollIntoView({block: "center", inline: "center"});
arguments[0].focus();
""",
                element,
            )
        except Exception:
            pass
        try:
            element.click()
            element.send_keys(Keys.CONTROL, "a")
            element.send_keys(Keys.DELETE)
            element.send_keys(Keys.BACKSPACE)
            element.send_keys(value)
            self.driver.execute_script(
                """
arguments[0].dispatchEvent(new Event("input", { bubbles: true }));
arguments[0].dispatchEvent(new Event("change", { bubbles: true }));
""",
                element,
            )
            return (element.get_attribute("value") or "").strip() == value
        except Exception:
            return False

    def click_contract_display_button(self) -> bool:
        if not self.driver:
            return False
        if self.click_button_by_text("表示"):
            return True
        script = """
const nodes = Array.from(document.querySelectorAll("button, input[type='submit'], input[type='button'], a"));
function normalize(value) {
  return (value || "").replace(/\\s+/g, "");
}
const target = nodes.find(node => normalize(node.value || node.innerText || "") === "表示");
if (!target) return false;
target.scrollIntoView({block: "center", inline: "center"});
target.click();
return true;
"""
        try:
            return bool(self.driver.execute_script(script))
        except Exception:
            return False

    def submit_contract_search(self, target_date: str, assignee: str, timeout: int = 10) -> bool:
        if not self.driver:
            return False
        before_url = self.driver.current_url or ""
        before_rows = self.collect_secondary_results()
        before_signature = "|".join(
            f"{row.get('start_time','')}::{row.get('customer_name','')}::{row.get('assignee','')}"
            for row in before_rows[:5]
        )

        assignee_element = self.find_input_by_label("点検担当")
        if assignee_element:
            try:
                assignee_element.send_keys(Keys.TAB)
            except Exception:
                pass

        if not self.click_contract_display_button():
            return False

        expected_target = f"targetdate={target_date}" if target_date else ""
        expected_assignee = assignee
        try:
            WebDriverWait(self.driver, timeout).until(
                lambda driver: self._contract_search_submitted(
                    before_signature,
                    expected_target,
                    expected_assignee,
                )
            )
            return True
        except TimeoutException:
            return False

    def _contract_search_submitted(
        self,
        before_signature: str,
        expected_target: str,
        expected_assignee: str,
    ) -> bool:
        if not self.driver:
            return False
        current_url = self.driver.current_url or ""
        if expected_target:
            if expected_target not in current_url:
                return False
        rows = self.collect_secondary_results()
        current_signature = "|".join(
            f"{row.get('start_time','')}::{row.get('customer_name','')}::{row.get('assignee','')}"
            for row in rows[:5]
        )
        if expected_target:
            return bool(rows)
        return current_signature != before_signature

    def click_button_by_text(self, text: str) -> bool:
        if not self.driver or not text:
            return False
        script = """
const text = arguments[0];
function normalize(value) {
  return (value || "").replace(/\\s+/g, "");
}
const nodes = Array.from(document.querySelectorAll("button, input[type='submit'], input[type='button'], a"));
const target = nodes.find(node => {
  const label = node.value || node.innerText || "";
  return normalize(label).includes(normalize(text));
});
if (!target) return false;
target.click();
return true;
"""
        try:
            return bool(self.driver.execute_script(script, text))
        except Exception:
            return False

    def collect_secondary_results(self) -> List[Dict[str, str]]:
        if not self.driver:
            return []
        script = """
function normalize(text) {
  return (text || "").replace(/\\s+/g, " ").trim();
}
function compact(text) {
  return (text || "").replace(/\\s+/g, "");
}
const rows = [];
for (const table of Array.from(document.querySelectorAll("table"))) {
  const headers = Array.from(table.querySelectorAll("th")).map(th => normalize(th.innerText));
  const compactHeaders = headers.map(compact);
  if (!compactHeaders.includes("開始時間") || !compactHeaders.includes("物件名")) continue;
  const timeIndex = compactHeaders.indexOf("開始時間");
  const nameIndex = compactHeaders.indexOf("物件名");
  const assigneeIndex = compactHeaders.indexOf("担当");
  const issuerIndex = compactHeaders.indexOf("発注者");
  const typeIndex = compactHeaders.indexOf("物件タイプ");
  for (const tr of Array.from(table.querySelectorAll("tr")).slice(1)) {
    const cells = Array.from(tr.querySelectorAll("td"));
    if (!cells.length) continue;
    rows.push({
      start_time: normalize(cells[timeIndex] ? cells[timeIndex].innerText : ""),
      customer_name: normalize(cells[nameIndex] ? cells[nameIndex].innerText : ""),
      assignee: normalize(cells[assigneeIndex] ? cells[assigneeIndex].innerText : ""),
      task_subtype: normalize(cells[issuerIndex] ? cells[issuerIndex].innerText : ""),
      property_type: normalize(cells[typeIndex] ? cells[typeIndex].innerText : ""),
      raw_text: normalize(tr.innerText),
    });
  }
  if (rows.length) return rows;
}
return rows;
"""
        try:
            return self.driver.execute_script(script) or []
        except Exception:
            return []

    def wait_for_secondary_results(self, timeout: int = 8):
        if not self.driver:
            return
        try:
            WebDriverWait(self.driver, timeout).until(
                lambda driver: len(self.collect_secondary_results()) > 0
            )
        except TimeoutException:
            pass
