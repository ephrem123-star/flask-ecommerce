

from models.cart_model import get_cart_items, update_cart_item, remove_cart_item
from flask import Flask, request, redirect, session, url_for, jsonify, render_template
from config import get_db_connection
from models.user_model import create_user, get_user_by_email, verify_password
from models.product_model import get_all_products
from models.cart_model import add_to_cart_db
import mysql.connector

app = Flask(__name__)
app.secret_key = "replace-with-a-strong-secret"  # change for production

# --- Home renders template (frontend will fetch products via JS) ---
@app.route('/')
def home():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM products")
    products = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("home.html", products=products)


# --- Register / Login / Logout (same as before) ---
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if not name or not email or not password:
            return render_template('register.html', error="Please provide name, email and password.")

        if get_user_by_email(email):
            return render_template('register.html', error="Email already registered. Please login.")

        create_user(name, email, password)
        user = get_user_by_email(email)
        session['user_id'] = user['id']
        return redirect(url_for('home'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        user = get_user_by_email(email)

        if user and verify_password(user['password'], password):
            session['user_id'] = user['id']
            session['user_name'] = user['name']
            session['is_admin'] = user['is_admin']  # 🔥 IMPORTANT
            print("Logged in. is_admin =", user['is_admin'])

            return redirect(url_for('home'))

        return render_template('login.html', error="Invalid credentials. Try again.")

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

# --- API: get products as JSON (used by frontend JS) ---
@app.route('/api/products')
def api_products():
    products = get_all_products()
    return jsonify(products)

# --- Add to cart (called by JS). Requires login. ---
@app.route('/api/add-to-cart', methods=['POST'])
def api_add_to_cart():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'not_logged_in'}), 401

    data = request.get_json() or {}
    product_id = data.get('product_id')
    quantity = int(data.get('quantity', 1))

    if not product_id:
        return jsonify({'success': False, 'error': 'missing_product_id'}), 400

    try:
        add_to_cart_db(user_id=session['user_id'], product_id=product_id, quantity=quantity)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
    # Render cart page (HTML)
@app.route('/cart')
def cart_page():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('cart.html')

# API: return cart items as JSON
@app.route('/api/cart')
def api_get_cart():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'not_logged_in'}), 401
    items = get_cart_items(session['user_id'])
    total = round(sum(item['subtotal'] for item in items), 2)
    return jsonify({'success': True, 'items': items, 'total': total})

# API: update quantity
@app.route('/api/cart/update', methods=['POST'])
def api_update_cart():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'not_logged_in'}), 401
    data = request.get_json() or {}
    pid = data.get('product_id')
    qty = int(data.get('quantity', 0))
    if not pid:
        return jsonify({'success': False, 'error': 'missing_product_id'}), 400
    update_cart_item(session['user_id'], pid, qty)
    return jsonify({'success': True})

# API: remove an item
@app.route('/api/cart/remove', methods=['POST'])
def api_remove_cart():
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'not_logged_in'}), 401
    data = request.get_json() or {}
    pid = data.get('product_id')
    if not pid:
        return jsonify({'success': False, 'error': 'missing_product_id'}), 400
    remove_cart_item(session['user_id'], pid)
    return jsonify({'success': True})
