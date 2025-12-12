#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Generic, TypeVar
from functools import singledispatchmethod, wraps
import uuid
import statistics
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import datetime

T = TypeVar("T")

# Utilities
def singleton(cls):
    instances = {}
    @wraps(cls)
    def wrapper(*args, **kwargs):
        if cls not in instances:
            instances[cls] = cls(*args, **kwargs)
        return instances[cls]
    return wrapper

def override(func):
    return func

# Collection (generic)
class Collection(Generic[T]):
    def __init__(self):
        self._items: Dict[str, T] = {}
    def add(self, key: str, item: T):
        self._items[key] = item
    def remove(self, key: str):
        if key in self._items:
            del self._items[key]
    def get(self, key: str) -> Optional[T]:
        return self._items.get(key)
    def all(self) -> List[T]:
        return list(self._items.values())
    def find(self, predicate):
        return [v for v in self._items.values() if predicate(v)]
    def __len__(self):
        return len(self._items)

# Menu
@dataclass
class MenuItem:
    id: str
    name: str
    category: str
    price: float
    ingredients: Dict[str, float] = field(default_factory=dict)
    def __post_init__(self):
        if self.price < 0:
            raise ValueError("Цена не может быть отрицательной")
    def __add__(self, other: "MenuItem") -> "MenuItem":
        combo_name = f"{self.name} + {other.name}"
        combo_price = round((self.price + other.price) * 0.95, 2)
        combo_ingredients = dict(self.ingredients)
        for k, v in other.ingredients.items():
            combo_ingredients[k] = combo_ingredients.get(k, 0.0) + v
        return MenuItem(id=str(uuid.uuid4()), name=combo_name, category="Combo", price=combo_price, ingredients=combo_ingredients)
    def __str__(self):
        return f"{self.name} ({self.category}) — {self.price:.2f}₽"

class Menu(Collection[MenuItem]):
    def add_item(self, item: MenuItem):
        self.add(item.id, item)
    def remove_item(self, item_id: str):
        self.remove(item_id)
    def find_by_category(self, category: str) -> List[MenuItem]:
        return self.find(lambda x: x.category == category)

# Inventory
@singleton
class Inventory:
    def __init__(self):
        self.stock: Dict[str, float] = {}
    def add(self, name: str, qty: float):
        if qty < 0:
            raise ValueError("Количество должно быть >= 0")
        self.stock[name] = self.stock.get(name, 0.0) + qty
    def set_qty(self, name: str, qty: float):
        if qty < 0:
            raise ValueError("Количество должно быть >= 0")
        self.stock[name] = qty
    def consume(self, name: str, qty: float) -> bool:
        have = self.stock.get(name, 0.0)
        if have >= qty:
            self.stock[name] = have - qty
            return True
        return False
    def check(self, name: str) -> float:
        return self.stock.get(name, 0.0)
    def low_items(self, threshold=5.0) -> List[str]:
        return [k for k, v in self.stock.items() if v <= threshold]
    def can_make(self, menu_item: MenuItem, qty: int = 1) -> bool:
        for ing, need in menu_item.ingredients.items():
            if self.check(ing) < need * qty:
                return False
        return True
    def use_for_order(self, order: "Order") -> bool:
        needed: Dict[str, float] = {}
        for oi in order.items:
            for ing, q in oi.item.ingredients.items():
                needed[ing] = needed.get(ing, 0.0) + q * oi.qty
        for ing, q in needed.items():
            if self.check(ing) < q:
                return False
        for ing, q in needed.items():
            self.consume(ing, q)
        return True

# Orders and Tables
@dataclass
class OrderItem:
    item: MenuItem
    qty: int = 1

