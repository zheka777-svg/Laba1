import sys
import os
import sqlite3
import json
import csv
import re
import datetime
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Any
import traceback

# Optional imports for analysis and GUI
try:
    import pandas as pd
except Exception:
    pd = None

try:
    import matplotlib.pyplot as plt
except Exception:
    plt = None

try:
    import networkx as nx
except Exception:
    nx = None

try:
    import tkinter as tk
    from tkinter import ttk, messagebox, simpledialog, filedialog
except Exception:
    tk = None


# ---------------------------- models (OO design) ----------------------------
@dataclass
class BaseModel:
    """BaseModel providing common methods for all models."""
    id: Optional[int] = None

    def to_dict(self) -> dict:
        """Convert model to a dictionary."""
        return asdict(self)


@dataclass
class Product(BaseModel):
    """Product model representing an item for sale."""
    name: str = ""
    price: float = 0.0
    sku: Optional[str] = None

    def __post_init__(self):
        # encapsulation: ensure price is non-negative
        if self.price < 0:
            raise ValueError('Price cannot be negative')

    def apply_discount(self, percent: float) -> None:
        """Apply a discount percentage to the product price."""
        if percent < 0 or percent > 100:
            raise ValueError('Discount percent must be between 0 and 100')
        self.price = round(self.price * (1 - percent / 100.0), 2)


@dataclass
class Person(BaseModel):
    """Person base class to demonstrate inheritance (Client inherits)."""
    name: str = ""
    email: str = ""
    phone: str = ""


@dataclass
class Client(Person):
    """Client model for customers."""
    address: str = ""
    city: str = ""

    def validate_contact(self) -> bool:
        """Validate email and phone via regex."""
        email_ok = re.match(r'^[\w\.-]+@[\w\.-]+\.\w{2,}$', self.email or '') is not None
        phone_ok = re.match(r'^\+?[0-9\-\s]{7,15}$', self.phone or '') is not None
        return email_ok and phone_ok


@dataclass
class Order(BaseModel):
    """Order containing products and linking to a client."""
    client_id: int = 0
    items: List[Dict[str, Any]] = field(default_factory=list)  # [{'product_id': int, 'qty': int, 'price': float}]
    created_at: str = field(default_factory=lambda: datetime.datetime.utcnow().isoformat())

    def total(self) -> float:
        """Compute total cost of the order."""
        return round(sum(i.get('qty', 0) * i.get('price', 0.0) for i in self.items), 2)

    def add_item(self, product_id: int, qty: int, price: float) -> None:
        """Add an item to the order."""
        if qty <= 0:
            raise ValueError('Quantity must be positive')
        self.items.append({'product_id': product_id, 'qty': qty, 'price': price})


# Demonstrate polymorphism
class Printable:
    def as_line(self) -> str:
        raise NotImplementedError

class ProductPrintable(Product, Printable):
    def as_line(self) -> str:
        return f"Product: {self.name} (SKU: {self.sku}) - {self.price:.2f}\n"

class ClientPrintable(Client, Printable):
    def as_line(self) -> str:
        return f"Client: {self.name} - {self.email} - {self.phone}\n"
