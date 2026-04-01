from flask import Flask, render_template, request, redirect, session, url_for
import sqlite3
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = "supersecretkey"

DB = "pharmacy.db"

# ---------------------- DATABASE SETUP ----------------------
def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()

    # USERS TABLE
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password TEXT,
        role TEXT
    )''')

    # DEFAULT ADMIN
    c.execute("SELECT * FROM users WHERE email=?", ("admin@pharmacy.com",))
    if not c.fetchone():
        c.execute("INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)",
                  ("Admin", "admin@pharmacy.com",
                   generate_password_hash("admin123"), "admin"))

    # SUPPLIERS TABLE
    c.execute('''CREATE TABLE IF NOT EXISTS suppliers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        contact TEXT,
        email TEXT
    )''')

    # STOCK TABLE
    c.execute('''CREATE TABLE IF NOT EXISTS stock (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        supplier_id INTEGER,
        quantity INTEGER,
        reorder_level INTEGER DEFAULT 5,
        buy_price REAL,
        sell_price REAL,
        expiry_date TEXT,
        FOREIGN KEY (supplier_id) REFERENCES suppliers(id)
    )''')

    # SALES TABLE
    c.execute('''CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        stock_id INTEGER,
        quantity INTEGER,
        date TEXT,
        cashier_id INTEGER,
        FOREIGN KEY (stock_id) REFERENCES stock(id)
    )''')

    # REORDERS TABLE
    c.execute('''CREATE TABLE IF NOT EXISTS reorders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        stock_id INTEGER,
        quantity INTEGER,
        status TEXT DEFAULT 'Pending',
        date TEXT,
        FOREIGN KEY (stock_id) REFERENCES stock(id)
    )''')

    conn.commit()
    conn.close()

init_db()

# ---------------------- AUTHENTICATION ----------------------
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = sqlite3.connect(DB)
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE email=?", (email,))
        user = c.fetchone()
        conn.close()

        if user and check_password_hash(user[3], password):
            session["user_id"] = user[0]
            session["role"] = user[4]
            session["user_name"] = user[1]

            if user[4] == "admin":
                return redirect(url_for("admin_dashboard"))
            return redirect(url_for("admin_dashboard")) # Default fallback

        return render_template("login.html", error="Invalid email or password")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = generate_password_hash(request.form["password"])
        role = request.form["role"]
        try:
            conn = sqlite3.connect(DB)
            c = conn.cursor()
            c.execute("INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)",
                      (name, email, password, role))
            conn.commit()
            conn.close()
            return redirect("/")
        except:
            return render_template("register.html", error="Email already exists")
    return render_template("register.html")

# ---------------------- UTILS & DASHBOARDS ----------------------
def get_counters():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")

    c.execute("SELECT COUNT(*) FROM sales WHERE date=?", (today,))
    sales_today = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM stock WHERE quantity <= reorder_level")
    low_stock = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM suppliers")
    suppliers_count = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM stock WHERE expiry_date <= ?", (today,))
    expired = c.fetchone()[0]

    conn.close()
    return [sales_today, low_stock, suppliers_count, expired]

@app.route("/admin_dashboard")
def admin_dashboard():
    if not session.get("user_id"): return redirect("/")
    return render_template("admin_dashboard.html", counters=get_counters())

# ---------------------- SUPPLIER MANAGEMENT ----------------------
@app.route('/suppliers')
def suppliers():
    if not session.get("user_id"): return redirect('/')
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT * FROM suppliers")
    all_suppliers = c.fetchall()
    conn.close()
    return render_template('suppliers.html', suppliers=all_suppliers)

@app.route("/add_supplier", methods=["GET", "POST"])
def add_supplier():
    if not session.get("user_id"): return redirect('/')
    if request.method == "POST":
        conn = sqlite3.connect(DB)
        c = conn.cursor()
        c.execute("INSERT INTO suppliers (name, contact, email) VALUES (?, ?, ?)", 
                  (request.form["name"], request.form["contact"], request.form["email"]))
        conn.commit()
        conn.close()
        return redirect(url_for("suppliers"))
    return render_template("add_supplier.html")

@app.route("/edit_supplier/<int:id>", methods=["GET", "POST"])
def edit_supplier(id):
    if not session.get("user_id"): return redirect('/')
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    if request.method == "POST":
        c.execute("UPDATE suppliers SET name=?, contact=?, email=? WHERE id=?", 
                  (request.form["name"], request.form["contact"], request.form["email"], id))
        conn.commit()
        conn.close()
        return redirect(url_for("suppliers"))
    c.execute("SELECT * FROM suppliers WHERE id=?", (id,))
    supplier = c.fetchone()
    conn.close()
    return render_template("edit_supplier.html", supplier=supplier)

@app.route("/delete_supplier/<int:id>")
def delete_supplier(id):
    if not session.get("user_id"): return redirect('/')
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("DELETE FROM suppliers WHERE id=?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for("suppliers"))

# ---------------------- STOCK & REORDERS (FIXED) ----------------------
@app.route("/manage_stock")
def manage_stock():
    if not session.get("user_id"): return redirect('/')
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''SELECT stock.*, suppliers.name FROM stock 
                 LEFT JOIN suppliers ON stock.supplier_id = suppliers.id''')
    items = c.fetchall()
    conn.close()
    return render_template("manage_stock.html", items=items)