@dataclass
class Order:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    items: List[OrderItem] = field(default_factory=list)
    created_at: datetime.datetime = field(default_factory=datetime.datetime.now)
    paid: bool = False
    table_id: Optional[str] = None
    delivery: Optional[str] = None
    def add(self, menu_item: MenuItem, qty: int = 1):
        if qty <= 0:
            raise ValueError("Кол-во должно быть > 0")
        for oi in self.items:
            if oi.item.id == menu_item.id:
                oi.qty += qty
                return
        self.items.append(OrderItem(menu_item, qty))
    def remove_item(self, menu_item_id: str):
        self.items = [oi for oi in self.items if oi.item.id != menu_item_id]
    def __iadd__(self, other: MenuItem):
        self.add(other, 1)
        return self
    def total(self) -> float:
        return round(sum(oi.qty * oi.item.price for oi in self.items), 2)
    def needed_ingredients(self) -> Dict[str, float]:
        need: Dict[str, float] = {}
        for oi in self.items:
            for ing, q in oi.item.ingredients.items():
                need[ing] = need.get(ing, 0.0) + q * oi.qty
        return need
    def can_process_kitchen(self) -> bool:
        inv = Inventory()
        for ing, q in self.needed_ingredients().items():
            if inv.check(ing) < q:
                return False
        return True
    def process_kitchen(self) -> bool:
        inv = Inventory()
        if not self.can_process_kitchen():
            return False
        for ing, q in self.needed_ingredients().items():
            inv.consume(ing, q)
        return True

@dataclass
class Table:
    id: str
    seats: int
    order: Optional[Order] = None
    reserved_for: Optional[str] = None
    def seat(self, reservation_name: Optional[str] = None):
        if self.order is not None:
            raise RuntimeError("Стол уже занят")
        self.order = Order(table_id=self.id)
        self.reserved_for = reservation_name
    def free(self):
        self.order = None
        self.reserved_for = None
    def is_occupied(self) -> bool:
        return self.order is not None
    def __bool__(self):
        return self.is_occupied()

# Bookings
@dataclass
class Booking:
    id: str
    name: str
    table_id: str
    time: datetime.datetime
    guests: int

@singleton
class BookingManager:
    def __init__(self):
        self.bookings: Dict[str, Booking] = {}
    def create_booking(self, name: str, table_id: str, time: datetime.datetime, guests: int) -> Booking:
        bid = str(uuid.uuid4())
        b = Booking(id=bid, name=name, table_id=table_id, time=time, guests=guests)
        self.bookings[bid] = b
        return b
    def cancel(self, booking_id: str):
        if booking_id in self.bookings:
            del self.bookings[booking_id]
    def list_for_table(self, table_id: str) -> List[Booking]:
        return [b for b in self.bookings.values() if b.table_id == table_id]
    def upcoming(self) -> List[Booking]:
        now = datetime.datetime.now()
        return [b for b in self.bookings.values() if isinstance(b.time, datetime.datetime) and b.time >= now]

# Staff
@dataclass
class Person:
    id: str
    name: str

@dataclass
class Staff(Person):
    role: str
    duty: str = ""
    active: bool = True
    def assign_role(self, role: str):
        self.role = role
    def assign_duty(self, duty: str):
        self.duty = duty
    def toggle_active(self):
        self.active = not self.active
    def __str__(self):
        return f"{self.name} — {self.role} — {self.duty} ({'active' if self.active else 'off'})"

@singleton
class StaffManager:
    def __init__(self):
        self.staff: Dict[str, Staff] = {}
    def add_staff(self, name: str, role: str, duty: str = "") -> Staff:
        sid = str(uuid.uuid4())
        s = Staff(id=sid, name=name, role=role, duty=duty)
        self.staff[sid] = s
        return s
    def remove_staff(self, staff_id: str):
        if staff_id in self.staff:
            del self.staff[staff_id]
    def list_staff(self) -> List[Staff]:
        return list(self.staff.values())
    def update_role(self, staff_id: str, role: str):
        if staff_id in self.staff:
            self.staff[staff_id].role = role
    def update_duty(self, staff_id: str, duty: str):
        if staff_id in self.staff:
            self.staff[staff_id].duty = duty
    def toggle_active(self, staff_id: str):
        if staff_id in self.staff:
            self.staff[staff_id].toggle_active()

# Payments
class PaymentProcessor:
    @singledispatchmethod
    def process(self, amount: float, **kwargs):
        raise NotImplementedError

