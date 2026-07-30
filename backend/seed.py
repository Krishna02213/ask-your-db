"""
Seeds a sample e-commerce SQLite database with realistic fake data.
Run automatically by main.py on startup if the DB file doesn't exist yet.
"""
import sqlite3
import random
import os
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(__file__), "app.db")

FIRST_NAMES = ["Aarav", "Isha", "Rohan", "Meera", "Kabir", "Ananya", "Vikram",
               "Sara", "Dev", "Priya", "Arjun", "Neha", "Karan", "Divya",
               "Rahul", "Tara", "Aditya", "Naina", "Yash", "Simran"]
LAST_NAMES = ["Sharma", "Verma", "Iyer", "Kapoor", "Reddy", "Nair", "Mehta",
              "Chopra", "Rao", "Gupta", "Singh", "Joshi", "Malhotra", "Bose"]
CITIES = ["Bhopal", "Mumbai", "Delhi", "Bengaluru", "Pune", "Hyderabad",
          "Chennai", "Kolkata", "Indore", "Ahmedabad"]

CATEGORIES = ["Electronics", "Books", "Home & Kitchen", "Sportswear", "Toys"]
PRODUCT_NAMES = {
    "Electronics": ["Wireless Earbuds", "Bluetooth Speaker", "Smart Watch",
                    "USB-C Hub", "Mechanical Keyboard", "Webcam HD",
                    "Power Bank 20000mAh", "Noise Cancelling Headphones"],
    "Books": ["Atomic Habits", "The Pragmatic Programmer", "Deep Work",
              "Sapiens", "Clean Code", "The Alchemist"],
    "Home & Kitchen": ["Air Fryer", "Ceramic Mug Set", "Non-stick Pan",
                       "LED Desk Lamp", "Electric Kettle", "Cutlery Set"],
    "Sportswear": ["Running Shoes", "Yoga Mat", "Gym Gloves",
                   "Track Jacket", "Football", "Resistance Bands"],
    "Toys": ["Building Blocks Set", "Remote Control Car", "Puzzle Cube",
             "Board Game", "Stuffed Bear"],
}


def seed_database():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            city TEXT NOT NULL,
            signup_date TEXT NOT NULL
        );

        CREATE TABLE products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL
        );

        CREATE TABLE orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            order_date TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        );

        CREATE TABLE order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );
        """
    )

    # Customers
    customers = []
    for i in range(50):
        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        name = f"{first} {last}"
        email = f"{first.lower()}.{last.lower()}{i}@example.com"
        city = random.choice(CITIES)
        signup = (datetime.now() - timedelta(days=random.randint(30, 900))).strftime("%Y-%m-%d")
        customers.append((name, email, city, signup))
    cur.executemany(
        "INSERT INTO customers (name, email, city, signup_date) VALUES (?, ?, ?, ?)",
        customers,
    )

    # Products
    products = []
    for category, names in PRODUCT_NAMES.items():
        for name in names:
            price = round(random.uniform(199, 15999), 2)
            stock = random.randint(0, 200)
            products.append((name, category, price, stock))
    cur.executemany(
        "INSERT INTO products (name, category, price, stock) VALUES (?, ?, ?, ?)",
        products,
    )

    conn.commit()

    # Orders + order_items
    cur.execute("SELECT id FROM customers")
    customer_ids = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT id, price FROM products")
    product_rows = cur.fetchall()

    statuses = ["completed", "completed", "completed", "pending", "cancelled", "shipped"]

    for _ in range(120):
        customer_id = random.choice(customer_ids)
        order_date = (datetime.now() - timedelta(days=random.randint(0, 400))).strftime("%Y-%m-%d")
        status = random.choice(statuses)
        cur.execute(
            "INSERT INTO orders (customer_id, order_date, status) VALUES (?, ?, ?)",
            (customer_id, order_date, status),
        )
        order_id = cur.lastrowid

        for _ in range(random.randint(1, 4)):
            product_id, price = random.choice(product_rows)
            quantity = random.randint(1, 3)
            cur.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
                (order_id, product_id, quantity, price),
            )

    conn.commit()
    conn.close()
    print(f"Seeded database at {DB_PATH}")


if __name__ == "__main__":
    seed_database()