@app.route("/add_stock", methods=["GET", "POST"])
def add_stock():
    if not session.get("user_id"): return redirect('/')
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    if request.method == "POST":
        c.execute('''INSERT INTO stock (name, supplier_id, quantity, reorder_level, buy_price, sell_price, expiry_date) 
                     VALUES (?,?,?,?,?,?,?)''',
                  (request.form["name"], request.form["supplier_id"], request.form["quantity"], 
                   request.form["reorder_level"], request.form["buy_price"], request.form["sell_price"], request.form["expiry_date"]))
        conn.commit()
        conn.close()
        return redirect(url_for("manage_stock"))
    c.execute("SELECT id, name FROM suppliers")
    suppliers_list = c.fetchall()
    conn.close()
    return render_template("add_stock.html", suppliers=suppliers_list)

@app.route("/edit_stock/<int:id>", methods=["GET", "POST"])
def edit_stock(id):
    if not session.get("user_id"): return redirect('/')
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    if request.method == "POST":
        c.execute('''UPDATE stock SET name=?, quantity=?, reorder_level=?, buy_price=?, sell_price=?, expiry_date=? 
                     WHERE id=?''', (request.form["name"], request.form["quantity"], request.form["reorder_level"], 
                                    request.form["buy_price"], request.form["sell_price"], request.form["expiry_date"], id))
        conn.commit()
        conn.close()
        return redirect(url_for("manage_stock"))
    c.execute("SELECT * FROM stock WHERE id=?", (id,))
    item = c.fetchone()
    conn.close()
    return render_template("edit_stock.html", item=item)

@app.route("/reorder", methods=["GET", "POST"])
def reorder():
    if not session.get("user_id"): return redirect('/')
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    if request.method == "POST":
        stock_id = request.form["stock_id"]
        qty = request.form["quantity"]
        date = datetime.now().strftime("%Y-%m-%d")
        c.execute("INSERT INTO reorders (stock_id, quantity, date, status) VALUES (?,?,?,'Pending')", (stock_id, qty, date))
        conn.commit()
        conn.close()
        return redirect(url_for("order_history"))
    c.execute("SELECT id, name, quantity, reorder_level FROM stock WHERE quantity <= reorder_level")
    low_items = c.fetchall()
    conn.close()
    return render_template("reorder.html", low_items=low_items)

@app.route("/order_history")
def order_history():
    if not session.get("user_id"): return redirect('/')
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''SELECT reorders.id, stock.name, reorders.quantity, reorders.status, reorders.date 
                 FROM reorders JOIN stock ON reorders.stock_id = stock.id ORDER BY reorders.id DESC''')
    orders = c.fetchall()
    conn.close()
    return render_template("reorder_list.html", orders=orders)

@app.route("/complete_reorder/<int:id>")
def complete_reorder(id):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT stock_id, quantity FROM reorders WHERE id=?", (id,))
    order = c.fetchone()
    if order:
        c.execute("UPDATE stock SET quantity = quantity + ? WHERE id=?", (order[1], order[0]))
        c.execute("UPDATE reorders SET status='Stocked' WHERE id=?", (id,))
        conn.commit()
    conn.close()
    return redirect(url_for("order_history"))

@app.route("/expiry")
def expiry():
    if not session.get("user_id"): return redirect('/')
    conn = sqlite3.connect(DB)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM stock")
    rows = cursor.fetchall()
    expired_items = []
    today = datetime.now()
    for row in rows:
        try:
            expiry_date = datetime.strptime(row[7], '%Y-%m-%d')
            days_left = (expiry_date - today).days
            if days_left <= 30:
                item_data = list(row)
                item_data.append(days_left)
                expired_items.append(item_data)
        except: continue
    conn.close()
    return render_template('expiry.html', expired_items=expired_items)

@app.route("/sell", methods=["GET", "POST"])
def sell():
    if not session.get("user_id"): return redirect('/')
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    if request.method == "POST":
        stock_id = request.form["stock_id"]
        qty = int(request.form["quantity"])
        c.execute("SELECT quantity FROM stock WHERE id=?", (stock_id,))
        available = c.fetchone()
        if available and available[0] >= qty:
            c.execute("UPDATE stock SET quantity = quantity - ? WHERE id=?", (qty, stock_id))
            c.execute("INSERT INTO sales (stock_id, quantity, date, cashier_id) VALUES (?,?,?,?)",
                      (stock_id, qty, datetime.now().strftime("%Y-%m-%d"), session["user_id"]))
            conn.commit()
            conn.close()
            return redirect(url_for("admin_dashboard"))
        return "Insufficient Stock!"
    c.execute("SELECT id, name, quantity, sell_price FROM stock WHERE quantity > 0")
    items = c.fetchall()
    conn.close()
    return render_template("sell.html", stock_items=items)

@app.route("/reports")
def reports():
    return render_template("reports.html")

if __name__ == "__main__":
    app.run(debug=True)