class CashPayment(PaymentProcessor):
    @override
    @singledispatchmethod
    def process(self, amount: float, received: float = 0.0, **kwargs):
        if received < amount:
            raise ValueError("Нехватает наличных")
        return {"status": "ok", "method": "cash", "change": round(received - amount, 2)}

class CardPayment(PaymentProcessor):
    @override
    @singledispatchmethod
    def process(self, amount: float, card_number: str = "", cvv: str = "", **kwargs):
        if len(card_number) < 12:
            raise ValueError("Неверный номер карты")
        return {"status": "ok", "method": "card", "amount": amount}

# Promotions
@dataclass
class Promotion:
    id: str
    code: str
    discount_pct: float
    active: bool = True
    def apply(self, amount: float) -> float:
        if not self.active or self.discount_pct <= 0:
            return amount
        return round(amount * (1 - self.discount_pct / 100.0), 2)

@singleton
class PromotionManager:
    def __init__(self):
        self.promotions: Dict[str, Promotion] = {}
    def create(self, code: str, discount_pct: float) -> Promotion:
        pid = str(uuid.uuid4())
        p = Promotion(id=pid, code=code, discount_pct=discount_pct)
        self.promotions[pid] = p
        return p
    def find_by_code(self, code: str) -> Optional[Promotion]:
        for p in self.promotions.values():
            if p.code == code and p.active:
                return p
        return None

# Delivery
class DeliveryService:
    def __init__(self, name: str):
        self.name = name
    def create(self, order: Order, address: str) -> Dict:
        return {"delivery_id": str(uuid.uuid4()), "service": self.name, "status": "created", "address": address}

# Analytics
@singleton
class Analytics:
    def __init__(self):
        self.sales: List[float] = []
        self.reviews: List[int] = []
    def record_sale(self, amount: float):
        self.sales.append(amount)
    def record_review(self, rating: int):
        if 1 <= rating <= 5:
            self.reviews.append(rating)
    def sales_report(self):
        total = round(sum(self.sales), 2)
        avg = round(statistics.mean(self.sales), 2) if self.sales else 0.0
        return {"total": total, "average": avg, "count": len(self.sales)}
    def review_report(self):
        avg = round(statistics.mean(self.reviews), 2) if self.reviews else 0.0
        return {"average_rating": avg, "count": len(self.reviews)}

# Reporter
class Reporter:
    @staticmethod
    def simple_sales_text():
        rep = Analytics().sales_report()
        return f"Продажи: всего {rep['total']}₽, средний чек {rep['average']}₽, заказов {rep['count']}."