# ---------------------------- db (SQLite) ----------------------------
class DB:
    """Simple DB wrapper around sqlite3; auto-creates tables."""

    def __init__(self, path='ecom.sqlite'):
        self.path = path
        self.conn = None
        try:
            self.conn = sqlite3.connect(self.path, check_same_thread=False)
            self._create_tables()
        except Exception as e:
            print(f"SQLite unavailable, falling back to JSON files. Error: {e}")
            self.conn = None
            os.makedirs('data_json', exist_ok=True)

    def _create_tables(self):
        sql_clients = """CREATE TABLE IF NOT EXISTS clients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT,
            phone TEXT,
            address TEXT,
            city TEXT
        );"""
        sql_products = """CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            price REAL,
            sku TEXT
        );"""
        sql_orders = """CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id INTEGER,
            items TEXT,
            created_at TEXT,
            FOREIGN KEY(client_id) REFERENCES clients(id)
        );"""
        cur = self.conn.cursor()
        cur.executescript(sql_clients + sql_products + sql_orders)
        self.conn.commit()

    # --- Clients ---
    def add_client(self, client: Client) -> int:
        """Insert client and return id."""
        try:
            if self.conn:
                cur = self.conn.cursor()
                cur.execute(
                    "INSERT INTO clients (name,email,phone,address,city) VALUES (?,?,?,?,?)",
                    (client.name, client.email, client.phone, client.address, client.city)
                )
                self.conn.commit()
                return cur.lastrowid
            else:
                path = os.path.join('data_json', 'clients.json')
                clients = []
                if os.path.exists(path):
                    with open(path, 'r', encoding='utf-8') as f:
                        clients = json.load(f)
                next_id = max([c['id'] for c in clients], default=0) + 1
                d = client.to_dict()
                d['id'] = next_id
                clients.append(d)
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(clients, f, ensure_ascii=False, indent=2)
                return next_id
        except Exception as e:
            print('Error add_client', e)
            raise

    def get_client(self, client_id: int) -> Optional[Client]:
        try:
            if self.conn:
                cur = self.conn.cursor()
                cur.execute('SELECT id,name,email,phone,address,city FROM clients WHERE id=?', (client_id,))
                row = cur.fetchone()
                if row:
                    return Client(id=row[0], name=row[1], email=row[2], phone=row[3], address=row[4], city=row[5])
                return None
            else:
                path = os.path.join('data_json', 'clients.json')
                if not os.path.exists(path):
                    return None
                with open(path, 'r', encoding='utf-8') as f:
                    clients = json.load(f)
                for c in clients:
                    if c['id'] == client_id:
                        return Client(**c)
                return None
        except Exception as e:
            print('Error get_client', e)
            raise

    def list_clients(self) -> List[Client]:
        try:
            if self.conn:
                cur = self.conn.cursor()
                cur.execute('SELECT id,name,email,phone,address,city FROM clients')
                rows = cur.fetchall()
                return [Client(id=r[0], name=r[1], email=r[2], phone=r[3], address=r[4], city=r[5]) for r in rows]
            else:
                path = os.path.join('data_json', 'clients.json')
                if not os.path.exists(path):
                    return []
                with open(path, 'r', encoding='utf-8') as f:
                    clients = json.load(f)
                return [Client(**c) for c in clients]
        except Exception as e:
            print('Error list_clients', e)
            raise

    # --- Products ---
    def add_product(self, product: Product) -> int:
        try:
            if self.conn:
                cur = self.conn.cursor()
                cur.execute(
                    'INSERT INTO products (name,price,sku) VALUES (?,?,?)',
                    (product.name, product.price, product.sku)
                )
                self.conn.commit()
                return cur.lastrowid
            else:
                path = os.path.join('data_json', 'products.json')
                products = []
                if os.path.exists(path):
                    with open(path, 'r', encoding='utf-8') as f:
                        products = json.load(f)
                next_id = max([p['id'] for p in products], default=0) + 1
                d = product.to_dict()
                d['id'] = next_id
                products.append(d)
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(products, f, ensure_ascii=False, indent=2)
                return next_id
        except Exception as e:
            print('Error add_product', e)
            raise

    def get_product(self, product_id: int) -> Optional[Product]:
        try:
            if self.conn:
                cur = self.conn.cursor()
                cur.execute('SELECT id,name,price,sku FROM products WHERE id=?', (product_id,))
                row = cur.fetchone()
                if row:
                    return Product(id=row[0], name=row[1], price=row[2], sku=row[3])
                return None
            else:
                path = os.path.join('data_json', 'products.json')
                if not os.path.exists(path):
                    return None
                with open(path, 'r', encoding='utf-8') as f:
                    products = json.load(f)
                for p in products:
                    if p['id'] == product_id:
                        return Product(**p)
                return None
        except Exception as e:
            print('Error get_product', e)
            raise

    def list_products(self) -> List[Product]:
        try:
            if self.conn:
                cur = self.conn.cursor()
                cur.execute('SELECT id,name,price,sku FROM products')
                rows = cur.fetchall()
                return [Product(id=r[0], name=r[1], price=r[2], sku=r[3]) for r in rows]
            else:
                path = os.path.join('data_json', 'products.json')
                if not os.path.exists(path):
                    return []
                with open(path, 'r', encoding='utf-8') as f:
                    products = json.load(f)
                return [Product(**p) for p in products]
        except Exception as e:
            print('Error list_products', e)
            raise

    # --- Orders ---
    def add_order(self, order: Order) -> int:
        try:
            if self.conn:
                cur = self.conn.cursor()
                items_json = json.dumps(order.items, ensure_ascii=False)
                cur.execute(
                    'INSERT INTO orders (client_id,items,created_at) VALUES (?,?,?)',
                    (order.client_id, items_json, order.created_at)
                )
                self.conn.commit()
                return cur.lastrowid
            else:
                path = os.path.join('data_json', 'orders.json')
                orders = []
                if os.path.exists(path):
                    with open(path, 'r', encoding='utf-8') as f:
                        orders = json.load(f)
                next_id = max([o['id'] for o in orders], default=0) + 1
                d = order.to_dict()
                d['id'] = next_id
                orders.append(d)
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(orders, f, ensure_ascii=False, indent=2)
                return next_id
        except Exception as e:
            print('Error add_order', e)
            raise

    def get_order(self, order_id: int) -> Optional[Order]:
        try:
            if self.conn:
                cur = self.conn.cursor()
                cur.execute('SELECT id,client_id,items,created_at FROM orders WHERE id=?', (order_id,))
                row = cur.fetchone()
                if row:
                    items = json.loads(row[2])
                    return Order(id=row[0], client_id=row[1], items=items, created_at=row[3])
                return None
            else:
                path = os.path.join('data_json', 'orders.json')
                if not os.path.exists(path):
                    return None
                with open(path, 'r', encoding='utf-8') as f:
                    orders = json.load(f)
                for o in orders:
                    if o['id'] == order_id:
                        return Order(**o)
                return None
        except Exception as e:
            print('Error get_order', e)
            raise

    def list_orders(self) -> List[Order]:
        try:
            if self.conn:
                cur = self.conn.cursor()
                cur.execute('SELECT id,client_id,items,created_at FROM orders')
                rows = cur.fetchall()
                orders = []
                for r in rows:
                    items = json.loads(r[2])
                    orders.append(Order(id=r[0], client_id=r[1], items=items, created_at=r[3]))
                return orders
            else:
                path = os.path.join('data_json', 'orders.json')
                if not os.path.exists(path):
                    return []
                with open(path, 'r', encoding='utf-8') as f:
                    orders = json.load(f)
                return [Order(**o) for o in orders]
        except Exception as e:
            print('Error list_orders', e)
            raise