@app.route('/product/<int:product_id>')
def product_page(product_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM products WHERE id = %s", (product_id,))
    product = cursor.fetchone()

    cursor.close()
    conn.close()

    if not product:
        return "Product not found", 404

    return render_template('product.html', product=product)

@app.route('/checkout')
def checkout():
    if 'user_id' not in session:
        return redirect('/login')

    user_id = session['user_id']

    # Connect to DB
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT c.quantity, 
               p.title AS product_name,
               p.price,
               (c.quantity * p.price) AS total_price
        FROM cart c
        JOIN products p ON c.product_id = p.id
        WHERE c.user_id = %s
    """, (user_id,))
    cart_data = cursor.fetchall()
    conn.close()

    grand_total = sum(item['total_price'] for item in cart_data)

    return render_template("checkout.html", cart=cart_data, grand_total=grand_total)

#place order route 

@app.route('/place-order', methods=['POST'])
def place_order():
    if 'user_id' not in session:
        return redirect('/login')

    user_id = session['user_id']
    full_name = request.form['full_name']
    email = request.form['email']
    phone = request.form['phone']
    address = request.form['address']
    payment = request.form['payment']

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        # 1️ Get cart items
        cursor.execute("""
            SELECT c.product_id, c.quantity, p.price
            FROM cart c
            JOIN products p ON c.product_id = p.id
            WHERE c.user_id = %s
        """, (user_id,))
        cart_items = cursor.fetchall()

        if not cart_items:
            return "Cart is empty!", 400

        # 2️Insert order
        cursor.execute("""
            INSERT INTO orders (user_id, full_name, email, phone, address, payment_method)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (user_id, full_name, email, phone, address, payment))

        order_id = cursor.lastrowid  # 🔥 CRITICAL

        # 3️ Insert order items
        for item in cart_items:
            cursor.execute("""
                INSERT INTO order_items (order_id, product_id, quantity, price)
                VALUES (%s, %s, %s, %s)
            """, (
                order_id,
                item['product_id'],
                item['quantity'],
                item['price']
            ))

        # 4️ Clear cart
        cursor.execute("DELETE FROM cart WHERE user_id = %s", (user_id,))

        conn.commit()

    except Exception as e:
        conn.rollback()
        raise e

    finally:
        conn.close()

    return "Order placed successfully!"



# --------------------- Admin: Products ---------------------
@app.route('/admin/products', methods=['GET', 'POST'])
def admin_products():
    # Only admin can access
    if 'user_id' not in session or not session.get('is_admin'):
        return redirect('/login')

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Add new product
    if request.method == 'POST':
        title = request.form['title']
        price = request.form['price']
        description = request.form['description']
        image = request.form['image']

        cursor.execute("""
            INSERT INTO products (title, price, description, image)
            VALUES (%s, %s, %s, %s)
        """, (title, price, description, image))
        conn.commit()

    # Fetch all products
    cursor.execute("SELECT * FROM products ORDER BY id DESC")
    products = cursor.fetchall()
    conn.close()

    return render_template('admin_products.html', products=products)


# --------------------- Admin: Delete Product ---------------------
@app.route('/admin/delete-product/<int:product_id>', methods=['GET', 'POST'])
def delete_product(product_id):
    if 'user_id' not in session or not session.get('is_admin'):
        return redirect('/login')

    if request.method == 'POST':
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
        conn.commit()
        conn.close()
        return redirect('/admin/products')

    return render_template('admin_delete.html', product_id=product_id)


# --------------------- Admin: View Orders ---------------------
@app.route('/admin/orders')
def admin_orders():
    if 'user_id' not in session or not session.get('is_admin'):
        return redirect('/login')

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT o.id, o.full_name, o.email, o.phone, o.address, o.payment_method,
               o.created_at,
               GROUP_CONCAT(CONCAT(p.title, ' x', c.quantity) SEPARATOR '<br>') AS products,
               SUM(c.quantity * p.price) AS total
        FROM orders o
        JOIN order_items c ON o.id = c.order_id
        JOIN products p ON c.product_id = p.id
        GROUP BY o.id, o.full_name, o.email, o.phone, o.address,
                 o.payment_method, o.created_at
        ORDER BY o.created_at DESC;
    """)

    orders = cursor.fetchall()
    conn.close()

    return render_template('admin_orders.html', orders=orders)




@app.route('/products')
def products_page():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM products")
    products = cursor.fetchall()

    conn.close()
    return render_template("products.html", products=products)


#  footer

@app.route("/contact")
def contact():
    return render_template("contact.html")

@app.route("/faq")
def faq():
    return render_template("faq.html")

@app.route("/returns")
def returns():
    return render_template("returns.html")

@app.route("/privacy")
def privacy():
    return render_template("privacy.html")





if __name__ == '__main__':
    app.run(debug=True)