# GUI
class AppGUI:
    def __init__(self, menu: Menu, tables: Dict[str, Table]):
        self.menu = menu
        self.tables = tables
        self.root = tk.Tk()
        self.root.title("Ресторан — Полноценная система")
        self.root.geometry("980x650")
        self.build_ui()

    def build_ui(self):
        nb = ttk.Notebook(self.root)
        nb.pack(fill=tk.BOTH, expand=True)
        self.tab_menu = ttk.Frame(nb); nb.add(self.tab_menu, text="Меню")
        self.tab_tables = ttk.Frame(nb); nb.add(self.tab_tables, text="Столы & Бронирования")
        self.tab_staff = ttk.Frame(nb); nb.add(self.tab_staff, text="Персонал")
        self.tab_promos = ttk.Frame(nb); nb.add(self.tab_promos, text="Акции")
        self.tab_reports = ttk.Frame(nb); nb.add(self.tab_reports, text="Отчёты")
        self.build_menu_tab()
        self.build_tables_tab()
        self.build_staff_tab()
        self.build_promos_tab()
        self.build_reports_tab()

    # Menu
    def build_menu_tab(self):
        frm = ttk.Frame(self.tab_menu, padding=8); frm.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(frm); left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ttk.Label(left, text="Список блюд (Ctrl/Shift для множественного выбора)").pack()
        self.menu_listbox = tk.Listbox(left, selectmode=tk.EXTENDED); self.menu_listbox.pack(fill=tk.BOTH, expand=True)
        self.refresh_menu_list()
        right = ttk.Frame(frm); right.pack(side=tk.LEFT, fill=tk.Y)
        ttk.Button(right, text="Добавить блюдо", command=self.add_menu_item).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Создать комбо (выбрать 2)", command=self.create_combo).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Удалить выбранное", command=self.delete_menu_item).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Управление запасами", command=self.open_inventory_manager).pack(fill=tk.X, pady=6)
        ttk.Button(right, text="Добавить выбранное блюдо в заказ", command=self.add_selected_menu_to_table_from_menu_tab).pack(fill=tk.X, pady=6)

    def refresh_menu_list(self):
        self.menu_listbox.delete(0, tk.END)
        for m in self.menu.all():
            ingr = ", ".join([f"{k}:{v}" for k, v in m.ingredients.items()]) if m.ingredients else ""
            self.menu_listbox.insert(tk.END, f"{m.name} — {m.category} — {m.price}₽  [{ingr}]")

    def add_menu_item(self):
        name = simpledialog.askstring("Добавить блюдо", "Название:")
        if not name: return
        category = simpledialog.askstring("Категория", "Категория:")
        try:
            price = float(simpledialog.askstring("Цена", "Цена (число):"))
        except Exception:
            messagebox.showerror("Ошибка", "Неверная цена"); return
        ing_text = simpledialog.askstring("Ингредиенты", "Формат: 'ing1:qty,ing2:qty' (опционально):")
        ingredients = {}
        if ing_text:
            try:
                for part in ing_text.split(","):
                    if not part.strip(): continue
                    if ":" in part:
                        n, q = part.split(":")
                        ingredients[n.strip()] = float(q.strip())
                    else:
                        ingredients[part.strip()] = 1.0
            except Exception:
                messagebox.showwarning("Внимание", "Ошибка в разборе ингредиентов — пропускаем")
        item = MenuItem(id=str(uuid.uuid4()), name=name, category=category, price=price, ingredients=ingredients)
        self.menu.add_item(item); self.refresh_menu_list()

    def create_combo(self):
        sel = self.menu_listbox.curselection()
        if len(sel) != 2:
            messagebox.showinfo("Инфо", "Выберите ровно 2 блюда для комбо (Ctrl/Shift + клик)."); return
        items = [self.menu.all()[i] for i in sel]
        combo = items[0] + items[1]; self.menu.add_item(combo); self.refresh_menu_list()
        messagebox.showinfo("Ок", f"Создано комбо: {combo.name} — {combo.price}₽")

    def delete_menu_item(self):
        sel = self.menu_listbox.curselection()
        if not sel: return
        for i in reversed(sel):
            item = self.menu.all()[i]; self.menu.remove_item(item.id)
        self.refresh_menu_list()

    def add_selected_menu_to_table_from_menu_tab(self):
        sel = self.menu_listbox.curselection()
        if not sel:
            messagebox.showinfo("Инфо", "Выберите блюдо(а) в списке меню."); return
        table_id = simpledialog.askstring("Добавить в заказ", "Введите ID стола (например T1):")
        if not table_id: return
        table = self.tables.get(table_id)
        if not table:
            messagebox.showerror("Ошибка", f"Стол {table_id} не найден."); return
        if not table.order:
            if messagebox.askyesno("Создать заказ", f"У стола {table_id} нет заказа. Создать и добавить блюдо?"):
                table.seat()
            else:
                return
        inv = Inventory(); added = 0
        for i in sel:
            item = self.menu.all()[i]
            if not inv.can_make(item, qty=1):
                ok = messagebox.askyesno("Недостаточно ингредиентов", f"Для блюда '{item.name}' недостаточно ингредиентов. Добавить в заказ (списание будет при оплате)?")
                if not ok:
                    continue
            table.order += item; added += 1
        messagebox.showinfo("ОК", f"Добавлено {added} позиция(ий) в заказ стола {table_id}."); self.refresh_tables_list()

    # Tables
    def build_tables_tab(self):
        frm = ttk.Frame(self.tab_tables, padding=8); frm.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(frm); left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ttk.Label(left, text="Столы").pack()
        self.tables_listbox = tk.Listbox(left); self.tables_listbox.pack(fill=tk.BOTH, expand=True)
        self.refresh_tables_list()
        right = ttk.Frame(frm); right.pack(side=tk.LEFT, fill=tk.Y)
        ttk.Button(right, text="Посадить", command=self.seat_selected_table).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Добавить блюдо в заказ", command=self.add_item_to_selected_table).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Оплата (нал/карта)", command=self.checkout_selected_table).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Создать бронь", command=self.create_booking).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Показать брони", command=self.show_bookings).pack(fill=tk.X, pady=2)

    def refresh_tables_list(self):
        self.tables_listbox.delete(0, tk.END)
        for t in self.tables.values():
            status = "занят" if t.is_occupied() else ("зарезервирован" if t.reserved_for else "свободен")
            self.tables_listbox.insert(tk.END, f"{t.id} ({t.seats} мест) — {status}")

    def seat_selected_table(self):
        sel = self.tables_listbox.curselection()
        if not sel: messagebox.showinfo("Инфо", "Выберите стол"); return
        idx = sel[0]; table = list(self.tables.values())[idx]
        if table.is_occupied(): messagebox.showwarning("Ошибка", "Стол уже занят"); return
        name = simpledialog.askstring("Бронирование/имя", "Имя для брони (оставьте пустым):")
        table.seat(reservation_name=name); self.refresh_tables_list(); messagebox.showinfo("OK", f"Стол {table.id} — посажены гости")

    def add_item_to_selected_table(self):
        tsel = self.tables_listbox.curselection(); msel = self.menu_listbox.curselection()
        if not tsel or not msel: messagebox.showinfo("Инфо", "Выберите стол и блюдо"); return
        table = list(self.tables.values())[tsel[0]]
        if not table.order: messagebox.showerror("Ошибка", "Стол не занят"); return
        inv = Inventory(); item = self.menu.all()[msel[0]]
        if not inv.can_make(item, qty=1):
            if not messagebox.askyesno("Недостаточно ингредиентов", f"Для блюда '{item.name}' недостаточно ингредиентов. Добавить в заказ (списание при оплате)?"):
                return
        table.order += item; messagebox.showinfo("OK", f"Добавлено {item.name}")

    def checkout_selected_table(self):
        tsel = self.tables_listbox.curselection()
        if not tsel: messagebox.showinfo("Инфо", "Выберите стол"); return
        table = list(self.tables.values())[tsel[0]]
        if not table.order: messagebox.showerror("Ошибка", "Заказ пуст"); return
        order = table.order; inv = Inventory()
        if not inv.use_for_order(order):
            if not messagebox.askyesno("Кухня", "Недостаточно ингредиентов для полного заказа. Оплатить и не списывать недостающие?"):
                return
        total = order.total()
        method = simpledialog.askstring("Оплата", "Метод: 'cash' или 'card'")
        try:
            if method == "cash":
                received = float(simpledialog.askstring("Наличные", f"Сумма к оплате {total} — введи полученные:"))
                res = CashPayment().process(total, received=received)
            else:
                card = simpledialog.askstring("Карта", "Номер карты (строка):")
                res = CardPayment().process(total, card_number=card)
            order.paid = True; Analytics().record_sale(total); table.free(); self.refresh_tables_list()
            messagebox.showinfo("Оплата", f"Оплата успешна: {res}")
        except Exception as e:
            messagebox.showerror("Ошибка оплаты", str(e))

    def create_booking(self):
        name = simpledialog.askstring("Бронь", "Имя:")
        table_id = simpledialog.askstring("Бронь", "ID стола:")
        dt_text = simpledialog.askstring("Время", "Время (YYYY-MM-DD HH:MM):")
        guests_str = simpledialog.askstring("Гости", "Кол-во гостей:")
        if not (name and table_id and dt_text and guests_str):
            messagebox.showinfo("Инфо", "Отмена — не все данные"); return
        try:
            guests = int(guests_str)
        except Exception:
            messagebox.showerror("Ошибка", "Неверное число гостей"); return
        try:
            time = datetime.datetime.strptime(dt_text, "%Y-%m-%d %H:%M")
        except Exception:
            messagebox.showerror("Ошибка", "Неверный формат времени (ожидается YYYY-MM-DD HH:MM)"); return
        b = BookingManager().create_booking(name, table_id, time, guests)
        messagebox.showinfo("Бронь", f"Создана бронь {b.id} для {b.name}")

    def show_bookings(self):
        up = BookingManager().upcoming()
        if not up: messagebox.showinfo("Брони", "Нет предстоящих броней"); return
        lines = []
        for b in up:
            tstr = b.time.strftime("%Y-%m-%d %H:%M") if isinstance(b.time, datetime.datetime) else str(b.time)
            lines.append(f"{b.id}: {b.name} at {tstr} table {b.table_id} guests {b.guests}")
        txt = "\n".join(lines)
        messagebox.showinfo("Брони", txt)

    # Staff
    def build_staff_tab(self):
        frm = ttk.Frame(self.tab_staff, padding=8); frm.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(frm); left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ttk.Label(left, text="Персонал").pack()
        self.staff_listbox = tk.Listbox(left); self.staff_listbox.pack(fill=tk.BOTH, expand=True)
        right = ttk.Frame(frm); right.pack(side=tk.LEFT, fill=tk.Y)
        ttk.Button(right, text="Добавить сотрудника", command=self.add_staff_ui).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Удалить выбранного", command=self.delete_staff_ui).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Изменить роль", command=self.edit_staff_role_ui).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Изменить обязанность", command=self.edit_staff_duty_ui).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Переключить активность", command=self.toggle_staff_active_ui).pack(fill=tk.X, pady=2)
        self.refresh_staff_list()

    def refresh_staff_list(self):
        self.staff_listbox.delete(0, tk.END)
        for s in StaffManager().list_staff():
            self.staff_listbox.insert(tk.END, f"{s.name} — {s.role} — {s.duty} ({'active' if s.active else 'off'})")

    def add_staff_ui(self):
        name = simpledialog.askstring("Новый сотрудник", "Имя:")
        if not name: return
        role = simpledialog.askstring("Роль", "Роль:")
        if role is None: return
        duty = simpledialog.askstring("Обязанность", "Краткое описание обязанностей (опционально):") or ""
        StaffManager().add_staff(name, role, duty)
        self.refresh_staff_list()

    def delete_staff_ui(self):
        sel = self.staff_listbox.curselection()
        if not sel: return
        idx = sel[0]; staff = StaffManager().list_staff()[idx]
        if messagebox.askyesno("Подтвердить", f"Удалить сотрудника {staff.name}?"):
            StaffManager().remove_staff(staff.id); self.refresh_staff_list()

    def edit_staff_role_ui(self):
        sel = self.staff_listbox.curselection()
        if not sel: return
        idx = sel[0]; staff = StaffManager().list_staff()[idx]
        new_role = simpledialog.askstring("Изменить роль", f"Новая роль для {staff.name}:", initialvalue=staff.role)
        if new_role is None: return
        StaffManager().update_role(staff.id, new_role); self.refresh_staff_list()

    def edit_staff_duty_ui(self):
        sel = self.staff_listbox.curselection()
        if not sel: return
        idx = sel[0]; staff = StaffManager().list_staff()[idx]
        new_duty = simpledialog.askstring("Изменить обязанность", f"Новая обязанность для {staff.name}:", initialvalue=staff.duty)
        if new_duty is None: return
        StaffManager().update_duty(staff.id, new_duty); self.refresh_staff_list()

    def toggle_staff_active_ui(self):
        sel = self.staff_listbox.curselection()
        if not sel: return
        idx = sel[0]; staff = StaffManager().list_staff()[idx]
        StaffManager().toggle_active(staff.id); self.refresh_staff_list()

    # Promos
    def build_promos_tab(self):
        frm = ttk.Frame(self.tab_promos, padding=8); frm.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(frm); left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ttk.Label(left, text="Акции (создавай и применяй к заказу)").pack()
        self.promo_listbox = tk.Listbox(left); self.promo_listbox.pack(fill=tk.BOTH, expand=True)
        right = ttk.Frame(frm); right.pack(side=tk.LEFT, fill=tk.Y)
        ttk.Button(right, text="Создать акцию", command=self.add_promo).pack(fill=tk.X, pady=2)
        ttk.Button(right, text="Применить промо к таблице (код)", command=self.apply_promo_to_table).pack(fill=tk.X, pady=2)
        self.refresh_promos()

    def refresh_promos(self):
        self.promo_listbox.delete(0, tk.END)
        for p in PromotionManager().promotions.values():
            self.promo_listbox.insert(tk.END, f"{p.code} — {p.discount_pct}% — {'active' if p.active else 'off'}")

    def add_promo(self):
        code = simpledialog.askstring("Код акции", "Код:")
        if not code: return
        try:
            pct = float(simpledialog.askstring("Скидка", "Процент скидки:"))
        except Exception:
            messagebox.showerror("Ошибка", "Неверный процент"); return
        PromotionManager().create(code, pct); self.refresh_promos()

    def apply_promo_to_table(self):
        tsel = self.tables_listbox.curselection()
        if not tsel: messagebox.showinfo("Инфо", "Выберите стол"); return
        code = simpledialog.askstring("Код", "Код акции:")
        if not code: return
        promo = PromotionManager().find_by_code(code)
        if not promo: messagebox.showerror("Ошибка", "Промо не найдено"); return
        table = list(self.tables.values())[tsel[0]]
        if not table.order: messagebox.showerror("Ошибка", "Нет заказа у стола"); return
        total = table.order.total(); new_total = promo.apply(total)
        Analytics().record_sale(new_total); table.free(); self.refresh_tables_list()
        messagebox.showinfo("Акция", f"Скидка применена. Было {total}₽, стало {new_total}₽")

    # Reports
    def build_reports_tab(self):
        frm = ttk.Frame(self.tab_reports, padding=8); frm.pack(fill=tk.BOTH, expand=True)
        ttk.Button(frm, text="Показать продажи", command=self.show_sales_report).pack(fill=tk.X, pady=4)
        ttk.Button(frm, text="Показать отзывы (имитация)", command=self.show_reviews_report).pack(fill=tk.X, pady=4)
        ttk.Button(frm, text="Проверить запасы (низкие)", command=self.show_low_stock).pack(fill=tk.X, pady=4)

    def show_sales_report(self):
        text = Reporter.simple_sales_text(); messagebox.showinfo("Отчёт по продажам", text)

    def show_reviews_report(self):
        rep = Analytics().review_report(); text = f"Отзывы: ср. оценка {rep['average_rating']}, всего {rep['count']}"
        messagebox.showinfo("Отзывы", text)

    def show_low_stock(self):
        low = Inventory().low_items(); text = "\n".join(low) or "Все в порядке"; messagebox.showinfo("Низкие запасы", text)

    def open_inventory_manager(self):
        inv = Inventory(); win = tk.Toplevel(self.root); win.title("Управление запасами"); win.geometry("400x300")
        lb = tk.Listbox(win); lb.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        def refresh_lb():
            lb.delete(0, tk.END)
            for k, v in inv.stock.items():
                lb.insert(tk.END, f"{k}: {v}")
        def add_stock():
            name = simpledialog.askstring("Ингредиент", "Название ингредиента:")
            if not name: return
            try:
                qty = float(simpledialog.askstring("Кол-во", "Количество:"))
            except Exception:
                messagebox.showerror("Ошибка", "Неверное число"); return
            inv.add(name, qty); refresh_lb()
        def set_stock():
            name = simpledialog.askstring("Ингредиент", "Название ингредиента (существующее):")
            if not name: return
            try:
                qty = float(simpledialog.askstring("Установить кол-во", "Новое количество:"))
            except Exception:
                messagebox.showerror("Ошибка", "Неверное число"); return
            inv.set_qty(name, qty); refresh_lb()
        def remove_item():
            sel = lb.curselection()
            if not sel: return
            text = lb.get(sel[0]); name = text.split(":")[0].strip()
            if name in inv.stock: del inv.stock[name]
            refresh_lb()
        ttk.Button(win, text="Пополнить", command=add_stock).pack(fill=tk.X, padx=6)
        ttk.Button(win, text="Установить кол-во", command=set_stock).pack(fill=tk.X, padx=6)
        ttk.Button(win, text="Удалить", command=remove_item).pack(fill=tk.X, padx=6)
        refresh_lb()

    def run(self):
        self.root.mainloop()

