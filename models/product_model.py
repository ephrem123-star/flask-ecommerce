# models/product_model.py
from config import get_db_connection

def get_all_products():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT id, title, description, price, image FROM products ORDER BY created_at DESC")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    # ensure price is serializable (Decimal -> float)
    products = []
    for r in rows:
        r['price'] = float(r['price']) if r.get('price') is not None else 0.0
        products.append(r)
    return products
