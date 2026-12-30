"""SQLite store: customers, orders, tickets, escalations. Seeded demo data only."""
import sqlite3, os
from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers(id TEXT PRIMARY KEY, name TEXT, phone TEXT, city TEXT);
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, customer_id TEXT, item TEXT, amount REAL, status TEXT, address TEXT);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, kind TEXT, detail TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS escalations(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, reason TEXT, transcript TEXT);
"""

SEED_CUSTOMERS = [
    ("CUST-1", "Aarav Sharma", "9876500001", "Bengaluru"),
    ("CUST-2", "Priya Nair", "9876500002", "Bengaluru"),
    ("CUST-3", "Rohan Gupta", "9876500003", "Mumbai"),
    ("CUST-4", "Sana Khan", "9876500004", "Delhi"),
    ("CUST-5", "Vikram Reddy", "9876500005", "Hyderabad"),
]
SEED_ORDERS = [
    ("ORD-1001", "CUST-1", "Wireless Headphones", 2499, "out_for_delivery", "HSR Layout, Bengaluru"),
    ("ORD-1002", "CUST-2", "Running Shoes", 3499, "shipped", "Electronic City, Bengaluru"),
    ("ORD-1003", "CUST-3", "Smart TV 43 inch", 21999, "delivered", "Andheri, Mumbai"),
    ("ORD-1004", "CUST-4", "Mixer Grinder", 4999, "processing", "Lajpat Nagar, Delhi"),
    ("ORD-1005", "CUST-5", "Laptop Stand", 1299, "delivered", "Hitech City, Hyderabad"),
    ("ORD-1006", "CUST-1", "Bluetooth Speaker", 1999, "shipped", "HSR Layout, Bengaluru"),
    ("ORD-1007", "CUST-2", "Washing Machine", 18999, "out_for_delivery", "Electronic City, Bengaluru"),
    ("ORD-1008", "CUST-4", "Kurta Set", 1799, "delivered", "Lajpat Nagar, Delhi"),
]

def connect(path=DB_PATH):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn

def init_db(path=DB_PATH):
    conn = connect(path)
    conn.executescript(SCHEMA)
    conn.executemany("INSERT OR REPLACE INTO customers VALUES (?,?,?,?)", SEED_CUSTOMERS)
    conn.executemany("INSERT OR REPLACE INTO orders VALUES (?,?,?,?,?,?)", SEED_ORDERS)
    conn.commit(); conn.close()

def lookup_order(order_id, path=DB_PATH):
    conn = connect(path)
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

def update_address(order_id, new_address, path=DB_PATH):
    conn = connect(path)
    cur = conn.execute("UPDATE orders SET address=? WHERE id=?", (new_address, order_id))
    conn.commit(); conn.close()
    return cur.rowcount == 1

def create_ticket(order_id, kind, detail, path=DB_PATH):
    conn = connect(path)
    cur = conn.execute("INSERT INTO tickets(order_id, kind, detail, status) VALUES (?,?,?,'open')", (order_id, kind, detail))
    conn.commit(); tid = cur.lastrowid; conn.close()
    return tid

def log_escalation(session_id, reason, transcript, path=DB_PATH):
    conn = connect(path)
    conn.executescript(SCHEMA)
    conn.execute("INSERT INTO escalations(session_id, reason, transcript) VALUES (?,?,?)", (session_id, reason, transcript))
    conn.commit(); conn.close()