# Demo setup
def demo_setup():
    menu = Menu()
    menu.add_item(MenuItem(id="M1", name="Маргарита", category="Пицца", price=450.0, ingredients={"dough":1, "cheese":0.2}))
    menu.add_item(MenuItem(id="M2", name="Цезарь", category="Салат", price=350.0, ingredients={"lettuce":0.2, "dressing":0.05}))
    menu.add_item(MenuItem(id="M3", name="Кола", category="Напитки", price=120.0, ingredients={}))
    inv = Inventory(); inv.add("dough", 10); inv.add("cheese", 5); inv.add("lettuce", 5); inv.add("dressing", 1)
    tables = {"T1": Table(id="T1", seats=4), "T2": Table(id="T2", seats=2), "T3": Table(id="T3", seats=6)}
    sm = StaffManager(); sm.add_staff("Иван", "Официант", "Обслуживание столов"); sm.add_staff("Ольга", "Повар", "Кухня")
    PromotionManager().create("SALE10", 10.0)
    return menu, tables

# Tests
def run_tests():
    m1 = MenuItem(id="t1", name="Бургер", category="Main", price=300.0, ingredients={"bun":1, "patty":1})
    m2 = MenuItem(id="t2", name="Картофель", category="Sides", price=150.0, ingredients={"potato":2})
    combo = m1 + m2
    assert "Бургер" in combo.name and "Картофель" in combo.name
    assert combo.price < m1.price + m2.price
    menu = Menu(); menu.add_item(m1); menu.add_item(m2); menu.add_item(combo); assert len(menu) == 3
    inv = Inventory(); inv.add("bun", 5); inv.add("patty", 5); inv.add("potato", 10)
    order = Order(); order += m1; order += m2; assert order.total() == round(300 + 150, 2)
    assert order.process_kitchen() is True
    assert inv.check("bun") <= 4.0
    table = Table(id="TT", seats=4); assert not bool(table); table.seat(); assert bool(table); table.free(); assert not bool(table)
    bm = BookingManager(); b = bm.create_booking("Клиент", "T1", datetime.datetime.now() + datetime.timedelta(hours=1), 3)
    assert b.name == "Клиент"; bm.cancel(b.id); assert b.id not in bm.bookings
    sm = StaffManager(); s = sm.add_staff("Петр", "Бармен", "Бар"); assert s.name == "Петр"; sm.remove_staff(s.id)
    pm = PromotionManager(); p = pm.create("TEST", 15.0); assert p.apply(100) == 85.0
    cash = CashPayment(); assert cash.process(100.0, received=100.0)["status"] == "ok"
    try: cash.process(100.0, received=50.0); raise AssertionError("Должно было упасть")
    except ValueError: pass
    card = CardPayment()
    try: card.process(10.0, card_number="1"); raise AssertionError("Короткая карта должна упасть")
    except ValueError: pass
    an = Analytics(); an.record_sale(200); an.record_review(5); sr = an.sales_report(); assert sr["count"] >= 1
    print("Все тесты пройдены.")

# Main
if __name__ == "__main__":
    run_tests()
    menu, tables = demo_setup()
    app = AppGUI(menu, tables)
    app.run()