# ---------------------------- analysis ----------------------------
class Analysis:
    """Analysis and visualization functions using pandas/matplotlib/networkx when available."""
    def __init__(self, db: DB):
        self.db = db

    def top_clients_by_orders(self, top_n=5):
        """Return top N clients by number of orders as a list of (client, count)."""
        orders = self.db.list_orders()
        counts = {}
        for o in orders:
            counts[o.client_id] = counts.get(o.client_id, 0) + 1
        sorted_clients = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:top_n]
        result = []
        for cid, cnt in sorted_clients:
            client = self.db.get_client(cid)
            if client:
                result.append((client, cnt))
        return result

    def orders_over_time(self):
        """Return a pandas Series (date -> number of orders) if pandas available, else a dict."""
        orders = self.db.list_orders()
        dates = [o.created_at.split('T')[0] for o in orders]
        if pd is None:
            counts = {}
            for d in dates:
                counts[d] = counts.get(d, 0) + 1
            return counts
        df = pd.DataFrame({'date': pd.to_datetime(dates)})
        series = df['date'].dt.date.value_counts().sort_index()
        return series

    def client_network(self):
        """Build a graph of clients connected by common purchased products or same city."""
        if nx is None:
            raise ImportError('networkx is required for client_network')
        orders = self.db.list_orders()
        client_products = {}
        client_city = {}
        for o in orders:
            client_products.setdefault(o.client_id, set()).update([i['product_id'] for i in o.items])
            c = self.db.get_client(o.client_id)
            if c:
                client_city[o.client_id] = c.city or ''
        G = nx.Graph()
        for cid in client_products.keys():
            G.add_node(cid)
        # connect by common product or same city
        for a in client_products:
            for b in client_products:
                if a >= b:
                    continue
                if client_products[a] & client_products[b]:
                    G.add_edge(a, b, relation='common_product')
                elif client_city.get(a) and client_city.get(a) == client_city.get(b):
                    G.add_edge(a, b, relation='same_city')
        return G

    def plot_orders_over_time(self):
        """Plot number of orders over time if matplotlib/pandas available."""
        series = self.orders_over_time()
        if plt is None:
            raise ImportError('matplotlib is required for plotting')
        if pd is not None and hasattr(series, 'plot'):
            series.plot(title='Orders over time')
            plt.xlabel('Date')
            plt.ylabel('Orders')
            plt.tight_layout()
            plt.show()
        else:
            dates = sorted(series.keys())
            counts = [series[d] for d in dates]
            plt.plot(dates, counts)
            plt.xticks(rotation=45)
            plt.tight_layout()
            plt.show()

