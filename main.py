"""
Parachottil Earth Movers - Machine Rent app (Python / Kivy).

Single-file app. All data is stored locally in SQLite (parachottil.db),
so no internet connection is needed.

Run on computer :  pip install kivy  ->  python main.py
Build Android APK: see README.txt (Buildozer).
"""

import os
import sqlite3
import webbrowser
from datetime import date
from urllib.parse import quote

from kivy.app import App
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.utils import platform

# --------------------------------------------------------------------------
# Constants / small helpers
# --------------------------------------------------------------------------

RED = (0.85, 0.1, 0.1, 1)
GREEN = (0.1, 0.55, 0.2, 1)
DARK = (0.12, 0.12, 0.12, 1)
WHITE = (1, 1, 1, 1)
HEADER_BG = (0.08, 0.25, 0.45, 1)
BUTTON_BG = (0.08, 0.25, 0.45, 1)
LIGHT_BG = (0.93, 0.95, 0.98, 1)

MONTHS = ["January", "February", "March", "April", "May", "June",
          "July", "August", "September", "October", "November", "December"]


def money(amount):
    """Format an amount. Minus balances show as absolute value (no minus sign)."""
    value = abs(float(amount or 0))
    if value == int(value):
        return "Rs. {:,}".format(int(value))
    return "Rs. {:,.2f}".format(value)


def num(text):
    """Parse a number typed by the user; commas are allowed. Blank -> 0."""
    if text is None:
        return 0.0
    cleaned = str(text).replace(",", "").replace("Rs.", "").strip()
    if not cleaned:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def fmt_hours(hours):
    value = float(hours or 0)
    if value == int(value):
        return "{} hrs".format(int(value))
    return "{:.1f} hrs".format(value)


def today_str():
    return date.today().isoformat()


def month_of(date_text):
    """Return (year, month) from a YYYY-MM-DD string, or (None, None)."""
    try:
        parts = str(date_text).strip().split("-")
        return int(parts[0]), int(parts[1])
    except (ValueError, IndexError):
        return None, None


def in_month(date_text, year, month):
    y, m = month_of(date_text)
    return y == year and m == month


# --------------------------------------------------------------------------
# Database (SQLite, local only)
# --------------------------------------------------------------------------

