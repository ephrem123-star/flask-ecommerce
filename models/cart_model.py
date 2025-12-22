# models/cart_model.py
from config import get_db_connection

def add_to_cart_db(user_id, product_id, quantity=1):
    conn = get_db_connection()
    cursor = conn.cursor()
    # check existing
    cursor.execute("SELECT id, quantity FROM cart WHERE user_id = %s AND product_id = %s", (user_id, product_id))
    row = cursor.fetchone()
    if row:
        new_q = row[1] + quantity
        cursor.execute("UPDATE cart SET quantity = %s WHERE id = %s", (new_q, row[0]))
    else:
        cursor.execute("INSERT INTO cart (user_id, product_id, quantity) VALUES (%s, %s, %s)",
                       (user_id, product_id, quantity))
    conn.commit()
    cursor.close()
    conn.close()

def get_cart_items(user_id):
    """
    Returns a list of cart items with product info and computed subtotal:
    [{ 'product_id':..., 'title':..., 'price':..., 'quantity':..., 'subtotal':... }, ...]
    """
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    sql = """
        SELECT c.product_id, c.quantity, p.title, p.description, p.price, p.image
        FROM cart c
        JOIN products p ON p.id = c.product_id
        WHERE c.user_id = %s
        ORDER BY c.id DESC
    """
    cursor.execute(sql, (user_id,))
    rows = cursor.fetchall()
    cursor.close()
    conn.close()
    items = []
    for r in rows:
        price = float(r['price']) if r.get('price') is not None else 0.0
        qty = int(r['quantity'])
        items.append({
            'product_id': r['product_id'],
            'title': r['title'],
            'description': r.get('description'),
            'image': r.get('image'),
            'price': price,
            'quantity': qty,
            'subtotal': round(price * qty, 2)
        })
    return items

def update_cart_item(user_id, product_id, quantity):
    conn = get_db_connection()
    cursor = conn.cursor()
    if int(quantity) <= 0:
        cursor.execute("DELETE FROM cart WHERE user_id = %s AND product_id = %s", (user_id, product_id))
    else:
        cursor.execute("UPDATE cart SET quantity = %s WHERE user_id = %s AND product_id = %s", (quantity, user_id, product_id))
    conn.commit()
    cursor.close()
    conn.close()

def remove_cart_item(user_id, product_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM cart WHERE user_id = %s AND product_id = %s", (user_id, product_id))
    conn.commit()
    cursor.close()
    conn.close()