# ---------------------------- utilities ----------------------------
def quicksort_orders(orders: List[Order], key_func=lambda o: o.created_at):
    """Custom quicksort implementation to sort orders by key_func (demonstrates recursion)."""
    if len(orders) <= 1:
        return orders[:]
    pivot = orders[len(orders) // 2]
    pivot_key = key_func(pivot)
    left = [o for o in orders if key_func(o) < pivot_key]
    middle = [o for o in orders if key_func(o) == pivot_key]
    right = [o for o in orders if key_func(o) > pivot_key]
    return quicksort_orders(left, key_func) + middle + quicksort_orders(right, key_func)

# ---------------------------- GUI (tkinter) ----------------------------
if tk is not None:
    class App:
        """Tkinter GUI for basic management. Minimal but functional."""
        def __init__(self, root, db: DB, analysis: Analysis):
            self.root = root
            self.db = db
            self.analysis = analysis
            root.title('E-Commerce Manager - Single File')
            root.geometry('900x600')

            self.tab_control = ttk.Notebook(root)
            self.tab_clients = ttk.Frame(self.tab_control)
            self.tab_products = ttk.Frame(self.tab_control)
            self.tab_orders = ttk.Frame(self.tab_control)
            self.tab_analysis = ttk.Frame(self.tab_control)

            self.tab_control.add(self.tab_clients, text='Clients')
            self.tab_control.add(self.tab_products, text='Products')
            self.tab_control.add(self.tab_orders, text='Orders')
            self.tab_control.add(self.tab_analysis, text='Analysis')
            self.tab_control.pack(expand=1, fill='both')

            self._build_clients_tab()
            self._build_products_tab()
            self._build_orders_tab()
            self._build_analysis_tab()

        # Clients tab
        def _build_clients_tab(self):
            frm = self.tab_clients
            lbl = ttk.Label(frm, text='Add Client')
            lbl.pack(pady=5)
            form = ttk.Frame(frm)
            form.pack(pady=5)
            self.c_name = tk.StringVar()
            self.c_email = tk.StringVar()
            self.c_phone = tk.StringVar()
            self.c_address = tk.StringVar()
            self.c_city = tk.StringVar()

            ttk.Label(form, text='Name').grid(row=0, column=0)
            ttk.Entry(form, textvariable=self.c_name).grid(row=0, column=1)
            ttk.Label(form, text='Email').grid(row=1, column=0)
            ttk.Entry(form, textvariable=self.c_email).grid(row=1, column=1)
            ttk.Label(form, text='Phone').grid(row=2, column=0)
            ttk.Entry(form, textvariable=self.c_phone).grid(row=2, column=1)
            ttk.Label(form, text='Address').grid(row=3, column=0)
            ttk.Entry(form, textvariable=self.c_address).grid(row=3, column=1)
            ttk.Label(form, text='City').grid(row=4, column=0)
            ttk.Entry(form, textvariable=self.c_city).grid(row=4, column=1)

            ttk.Button(form, text='Add Client', command=self.add_client).grid(row=5, column=0, columnspan=2, pady=5)

            ttk.Button(frm, text='Refresh List', command=self.refresh_clients).pack(pady=5)
            self.clients_listbox = tk.Text(frm, height=10)
            self.clients_listbox.pack(fill='both', expand=True, padx=5, pady=5)
            self.refresh_clients()

        def add_client(self):
            try:
                c = Client(name=self.c_name.get(), email=self.c_email.get(), phone=self.c_phone.get(),
                           address=self.c_address.get(), city=self.c_city.get())
                if not c.validate_contact():
                    messagebox.showwarning('Validation', 'Email or phone invalid (basic check)')
                cid = self.db.add_client(c)
                messagebox.showinfo('Success', f'Client added with id {cid}')
                self.refresh_clients()
            except Exception as e:
                messagebox.showerror('Error', str(e))

        def refresh_clients(self):
            try:
                clients = self.db.list_clients()
                self.clients_listbox.delete('1.0', tk.END)
                for c in clients:
                    self.clients_listbox.insert(tk.END, f"{c.id}: {c.name} | {c.email} | {c.phone} | {c.city}\n")
            except Exception as e:
                messagebox.showerror('Error', str(e))

        # Products tab
        def _build_products_tab(self):
            frm = self.tab_products
            lbl = ttk.Label(frm, text='Add Product')
            lbl.pack(pady=5)
            form = ttk.Frame(frm)
            form.pack(pady=5)
            self.p_name = tk.StringVar()
            self.p_price = tk.StringVar()
            self.p_sku = tk.StringVar()

            ttk.Label(form, text='Name').grid(row=0, column=0)
            ttk.Entry(form, textvariable=self.p_name).grid(row=0, column=1)
            ttk.Label(form, text='Price').grid(row=1, column=0)
            ttk.Entry(form, textvariable=self.p_price).grid(row=1, column=1)
            ttk.Label(form, text='SKU').grid(row=2, column=0)
            ttk.Entry(form, textvariable=self.p_sku).grid(row=2, column=1)

            ttk.Button(form, text='Add Product', command=self.add_product).grid(row=3, column=0, columnspan=2, pady=5)
            ttk.Button(frm, text='Refresh List', command=self.refresh_products).pack(pady=5)
            self.products_listbox = tk.Text(frm, height=10)
            self.products_listbox.pack(fill='both', expand=True, padx=5, pady=5)
            self.refresh_products()

        def add_product(self):
            try:
                price = float(self.p_price.get())
                p = Product(name=self.p_name.get(), price=price, sku=self.p_sku.get())
                pid = self.db.add_product(p)
                messagebox.showinfo('Success', f'Product added with id {pid}')
                self.refresh_products()
            except Exception as e:
                messagebox.showerror('Error', str(e))

        def refresh_products(self):
            try:
                products = self.db.list_products()
                self.products_listbox.delete('1.0', tk.END)
                for p in products:
                    self.products_listbox.insert(tk.END, f"{p.id}: {p.name} | {p.price:.2f} | {p.sku}\n")
            except Exception as e:
                messagebox.showerror('Error', str(e))

        # Orders tab
        def _build_orders_tab(self):
            frm = self.tab_orders
            ttk.Button(frm, text='Create Order', command=self.gui_create_order).pack(pady=5)
            ttk.Button(frm, text='Refresh Orders', command=self.refresh_orders).pack(pady=5)
            self.orders_listbox = tk.Text(frm, height=20)
            self.orders_listbox.pack(fill='both', expand=True, padx=5, pady=5)
            self.refresh_orders()

        def gui_create_order(self):
            try:
                cid = simpledialog.askinteger('Client ID', 'Enter client id:')
                if cid is None:
                    return
                client = self.db.get_client(cid)
                if not client:
                    messagebox.showerror('Error', 'Client not found')
                    return
                order = Order(client_id=cid)
                while True:
                    pid = simpledialog.askinteger('Product ID', 'Enter product id (Cancel to finish):')
                    if pid is None:
                        break
                    product = self.db.get_product(pid)
                    if not product:
                        messagebox.showerror('Error', f'Product {pid} not found')
                        continue
                    qty = simpledialog.askinteger('Quantity', 'Enter quantity:', initialvalue=1)
                    if qty is None:
                        continue
                    order.add_item(pid, qty, product.price)
                if not order.items:
                    messagebox.showwarning('No items', 'Order has no items and will not be saved')
                    return
                oid = self.db.add_order(order)
                messagebox.showinfo('Order created', f'Order {oid} created, total {order.total():.2f}')
                self.refresh_orders()
            except Exception as e:
                messagebox.showerror('Error', str(e))

        def refresh_orders(self):
            try:
                orders = self.db.list_orders()
                self.orders_listbox.delete('1.0', tk.END)
                for o in orders:
                    self.orders_listbox.insert(tk.END, f"{o.id}: Client {o.client_id} | Items {len(o.items)} | Total {o.total():.2f} | {o.created_at}\n")
            except Exception as e:
                messagebox.showerror('Error', str(e))

        # Analysis tab
        def _build_analysis_tab(self):
            frm = self.tab_analysis
            ttk.Button(frm, text='Top 5 Clients by Orders', command=self.show_top_clients).pack(pady=5)
            ttk.Button(frm, text='Plot Orders Over Time', command=self.plot_orders).pack(pady=5)
            ttk.Button(frm, text='Show Client Network (print edges)', command=self.show_client_network).pack(pady=5)
            self.analysis_text = tk.Text(frm, height=20)
            self.analysis_text.pack(fill='both', expand=True, padx=5, pady=5)

        def show_top_clients(self):
            try:
                top = self.analysis.top_clients_by_orders(5)
                self.analysis_text.delete('1.0', tk.END)
                for c, cnt in top:
                    self.analysis_text.insert(tk.END, f"{c.id}: {c.name} - {cnt} orders\n")
            except Exception as e:
                messagebox.showerror('Error', str(e))

        def plot_orders(self):
            try:
                self.analysis.plot_orders_over_time()
            except Exception as e:
                messagebox.showerror('Error', str(e))

        def show_client_network(self):
            try:
                G = self.analysis.client_network()
                s = f"Nodes: {G.number_of_nodes()} Edges: {G.number_of_edges()}\n"
                for a, b, d in G.edges(data=True):
                    s += f"{a} - {b}: {d}\n"
                self.analysis_text.delete('1.0', tk.END)
                self.analysis_text.insert(tk.END, s)
            except Exception as e:
                messagebox.showerror('Error', str(e))

# ---------------------------- unit tests ----------------------------
import unittest

class TestModels(unittest.TestCase):
    def test_product_discount_and_validation(self):
        p = Product(name='T', price=100.0, sku='S1')
        p.apply_discount(10)
        self.assertAlmostEqual(p.price, 90.0)
        with self.assertRaises(ValueError):
            p.apply_discount(-5)
        with self.assertRaises(ValueError):
            Product(name='Bad', price=-5)

    def test_client_validation(self):
        good = Client(name='Alice', email='alice@example.com', phone='+123456789', address='A', city='C')
        self.assertTrue(good.validate_contact())
        bad = Client(name='B', email='bademail', phone='123', address='A', city='C')
        self.assertFalse(bad.validate_contact())

    def test_order_total_and_items(self):
        o = Order(client_id=1)
        o.add_item(1, 2, 10.0)
        o.add_item(2, 1, 5.5)
        self.assertAlmostEqual(o.total(), 25.5)
        with self.assertRaises(ValueError):
            o.add_item(1, 0, 10.0)

class TestDBAndAnalysis(unittest.TestCase):
    def setUp(self):
        # use a temporary sqlite file in memory (via DB wrapper)
        self.db = DB(':memory:')
        # add sample data
        self.c1 = Client(name='A', email='a@example.com', phone='+100000000', city='City1')
        self.c1.id = self.db.add_client(self.c1)
        self.c2 = Client(name='B', email='b@example.com', phone='+200000000', city='City1')
        self.c2.id = self.db.add_client(self.c2)
        self.p1 = Product(name='P1', price=10.0)
        self.p1.id = self.db.add_product(self.p1)
        self.p2 = Product(name='P2', price=20.0)
        self.p2.id = self.db.add_product(self.p2)

        o1 = Order(client_id=self.c1.id)
        o1.add_item(self.p1.id, 1, self.p1.price)
        o1.created_at = '2025-09-20T00:00:00'
        self.o1id = self.db.add_order(o1)

        o2 = Order(client_id=self.c2.id)
        o2.add_item(self.p2.id, 2, self.p2.price)
        o2.created_at = '2025-09-21T00:00:00'
        self.o2id = self.db.add_order(o2)

        o3 = Order(client_id=self.c1.id)
        o3.add_item(self.p2.id, 1, self.p2.price)
        o3.created_at = '2025-09-22T00:00:00'
        self.o3id = self.db.add_order(o3)

        self.analysis = Analysis(self.db)

    def test_top_clients(self):
        top = self.analysis.top_clients_by_orders(2)
        self.assertEqual(len(top), 2)
        self.assertEqual(top[0][0].id, self.c1.id)
        self.assertEqual(top[0][1], 2)

    def test_orders_over_time(self):
        series = self.analysis.orders_over_time()
        if pd is None:
            self.assertIsInstance(series, dict)
            self.assertTrue(series.get('2025-09-20') >= 1)
        else:
            self.assertTrue(len(series) >= 2)

    def test_client_network(self):
        if nx is None:
            with self.assertRaises(ImportError):
                self.analysis.client_network()
        else:
            G = self.analysis.client_network()
            self.assertTrue(G.number_of_nodes() >= 2)

class TestUtilities(unittest.TestCase):
    def test_quicksort_orders(self):
        o1 = Order(client_id=1); o1.created_at = '2025-09-20T00:00:00'
        o2 = Order(client_id=1); o2.created_at = '2025-09-22T00:00:00'
        o3 = Order(client_id=1); o3.created_at = '2025-09-21T00:00:00'
        arr = [o1, o2, o3]
        sorted_arr = quicksort_orders(arr, key_func=lambda o: o.created_at)
        self.assertEqual([o.created_at for o in sorted_arr], sorted([o.created_at for o in arr]))

# ---------------------------- main / helpers ----------------------------
def create_sample_data(db):
    try:
        if not db.list_clients():
            db.add_client(Client(name='Ivan Petrov', email='ivan@example.com', phone='+79110001122', address='Lenina 1', city='Moscow'))
            db.add_client(Client(name='Anna Ivanova', email='anna@example.com', phone='+79110001123', address='Pushkina 2', city='Moscow'))
        if not db.list_products():
            db.add_product(Product(name='Keyboard', price=49.99, sku='KBD-001'))
            db.add_product(Product(name='Mouse', price=19.99, sku='MSE-001'))
        if not db.list_orders():
            p = db.list_products()[0]
            c = db.list_clients()[0]
            o = Order(client_id=c.id)
            o.add_item(p.id, 1, p.price)
            db.add_order(o)
    except Exception as e:
        print('Error creating sample data', e)

def run_tests():
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result

def main():
    db = DB('ecom.sqlite')
    create_sample_data(db)
    analysis = Analysis(db)
    if len(sys.argv) > 1 and sys.argv[1] == 'test':
        run_tests()
        return
    if tk is None:
        print('Tkinter not available in this environment. Run tests with: python ecom_app_single_file.py test')
        return
    root = tk.Tk()
    app = App(root, db, analysis)
    root.mainloop()

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'test':
        run_tests()
    else:
        main()