class DB:
    def __init__(self, path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    def create_tables(self):
        c = self.conn
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS machines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                number TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS operators (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                salary_per_hour REAL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_seq INTEGER NOT NULL,
                invoice_no TEXT NOT NULL,
                machine_id INTEGER NOT NULL,
                operator_id INTEGER,
                operator_name TEXT DEFAULT '',
                date TEXT NOT NULL,
                name TEXT DEFAULT '',
                place TEXT DEFAULT '',
                phone TEXT DEFAULT '',
                start_reading REAL,
                close_reading REAL,
                wrk_hours REAL DEFAULT 0,
                hrs_rent REAL DEFAULT 0,
                min_start REAL,
                min_close REAL,
                min_hours REAL DEFAULT 0,
                min_amount REAL DEFAULT 0,
                rent_amount REAL DEFAULT 0,
                bata REAL DEFAULT 0,
                shifting REAL DEFAULT 0,
                discount REAL DEFAULT 0,
                diesel REAL DEFAULT 0,
                site_advance REAL DEFAULT 0,
                advance_mode TEXT DEFAULT 'Cash',
                total REAL DEFAULT 0,
                total_amount REAL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                received REAL DEFAULT 0,
                discount REAL DEFAULT 0,
                mode TEXT DEFAULT 'Cash'
            );
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                amount REAL DEFAULT 0,
                description TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS operator_advances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operator_id INTEGER NOT NULL,
                machine_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                amount REAL DEFAULT 0,
                description TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS operator_additional (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operator_id INTEGER NOT NULL,
                machine_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                amount REAL DEFAULT 0,
                description TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            """
        )
        c.commit()

    # -- generic -----------------------------------------------------------
    def query(self, sql, args=()):
        return self.conn.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        return self.conn.execute(sql, args).fetchone()

    def execute(self, sql, args=()):
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur.lastrowid

    def get_setting(self, key, default=None):
        row = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return row["value"] if row else default

    def set_setting(self, key, value):
        self.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (key, str(value)),
        )

    # -- machines / operators ---------------------------------------------
    def machines(self):
        return self.query("SELECT * FROM machines ORDER BY id")

    def machine(self, machine_id):
        if not machine_id:
            return None
        return self.one("SELECT * FROM machines WHERE id=?", (machine_id,))

    def operators(self):
        return self.query("SELECT * FROM operators ORDER BY id")

    def operator(self, operator_id):
        if not operator_id:
            return None
        return self.one("SELECT * FROM operators WHERE id=?", (operator_id,))

    # -- entries -----------------------------------------------------------
    def entries(self, machine_id):
        return self.query(
            "SELECT * FROM entries WHERE machine_id=? ORDER BY date, invoice_seq",
            (machine_id,),
        )

    def entry(self, entry_id):
        return self.one("SELECT * FROM entries WHERE id=?", (entry_id,))

    def next_invoice_seq(self):
        row = self.one("SELECT COALESCE(MAX(invoice_seq), 0) AS m FROM entries")
        return int(row["m"]) + 1

    def payments_for_entry(self, entry_id):
        return self.query(
            "SELECT * FROM payments WHERE entry_id=? ORDER BY date, id", (entry_id,)
        )

    def paid_for_entry(self, entry_id):
        """Adjustment received + discount already recorded against an entry."""
        row = self.one(
            "SELECT COALESCE(SUM(received),0) AS r, COALESCE(SUM(discount),0) AS d "
            "FROM payments WHERE entry_id=?",
            (entry_id,),
        )
        return float(row["r"]), float(row["d"])

    def pending_of(self, entry):
        received, discount = self.paid_for_entry(entry["id"])
        return float(entry["total_amount"]) - float(entry["site_advance"]) \
            - received - discount


def machine_label(machine):
    if machine is None:
        return "Select Machine"
    number = (machine["number"] or "").strip()
    if number:
        return "{} ({})".format(machine["name"], number)
    return machine["name"]


# --------------------------------------------------------------------------
# Widget factories
# --------------------------------------------------------------------------

def lbl(text, size=15, bold=False, color=DARK, height=30, halign="left"):
    label = Label(
        text=text, font_size=dp(size), bold=bold, color=color,
        size_hint_y=None, height=dp(height), halign=halign, valign="middle",
    )
    label.bind(size=lambda w, s: setattr(w, "text_size", s))
    return label


def heading(text):
    return lbl(text, size=17, bold=True, height=38)


def btn(text, height=48, bg=BUTTON_BG, color=WHITE, size=15, bold=False):
    return Button(
        text=text, font_size=dp(size), bold=bold, color=color,
        background_normal="", background_color=bg,
        size_hint_y=None, height=dp(height),
    )


def field(hint="", text="", numeric=False, height=48):
    return TextInput(
        hint_text=hint, text=text, multiline=False,
        input_filter="float" if numeric else None,
        font_size=dp(15), size_hint_y=None, height=dp(height),
        padding=[dp(10), dp(12), dp(10), dp(12)],
    )


def row(*widgets, height=48, spacing=8):
    layout = BoxLayout(
        orientation="horizontal", size_hint_y=None, height=dp(height),
        spacing=dp(spacing),
    )
    for widget in widgets:
        layout.add_widget(widget)
    return layout


def money_row(label_text, amount, bold=False, force_red=False):
    """Label + amount; negative amounts show absolute value in red, no minus."""
    amount = float(amount or 0)
    color = RED if (amount < 0 or force_red) else DARK
    layout = row(height=32)
    layout.add_widget(lbl(label_text, bold=bold, height=32))
    value = lbl(money(amount), bold=bold, color=color, height=32, halign="right")
    layout.add_widget(value)
    return layout


def scroll_box():
    """Return (ScrollView, inner BoxLayout) for a vertically scrolling page."""
    inner = BoxLayout(
        orientation="vertical", size_hint_y=None,
        padding=dp(14), spacing=dp(10),
    )
    inner.bind(minimum_height=inner.setter("height"))
    scroll = ScrollView()
    scroll.add_widget(inner)
    return scroll, inner


def show_popup(title, content, height=0.75):
    popup = Popup(
        title=title, content=content, size_hint=(0.92, height),
        auto_dismiss=True,
    )
    popup.open()
    return popup


def error_popup(message):
    box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(12))
    box.add_widget(lbl(message, height=60))
    close = btn("OK")
    box.add_widget(close)
    popup = show_popup("Parachottil Earth Movers", box, height=0.35)
    close.bind(on_release=lambda *_: popup.dismiss())


def confirm_popup(message, on_yes):
    box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(12))
    box.add_widget(lbl(message, height=50))
    yes = btn("Yes, Delete", bg=(0.8, 0.15, 0.15, 1))
    no = btn("Cancel - Do Not Delete", bg=(0.45, 0.45, 0.45, 1))
    box.add_widget(yes)
    box.add_widget(no)
    popup = show_popup("Delete", box, height=0.42)

    def do_yes(*_):
        popup.dismiss()
        on_yes()

    yes.bind(on_release=do_yes)
    no.bind(on_release=lambda *_: popup.dismiss())


def month_year_spinners():
    today = date.today()
    month_spinner = Spinner(
        text=MONTHS[today.month - 1], values=MONTHS,
        size_hint_y=None, height=dp(48), font_size=dp(15),
    )
    years = [str(y) for y in range(today.year - 3, today.year + 4)]
    year_spinner = Spinner(
        text=str(today.year), values=years,
        size_hint_y=None, height=dp(48), font_size=dp(15),
    )
    return month_spinner, year_spinner


def spinner_month_year(month_spinner, year_spinner):
    return int(year_spinner.text), MONTHS.index(month_spinner.text) + 1


# --------------------------------------------------------------------------
# Shared screen base + popups
# --------------------------------------------------------------------------

NAV_ITEMS = [
    ("home", "Home"),
    ("rent", "Machine Rent"),
    ("history", "History"),
    ("adjustment", "Adjustment"),
    ("report", "Report"),
]


class BaseScreen(Screen):
    show_nav = True

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.root_layout = BoxLayout(orientation="vertical")
        self.scroll, self.body = scroll_box()
        self.root_layout.add_widget(self.scroll)
        if self.show_nav:
            nav = BoxLayout(
                orientation="horizontal", size_hint_y=None, height=dp(56),
                spacing=dp(2),
            )
            for screen_name, text in NAV_ITEMS:
                button = btn(text, height=56, size=12)
                button.bind(
                    on_release=lambda *_a, n=screen_name: self.go(n))
                nav.add_widget(button)
            self.root_layout.add_widget(nav)
        self.add_widget(self.root_layout)

    @property
    def app(self):
        return App.get_running_app()

    @property
    def db(self):
        return self.app.db

    def go(self, screen_name):
        self.manager.current = screen_name

    def clear_body(self):
        self.body.clear_widgets()

    def require_machine(self):
        """True if a machine is selected; otherwise show the select button."""
        if self.app.selected_machine_id and \
                self.db.machine(self.app.selected_machine_id):
            return True
        self.body.add_widget(heading("Select Machine"))
        button = btn("Select Machine")
        button.bind(on_release=lambda *_: self.app.select_machine_popup(
            self.refresh))
        self.body.add_widget(button)
        return False

    def refresh(self):
        pass

    def on_enter(self, *args):
        self.refresh()


class ParachottilApp(App):
    title = "Parachottil Earth Movers"

    def build(self):
        Window.clearcolor = (1, 1, 1, 1)
        db_path = os.path.join(self.user_data_dir, "parachottil.db")
        self.db = DB(db_path)
        self.selected_machine_id = None
        saved = self.db.get_setting("selected_machine_id")
        if saved and self.db.machine(int(saved)):
            self.selected_machine_id = int(saved)
        elif self.db.machines():
            self.selected_machine_id = self.db.machines()[0]["id"]
        self.selected_operator_id = None
        self.editing_entry_id = None
        self.adjustment_entry_ids = []

        manager = ScreenManager()
        manager.add_widget(HomeScreen(name="home"))
        manager.add_widget(RentScreen(name="rent"))
        manager.add_widget(HistoryScreen(name="history"))
        manager.add_widget(AdjustmentScreen(name="adjustment"))
        manager.add_widget(ReportScreen(name="report"))
        manager.add_widget(ExpenseScreen(name="expense"))
        manager.add_widget(OperatorSalaryScreen(name="operator_salary"))
        manager.current = "home"
        return manager

    # -- selection ---------------------------------------------------------
    def set_machine(self, machine_id):
        self.selected_machine_id = machine_id
        self.db.set_setting("selected_machine_id", machine_id or "")
        self.adjustment_entry_ids = []

    def selected_machine(self):
        return self.db.machine(self.selected_machine_id)

    # -- popups ------------------------------------------------------------
    def select_machine_popup(self, after=None):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        scroll, inner = scroll_box()
        box.add_widget(scroll)
        popup = show_popup("Select Machine", box, height=0.8)

        def rebuild():
            inner.clear_widgets()
            for machine in self.db.machines():
                line = row(height=52)
                pick = btn(machine_label(machine), height=52, bg=LIGHT_BG,
                           color=DARK)
                delete = btn("Delete", height=52, bg=(0.8, 0.15, 0.15, 1))
                delete.size_hint_x = 0.32

                def choose(*_a, mid=machine["id"]):
                    self.set_machine(mid)
                    popup.dismiss()
                    if after:
                        after()

                def remove(*_a, mid=machine["id"]):
                    def do_delete():
                        self.db.execute(
                            "DELETE FROM payments WHERE entry_id IN "
                            "(SELECT id FROM entries WHERE machine_id=?)",
                            (mid,))
                        self.db.execute(
                            "DELETE FROM entries WHERE machine_id=?", (mid,))
                        self.db.execute(
                            "DELETE FROM expenses WHERE machine_id=?", (mid,))
                        self.db.execute(
                            "DELETE FROM operator_advances WHERE machine_id=?",
                            (mid,))
                        self.db.execute(
                            "DELETE FROM operator_additional WHERE machine_id=?",
                            (mid,))
                        self.db.execute(
                            "DELETE FROM machines WHERE id=?", (mid,))
                        if self.selected_machine_id == mid:
                            remaining = self.db.machines()
                            self.set_machine(
                                remaining[0]["id"] if remaining else None)
                        rebuild()
                        if after:
                            after()
                    confirm_popup("Delete this machine?", do_delete)

                pick.bind(on_release=choose)
                delete.bind(on_release=remove)
                line.add_widget(pick)
                line.add_widget(delete)
                inner.add_widget(line)

            add = btn("+ Add Machine", height=52)
            add.bind(on_release=lambda *_: self.add_machine_popup(
                after, popup))
            inner.add_widget(add)

        rebuild()

    def add_machine_popup(self, after=None, parent_popup=None):
        box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        name_input = field("Machine Name")
        number_input = field("Machine Number")
        box.add_widget(lbl("Machine Name", height=26))
        box.add_widget(name_input)
        box.add_widget(lbl("Machine Number", height=26))
        box.add_widget(number_input)
        save = btn("Save Machine")
        box.add_widget(save)
        popup = show_popup("Add Machine", box, height=0.55)

        def do_save(*_):
            name = name_input.text.strip()
            if not name:
                error_popup("Machine Name")
                return
            machine_id = self.db.execute(
                "INSERT INTO machines (name, number) VALUES (?, ?)",
                (name, number_input.text.strip()))
            self.set_machine(machine_id)
            popup.dismiss()
            if parent_popup:
                parent_popup.dismiss()
            if after:
                after()

        save.bind(on_release=do_save)

    def select_operator_popup(self, after=None):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        scroll, inner = scroll_box()
        box.add_widget(scroll)
        popup = show_popup("Select Operator", box, height=0.8)

        def rebuild():
            inner.clear_widgets()
            for operator in self.db.operators():
                line = row(height=52)
                pick = btn(operator["name"], height=52, bg=LIGHT_BG,
                           color=DARK)
                delete = btn("Delete", height=52, bg=(0.8, 0.15, 0.15, 1))
                delete.size_hint_x = 0.32

                def choose(*_a, oid=operator["id"]):
                    self.selected_operator_id = oid
                    popup.dismiss()
                    if after:
                        after()

                def remove(*_a, oid=operator["id"]):
                    def do_delete():
                        self.db.execute(
                            "DELETE FROM operator_advances "
                            "WHERE operator_id=?", (oid,))
                        self.db.execute(
                            "DELETE FROM operator_additional "
                            "WHERE operator_id=?", (oid,))
                        self.db.execute(
                            "DELETE FROM operators WHERE id=?", (oid,))
                        if self.selected_operator_id == oid:
                            self.selected_operator_id = None
                        rebuild()
                        if after:
                            after()
                    confirm_popup("Delete this operator?", do_delete)

                pick.bind(on_release=choose)
                delete.bind(on_release=remove)
                line.add_widget(pick)
                line.add_widget(delete)
                inner.add_widget(line)

            add = btn("+ Add Operator", height=52)
            add.bind(on_release=lambda *_: self.add_operator_popup(
                after, popup))
            inner.add_widget(add)

        rebuild()

    def add_operator_popup(self, after=None, parent_popup=None):
        box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        name_input = field("Operator Name")
        rate_input = field("Salary Per Hour", numeric=True)
        box.add_widget(lbl("Operator Name", height=26))
        box.add_widget(name_input)
        box.add_widget(lbl("Salary Per Hour", height=26))
        box.add_widget(rate_input)
        save = btn("Save Operator")
        box.add_widget(save)
        popup = show_popup("Add Operator", box, height=0.55)

        def do_save(*_):
            name = name_input.text.strip()
            if not name:
                error_popup("Operator Name")
                return
            operator_id = self.db.execute(
                "INSERT INTO operators (name, salary_per_hour) VALUES (?, ?)",
                (name, num(rate_input.text)))
            self.selected_operator_id = operator_id
            popup.dismiss()
            if parent_popup:
                parent_popup.dismiss()
            if after:
                after()

        save.bind(on_release=do_save)


def reading_popup(title, start_value, close_value, on_done):
    """Starting / Closing Reading popup. 0.1 = 6 minute, 1.0 = 1 hour."""
    box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
    start_input = field(
        "Starting Reading",
        text="" if start_value is None else str(start_value), numeric=True)
    close_input = field(
        "Closing Reading",
        text="" if close_value is None else str(close_value), numeric=True)
    box.add_widget(lbl("Starting Reading", height=26))
    box.add_widget(start_input)
    box.add_widget(lbl("Closing Reading", height=26))
    box.add_widget(close_input)
    hours_label = lbl("", bold=True, height=32)
    box.add_widget(hours_label)
    ok = btn("OK")
    clear = btn("Clear", bg=(0.45, 0.45, 0.45, 1))
    box.add_widget(ok)
    box.add_widget(clear)
    popup = show_popup(title, box, height=0.62)

    def update_label(*_):
        if start_input.text.strip() and close_input.text.strip():
            hours = num(close_input.text) - num(start_input.text)
            hours_label.text = fmt_hours(hours) if hours >= 0 else ""
            hours_label.color = RED if hours < 0 else DARK
        else:
            hours_label.text = ""

    start_input.bind(text=update_label)
    close_input.bind(text=update_label)
    update_label()

    def do_ok(*_):
        if not start_input.text.strip() or not close_input.text.strip():
            error_popup("Starting Reading / Closing Reading")
            return
        start = num(start_input.text)
        close = num(close_input.text)
        if close < start:
            error_popup("Closing Reading")
            return
        popup.dismiss()
        on_done(start, close, round(close - start, 2))

    def do_clear(*_):
        popup.dismiss()
        on_done(None, None, 0.0)

    ok.bind(on_release=do_ok)
    clear.bind(on_release=do_clear)


# --------------------------------------------------------------------------
# Home + Expense
# --------------------------------------------------------------------------

class HomeScreen(BaseScreen):
    def refresh(self):
        self.clear_body()
        title = lbl("PARACHOTTIL EARTH MOVERS", size=22, bold=True,
                    color=HEADER_BG, height=54, halign="center")
        self.body.add_widget(title)
        self.body.add_widget(heading("Select Machine"))
        machine = self.app.selected_machine()
        select = btn(machine_label(machine) if machine else "Select Machine",
                     height=56, size=17)
        select.bind(on_release=lambda *_: self.app.select_machine_popup(
            self.refresh))
        self.body.add_widget(select)

        expense = btn("Expense", height=56, size=17)
        expense.bind(on_release=lambda *_: self.go("expense"))
        self.body.add_widget(expense)

        report = btn("Report", height=56, size=17)
        report.bind(on_release=lambda *_: self.go("report"))
        self.body.add_widget(report)


class ExpenseScreen(BaseScreen):
    show_nav = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.date_input = field("Date (YYYY-MM-DD)", text=today_str())
        self.amount_input = field("Amount", numeric=True)
        self.description_input = field("Description")

    def refresh(self):
        self.clear_body()
        back = btn("Back", height=48, bg=(0.45, 0.45, 0.45, 1))
        back.bind(on_release=lambda *_: self.go("home"))
        self.body.add_widget(back)
        self.body.add_widget(heading("Expense"))
        self.body.add_widget(lbl("Select Machine", height=26))
        machine = self.app.selected_machine()
        select = btn(machine_label(machine) if machine else "Select Machine")
        select.bind(on_release=lambda *_: self.app.select_machine_popup(
            self.refresh))
        self.body.add_widget(select)
        self.body.add_widget(lbl("Date", height=26))
        self.body.add_widget(self.date_input)
        self.body.add_widget(lbl("Amount", height=26))
        self.body.add_widget(self.amount_input)
        self.body.add_widget(lbl("Description", height=26))
        self.body.add_widget(self.description_input)
        save = btn("Save Expense", height=56)
        save.bind(on_release=self.save_expense)
        self.body.add_widget(save)

    def save_expense(self, *_):
        if not self.app.selected_machine_id:
            error_popup("Select Machine")
            return
        amount = num(self.amount_input.text)
        if amount <= 0:
            error_popup("Amount")
            return
        date_text = self.date_input.text.strip() or today_str()
        self.db.execute(
            "INSERT INTO expenses (machine_id, date, amount, description) "
            "VALUES (?, ?, ?, ?)",
            (self.app.selected_machine_id, date_text, amount,
             self.description_input.text.strip()))
        self.amount_input.text = ""
        self.description_input.text = ""
        report = self.manager.get_screen("report")
        year, month = month_of(date_text)
        if year:
            report.month_spinner.text = MONTHS[month - 1]
            report.year_spinner.text = str(year)
        report.income_expanded = True
        self.go("report")


# --------------------------------------------------------------------------
# Machine Rent
# --------------------------------------------------------------------------

class RentScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.start_reading = None
        self.close_reading = None
        self.wrk_hours = 0.0
        self.min_start = None
        self.min_close = None
        self.min_hours = 0.0

        self.machine_button = btn("Select Machine", height=52)
        self.machine_button.bind(
            on_release=lambda *_: self.app.select_machine_popup(self.refresh))
        self.operator_button = btn("Select Operator", height=52)
        self.operator_button.bind(
            on_release=lambda *_: self.app.select_operator_popup(
                self.refresh_labels))
        self.invoice_label = lbl("", bold=True, height=48)
        self.date_input = field("Date (YYYY-MM-DD)", text=today_str())
        self.name_input = field("Name")
        self.place_input = field("Place")
        self.phone_input = field("Phone Number")
        self.hrs_rent_input = field("Hrs/Rent", numeric=True)
        self.min_amount_input = field("Amount", numeric=True)
        self.bata_input = field("Bata", numeric=True)
        self.shifting_input = field("Shifting", numeric=True)
        self.discount_input = field("Discount", numeric=True)
        self.diesel_input = field("Diesel", numeric=True)
        self.advance_input = field("Site Advance", numeric=True)
        self.advance_mode = Spinner(
            text="Cash", values=["Cash", "Bank"],
            size_hint_y=None, height=dp(48), font_size=dp(15))
        self.wrk_button = btn("Wrk/Hrs", height=52, bg=LIGHT_BG, color=DARK)
        self.wrk_button.bind(on_release=self.open_wrk_reading)
        self.min_hour_button = btn("Hour", height=52, bg=LIGHT_BG, color=DARK)
        self.min_hour_button.bind(on_release=self.open_min_reading)
        self.summary_box = BoxLayout(
            orientation="vertical", size_hint_y=None, spacing=dp(2))
        self.summary_box.bind(
            minimum_height=self.summary_box.setter("height"))

        for widget in (self.hrs_rent_input, self.min_amount_input,
                       self.bata_input, self.shifting_input,
                       self.discount_input, self.diesel_input,
                       self.advance_input):
            widget.bind(text=lambda *_: self.refresh_summary())

    # -- form state --------------------------------------------------------
    def reset_form(self):
        self.app.editing_entry_id = None
        self.start_reading = self.close_reading = None
        self.min_start = self.min_close = None
        self.wrk_hours = 0.0
        self.min_hours = 0.0
        self.date_input.text = today_str()
        for widget in (self.name_input, self.place_input, self.phone_input,
                       self.hrs_rent_input, self.min_amount_input,
                       self.bata_input, self.shifting_input,
                       self.discount_input, self.diesel_input,
                       self.advance_input):
            widget.text = ""
        self.advance_mode.text = "Cash"

    def load_entry(self, entry):
        self.app.editing_entry_id = entry["id"]
        self.app.set_machine(entry["machine_id"])
        self.app.selected_operator_id = entry["operator_id"]
        self.start_reading = entry["start_reading"]
        self.close_reading = entry["close_reading"]
        self.wrk_hours = float(entry["wrk_hours"] or 0)
        self.min_start = entry["min_start"]
        self.min_close = entry["min_close"]
        self.min_hours = float(entry["min_hours"] or 0)
        self.date_input.text = entry["date"] or today_str()
        self.name_input.text = entry["name"] or ""
        self.place_input.text = entry["place"] or ""
        self.phone_input.text = entry["phone"] or ""
        self.hrs_rent_input.text = self._text(entry["hrs_rent"])
        self.min_amount_input.text = self._text(entry["min_amount"])
        self.bata_input.text = self._text(entry["bata"])
        self.shifting_input.text = self._text(entry["shifting"])
        self.discount_input.text = self._text(entry["discount"])
        self.diesel_input.text = self._text(entry["diesel"])
        self.advance_input.text = self._text(entry["site_advance"])
        self.advance_mode.text = entry["advance_mode"] or "Cash"

    @staticmethod
    def _text(value):
        value = float(value or 0)
        if not value:
            return ""
        return str(int(value)) if value == int(value) else str(value)

    def calculations(self):
        """Either/or rent: Wrk/Hrs x Hrs/Rent OR Minimum Amount exactly."""
        if self.wrk_hours > 0:
            rent = self.wrk_hours * num(self.hrs_rent_input.text)
        elif num(self.min_amount_input.text) > 0:
            rent = num(self.min_amount_input.text)
        else:
            rent = 0.0
        total = rent + num(self.bata_input.text) \
            + num(self.shifting_input.text)
        total_amount = total - num(self.discount_input.text)
        pending = total_amount - num(self.advance_input.text)
        return rent, total, total_amount, pending

    # -- readings ----------------------------------------------------------
    def open_wrk_reading(self, *_):
        def done(start, close, hours):
            self.start_reading, self.close_reading = start, close
            self.wrk_hours = hours
            if hours > 0:  # either/or: clear Minimum
                self.min_start = self.min_close = None
                self.min_hours = 0.0
                self.min_amount_input.text = ""
            self.refresh_labels()
        reading_popup("Wrk/Hrs", self.start_reading, self.close_reading, done)

    def open_min_reading(self, *_):
        def done(start, close, hours):
            self.min_start, self.min_close = start, close
            self.min_hours = hours
            if hours > 0:  # either/or: clear Wrk/Hrs
                self.start_reading = self.close_reading = None
                self.wrk_hours = 0.0
                self.hrs_rent_input.text = ""
            self.refresh_labels()
        reading_popup("Minimum Hour", self.min_start, self.min_close, done)

    # -- layout ------------------------------------------------------------
    def refresh(self):
        self.clear_body()
        self.body.add_widget(heading("Machine Rent"))
        self.body.add_widget(self.machine_button)
        self.body.add_widget(lbl("Select Operator", height=26))
        self.body.add_widget(self.operator_button)
        invoice_row = row(height=48)
        invoice_row.add_widget(self.invoice_label)
        invoice_row.add_widget(self.date_input)
        self.body.add_widget(invoice_row)

        self.body.add_widget(heading("Work Details"))
        self.body.add_widget(lbl("Name", height=26))
        self.body.add_widget(self.name_input)
        self.body.add_widget(lbl("Place", height=26))
        self.body.add_widget(self.place_input)
        self.body.add_widget(lbl("Phone Number", height=26))
        self.body.add_widget(self.phone_input)

        self.body.add_widget(heading("Rent"))
        self.body.add_widget(lbl("Wrk/Hrs", height=26))
        self.body.add_widget(self.wrk_button)
        self.body.add_widget(lbl("Hrs/Rent", height=26))
        self.body.add_widget(self.hrs_rent_input)

        self.body.add_widget(lbl("Minimum", bold=True, height=30))
        minimum_row = row(height=52)
        minimum_row.add_widget(self.min_hour_button)
        minimum_row.add_widget(self.min_amount_input)
        self.body.add_widget(minimum_row)

        for label_text, widget in (
                ("Bata", self.bata_input),
                ("Shifting", self.shifting_input),
                ("Discount", self.discount_input),
                ("Diesel", self.diesel_input),
                ("Site Advance", self.advance_input)):
            self.body.add_widget(lbl(label_text, height=26))
            self.body.add_widget(widget)
        self.body.add_widget(self.advance_mode)

        self.body.add_widget(self.summary_box)
        save = btn("Save Machine Entry", height=56)
        save.bind(on_release=self.save_entry)
        self.body.add_widget(save)
        whatsapp = btn("Share on WhatsApp — PDF", height=56,
                       bg=(0.1, 0.55, 0.25, 1))
        whatsapp.bind(on_release=self.share_pdf)
        self.body.add_widget(whatsapp)
        self.refresh_labels()

    def share_pdf(self, *_):
        if not self.app.selected_machine_id:
            error_popup("Select Machine")
            return
        if self.app.editing_entry_id:
            entry = self.db.entry(self.app.editing_entry_id)
        else:
            rent, total, total_amount, _pending = self.calculations()
            entry = {
                "invoice_no": "INV-{:04d}".format(
                    self.db.next_invoice_seq()),
                "machine_id": self.app.selected_machine_id,
                "date": self.date_input.text.strip() or today_str(),
                "name": self.name_input.text.strip(),
                "place": self.place_input.text.strip(),
                "phone": self.phone_input.text.strip(),
                "start_reading": self.start_reading,
                "close_reading": self.close_reading,
                "wrk_hours": self.wrk_hours,
                "hrs_rent": num(self.hrs_rent_input.text),
                "min_start": self.min_start,
                "min_close": self.min_close,
                "min_hours": self.min_hours,
                "min_amount": num(self.min_amount_input.text),
                "rent_amount": rent,
                "bata": num(self.bata_input.text),
                "shifting": num(self.shifting_input.text),
                "total": total,
                "total_amount": total_amount,
                "site_advance": num(self.advance_input.text),
            }
        share_invoice_whatsapp(self.app, entry)

    def refresh_labels(self):
        machine = self.app.selected_machine()
        self.machine_button.text = machine_label(machine) \
            if machine else "Select Machine"
        operator = self.db.operator(self.app.selected_operator_id)
        self.operator_button.text = operator["name"] if operator \
            else "Select Operator"
        if self.app.editing_entry_id:
            entry = self.db.entry(self.app.editing_entry_id)
            self.invoice_label.text = entry["invoice_no"] if entry else ""
        else:
            self.invoice_label.text = "INV-{:04d}".format(
                self.db.next_invoice_seq())
        self.wrk_button.text = "Wrk/Hrs: {}".format(fmt_hours(self.wrk_hours)) \
            if self.wrk_hours else "Wrk/Hrs"
        self.min_hour_button.text = "Hour: {}".format(
            fmt_hours(self.min_hours)) if self.min_hours else "Hour"
        # Either/or: disable the side that is not in use.
        minimum_in_use = self.min_hours > 0 \
            or num(self.min_amount_input.text) > 0
        self.wrk_button.disabled = minimum_in_use and not self.wrk_hours
        self.hrs_rent_input.disabled = minimum_in_use and not self.wrk_hours
        self.min_hour_button.disabled = self.wrk_hours > 0
        self.min_amount_input.disabled = self.wrk_hours > 0
        self.refresh_summary()

    def refresh_summary(self):
        if not hasattr(self, "summary_box"):
            return
        rent, total, total_amount, pending = self.calculations()
        self.summary_box.clear_widgets()
        self.summary_box.add_widget(money_row("Rent", rent))
        self.summary_box.add_widget(
            money_row("Bata", num(self.bata_input.text)))
        self.summary_box.add_widget(
            money_row("Shifting", num(self.shifting_input.text)))
        self.summary_box.add_widget(money_row("Total", total, bold=True))
        self.summary_box.add_widget(
            money_row("Discount", num(self.discount_input.text)))
        self.summary_box.add_widget(
            money_row("Total Amount", total_amount, bold=True))
        self.summary_box.add_widget(
            money_row("Diesel", num(self.diesel_input.text)))
        self.summary_box.add_widget(money_row(
            "Net Income", total_amount - num(self.diesel_input.text)))
        self.summary_box.add_widget(
            money_row("Site Advance", num(self.advance_input.text)))
        pending_row = money_row("Pending", pending, bold=True,
                                force_red=pending > 0)
        self.summary_box.add_widget(pending_row)

    # -- save --------------------------------------------------------------
    def save_entry(self, *_):
        if not self.app.selected_machine_id:
            error_popup("Select Machine")
            return
        rent, total, total_amount, _pending = self.calculations()
        operator = self.db.operator(self.app.selected_operator_id)
        values = (
            self.app.selected_machine_id,
            self.app.selected_operator_id,
            operator["name"] if operator else "",
            self.date_input.text.strip() or today_str(),
            self.name_input.text.strip(),
            self.place_input.text.strip(),
            self.phone_input.text.strip(),
            self.start_reading, self.close_reading, self.wrk_hours,
            num(self.hrs_rent_input.text),
            self.min_start, self.min_close, self.min_hours,
            num(self.min_amount_input.text),
            rent, num(self.bata_input.text), num(self.shifting_input.text),
            num(self.discount_input.text), num(self.diesel_input.text),
            num(self.advance_input.text), self.advance_mode.text,
            total, total_amount,
        )
        columns = (
            "machine_id, operator_id, operator_name, date, name, place, "
            "phone, start_reading, close_reading, wrk_hours, hrs_rent, "
            "min_start, min_close, min_hours, min_amount, rent_amount, "
            "bata, shifting, discount, diesel, site_advance, advance_mode, "
            "total, total_amount"
        )
        if self.app.editing_entry_id:
            assignments = ", ".join(
                "{}=?".format(c.strip()) for c in columns.split(","))
            self.db.execute(
                "UPDATE entries SET {} WHERE id=?".format(assignments),
                values + (self.app.editing_entry_id,))
            entry_date = values[3]
        else:
            seq = self.db.next_invoice_seq()
            placeholders = ", ".join("?" for _ in values)
            self.db.execute(
                "INSERT INTO entries (invoice_seq, invoice_no, {}) "
                "VALUES (?, ?, {})".format(columns, placeholders),
                (seq, "INV-{:04d}".format(seq)) + values)
            entry_date = values[3]
        self.reset_form()
        history = self.manager.get_screen("history")
        year, month = month_of(entry_date)
        if year:
            history.month_spinner.text = MONTHS[month - 1]
            history.year_spinner.text = str(year)
        self.go("history")


# --------------------------------------------------------------------------
# Entry detail / Share Bill
# --------------------------------------------------------------------------

def bill_text(app, entry):
    machine = app.db.machine(entry["machine_id"])
    hours = float(entry["wrk_hours"] or 0) or float(entry["min_hours"] or 0)
    total_balance = float(entry["total_amount"]) - float(entry["site_advance"])
    lines = [
        "PARACHOTTIL EARTH MOVERS",
        "ATTAPPADI, SHOLAYUR",
        "",
        "Invoice No: {}".format(entry["invoice_no"]),
        "Date: {}".format(entry["date"]),
        "Name: {}".format(entry["name"]),
        "Place: {}".format(entry["place"]),
        "Phone Number: {}".format(entry["phone"]),
        "Machine: {}".format(machine_label(machine)),
    ]
    if entry["start_reading"] is not None and entry["close_reading"] is not None:
        lines.append("Reading: {} - {}".format(
            entry["start_reading"], entry["close_reading"]))
    if entry["min_start"] is not None and entry["min_close"] is not None:
        lines.append("Reading: {} - {}".format(
            entry["min_start"], entry["min_close"]))
    lines += [
        "Working Hours: {}".format(fmt_hours(hours)),
        "Rent: {}".format(money(entry["rent_amount"])),
        "Bata: {}".format(money(entry["bata"])),
        "Shifting: {}".format(money(entry["shifting"])),
        "Total: {}".format(money(entry["total_amount"])),
        "Site Advance: {}".format(money(entry["site_advance"])),
        "Total Balance: {}".format(money(total_balance)),
    ]
    return "\n".join(lines)


def generate_invoice_pdf(app, entry):
    """Create the WhatsApp invoice PDF. Returns the saved file path."""
    from fpdf import FPDF  # fpdf2

    machine = app.db.machine(entry["machine_id"])
    hours = float(entry["wrk_hours"] or 0)
    min_hours = float(entry["min_hours"] or 0)
    total_balance = float(entry["total_amount"]) \
        - float(entry["site_advance"])

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_margins(15, 15, 15)

    # Letterhead box.
    pdf.set_draw_color(20, 64, 115)
    pdf.set_line_width(0.6)
    pdf.rect(15, 12, 180, 30)
    pdf.set_xy(18, 15)
    pdf.set_font("helvetica", "B", 17)
    pdf.cell(105, 8, "PARACHOTTIL EARTH MOVERS")
    pdf.set_xy(18, 25)
    pdf.set_font("helvetica", "B", 12)
    pdf.cell(105, 7, "ATTAPPADI, SHOLAYUR")
    pdf.set_font("helvetica", "", 11)
    for index, contact in enumerate((
            "Satheesh - 9847975359",
            "Kumar - 9747287095",
            "Office - 9947165359")):
        pdf.set_xy(128, 16 + index * 8)
        pdf.cell(64, 7, contact, align="R")

    y = 50

    def row(label_text, value, bold=False, size=12):
        nonlocal y
        pdf.set_xy(15, y)
        pdf.set_font("helvetica", "B" if bold else "", size)
        pdf.cell(70, 8, label_text)
        pdf.set_xy(85, y)
        pdf.cell(110, 8, str(value))
        y += 9

    def amount_row(label_text, amount, bold=False, size=12):
        nonlocal y
        pdf.set_xy(15, y)
        pdf.set_font("helvetica", "B" if bold else "", size)
        pdf.cell(110, 8, label_text)
        pdf.set_xy(125, y)
        pdf.cell(70, 8, money(amount), align="R")
        y += 9

    row("Invoice No", entry["invoice_no"], bold=True)
    row("Date", entry["date"])
    row("Name", entry["name"])
    row("Place", entry["place"])
    row("Phone Number", entry["phone"])
    row("Machine", machine_label(machine))

    y += 3
    pdf.set_xy(15, y)
    pdf.set_font("helvetica", "B", 13)
    pdf.cell(180, 8, "Working Details")
    y += 10
    if entry["start_reading"] is not None \
            and entry["close_reading"] is not None:
        row("Starting Reading", entry["start_reading"])
        row("Closing Reading", entry["close_reading"])
    if entry["min_start"] is not None and entry["min_close"] is not None:
        row("Starting Reading", entry["min_start"])
        row("Closing Reading", entry["min_close"])
    if hours:
        row("Working Hours", fmt_hours(hours))
        amount_row("Hrs/Rent", entry["hrs_rent"])
    if min_hours or float(entry["min_amount"] or 0):
        if min_hours:
            row("Minimum Hour", fmt_hours(min_hours))
        amount_row("Minimum Amount", entry["min_amount"])
    amount_row("Rent", entry["rent_amount"])
    amount_row("Bata", entry["bata"])
    amount_row("Shifting", entry["shifting"])

    y += 3
    pdf.line(15, y, 195, y)
    y += 4
    amount_row("Total", entry["total_amount"], bold=True)
    amount_row("Site Advance", entry["site_advance"])
    amount_row("Total Balance", total_balance, bold=True, size=15)

    # Footer.
    y += 8
    pdf.set_xy(15, y)
    pdf.set_font("helvetica", "B", 14)
    pdf.cell(180, 8, "THANKS", align="C")
    y += 10
    pdf.set_xy(15, y)
    pdf.set_font("helvetica", "B", 12)
    pdf.cell(180, 8, "Jcb, Hitachi, Breaker & Tripper For Rent", align="C")
    y += 12
    footer_lines = [
        "Account Holder Name: Parachottil Earth Movers",
        "Account Number: 1024000130484",
        "Ifsc Code: ESMF0001861",
        "A/C Details: ESAF Bank",
        "G pay Number: +919947185359",
    ]
    pdf.set_font("helvetica", "", 11)
    for line in footer_lines:
        pdf.set_xy(15, y)
        pdf.cell(120, 7, line)
        y += 8

    # QR code for the GPay number (segno, pure Python). Optional: if segno
    # is unavailable the GPay number text above still shows.
    try:
        import segno
        qr_path = os.path.join(app.user_data_dir, "gpay_qr.png")
        segno.make_qr("+919947185359").save(qr_path, scale=5)
        pdf.image(qr_path, x=150, y=y - 40, w=38, h=38)
        pdf.set_xy(148, y - 1)
        pdf.set_font("helvetica", "", 9)
        pdf.cell(42, 6, "G pay: +919947185359", align="C")
    except Exception:
        pass

    y += 14
    pdf.set_xy(140, y)
    pdf.set_font("helvetica", "", 11)
    pdf.cell(55, 7, "Signature", align="R")
    pdf.line(145, y - 2, 195, y - 2)

    folder = os.path.join(app.user_data_dir, "invoices")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "{}.pdf".format(entry["invoice_no"]))
    pdf.output(path)
    return path


def share_invoice_whatsapp(app, entry):
    """Generate the invoice PDF and share it to WhatsApp.

    Android: ACTION_SEND intent with application/pdf via pyjnius
    (FileProvider first, generic share intent as fallback).
    Desktop: PDF is saved and a wa.me link opens with the bill text.
    Never crashes: on any failure the saved PDF path is shown.
    """
    try:
        path = generate_invoice_pdf(app, entry)
    except Exception as exc:  # fpdf2 missing, disk error, etc.
        error_popup("PDF Error: {}".format(exc))
        return

    if platform == "android":
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Intent = autoclass("android.content.Intent")
            File = autoclass("java.io.File")
            activity = PythonActivity.mActivity
            java_file = File(path)
            uri = None
            try:
                FileProvider = autoclass(
                    "androidx.core.content.FileProvider")
                authority = activity.getPackageName() + ".fileprovider"
                uri = FileProvider.getUriForFile(
                    activity, authority, java_file)
            except Exception:
                Uri = autoclass("android.net.Uri")
                uri = Uri.fromFile(java_file)
            intent = Intent(Intent.ACTION_SEND)
            intent.setType("application/pdf")
            intent.putExtra(Intent.EXTRA_STREAM, uri)
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            try:
                intent.setPackage("com.whatsapp")
                activity.startActivity(intent)
            except Exception:
                intent.setPackage(None)
                chooser = Intent.createChooser(intent, "Share Bill")
                activity.startActivity(chooser)
            return
        except Exception:
            error_popup("PDF Saved: {}".format(path))
            return

    # Desktop fallback: save PDF + open WhatsApp Web/App link with text.
    try:
        webbrowser.open(
            "https://wa.me/?text={}".format(quote(bill_text(app, entry))))
    except Exception:
        pass
    error_popup("PDF Saved: {}".format(path))


def entry_detail_popup(app, entry_id, after=None):
    entry = app.db.entry(entry_id)
    if entry is None:
        return
    machine = app.db.machine(entry["machine_id"])
    pending = app.db.pending_of(entry)
    received, adj_discount = app.db.paid_for_entry(entry["id"])

    box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
    scroll, inner = scroll_box()
    box.add_widget(scroll)
    inner.add_widget(lbl(entry["invoice_no"], size=18, bold=True, height=34))
    inner.add_widget(lbl(entry["date"], height=26))
    inner.add_widget(lbl("Machine: {}".format(machine_label(machine)),
                         height=26))
    if entry["operator_name"]:
        inner.add_widget(lbl("Operator: {}".format(entry["operator_name"]),
                             height=26))
    inner.add_widget(lbl("Name: {}".format(entry["name"]), height=26))
    inner.add_widget(lbl("Place: {}".format(entry["place"]), height=26))
    inner.add_widget(lbl("Phone Number: {}".format(entry["phone"]),
                         height=26))
    if entry["start_reading"] is not None:
        inner.add_widget(lbl("Reading: {} - {}".format(
            entry["start_reading"], entry["close_reading"]), height=26))
        inner.add_widget(lbl("Wrk/Hrs: {}".format(
            fmt_hours(entry["wrk_hours"])), height=26))
        inner.add_widget(money_row("Hrs/Rent", entry["hrs_rent"]))
    if entry["min_hours"]:
        if entry["min_start"] is not None:
            inner.add_widget(lbl("Reading: {} - {}".format(
                entry["min_start"], entry["min_close"]), height=26))
        inner.add_widget(lbl("Minimum Hour: {}".format(
            fmt_hours(entry["min_hours"])), height=26))
        inner.add_widget(money_row("Minimum Amount", entry["min_amount"]))
    inner.add_widget(money_row("Rent", entry["rent_amount"]))
    inner.add_widget(money_row("Bata", entry["bata"]))
    inner.add_widget(money_row("Shifting", entry["shifting"]))
    inner.add_widget(money_row("Total", entry["total"], bold=True))
    inner.add_widget(money_row("Discount", entry["discount"]))
    inner.add_widget(money_row("Total Amount", entry["total_amount"],
                               bold=True))
    inner.add_widget(money_row("Diesel", entry["diesel"]))
    inner.add_widget(money_row(
        "Site Advance ({})".format(entry["advance_mode"]),
        entry["site_advance"]))
    if received:
        inner.add_widget(money_row("Received", received))
    if adj_discount:
        inner.add_widget(money_row("Adjustment Discount", adj_discount))
    pending_color = RED if pending > 0 else GREEN
    pending_row = row(height=34)
    pending_row.add_widget(lbl("Pending", bold=True, height=34))
    pending_row.add_widget(lbl(money(pending), bold=True,
                               color=pending_color, height=34,
                               halign="right"))
    inner.add_widget(pending_row)

    edit = btn("Edit")
    delete = btn("Delete", bg=(0.8, 0.15, 0.15, 1))
    whatsapp = btn("Share on WhatsApp — PDF", bg=(0.1, 0.55, 0.25, 1))
    share = btn("Share Bill")
    close = btn("Close", bg=(0.45, 0.45, 0.45, 1))
    box.add_widget(edit)
    box.add_widget(delete)
    box.add_widget(whatsapp)
    box.add_widget(share)
    box.add_widget(close)
    popup = show_popup(entry["invoice_no"], box, height=0.92)

    def do_edit(*_):
        popup.dismiss()
        rent_screen = app.root.get_screen("rent")
        rent_screen.load_entry(entry)
        app.root.current = "rent"

    def do_delete(*_):
        def confirmed():
            app.db.execute("DELETE FROM payments WHERE entry_id=?",
                           (entry["id"],))
            app.db.execute("DELETE FROM entries WHERE id=?", (entry["id"],))
            popup.dismiss()
            if after:
                after()
        confirm_popup("Delete {}?".format(entry["invoice_no"]), confirmed)

    def do_share(*_):
        Clipboard.copy(bill_text(app, entry))
        error_popup("Bill Copied")

    edit.bind(on_release=do_edit)
    delete.bind(on_release=do_delete)
    whatsapp.bind(on_release=lambda *_: share_invoice_whatsapp(app, entry))
    share.bind(on_release=do_share)
    close.bind(on_release=lambda *_: popup.dismiss())


def search_matches(entry, text):
    needle = "".join(ch for ch in text.lower() if ch.isalnum())
    if not needle:
        return True
    haystacks = [
        (entry["name"] or "").lower(),
        (entry["invoice_no"] or "").lower(),
        "".join(ch for ch in (entry["invoice_no"] or "").lower()
                if ch.isalnum()),
        "".join(ch for ch in (entry["phone"] or "") if ch.isdigit()),
        str(entry["invoice_seq"]),
        "inv{}".format(entry["invoice_seq"]),
        "{:04d}".format(entry["invoice_seq"]),
    ]
    phone_digits = haystacks[3]
    if phone_digits.startswith("91") and len(phone_digits) > 10:
        haystacks.append(phone_digits[2:])
    if phone_digits.startswith("0"):
        haystacks.append(phone_digits[1:])
    return any(needle in h for h in haystacks)


# --------------------------------------------------------------------------
# History
# --------------------------------------------------------------------------

class HistoryScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.month_spinner, self.year_spinner = month_year_spinners()
        self.search_input = field("Search Name / Invoice / Mobile")
        self.month_spinner.bind(text=lambda *_: self.refresh())
        self.year_spinner.bind(text=lambda *_: self.refresh())
        self.search_input.bind(text=lambda *_: self.refresh_list())

    def refresh(self):
        self.clear_body()
        self.body.add_widget(heading("History"))
        filter_row = row(height=48)
        filter_row.add_widget(self.month_spinner)
        filter_row.add_widget(self.year_spinner)
        self.body.add_widget(filter_row)
        if not self.require_machine():
            return
        machine = self.app.selected_machine()
        self.body.add_widget(lbl(machine_label(machine), bold=True,
                                 height=30))
        self.body.add_widget(self.search_input)
        self.list_box = BoxLayout(
            orientation="vertical", size_hint_y=None, spacing=dp(8))
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        self.body.add_widget(self.list_box)
        self.refresh_list()

    def refresh_list(self):
        if not hasattr(self, "list_box") or not self.app.selected_machine_id:
            return
        self.list_box.clear_widgets()
        year, month = spinner_month_year(self.month_spinner,
                                         self.year_spinner)
        search = self.search_input.text.strip()
        for entry in self.db.entries(self.app.selected_machine_id):
            if not in_month(entry["date"], year, month):
                continue
            if not search_matches(entry, search):
                continue
            pending = self.db.pending_of(entry)
            color = "cc1a1a" if pending > 0 else "1a8c33"
            text = (
                "[b]{}[/b]\n{}\n{}  |  {}  |  {}\n"
                "Total Amount: {}    [color={}]Pending: {}[/color]"
            ).format(
                entry["invoice_no"], entry["date"], entry["name"],
                entry["place"], entry["phone"],
                money(entry["total_amount"]), color, money(pending))
            card = Button(
                text=text, markup=True, font_size=dp(14), color=DARK,
                halign="left", valign="middle",
                background_normal="", background_color=LIGHT_BG,
                size_hint_y=None, height=dp(96),
            )
            card.bind(size=lambda w, s: setattr(w, "text_size", s))
            card.bind(on_release=lambda *_a, eid=entry["id"]:
                      entry_detail_popup(self.app, eid, self.refresh))
            self.list_box.add_widget(card)


# --------------------------------------------------------------------------
# Adjustment
# --------------------------------------------------------------------------

class AdjustmentScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.search_input = field("Search Name / Invoice / Mobile")
        self.received_input = field("Received Amount", numeric=True)
        self.discount_input = field("Discount Amount", numeric=True)
        self.date_input = field("Date (YYYY-MM-DD)", text=today_str())
        self.mode_spinner = Spinner(
            text="Cash", values=["Cash", "Bank"],
            size_hint_y=None, height=dp(48), font_size=dp(15))
        self.received_input.bind(text=lambda *_: self.refresh_summary())
        self.discount_input.bind(text=lambda *_: self.refresh_summary())

    def selected_total(self):
        total = 0.0
        for entry_id in self.app.adjustment_entry_ids:
            entry = self.db.entry(entry_id)
            if entry:
                total += max(self.db.pending_of(entry), 0)
        return total

    def refresh(self):
        self.clear_body()
        self.body.add_widget(heading("Adjustment"))
        if not self.require_machine():
            return
        machine = self.app.selected_machine()
        self.body.add_widget(lbl(machine_label(machine), bold=True,
                                 height=30))
        self.body.add_widget(self.search_input)
        add = btn("Add +")
        add.bind(on_release=self.open_invoice_picker)
        self.body.add_widget(add)

        self.selected_box = BoxLayout(
            orientation="vertical", size_hint_y=None, spacing=dp(8))
        self.selected_box.bind(
            minimum_height=self.selected_box.setter("height"))
        self.body.add_widget(self.selected_box)

        self.body.add_widget(lbl("Received Amount", height=26))
        self.body.add_widget(self.received_input)
        self.body.add_widget(lbl("Discount Amount", height=26))
        self.body.add_widget(self.discount_input)
        self.body.add_widget(lbl("Date", height=26))
        self.body.add_widget(self.date_input)
        self.body.add_widget(self.mode_spinner)
        self.summary_box = BoxLayout(
            orientation="vertical", size_hint_y=None, spacing=dp(2))
        self.summary_box.bind(
            minimum_height=self.summary_box.setter("height"))
        self.body.add_widget(self.summary_box)
        save = btn("Save Adjustment", height=56)
        save.bind(on_release=self.save_adjustment)
        self.body.add_widget(save)
        self.refresh_selected()

    def refresh_selected(self):
        if not hasattr(self, "selected_box"):
            return
        self.selected_box.clear_widgets()
        for entry_id in list(self.app.adjustment_entry_ids):
            entry = self.db.entry(entry_id)
            if entry is None:
                self.app.adjustment_entry_ids.remove(entry_id)
                continue
            line = row(height=52)
            label_button = btn(
                "{}  |  {}  |  Pending: {}".format(
                    entry["invoice_no"], entry["name"],
                    money(self.db.pending_of(entry))),
                height=52, bg=LIGHT_BG, color=DARK, size=13)
            remove = btn("Remove", height=52, bg=(0.8, 0.15, 0.15, 1),
                         size=13)
            remove.size_hint_x = 0.3
            label_button.bind(
                on_release=lambda *_a, eid=entry_id:
                entry_detail_popup(self.app, eid, self.refresh))
            remove.bind(on_release=lambda *_a, eid=entry_id:
                        self.remove_invoice(eid))
            line.add_widget(label_button)
            line.add_widget(remove)
            self.selected_box.add_widget(line)
        self.refresh_summary()

    def remove_invoice(self, entry_id):
        if entry_id in self.app.adjustment_entry_ids:
            self.app.adjustment_entry_ids.remove(entry_id)
        self.refresh_selected()

    def refresh_summary(self):
        if not hasattr(self, "summary_box"):
            return
        total = self.selected_total()
        balance = total - num(self.received_input.text) \
            - num(self.discount_input.text)
        self.summary_box.clear_widgets()
        self.summary_box.add_widget(money_row("Total Amount", total,
                                              bold=True))
        self.summary_box.add_widget(money_row(
            "Received Amount", num(self.received_input.text)))
        self.summary_box.add_widget(money_row(
            "Discount Amount", num(self.discount_input.text)))
        # Balance Amount always red, absolute value, no minus sign.
        self.summary_box.add_widget(money_row(
            "Balance Amount", balance, bold=True, force_red=True))

    def open_invoice_picker(self, *_):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        scroll, inner = scroll_box()
        box.add_widget(scroll)
        popup = show_popup("Invoice Number", box, height=0.85)
        search = self.search_input.text.strip()
        for entry in self.db.entries(self.app.selected_machine_id):
            pending = self.db.pending_of(entry)
            if pending <= 0:
                continue
            if entry["id"] in self.app.adjustment_entry_ids:
                continue
            if not search_matches(entry, search):
                continue
            pick = btn(
                "{}  |  {}  |  {}  |  Pending: {}".format(
                    entry["invoice_no"], entry["name"], entry["phone"],
                    money(pending)),
                height=56, bg=LIGHT_BG, color=DARK, size=13)
            pick.bind(on_release=lambda *_a, eid=entry["id"]:
                      self.pick_invoice(eid, popup))
            inner.add_widget(pick)

    def pick_invoice(self, entry_id, popup):
        if entry_id not in self.app.adjustment_entry_ids:
            self.app.adjustment_entry_ids.append(entry_id)
        popup.dismiss()
        self.refresh_selected()

    def save_adjustment(self, *_):
        if not self.app.adjustment_entry_ids:
            error_popup("Invoice Number")
            return
        received = num(self.received_input.text)
        discount = num(self.discount_input.text)
        total = self.selected_total()
        if received + discount <= 0:
            error_popup("Received Amount")
            return
        if received + discount > total + 0.001:
            error_popup("Balance Amount")
            return
        date_text = self.date_input.text.strip() or today_str()
        remaining_received = received
        remaining_discount = discount
        # Deduct pending in selection order.
        for entry_id in self.app.adjustment_entry_ids:
            entry = self.db.entry(entry_id)
            if entry is None:
                continue
            pending = max(self.db.pending_of(entry), 0)
            alloc_received = min(pending, remaining_received)
            pending -= alloc_received
            remaining_received -= alloc_received
            alloc_discount = min(pending, remaining_discount)
            remaining_discount -= alloc_discount
            if alloc_received > 0 or alloc_discount > 0:
                self.db.execute(
                    "INSERT INTO payments (entry_id, date, received, "
                    "discount, mode) VALUES (?, ?, ?, ?, ?)",
                    (entry_id, date_text, alloc_received, alloc_discount,
                     self.mode_spinner.text))
        self.app.adjustment_entry_ids = []
        self.received_input.text = ""
        self.discount_input.text = ""
        self.search_input.text = ""
        self.refresh()


# --------------------------------------------------------------------------
# Operator salary calculations (shared by Report and Operator Salary)
# --------------------------------------------------------------------------

def operator_month(db, machine_id, year, month):
    """Per-operator hours / salary / advance for one machine and month.

    CRITICAL RULE: if the advance taken is more than the salary, the FULL
    advance deducts from Company Income. Deduction per operator is
    max(salary + additional, advance) - the excess never adds to Income.
    Example: salary 10000, advance 26000 -> deduct 26000, balance -16000
    shows as Amount to Return 16000 in red (no minus sign).
    """
    result = {}
    for entry in db.entries(machine_id):
        if not in_month(entry["date"], year, month):
            continue
        operator_id = entry["operator_id"]
        if not operator_id:
            continue
        item = result.setdefault(operator_id, {
            "operator_id": operator_id, "hours": 0.0,
            "additional": 0.0, "advance": 0.0})
        item["hours"] += float(entry["wrk_hours"] or 0) \
            + float(entry["min_hours"] or 0)
    for table, key in (("operator_advances", "advance"),
                       ("operator_additional", "additional")):
        rows = db.query(
            "SELECT * FROM {} WHERE machine_id=?".format(table),
            (machine_id,))
        for record in rows:
            if not in_month(record["date"], year, month):
                continue
            item = result.setdefault(record["operator_id"], {
                "operator_id": record["operator_id"], "hours": 0.0,
                "additional": 0.0, "advance": 0.0})
            item[key] += float(record["amount"] or 0)
    for operator_id, item in result.items():
        operator = db.operator(operator_id)
        item["name"] = operator["name"] if operator else ""
        item["rate"] = float(operator["salary_per_hour"] or 0) \
            if operator else 0.0
        item["salary"] = item["hours"] * item["rate"]
        item["balance"] = item["salary"] + item["additional"] \
            - item["advance"]
        item["deduction"] = max(item["salary"] + item["additional"],
                                item["advance"])
    return result


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

class ReportScreen(BaseScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.month_spinner, self.year_spinner = month_year_spinners()
        self.income_expanded = False
        self.pending_expanded = False
        self.month_spinner.bind(text=lambda *_: self.refresh())
        self.year_spinner.bind(text=lambda *_: self.refresh())

    def refresh(self):
        self.clear_body()
        self.body.add_widget(heading("Report"))
        self.body.add_widget(lbl("Select Machine", height=26))
        machine = self.app.selected_machine()
        select = btn(machine_label(machine) if machine else "Select Machine")
        select.bind(on_release=lambda *_: self.app.select_machine_popup(
            self.refresh))
        self.body.add_widget(select)
        filter_row = row(height=48)
        filter_row.add_widget(self.month_spinner)
        filter_row.add_widget(self.year_spinner)
        self.body.add_widget(filter_row)
        if not machine:
            return

        year, month = spinner_month_year(self.month_spinner,
                                         self.year_spinner)
        machine_id = machine["id"]
        entries = [e for e in self.db.entries(machine_id)
                   if in_month(e["date"], year, month)]
        site_advance = sum(float(e["site_advance"]) for e in entries)
        diesel = sum(float(e["diesel"]) for e in entries)
        total_hours = sum(float(e["wrk_hours"] or 0)
                          + float(e["min_hours"] or 0) for e in entries)
        pending_total = sum(max(self.db.pending_of(e), 0) for e in entries)

        payments = []
        for payment in self.db.query("SELECT * FROM payments ORDER BY date"):
            entry = self.db.entry(payment["entry_id"])
            if entry and entry["machine_id"] == machine_id \
                    and in_month(payment["date"], year, month):
                payments.append((payment, entry))
        adjustment_received = sum(float(p["received"]) for p, _e in payments)

        expenses = [x for x in self.db.query(
            "SELECT * FROM expenses WHERE machine_id=? ORDER BY date",
            (machine_id,)) if in_month(x["date"], year, month)]
        expense_total = sum(float(x["amount"]) for x in expenses)

        operators = operator_month(self.db, machine_id, year, month)
        salary_deduction = sum(i["deduction"] for i in operators.values())

        income = site_advance + adjustment_received - expense_total \
            - diesel - salary_deduction

        income_button = btn("Income\n{}".format(money(income)), height=76,
                            size=17, bold=True)
        if income < 0:
            income_button.color = (1, 0.75, 0.75, 1)
        income_button.bind(on_release=self.toggle_income)
        self.body.add_widget(income_button)
        if self.income_expanded:
            self.build_income_detail(
                entries, payments, expenses, operators, year, month)

        pending_button = btn(
            "Pending\n{}".format(money(pending_total)), height=76,
            size=17, bold=True, bg=(0.8, 0.15, 0.15, 1))
        pending_button.bind(on_release=self.toggle_pending)
        self.body.add_widget(pending_button)
        if self.pending_expanded:
            for entry in entries:
                pending = self.db.pending_of(entry)
                if pending <= 0:
                    continue
                line = btn(
                    "{}  |  {}  |  {}  |  {}".format(
                        entry["invoice_no"], entry["name"], entry["place"],
                        money(pending)),
                    height=52, bg=LIGHT_BG, color=RED, size=13)
                line.bind(on_release=lambda *_a, eid=entry["id"]:
                          entry_detail_popup(self.app, eid, self.refresh))
                self.body.add_widget(line)

        self.body.add_widget(btn(
            "Total Working Hours\n{}".format(fmt_hours(total_hours)),
            height=76, size=17, bold=True))

    def toggle_income(self, *_):
        self.income_expanded = not self.income_expanded
        self.refresh()

    def toggle_pending(self, *_):
        self.pending_expanded = not self.pending_expanded
        self.refresh()

    def build_income_detail(self, entries, payments, expenses, operators,
                            year, month):
        # Income Report: people who paid, one row per invoice.
        self.body.add_widget(heading("Income Report"))
        paid_by_invoice = {}
        for entry in entries:
            if float(entry["site_advance"]) > 0:
                paid_by_invoice[entry["id"]] = \
                    paid_by_invoice.get(entry["id"], 0) \
                    + float(entry["site_advance"])
        for payment, entry in payments:
            if float(payment["received"]) > 0:
                paid_by_invoice[entry["id"]] = \
                    paid_by_invoice.get(entry["id"], 0) \
                    + float(payment["received"])
        total_received = 0.0
        for entry_id, amount in paid_by_invoice.items():
            entry = self.db.entry(entry_id)
            total_received += amount
            line = btn(
                "{}  |  {}  |  {}".format(
                    entry["invoice_no"], entry["name"], money(amount)),
                height=52, bg=LIGHT_BG, color=DARK, size=13)
            line.bind(on_release=lambda *_a, eid=entry_id:
                      entry_detail_popup(self.app, eid, self.refresh))
            self.body.add_widget(line)
        self.body.add_widget(money_row("Total Received", total_received,
                                       bold=True))

        # Cash / Bank received.
        for mode in ("Cash", "Bank"):
            mode_total = sum(float(e["site_advance"]) for e in entries
                             if e["advance_mode"] == mode)
            mode_total += sum(float(p["received"]) for p, _e in payments
                              if p["mode"] == mode)
            self.body.add_widget(money_row(
                "{} Received".format(mode), mode_total, bold=True))
            for entry in entries:
                if entry["advance_mode"] == mode \
                        and float(entry["site_advance"]) > 0:
                    self.body.add_widget(lbl(
                        "    {}  |  {}  |  {}".format(
                            money(entry["site_advance"]), entry["date"],
                            entry["place"]), height=26))
            for payment, entry in payments:
                if payment["mode"] == mode and float(payment["received"]) > 0:
                    self.body.add_widget(lbl(
                        "    {}  |  {}  |  {}".format(
                            money(payment["received"]), payment["date"],
                            entry["place"]), height=26))

        # Operator Salary.
        salary_button = btn("Operator Salary", height=52)
        salary_button.bind(
            on_release=lambda *_: self.go("operator_salary"))
        self.body.add_widget(salary_button)
        for item in operators.values():
            self.body.add_widget(money_row(
                "{} ({})".format(item["name"], fmt_hours(item["hours"])),
                item["deduction"]))

        # Expense list.
        self.body.add_widget(heading("Expense"))
        for expense in expenses:
            line = row(height=48)
            line.add_widget(lbl("{}  |  {}  |  {}".format(
                expense["description"], expense["date"],
                money(expense["amount"])), height=48))
            delete = btn("Delete", height=48, bg=(0.8, 0.15, 0.15, 1),
                         size=13)
            delete.size_hint_x = 0.3
            delete.bind(on_release=lambda *_a, xid=expense["id"]:
                        self.delete_expense(xid))
            line.add_widget(delete)
            self.body.add_widget(line)
        self.body.add_widget(money_row(
            "Total Expense",
            sum(float(x["amount"]) for x in expenses), bold=True))

        # Diesel list.
        self.body.add_widget(heading("Diesel"))
        for entry in entries:
            if float(entry["diesel"]) > 0:
                self.body.add_widget(lbl(
                    "{}  |  {}".format(entry["date"], money(entry["diesel"])),
                    height=26))
        self.body.add_widget(money_row(
            "Total Diesel",
            sum(float(e["diesel"]) for e in entries), bold=True))

    def delete_expense(self, expense_id):
        def confirmed():
            self.db.execute("DELETE FROM expenses WHERE id=?", (expense_id,))
            self.refresh()
        confirm_popup("Delete Expense?", confirmed)


# --------------------------------------------------------------------------
# Operator Salary
# --------------------------------------------------------------------------

class OperatorSalaryScreen(BaseScreen):
    show_nav = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.month_spinner, self.year_spinner = month_year_spinners()
        self.month_spinner.bind(text=lambda *_: self.refresh())
        self.year_spinner.bind(text=lambda *_: self.refresh())
        self.rate_input = field("Salary Per Hour", numeric=True)
        self.advance_date = field("Date (YYYY-MM-DD)", text=today_str())
        self.advance_amount = field("Advance Amount", numeric=True)
        self.advance_description = field("Description")
        self.additional_amount = field("Additional Amount", numeric=True)
        self.additional_description = field("Description")
        self.editing_advance_id = None

    def refresh(self):
        self.clear_body()
        back = btn("Back", height=48, bg=(0.45, 0.45, 0.45, 1))
        back.bind(on_release=lambda *_: self.go("report"))
        self.body.add_widget(back)
        self.body.add_widget(heading("Operator Salary"))
        machine = self.app.selected_machine()
        if not machine:
            self.require_machine()
            return
        self.body.add_widget(lbl(machine_label(machine), bold=True,
                                 height=30))
        filter_row = row(height=48)
        filter_row.add_widget(self.month_spinner)
        filter_row.add_widget(self.year_spinner)
        self.body.add_widget(filter_row)

        year, month = spinner_month_year(self.month_spinner,
                                         self.year_spinner)
        operators = operator_month(self.db, machine["id"], year, month)

        for operator in self.db.operators():
            item = operators.get(operator["id"], {
                "hours": 0.0, "salary": 0.0,
                "rate": float(operator["salary_per_hour"] or 0)})
            line = row(height=64)
            pick = btn(
                "{}\n{}  |  Salary Per Hour: {}  |  {}".format(
                    operator["name"], fmt_hours(item["hours"]),
                    money(item["rate"]), money(item["salary"])),
                height=64, bg=LIGHT_BG, color=DARK, size=13)
            delete = btn("Delete", height=64, bg=(0.8, 0.15, 0.15, 1),
                         size=13)
            delete.size_hint_x = 0.28
            pick.bind(on_release=lambda *_a, oid=operator["id"]:
                      self.pick_operator(oid))
            delete.bind(on_release=lambda *_a, oid=operator["id"]:
                        self.delete_operator(oid))
            line.add_widget(pick)
            line.add_widget(delete)
            self.body.add_widget(line)

        add = btn("+ Add Operator", height=52)
        add.bind(on_release=lambda *_: self.app.add_operator_popup(
            self.refresh))
        self.body.add_widget(add)

        operator = self.db.operator(self.app.selected_operator_id)
        if operator:
            self.build_operator_detail(operator, operators, year, month)

    def pick_operator(self, operator_id):
        self.app.selected_operator_id = operator_id
        self.editing_advance_id = None
        operator = self.db.operator(operator_id)
        rate = float(operator["salary_per_hour"] or 0)
        self.rate_input.text = str(int(rate)) if rate == int(rate) \
            else str(rate)
        self.refresh()

    def delete_operator(self, operator_id):
        def confirmed():
            self.db.execute(
                "DELETE FROM operator_advances WHERE operator_id=?",
                (operator_id,))
            self.db.execute(
                "DELETE FROM operator_additional WHERE operator_id=?",
                (operator_id,))
            self.db.execute("DELETE FROM operators WHERE id=?",
                            (operator_id,))
            if self.app.selected_operator_id == operator_id:
                self.app.selected_operator_id = None
            self.refresh()
        confirm_popup("Delete this operator?", confirmed)

    def build_operator_detail(self, operator, operators, year, month):
        machine_id = self.app.selected_machine_id
        item = operators.get(operator["id"], {
            "hours": 0.0, "salary": 0.0, "additional": 0.0,
            "advance": 0.0, "balance": 0.0})
        self.body.add_widget(heading(operator["name"]))
        self.body.add_widget(lbl(
            "Total Hours: {}".format(fmt_hours(item["hours"])), height=30))
        self.body.add_widget(lbl("Salary Per Hour", height=26))
        self.body.add_widget(self.rate_input)
        self.body.add_widget(money_row("Salary Amount", item["salary"],
                                       bold=True))
        self.body.add_widget(money_row("Additional Amount",
                                       item["additional"]))
        self.body.add_widget(money_row("Advance", item["advance"]))
        if item["balance"] < 0:
            # Excess advance: red absolute value, no minus sign.
            self.body.add_widget(money_row(
                "Amount to Return", item["balance"], bold=True,
                force_red=True))
        else:
            self.body.add_widget(money_row("Balance Salary", item["balance"],
                                           bold=True))

        # Day-wise report for this operator.
        self.body.add_widget(heading("Report"))
        day_hours = {}
        for entry in self.db.entries(machine_id):
            if entry["operator_id"] != operator["id"]:
                continue
            if not in_month(entry["date"], year, month):
                continue
            hours = float(entry["wrk_hours"] or 0) \
                + float(entry["min_hours"] or 0)
            day_hours.setdefault(entry["date"], []).append((entry, hours))
        for day in sorted(day_hours):
            total = sum(h for _e, h in day_hours[day])
            self.body.add_widget(lbl(
                "{}  |  {}".format(day, fmt_hours(total)), bold=True,
                height=30))
            for entry, hours in day_hours[day]:
                line = btn(
                    "{}  |  {}  |  {}  |  {}".format(
                        entry["invoice_no"], entry["place"], entry["name"],
                        fmt_hours(hours)),
                    height=48, bg=LIGHT_BG, color=DARK, size=13)
                line.bind(on_release=lambda *_a, eid=entry["id"]:
                          entry_detail_popup(self.app, eid, self.refresh))
                self.body.add_widget(line)

        # Advance entry + list.
        self.body.add_widget(heading("Advance"))
        self.body.add_widget(lbl("Date", height=26))
        self.body.add_widget(self.advance_date)
        self.body.add_widget(lbl("Advance Amount", height=26))
        self.body.add_widget(self.advance_amount)
        self.body.add_widget(lbl("Description", height=26))
        self.body.add_widget(self.advance_description)
        advances = [a for a in self.db.query(
            "SELECT * FROM operator_advances "
            "WHERE operator_id=? AND machine_id=? ORDER BY date",
            (operator["id"], machine_id))
            if in_month(a["date"], year, month)]
        for advance in advances:
            line = row(height=48)
            line.add_widget(lbl("{}  |  {}  |  {}".format(
                advance["date"], advance["description"],
                money(advance["amount"])), height=48))
            edit = btn("Edit", height=48, size=13)
            edit.size_hint_x = 0.22
            delete = btn("Delete", height=48, bg=(0.8, 0.15, 0.15, 1),
                         size=13)
            delete.size_hint_x = 0.26
            edit.bind(on_release=lambda *_a, a=advance:
                      self.edit_advance(a))
            delete.bind(on_release=lambda *_a, aid=advance["id"]:
                        self.delete_advance(aid))
            line.add_widget(edit)
            line.add_widget(delete)
            self.body.add_widget(line)
        self.body.add_widget(money_row("Total Advance", item["advance"],
                                       bold=True))

        # Additional Amount entry.
        self.body.add_widget(heading("Additional Amount"))
        self.body.add_widget(lbl("Amount", height=26))
        self.body.add_widget(self.additional_amount)
        self.body.add_widget(lbl("Description", height=26))
        self.body.add_widget(self.additional_description)

        # Single Save: rate + advance (new/edited) + additional amount.
        save = btn("Save", height=56)
        save.bind(on_release=self.save_operator)
        self.body.add_widget(save)

    def edit_advance(self, advance):
        self.editing_advance_id = advance["id"]
        self.advance_date.text = advance["date"]
        amount = float(advance["amount"])
        self.advance_amount.text = str(int(amount)) \
            if amount == int(amount) else str(amount)
        self.advance_description.text = advance["description"] or ""
        self.refresh()

    def delete_advance(self, advance_id):
        def confirmed():
            self.db.execute(
                "DELETE FROM operator_advances WHERE id=?", (advance_id,))
            if self.editing_advance_id == advance_id:
                self.editing_advance_id = None
            self.refresh()
        confirm_popup("Delete Advance?", confirmed)

    def save_operator(self, *_):
        operator_id = self.app.selected_operator_id
        machine_id = self.app.selected_machine_id
        if not operator_id or not machine_id:
            return
        self.db.execute(
            "UPDATE operators SET salary_per_hour=? WHERE id=?",
            (num(self.rate_input.text), operator_id))
        advance = num(self.advance_amount.text)
        if advance > 0:
            values = (self.advance_date.text.strip() or today_str(),
                      advance, self.advance_description.text.strip())
            if self.editing_advance_id:
                self.db.execute(
                    "UPDATE operator_advances SET date=?, amount=?, "
                    "description=? WHERE id=?",
                    values + (self.editing_advance_id,))
            else:
                self.db.execute(
                    "INSERT INTO operator_advances (operator_id, "
                    "machine_id, date, amount, description) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (operator_id, machine_id) + values)
            self.editing_advance_id = None
            self.advance_amount.text = ""
            self.advance_description.text = ""
        additional = num(self.additional_amount.text)
        if additional > 0:
            self.db.execute(
                "INSERT INTO operator_additional (operator_id, machine_id, "
                "date, amount, description) VALUES (?, ?, ?, ?, ?)",
                (operator_id, machine_id, today_str(), additional,
                 self.additional_description.text.strip()))
            self.additional_amount.text = ""
            self.additional_description.text = ""
        self.refresh()


if __name__ == "__main__":
    ParachottilApp().run()
