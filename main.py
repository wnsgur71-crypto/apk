"""사계절한식뷔페 - 안드로이드(Kivy) 버전
갤럭시 Z 플립6 메인화면 / 커버(외부)화면 모두 쓸 수 있도록 세로 스크롤 + 큰 터치 버튼으로 구성.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime
from typing import Callable, Optional

from kivy.config import Config

Config.set("kivy", "exit_on_escape", "0")

from kivy.app import App
from kivy.clock import Clock
from kivy.core.text import LabelBase, DEFAULT_FONT
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

# ---------------------------------------------------------------- 한글 폰트
_HERE = os.path.dirname(os.path.abspath(__file__))
LabelBase.register(
    DEFAULT_FONT,
    fn_regular=os.path.join(_HERE, "fonts", "NanumGothic-Regular.ttf"),
    fn_bold=os.path.join(_HERE, "fonts", "NanumGothic-Bold.ttf"),
)

DB_NAME = "buffet_touch.db"  # App.build()에서 앱 전용 폴더 경로로 바뀝니다.
DEFAULT_PIN = "1234"
LIST_LIMIT = 150  # 목록에 한 번에 보여줄 최대 행 수 (합계는 전체 기준)

C_BG = (0.96, 0.97, 0.98, 1)
C_TEXT = (0.06, 0.09, 0.16, 1)
C_MUTED = (0.28, 0.33, 0.41, 1)
C_BLUE = (0.145, 0.388, 0.922, 1)
C_GREEN = (0.086, 0.639, 0.29, 1)
C_ORANGE = (0.918, 0.345, 0.047, 1)
C_RED = (0.72, 0.11, 0.11, 1)
C_GRAY = (0.886, 0.91, 0.941, 1)
C_ROW = (1, 1, 1, 1)
C_ROW_SEL = (0.78, 0.86, 0.99, 1)
WHITE = (1, 1, 1, 1)

PAY_TYPES = ["시급", "일급"]
CATEGORIES = ["매출", "식자재", "인건비", "공과금/기타"]

FIELD_LABELS = {
    "work_date": "날짜", "staff_name": "직원명", "check_in": "출근", "check_out": "퇴근",
    "pay_type": "급여기준", "wage_rate": "단가", "work_minutes": "근무시간", "wage_amount": "급여",
    "note": "비고", "entry_date": "날짜", "company_name": "기업체명", "headcount": "식수",
    "category": "구분", "amount": "금액", "memo": "비고",
}
TABLE_LABELS = {"attendance": "출근/급여", "ledger": "배달/장부"}


# ---------------------------------------------------------------- 계산/DB 로직 (원본 그대로)
def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def month_str() -> str:
    return datetime.now().strftime("%Y-%m")


def hm_str() -> str:
    return datetime.now().strftime("%H:%M")


def hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode("utf-8")).hexdigest()


def parse_hm_to_minutes(hm: str) -> Optional[int]:
    s = (hm or "").strip()
    if not s:
        return None
    try:
        dt = datetime.strptime(s, "%H:%M")
        return dt.hour * 60 + dt.minute
    except ValueError:
        return None


def calc_work_minutes(check_in: str, check_out: str) -> int:
    m_in = parse_hm_to_minutes(check_in)
    m_out = parse_hm_to_minutes(check_out)
    if m_in is None or m_out is None:
        return 0
    diff = m_out - m_in
    if diff < 0:
        diff += 24 * 60
    return diff


def format_duration_hm(total_minutes: int) -> str:
    mins = max(0, int(total_minutes))
    h, m = divmod(mins, 60)
    return f"{h}시간 {m:02d}분"


def calc_wage(pay_type: str, rate: int, total_minutes: int, check_in: str = "", check_out: str = "") -> int:
    rate = max(0, int(rate or 0))
    if pay_type == "일급":
        if total_minutes > 0 or parse_hm_to_minutes(check_in) is not None or parse_hm_to_minutes(check_out) is not None:
            return rate
        return 0
    return int(round((total_minutes / 60.0) * rate))


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS staff_wages (
            staff_name TEXT PRIMARY KEY,
            pay_type TEXT NOT NULL DEFAULT '시급',
            rate INTEGER NOT NULL DEFAULT 10000,
            updated_at TEXT NOT NULL
        )""")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            work_date TEXT NOT NULL,
            staff_name TEXT NOT NULL,
            check_in TEXT DEFAULT '',
            check_out TEXT DEFAULT '',
            pay_type TEXT NOT NULL DEFAULT '시급',
            wage_rate INTEGER NOT NULL DEFAULT 0,
            work_minutes INTEGER NOT NULL DEFAULT 0,
            wage_amount INTEGER NOT NULL DEFAULT 0,
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_date TEXT NOT NULL,
            company_name TEXT DEFAULT '',
            headcount INTEGER NOT NULL DEFAULT 0,
            category TEXT NOT NULL,
            amount INTEGER NOT NULL,
            memo TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            logged_at TEXT NOT NULL,
            target_table TEXT NOT NULL,
            target_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            before_data TEXT,
            after_data TEXT
        )""")
    cur.execute("SELECT value FROM settings WHERE key = 'admin_pin_hash'")
    if cur.fetchone() is None:
        cur.execute("INSERT INTO settings (key, value) VALUES (?, ?)", ("admin_pin_hash", hash_pin(DEFAULT_PIN)))
    conn.commit()
    conn.close()


def write_audit_log(cur, target_table, target_id, action, before_obj, after_obj) -> None:
    cur.execute(
        "INSERT INTO audit_logs (logged_at, target_table, target_id, action, before_data, after_data) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            now_str(), target_table, target_id, action,
            json.dumps(before_obj, ensure_ascii=False) if before_obj is not None else None,
            json.dumps(after_obj, ensure_ascii=False) if after_obj is not None else None,
        ),
    )


def format_audit_payload(raw_json: Optional[str]) -> str:
    if not raw_json:
        return "-"
    try:
        data = json.loads(raw_json)
    except Exception:
        return str(raw_json)
    if not isinstance(data, dict):
        return str(raw_json)
    parts = []
    for k, v in data.items():
        label = FIELD_LABELS.get(k, k)
        if k in ("wage_rate", "wage_amount", "amount") and isinstance(v, (int, float)):
            val = f"{int(v):,}원"
        elif k == "headcount" and isinstance(v, (int, float)):
            val = f"{int(v):,}명"
        elif k == "work_minutes" and isinstance(v, (int, float)):
            val = format_duration_hm(int(v))
        else:
            val = str(v) if v not in (None, "") else "-"
        parts.append(f"{label}: {val}")
    return " | ".join(parts)


def get_staff_wage_config(staff_name: str):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT pay_type, rate FROM staff_wages WHERE staff_name = ?", (staff_name,))
    row = cur.fetchone()
    conn.close()
    if row:
        return row["pay_type"], int(row["rate"])
    return "시급", 10000


# ---------------------------------------------------------------- 공통 위젯
class L(Label):
    """줄바꿈되는 왼쪽 정렬 라벨. auto=True면 글자 높이에 맞춰 높이가 늘어납니다."""

    def __init__(self, auto=True, **kw):
        kw.setdefault("font_size", sp(15))
        kw.setdefault("color", C_TEXT)
        kw.setdefault("halign", "left")
        kw.setdefault("valign", "middle")
        self.auto = auto
        if auto:
            kw.setdefault("size_hint_y", None)
        super().__init__(**kw)
        if auto:
            self.bind(width=lambda i, w: setattr(i, "text_size", (w, None)))
            self.bind(texture_size=lambda i, ts: setattr(i, "height", max(ts[1] + dp(6), dp(28))))
        else:
            self.bind(size=lambda i, s: setattr(i, "text_size", s))


def B(text, bg=C_BLUE, fg=WHITE, h=None, fs=15, **kw) -> Button:
    b = Button(text=text, background_normal="", background_down="", background_color=bg,
               color=fg, font_size=sp(fs), bold=True, **kw)
    if h:
        b.size_hint_y = None
        b.height = h
    b.bind(state=lambda i, s: setattr(i, "opacity", 0.7 if s == "down" else 1))
    return b


def T(text="", hint="", password=False, **kw) -> TextInput:
    return TextInput(text=text, hint_text=hint, password=password, multiline=False, write_tab=False,
                     font_size=sp(16), padding=[dp(8), dp(10)], **kw)


def S(text, values) -> Spinner:
    return Spinner(text=text, values=values, font_size=sp(16), background_normal="",
                   background_color=C_GRAY, color=C_TEXT)


def form_row(label, widget, label_w=0.32, h=dp(46)) -> BoxLayout:
    row = BoxLayout(size_hint_y=None, height=h, spacing=dp(6))
    row.add_widget(L(text=label, auto=False, size_hint_x=label_w, font_size=sp(13), color=C_MUTED))
    row.add_widget(widget)
    return row


def vgrid(**kw) -> GridLayout:
    g = GridLayout(cols=1, size_hint_y=None, spacing=kw.pop("spacing", dp(6)), **kw)
    g.bind(minimum_height=g.setter("height"))
    return g


_OPEN_POPUPS: list = []


def show_popup(title: str, content, size_hint=(0.94, None), height=None) -> Popup:
    pop = Popup(title=title, content=content, auto_dismiss=False, size_hint=size_hint,
                title_size=sp(16), separator_color=C_BLUE)
    if height:
        pop.size_hint_y = None
        pop.height = height
    _OPEN_POPUPS.append(pop)
    pop.bind(on_dismiss=lambda p: _OPEN_POPUPS.remove(p) if p in _OPEN_POPUPS else None)
    pop.open()
    return pop


def msg(title: str, text: str, on_close: Optional[Callable] = None) -> None:
    box = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(8))
    box.add_widget(L(text=text, auto=False, size_hint_y=1, font_size=sp(15)))
    ok = B("확인", h=dp(46))
    box.add_widget(ok)
    pop = show_popup(title, box, height=dp(240))

    def _close(*_):
        pop.dismiss()
        if on_close:
            on_close()
    ok.bind(on_release=_close)


def confirm(title: str, text: str, on_yes: Callable) -> None:
    box = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(8))
    box.add_widget(L(text=text, auto=False, size_hint_y=1, font_size=sp(15)))
    row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
    yes, no = B("예", C_RED), B("아니오", C_GRAY, C_TEXT)
    row.add_widget(yes)
    row.add_widget(no)
    box.add_widget(row)
    pop = show_popup(title, box, height=dp(260))
    no.bind(on_release=lambda *_: pop.dismiss())

    def _yes(*_):
        pop.dismiss()
        on_yes()
    yes.bind(on_release=_yes)


def ask_text(title: str, prompt: str, on_ok: Callable[[str], None], password=False) -> None:
    box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
    box.add_widget(L(text=prompt, auto=False, size_hint_y=1, font_size=sp(14)))
    ti = T(password=password, size_hint_y=None, height=dp(46))
    box.add_widget(ti)
    row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
    ok, cancel = B("확인"), B("취소", C_GRAY, C_TEXT)
    row.add_widget(ok)
    row.add_widget(cancel)
    box.add_widget(row)
    pop = show_popup(title, box, height=dp(280))
    pop.bind(on_open=lambda *_: Clock.schedule_once(lambda dt: setattr(ti, "focus", True), 0.2))
    cancel.bind(on_release=lambda *_: pop.dismiss())

    def _ok(*_):
        value = ti.text
        pop.dismiss()
        on_ok(value)
    ok.bind(on_release=_ok)
    ti.bind(on_text_validate=_ok)


def verify_pin(prompt: str, on_ok: Callable[[], None]) -> None:
    def _check(entered: str):
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT value FROM settings WHERE key = 'admin_pin_hash'")
        row = cur.fetchone()
        conn.close()
        if row and hash_pin(entered) == row["value"]:
            on_ok()
        else:
            msg("비밀번호 오류", "관리자 비밀번호가 일치하지 않습니다.")
    ask_text("관리자 비밀번호 확인", prompt, _check, password=True)


def form_popup(title: str, fields: list, on_submit: Callable[[dict], Optional[str]],
               done_msg: Optional[str] = None) -> None:
    """fields: (key, 라벨, 초기값, 선택목록 또는 None). on_submit이 문자열을 돌려주면 오류로 보여줍니다."""
    root = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
    sv = ScrollView(do_scroll_x=False, bar_width=dp(4))
    grid = vgrid(spacing=dp(8))
    widgets = {}
    for key, label, init, values in fields:
        w = S(init, values) if values else T(init)
        widgets[key] = w
        grid.add_widget(form_row(label, w, label_w=0.34))
    sv.add_widget(grid)
    root.add_widget(sv)
    row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
    save, cancel = B("저장"), B("취소", C_GRAY, C_TEXT)
    row.add_widget(save)
    row.add_widget(cancel)
    root.add_widget(row)
    pop = show_popup(title, root, size_hint=(0.96, 0.9))
    cancel.bind(on_release=lambda *_: pop.dismiss())

    def _save(*_):
        err = on_submit({k: w.text for k, w in widgets.items()})
        if err:
            msg("입력 확인", err)
            return
        pop.dismiss()
        if done_msg:
            msg("완료", done_msg)
    save.bind(on_release=_save)


class ListBox(GridLayout):
    """눌러서 선택하는 목록. 스크롤은 바깥 페이지가 담당합니다."""

    def __init__(self, on_pick: Optional[Callable] = None, **kw):
        super().__init__(cols=1, size_hint_y=None, spacing=dp(2), **kw)
        self.bind(minimum_height=self.setter("height"))
        self.on_pick = on_pick
        self.selected = None
        self._btns = {}

    def set_items(self, items: list, empty_text: str = "데이터가 없습니다.") -> None:
        keep = self.selected
        self.clear_widgets()
        self._btns = {}
        if not items:
            self.selected = None
            self.add_widget(L(text=empty_text, color=C_MUTED))
            return
        for key, text in items:
            lines = text.count("\n") + 1
            b = Button(text=text, size_hint_y=None, height=dp(21 * lines + 20), background_normal="",
                       background_down="", color=C_TEXT, font_size=sp(14), halign="left", valign="middle",
                       padding=(dp(10), dp(6)))
            b.bind(size=lambda i, s: setattr(i, "text_size", (s[0] - dp(20), s[1])))
            b.bind(on_release=lambda _b, k=key: self.pick(k))
            self._btns[key] = b
            self.add_widget(b)
        self.selected = keep if keep in self._btns else None
        self._paint()

    def pick(self, key) -> None:
        self.selected = key
        self._paint()
        if self.on_pick:
            self.on_pick(key)

    def _paint(self) -> None:
        for k, b in self._btns.items():
            b.background_color = C_ROW_SEL if k == self.selected else C_ROW


class PageScreen(Screen):
    def __init__(self, ctx, **kw):
        super().__init__(**kw)
        self.ctx = ctx
        sv = ScrollView(do_scroll_x=False, bar_width=dp(4))
        self.body = vgrid(spacing=dp(8), padding=dp(10))
        sv.add_widget(self.body)
        self.add_widget(sv)
        self.build()

    def build(self) -> None:  # pragma: no cover
        raise NotImplementedError

    def refresh(self) -> None:  # pragma: no cover
        raise NotImplementedError

    def title(self, text: str) -> None:
        self.body.add_widget(L(text=text, bold=True, font_size=sp(16)))


# ---------------------------------------------------------------- 출근/퇴근
class AttendanceScreen(PageScreen):
    def build(self) -> None:
        self.title("1. 직원 선택")
        self.staff_grid = GridLayout(cols=2, size_hint_y=None, spacing=dp(6))
        self.staff_grid.bind(minimum_height=self.staff_grid.setter("height"))
        self.staff_grid.bind(width=lambda g, w: setattr(g, "cols", max(2, int(w // dp(140)))))
        self.body.add_widget(self.staff_grid)

        self.title("2. 출근 / 퇴근 찍기")
        self.sel_lbl = L(text="선택 직원: 미선택", bold=True, font_size=sp(17), color=C_BLUE)
        self.body.add_widget(self.sel_lbl)
        self.att_date = T(today_str())
        self.body.add_widget(form_row("날짜", self.att_date))
        self.att_note = T()
        self.body.add_widget(form_row("비고", self.att_note))

        row = BoxLayout(size_hint_y=None, height=dp(68), spacing=dp(8))
        b_in = B("출근 찍기", C_GREEN, fs=18)
        b_out = B("퇴근 찍기", C_ORANGE, fs=18)
        b_in.bind(on_release=lambda *_: self.touch_check_in())
        b_out.bind(on_release=lambda *_: self.touch_check_out())
        row.add_widget(b_in)
        row.add_widget(b_out)
        self.body.add_widget(row)

        self.body.add_widget(L(text="※ 기록 수정·삭제 시 관리자 비밀번호가 필요합니다. (기록을 눌러 선택)",
                               font_size=sp(12), color=C_MUTED))
        erow = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        be, bd = B("선택 수정 (비번)", C_GRAY, C_TEXT, fs=13), B("선택 삭제 (비번)", C_GRAY, C_TEXT, fs=13)
        be.bind(on_release=lambda *_: self.edit_attendance())
        bd.bind(on_release=lambda *_: self.delete_attendance())
        erow.add_widget(be)
        erow.add_widget(bd)
        self.body.add_widget(erow)

        self.list = ListBox()
        self.body.add_widget(self.list)

    # --- 직원 버튼
    def rebuild_staff_buttons(self) -> None:
        self.staff_grid.clear_widgets()
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT staff_name FROM staff_wages ORDER BY staff_name ASC")
        rows = cur.fetchall()
        conn.close()
        names = [r["staff_name"] for r in rows]
        if self.ctx.selected_staff not in names:
            self.ctx.selected_staff = ""
        self.sel_lbl.text = f"선택 직원: {self.ctx.selected_staff or '미선택'}"
        if not names:
            self.staff_grid.add_widget(L(text="등록된 직원이 없습니다.\n[급여] 탭에서 직원을 먼저 추가하세요.",
                                         color=C_MUTED))
            return
        for name in names:
            sel = name == self.ctx.selected_staff
            b = B(name, C_BLUE if sel else C_GRAY, WHITE if sel else C_TEXT, h=dp(56), fs=16)
            b.bind(on_release=lambda _b, n=name: self.select_staff(n))
            self.staff_grid.add_widget(b)

    def select_staff(self, name: str) -> None:
        self.ctx.selected_staff = name
        self.rebuild_staff_buttons()

    # --- 출근 / 퇴근
    def touch_check_in(self) -> None:
        name = self.ctx.selected_staff.strip()
        if not name:
            msg("직원 선택", "먼저 출근할 직원을 터치해 선택하세요.")
            return
        work_date = self.att_date.text.strip() or today_str()
        check_in = hm_str()
        pay_type, rate = get_staff_wage_config(name)
        note = self.att_note.text.strip()
        ts = now_str()

        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT id FROM attendance WHERE work_date = ? AND staff_name = ? "
            "AND (check_out IS NULL OR check_out = '') ORDER BY id DESC LIMIT 1",
            (work_date, name),
        )
        if cur.fetchone():
            conn.close()
            msg("이미 출근 처리됨",
                f"{name}님은 [{work_date}]에 아직 퇴근 처리되지 않은 기록이 있습니다.\n기존 기록을 먼저 퇴근 처리해 주세요.")
            return
        cur.execute(
            "INSERT INTO attendance (work_date, staff_name, check_in, check_out, pay_type, wage_rate, "
            "work_minutes, wage_amount, note, created_at, updated_at) VALUES (?, ?, ?, '', ?, ?, 0, 0, ?, ?, ?)",
            (work_date, name, check_in, pay_type, rate, note, ts, ts),
        )
        conn.commit()
        conn.close()
        self.att_note.text = ""
        self.ctx.refresh_all()
        msg("출근 완료", f"{name}님 [{work_date} {check_in}] 출근이 기록되었습니다.")

    def touch_check_out(self) -> None:
        name = self.ctx.selected_staff.strip()
        if not name:
            msg("직원 선택", "먼저 퇴근할 직원을 터치해 선택하세요.")
            return
        work_date = self.att_date.text.strip() or today_str()
        check_out = hm_str()
        extra_note = self.att_note.text.strip()
        ts = now_str()

        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT * FROM attendance WHERE work_date = ? AND staff_name = ? "
            "AND (check_out IS NULL OR check_out = '') ORDER BY id DESC LIMIT 1",
            (work_date, name),
        )
        row = cur.fetchone()
        if not row:
            conn.close()
            msg("퇴근할 출근 기록 없음",
                f"[{work_date}] {name}님의 미퇴근 출근 기록이 없습니다.\n출근 처리 후 퇴근 버튼을 눌러 주세요.")
            return
        rec = dict(row)
        check_in = rec["check_in"] or check_out
        pay_type, rate = get_staff_wage_config(name)
        mins = calc_work_minutes(check_in, check_out)
        wage = calc_wage(pay_type, rate, mins, check_in, check_out)
        merged = rec["note"] or ""
        if extra_note:
            merged = f"{merged} / {extra_note}".strip(" /")
        cur.execute(
            "UPDATE attendance SET check_in = ?, check_out = ?, pay_type = ?, wage_rate = ?, "
            "work_minutes = ?, wage_amount = ?, note = ?, updated_at = ? WHERE id = ?",
            (check_in, check_out, pay_type, rate, mins, wage, merged, ts, rec["id"]),
        )
        conn.commit()
        conn.close()
        self.att_note.text = ""
        self.ctx.refresh_all()
        msg("퇴근 완료", f"{name}님 [{check_out}] 퇴근 처리됨\n총 근무시간: {format_duration_hm(mins)}")

    # --- 수정 / 삭제
    def _selected(self) -> Optional[dict]:
        rec_id = self.list.selected
        if rec_id is None:
            msg("선택 없음", "대상 출근기록을 먼저 눌러 선택하세요.")
            return None
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM attendance WHERE id = ?", (rec_id,))
        row = cur.fetchone()
        conn.close()
        if not row:
            msg("오류", "선택한 기록을 찾을 수 없습니다.")
            self.ctx.refresh_all()
            return None
        return dict(row)

    def edit_attendance(self) -> None:
        record = self._selected()
        if not record:
            return

        def open_form():
            def submit(v: dict) -> Optional[str]:
                work_date, name = v["work_date"].strip(), v["staff_name"].strip()
                if not work_date or not name:
                    return "날짜와 직원명은 필수입니다."
                check_in, check_out = v["check_in"].strip(), v["check_out"].strip()
                pay_type, rate = get_staff_wage_config(name)
                mins = calc_work_minutes(check_in, check_out)
                after = {
                    "work_date": work_date, "staff_name": name, "check_in": check_in, "check_out": check_out,
                    "pay_type": pay_type, "wage_rate": rate, "work_minutes": mins,
                    "wage_amount": calc_wage(pay_type, rate, mins, check_in, check_out),
                    "note": v["note"].strip(),
                }
                before = {k: record[k] for k in after}
                conn = get_conn()
                cur = conn.cursor()
                cur.execute(
                    "UPDATE attendance SET work_date = ?, staff_name = ?, check_in = ?, check_out = ?, "
                    "pay_type = ?, wage_rate = ?, work_minutes = ?, wage_amount = ?, note = ?, updated_at = ? "
                    "WHERE id = ?",
                    (after["work_date"], after["staff_name"], after["check_in"], after["check_out"],
                     after["pay_type"], after["wage_rate"], after["work_minutes"], after["wage_amount"],
                     after["note"], now_str(), record["id"]),
                )
                write_audit_log(cur, "attendance", record["id"], "수정", before, after)
                conn.commit()
                conn.close()
                self.ctx.refresh_all()
                return None

            form_popup(f"출근기록 수정 (#{record['id']})", [
                ("work_date", "날짜", record["work_date"], None),
                ("staff_name", "직원명", record["staff_name"], None),
                ("check_in", "출근 HH:MM", record["check_in"] or "", None),
                ("check_out", "퇴근 HH:MM", record["check_out"] or "", None),
                ("note", "비고", record["note"] or "", None),
            ], submit, "출근기록이 수정되고 이력이 저장되었습니다.")

        verify_pin("출근기록을 수정하려면 관리자 비밀번호를 입력하세요.", open_form)

    def delete_attendance(self) -> None:
        record = self._selected()
        if not record:
            return

        def after_pin():
            def do_delete():
                before = {k: record[k] for k in (
                    "work_date", "staff_name", "check_in", "check_out", "pay_type",
                    "wage_rate", "work_minutes", "wage_amount", "note")}
                conn = get_conn()
                cur = conn.cursor()
                cur.execute("DELETE FROM attendance WHERE id = ?", (record["id"],))
                write_audit_log(cur, "attendance", record["id"], "삭제", before, None)
                conn.commit()
                conn.close()
                self.list.selected = None
                self.ctx.refresh_all()
                msg("삭제 완료", "출근기록이 삭제되고 이력이 저장되었습니다.")
            confirm("삭제 확인", f"[{record['work_date']}] {record['staff_name']} 출근기록을 삭제하시겠습니까?", do_delete)

        verify_pin("출근기록을 삭제하려면 관리자 비밀번호를 입력하세요.", after_pin)

    def refresh(self) -> None:
        self.rebuild_staff_buttons()
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM attendance ORDER BY work_date DESC, id DESC LIMIT ?", (LIST_LIMIT,))
        rows = cur.fetchall()
        conn.close()
        items = []
        for r in rows:
            text = (f"#{r['id']}  {r['work_date']}  {r['staff_name']}\n"
                    f"출근 {r['check_in'] or '-'}  퇴근 {r['check_out'] or '-'}  "
                    f"({format_duration_hm(int(r['work_minutes'] or 0))})")
            if r["note"]:
                text += f"\n{r['note']}"
            items.append((r["id"], text))
        self.list.set_items(items, "출근 기록이 없습니다.")


# ---------------------------------------------------------------- 급여기준 / 급여
class PayrollScreen(PageScreen):
    def build(self) -> None:
        self.title("급여기준 등록/수정")
        self.rate_name = T()
        self.body.add_widget(form_row("직원명", self.rate_name))
        self.rate_type = S("시급", PAY_TYPES)
        self.body.add_widget(form_row("급여기준", self.rate_type))
        self.rate_amount = T("10000")
        self.body.add_widget(form_row("단가(원)", self.rate_amount))
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        bs, bd = B("급여기준 저장"), B("선택 기준 삭제", C_GRAY, C_TEXT, fs=14)
        bs.bind(on_release=lambda *_: self.save_staff_rate())
        bd.bind(on_release=lambda *_: self.delete_staff_rate())
        row.add_widget(bs)
        row.add_widget(bd)
        self.body.add_widget(row)
        self.rate_list = ListBox(on_pick=self.on_rate_picked)
        self.body.add_widget(self.rate_list)

        self.title("월 급여 조회")
        mrow = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        self.pay_month = T(month_str())
        bq = B("월 조회", fs=14, size_hint_x=0.45)
        bq.bind(on_release=lambda *_: self.refresh_payroll_list())
        mrow.add_widget(self.pay_month)
        mrow.add_widget(bq)
        self.body.add_widget(mrow)
        self.pay_summary = L(text="", bold=True, font_size=sp(14))
        self.body.add_widget(self.pay_summary)
        bsum = B("직원별 월간합계", C_GRAY, C_TEXT, h=dp(44), fs=14)
        bsum.bind(on_release=lambda *_: self.open_monthly_staff_summary())
        self.body.add_widget(bsum)

        self.body.add_widget(L(text="※ 급여 내역 수정·삭제 시 관리자 비밀번호가 필요합니다. (기록을 눌러 선택)",
                               font_size=sp(12), color=C_MUTED))
        erow = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        be, bx = B("선택 수정 (비번)", C_GRAY, C_TEXT, fs=13), B("선택 삭제 (비번)", C_GRAY, C_TEXT, fs=13)
        be.bind(on_release=lambda *_: self.edit_payroll())
        bx.bind(on_release=lambda *_: self.delete_payroll())
        erow.add_widget(be)
        erow.add_widget(bx)
        self.body.add_widget(erow)
        self.pay_list = ListBox()
        self.body.add_widget(self.pay_list)

    # --- 급여기준
    def on_rate_picked(self, name: str) -> None:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT pay_type, rate FROM staff_wages WHERE staff_name = ?", (name,))
        row = cur.fetchone()
        conn.close()
        if row:
            self.rate_name.text = name
            self.rate_type.text = row["pay_type"]
            self.rate_amount.text = str(int(row["rate"]))

    def save_staff_rate(self) -> None:
        name = self.rate_name.text.strip()
        pay_type = self.rate_type.text.strip()
        raw_rate = self.rate_amount.text.replace(",", "").strip()
        if not name:
            msg("입력 확인", "직원명을 입력하세요.")
            return
        if not raw_rate.isdigit():
            msg("입력 확인", "단가는 0 이상의 숫자로 입력하세요.")
            return

        def do_save():
            conn = get_conn()
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO staff_wages (staff_name, pay_type, rate, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(staff_name) DO UPDATE SET pay_type = excluded.pay_type, "
                "rate = excluded.rate, updated_at = excluded.updated_at",
                (name, pay_type, int(raw_rate), now_str()),
            )
            conn.commit()
            conn.close()
            self.ctx.refresh_all()
            msg("저장 완료", "급여기준이 저장되었습니다.")
        verify_pin("급여기준을 저장·변경하려면 관리자 비밀번호를 입력하세요.", do_save)

    def delete_staff_rate(self) -> None:
        name = self.rate_list.selected
        if not name:
            msg("선택 없음", "삭제할 급여기준 행을 눌러 선택하세요.")
            return

        def after_pin():
            def do_delete():
                conn = get_conn()
                cur = conn.cursor()
                cur.execute("DELETE FROM staff_wages WHERE staff_name = ?", (name,))
                conn.commit()
                conn.close()
                self.rate_list.selected = None
                self.ctx.refresh_all()
                msg("삭제 완료", "급여기준이 삭제되었습니다.")
            confirm("삭제 확인", f"[{name}] 직원의 급여기준을 삭제하시겠습니까?", do_delete)
        verify_pin("급여기준을 삭제하려면 관리자 비밀번호를 입력하세요.", after_pin)

    # --- 월간 합계
    def open_monthly_staff_summary(self) -> None:
        month = self.pay_month.text.strip() or month_str()
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "SELECT staff_name, COUNT(*) AS cnt, COALESCE(SUM(work_minutes), 0) AS sum_mins, "
            "COALESCE(SUM(wage_amount), 0) AS sum_wage FROM attendance "
            "WHERE substr(work_date, 1, 7) = ? GROUP BY staff_name ORDER BY sum_wage DESC, staff_name ASC",
            (month,),
        )
        rows = cur.fetchall()
        conn.close()

        root = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        sv = ScrollView(do_scroll_x=False, bar_width=dp(4))
        grid = vgrid(spacing=dp(6))
        if not rows:
            grid.add_widget(L(text="해당 월 기록이 없습니다.", color=C_MUTED))
        for r in rows:
            grid.add_widget(L(
                text=f"{r['staff_name']}\n{r['cnt']}건 · {format_duration_hm(int(r['sum_mins'] or 0))}\n"
                     f"총 급여 {int(r['sum_wage'] or 0):,}원", font_size=sp(15)))
        sv.add_widget(grid)
        root.add_widget(sv)
        close = B("닫기", h=dp(46))
        root.add_widget(close)
        pop = show_popup(f"{month} 직원별 월간 급여 합계", root, size_hint=(0.94, 0.8))
        close.bind(on_release=lambda *_: pop.dismiss())

    # --- 급여 기록 수정/삭제
    def _selected(self) -> Optional[dict]:
        rec_id = self.pay_list.selected
        if rec_id is None:
            msg("선택 없음", "대상 급여 기록을 먼저 눌러 선택하세요.")
            return None
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM attendance WHERE id = ?", (rec_id,))
        row = cur.fetchone()
        conn.close()
        if not row:
            msg("오류", "선택한 기록을 찾을 수 없습니다.")
            self.ctx.refresh_all()
            return None
        return dict(row)

    def edit_payroll(self) -> None:
        record = self._selected()
        if not record:
            return

        def open_form():
            def submit(v: dict) -> Optional[str]:
                work_date, name = v["work_date"].strip(), v["staff_name"].strip()
                raw_rate = v["wage_rate"].replace(",", "").strip()
                raw_mins = v["work_minutes"].replace(",", "").strip()
                raw_wage = v["wage_amount"].replace(",", "").strip()
                if not work_date or not name:
                    return "날짜와 직원명은 필수입니다."
                if not raw_rate.isdigit() or not raw_mins.isdigit() or not raw_wage.lstrip("-").isdigit():
                    return "단가, 근무시간(분), 급여금액은 숫자로 입력하세요."
                after = {
                    "work_date": work_date, "staff_name": name, "pay_type": v["pay_type"].strip(),
                    "wage_rate": int(raw_rate), "work_minutes": int(raw_mins), "wage_amount": int(raw_wage),
                }
                before = {k: record[k] for k in after}
                conn = get_conn()
                cur = conn.cursor()
                cur.execute(
                    "UPDATE attendance SET work_date = ?, staff_name = ?, pay_type = ?, wage_rate = ?, "
                    "work_minutes = ?, wage_amount = ?, updated_at = ? WHERE id = ?",
                    (after["work_date"], after["staff_name"], after["pay_type"], after["wage_rate"],
                     after["work_minutes"], after["wage_amount"], now_str(), record["id"]),
                )
                write_audit_log(cur, "attendance", record["id"], "수정", before, after)
                conn.commit()
                conn.close()
                self.ctx.refresh_all()
                return None

            form_popup(f"급여 항목 수정 (#{record['id']})", [
                ("work_date", "날짜", record["work_date"], None),
                ("staff_name", "직원명", record["staff_name"], None),
                ("pay_type", "급여기준", record.get("pay_type") or "시급", PAY_TYPES),
                ("wage_rate", "단가(원)", str(record.get("wage_rate") or 0), None),
                ("work_minutes", "근무시간(분)", str(record.get("work_minutes") or 0), None),
                ("wage_amount", "급여금액(원)", str(record.get("wage_amount") or 0), None),
            ], submit, "급여 기록이 수정되고 이력이 저장되었습니다.")
        verify_pin("급여 기록을 수정하려면 관리자 비밀번호를 입력하세요.", open_form)

    def delete_payroll(self) -> None:
        record = self._selected()
        if not record:
            return

        def after_pin():
            def do_delete():
                before = {k: record[k] for k in (
                    "work_date", "staff_name", "pay_type", "wage_rate", "work_minutes", "wage_amount")}
                conn = get_conn()
                cur = conn.cursor()
                cur.execute("DELETE FROM attendance WHERE id = ?", (record["id"],))
                write_audit_log(cur, "attendance", record["id"], "삭제", before, None)
                conn.commit()
                conn.close()
                self.pay_list.selected = None
                self.ctx.refresh_all()
                msg("삭제 완료", "급여 기록이 삭제되고 이력이 저장되었습니다.")
            confirm("삭제 확인",
                    f"[{record['work_date']}] {record['staff_name']} ({int(record['wage_amount'] or 0):,}원) "
                    "기록을 삭제하시겠습니까?", do_delete)
        verify_pin("급여 기록을 삭제하려면 관리자 비밀번호를 입력하세요.", after_pin)

    # --- 새로고침
    def refresh(self) -> None:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT staff_name, pay_type, rate, updated_at FROM staff_wages ORDER BY staff_name ASC")
        rates = cur.fetchall()
        conn.close()
        self.rate_list.set_items(
            [(r["staff_name"], f"{r['staff_name']}   {r['pay_type']} {int(r['rate']):,}원\n수정 {r['updated_at']}")
             for r in rates], "등록된 급여기준이 없습니다.")
        self.refresh_payroll_list()

    def refresh_payroll_list(self) -> None:
        month = self.pay_month.text.strip() or month_str()
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM attendance WHERE substr(work_date, 1, 7) = ? ORDER BY work_date DESC, id DESC",
                    (month,))
        rows = cur.fetchall()
        conn.close()
        total_mins = sum(int(r["work_minutes"] or 0) for r in rows)
        total_wage = sum(int(r["wage_amount"] or 0) for r in rows)
        self.pay_summary.text = (f"[{month}] {len(rows)}건\n총 근무시간: {format_duration_hm(total_mins)}\n"
                                 f"총 급여: {total_wage:,}원")
        items = []
        for r in rows:
            items.append((r["id"],
                          f"#{r['id']}  {r['work_date']}  {r['staff_name']}\n"
                          f"{r['pay_type'] or '시급'} {int(r['wage_rate'] or 0):,}원 · "
                          f"{format_duration_hm(int(r['work_minutes'] or 0))}\n"
                          f"급여 {int(r['wage_amount'] or 0):,}원"))
        self.pay_list.set_items(items, "해당 월 급여 기록이 없습니다.")


# ---------------------------------------------------------------- 기업체 배달장부
class LedgerScreen(PageScreen):
    def build(self) -> None:
        self.title("배달/장부 입력 (비밀번호 불필요)")
        self.led_date = T(today_str())
        self.led_company = T()
        self.led_headcount = T("0")
        self.led_cat = S(CATEGORIES[0], CATEGORIES)
        self.led_amount = T()
        self.led_memo = T()
        for label, w in (("날짜", self.led_date), ("기업체명", self.led_company), ("식수(명)", self.led_headcount),
                         ("구분", self.led_cat), ("금액(원)", self.led_amount), ("비고", self.led_memo)):
            self.body.add_widget(form_row(label, w))
        bs = B("장부 저장", h=dp(50), fs=16)
        bs.bind(on_release=lambda *_: self.add_ledger())
        self.body.add_widget(bs)

        self.summary = L(text="", bold=True, font_size=sp(14))
        self.body.add_widget(self.summary)
        erow = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        be, bd = B("선택 수정 (비번)", C_GRAY, C_TEXT, fs=13), B("선택 삭제 (비번)", C_GRAY, C_TEXT, fs=13)
        be.bind(on_release=lambda *_: self.edit_ledger())
        bd.bind(on_release=lambda *_: self.delete_ledger())
        erow.add_widget(be)
        erow.add_widget(bd)
        self.body.add_widget(erow)
        self.list = ListBox()
        self.body.add_widget(self.list)

    def add_ledger(self) -> None:
        entry_date = self.led_date.text.strip() or today_str()
        raw_hc = self.led_headcount.text.replace(",", "").strip() or "0"
        raw_amt = self.led_amount.text.replace(",", "").strip()
        category = self.led_cat.text.strip()
        if not raw_hc.isdigit():
            msg("입력 확인", "식수(인원)는 0 이상의 숫자로 입력하세요.")
            return
        if not raw_amt.lstrip("-").isdigit():
            msg("입력 확인", "금액은 숫자로 입력하세요.")
            return
        ts = now_str()
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO ledger (entry_date, company_name, headcount, category, amount, memo, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (entry_date, self.led_company.text.strip(), int(raw_hc), category, int(raw_amt),
             self.led_memo.text.strip(), ts, ts),
        )
        conn.commit()
        conn.close()
        self.led_company.text = ""
        self.led_headcount.text = "0"
        self.led_amount.text = ""
        self.led_memo.text = ""
        self.ctx.refresh_all()

    def _selected(self) -> Optional[dict]:
        rec_id = self.list.selected
        if rec_id is None:
            msg("선택 없음", "대상 장부 항목을 먼저 눌러 선택하세요.")
            return None
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM ledger WHERE id = ?", (rec_id,))
        row = cur.fetchone()
        conn.close()
        if not row:
            msg("오류", "선택한 장부 항목을 찾을 수 없습니다.")
            self.ctx.refresh_all()
            return None
        return dict(row)

    def edit_ledger(self) -> None:
        record = self._selected()
        if not record:
            return

        def open_form():
            def submit(v: dict) -> Optional[str]:
                entry_date, category = v["entry_date"].strip(), v["category"].strip()
                raw_hc = v["headcount"].replace(",", "").strip() or "0"
                raw_amt = v["amount"].replace(",", "").strip()
                if not entry_date or not category:
                    return "날짜와 구분은 필수입니다."
                if not raw_hc.isdigit():
                    return "식수(인원)는 0 이상의 숫자로 입력하세요."
                if not raw_amt.lstrip("-").isdigit():
                    return "금액은 숫자로 입력하세요."
                after = {
                    "entry_date": entry_date, "company_name": v["company_name"].strip(),
                    "headcount": int(raw_hc), "category": category, "amount": int(raw_amt),
                    "memo": v["memo"].strip(),
                }
                before = {k: record[k] for k in after}
                conn = get_conn()
                cur = conn.cursor()
                cur.execute(
                    "UPDATE ledger SET entry_date = ?, company_name = ?, headcount = ?, category = ?, "
                    "amount = ?, memo = ?, updated_at = ? WHERE id = ?",
                    (after["entry_date"], after["company_name"], after["headcount"], after["category"],
                     after["amount"], after["memo"], now_str(), record["id"]),
                )
                write_audit_log(cur, "ledger", record["id"], "수정", before, after)
                conn.commit()
                conn.close()
                self.ctx.refresh_all()
                return None

            cats = list(CATEGORIES)
            if record["category"] not in cats:
                cats.append(record["category"])
            form_popup(f"배달/장부 항목 수정 (#{record['id']})", [
                ("entry_date", "날짜", record["entry_date"], None),
                ("company_name", "기업체명", record.get("company_name") or "", None),
                ("headcount", "식수(명)", str(record.get("headcount") or 0), None),
                ("category", "구분", record["category"], cats),
                ("amount", "금액(원)", str(record["amount"]), None),
                ("memo", "내역/비고", record["memo"] or "", None),
            ], submit, "장부 항목이 수정되고 이력이 저장되었습니다.")
        verify_pin("장부 항목을 수정하려면 관리자 비밀번호를 입력하세요.", open_form)

    def delete_ledger(self) -> None:
        record = self._selected()
        if not record:
            return

        def after_pin():
            def do_delete():
                before = {
                    "entry_date": record["entry_date"], "company_name": record.get("company_name") or "",
                    "headcount": int(record.get("headcount") or 0), "category": record["category"],
                    "amount": int(record["amount"]), "memo": record["memo"] or "",
                }
                conn = get_conn()
                cur = conn.cursor()
                cur.execute("DELETE FROM ledger WHERE id = ?", (record["id"],))
                write_audit_log(cur, "ledger", record["id"], "삭제", before, None)
                conn.commit()
                conn.close()
                self.list.selected = None
                self.ctx.refresh_all()
                msg("삭제 완료", "장부 항목이 삭제되고 이력이 저장되었습니다.")
            confirm("삭제 확인",
                    f"[{record['entry_date']}] {record.get('company_name') or '-'} ({record['amount']:,}원) "
                    "항목을 삭제하시겠습니까?", do_delete)
        verify_pin("장부 항목을 삭제하려면 관리자 비밀번호를 입력하세요.", after_pin)

    def refresh(self) -> None:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM ledger ORDER BY entry_date DESC, id DESC")
        rows = cur.fetchall()
        conn.close()
        total_hc = sales = expense = 0
        for r in rows:
            total_hc += int(r["headcount"] or 0)
            if r["category"] == "매출":
                sales += int(r["amount"] or 0)
            else:
                expense += int(r["amount"] or 0)
        self.summary.text = (f"총 식수: {total_hc:,}명\n총 매출: {sales:,}원\n"
                             f"총 지출: {expense:,}원\n차액: {sales - expense:,}원")
        items = []
        for r in rows[:LIST_LIMIT]:
            text = (f"#{r['id']}  {r['entry_date']}  {r['company_name'] or '-'}\n"
                    f"{r['category']} · 식수 {int(r['headcount'] or 0):,}명 · {int(r['amount'] or 0):,}원")
            if r["memo"]:
                text += f"\n{r['memo']}"
            items.append((r["id"], text))
        self.list.set_items(items, "장부 기록이 없습니다.")


# ---------------------------------------------------------------- 수정/삭제 이력
class LogsScreen(PageScreen):
    def build(self) -> None:
        self.title("수정/삭제 이력")
        self.body.add_widget(L(text="기록을 누르면 변경 전/후 전체 내용을 볼 수 있습니다.",
                               font_size=sp(12), color=C_MUTED))
        self.list = ListBox(on_pick=self.show_detail)
        self.body.add_widget(self.list)

    def show_detail(self, log_id: int) -> None:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM audit_logs WHERE id = ?", (log_id,))
        r = cur.fetchone()
        conn.close()
        if not r:
            return
        root = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        sv = ScrollView(do_scroll_x=False, bar_width=dp(4))
        grid = vgrid(spacing=dp(6))
        grid.add_widget(L(text=f"처리일시: {r['logged_at']}\n대상: {TABLE_LABELS.get(r['target_table'], r['target_table'])} "
                               f"(#{r['target_id']})\n구분: {r['action']}", bold=True, font_size=sp(14)))
        grid.add_widget(L(text="[변경 전 내용]", bold=True, color=C_RED))
        grid.add_widget(L(text=format_audit_payload(r["before_data"]).replace(" | ", "\n"), font_size=sp(14)))
        grid.add_widget(L(text="[변경 후 내용]", bold=True, color=C_BLUE))
        grid.add_widget(L(text=format_audit_payload(r["after_data"]).replace(" | ", "\n"), font_size=sp(14)))
        sv.add_widget(grid)
        root.add_widget(sv)
        close = B("닫기", h=dp(46))
        root.add_widget(close)
        pop = show_popup(f"수정/삭제 상세 내역 (#{log_id})", root, size_hint=(0.94, 0.85))
        close.bind(on_release=lambda *_: pop.dismiss())

    def refresh(self) -> None:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (LIST_LIMIT,))
        rows = cur.fetchall()
        conn.close()
        items = []
        for r in rows:
            after = format_audit_payload(r["after_data"] if r["after_data"] else r["before_data"])
            if len(after) > 70:
                after = after[:70] + "…"
            items.append((r["id"],
                          f"#{r['id']}  {r['logged_at']}\n"
                          f"{TABLE_LABELS.get(r['target_table'], r['target_table'])} #{r['target_id']} · {r['action']}\n"
                          f"{after}"))
        self.list.set_items(items, "수정/삭제 이력이 없습니다.")
        self.list.selected = None


# ---------------------------------------------------------------- 루트 화면
class Root(BoxLayout):
    TABS = [("att", "출퇴근", AttendanceScreen), ("pay", "급여", PayrollScreen),
            ("led", "장부", LedgerScreen), ("log", "이력", LogsScreen)]

    def __init__(self, **kw):
        super().__init__(orientation="vertical", **kw)
        self.selected_staff = ""

        bar = BoxLayout(size_hint_y=None, height=dp(48), padding=(dp(10), dp(4)), spacing=dp(6))
        bar.add_widget(L(text="사계절한식뷔페", auto=False, bold=True, font_size=sp(17)))
        b_ref = B("새로고침", C_GRAY, C_TEXT, fs=12, size_hint_x=None, width=dp(78))
        b_pin = B("비밀번호", C_GRAY, C_TEXT, fs=12, size_hint_x=None, width=dp(78))
        b_ref.bind(on_release=lambda *_: self.refresh_all())
        b_pin.bind(on_release=lambda *_: self.change_admin_pin())
        bar.add_widget(b_ref)
        bar.add_widget(b_pin)
        self.add_widget(bar)

        self.sm = ScreenManager(transition=NoTransition())
        self.nav_btns = {}
        nav = BoxLayout(size_hint_y=None, height=dp(54))
        for name, label, cls in self.TABS:
            self.sm.add_widget(cls(ctx=self, name=name))
            nb = B(label, C_GRAY, C_TEXT, fs=15)
            nb.bind(on_release=lambda _b, n=name: self.go(n))
            self.nav_btns[name] = nb
            nav.add_widget(nb)
        self.add_widget(self.sm)
        self.add_widget(nav)
        self.go("att")
        self.refresh_all()

    def go(self, name: str) -> None:
        self.sm.current = name
        for n, b in self.nav_btns.items():
            b.background_color = C_BLUE if n == name else C_GRAY
            b.color = WHITE if n == name else C_TEXT

    def refresh_all(self) -> None:
        for scr in self.sm.screens:
            scr.refresh()

    def change_admin_pin(self) -> None:
        def step2():
            def got_new(new_pin: str):
                if not new_pin:
                    msg("입력 취소", "비밀번호는 비워둘 수 없습니다.")
                    return

                def got_confirm(confirm_pin: str):
                    if new_pin != confirm_pin:
                        msg("불일치", "비밀번호가 서로 일치하지 않습니다.")
                        return
                    conn = get_conn()
                    cur = conn.cursor()
                    cur.execute("UPDATE settings SET value = ? WHERE key = 'admin_pin_hash'", (hash_pin(new_pin),))
                    conn.commit()
                    conn.close()
                    msg("완료", "관리자 비밀번호가 변경되었습니다.")
                ask_text("비밀번호 확인", "새 비밀번호를 한 번 더 입력하세요.", got_confirm, password=True)
            ask_text("새 비밀번호", "새 관리자 비밀번호를 입력하세요.", got_new, password=True)
        verify_pin("현재 관리자 비밀번호를 입력하세요.", step2)


class BuffetApp(App):
    title = "사계절한식뷔페"

    def build(self):
        global DB_NAME
        DB_NAME = os.path.join(self.user_data_dir, "buffet_touch.db")  # 앱 전용 저장공간
        init_db()
        Window.clearcolor = C_BG
        Window.softinput_mode = "below_target"  # 키보드가 입력칸을 가리지 않게
        Window.bind(on_keyboard=self._on_keyboard)
        return Root()

    def _on_keyboard(self, _win, key, *_args):
        if key == 27:  # 안드로이드 뒤로가기: 열린 팝업이 있으면 닫기만 하고, 없으면 앱 종료
            if _OPEN_POPUPS:
                _OPEN_POPUPS[-1].dismiss()
            else:
                self.stop()
            return True
        return False

    def on_pause(self):
        return True  # 다른 앱으로 갔다 와도 화면 상태 유지


if __name__ == "__main__":
    BuffetApp().run()
