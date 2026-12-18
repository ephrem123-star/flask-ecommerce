# ============================================================
# 1. ENVIRONMENT CONFIGURATION
# ============================================================

import os
import uuid
from decimal import Decimal
from dotenv import load_dotenv

# Load environment variables BEFORE importing config.py
load_dotenv()


# ============================================================
# 2. IMPORTS
# ============================================================

from flask import (
    Flask,
    request,
    redirect,
    session,
    url_for,
    jsonify,
    render_template,
    flash
)
import mysql.connector
import cloudinary
from cloudinary import uploader as cloudinary_uploader
from cloudinary.exceptions import Error as CloudinaryError
from werkzeug.utils import secure_filename

from config import get_db_connection

from models.user_model import (
    create_user,
    get_user_by_email,
    verify_password
)

from models.product_model import get_all_products

from models.cart_model import (
    get_cart_items,
    update_cart_item,
    remove_cart_item,
    add_to_cart_db
)


# ============================================================
# 3. FLASK APPLICATION CONFIGURATION
# ============================================================

app = Flask(__name__)

# Read the secret key from the .env file
SECRET_KEY = os.getenv("SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError(
        "SECRET_KEY is missing. Please configure it in your .env file."
    )

app.secret_key = SECRET_KEY

ALLOWED_PRODUCT_IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}


def store_product_image(image_file):
    if image_file is None or not image_file.filename:
        raise ValueError("Select an image file to upload.")

    safe_filename = secure_filename(image_file.filename)
    if '.' not in safe_filename:
        raise ValueError("Use a PNG, JPG, JPEG, or WEBP image.")

    extension = safe_filename.rsplit('.', 1)[1].lower()
    if extension not in ALLOWED_PRODUCT_IMAGE_EXTENSIONS:
        raise ValueError("Use a PNG, JPG, JPEG, or WEBP image.")

    cloudinary_url = os.getenv('CLOUDINARY_URL')
    cloud_name = os.getenv('CLOUDINARY_CLOUD_NAME')
    api_key = os.getenv('CLOUDINARY_API_KEY') or os.getenv('API_KEY')
    api_secret = os.getenv('CLOUDINARY_API_SECRET') or os.getenv('API_SECRET')
    cloudinary_values = (cloud_name, api_key, api_secret)

    if cloudinary_url or any(cloudinary_values):
        if not cloudinary_url and not all(cloudinary_values):
            raise ValueError("Cloudinary is configured incompletely.")

        if not cloudinary_url:
            cloudinary.config(
                cloud_name=cloud_name,
                api_key=api_key,
                api_secret=api_secret,
                secure=True
            )
        else:
            cloudinary.config(secure=True)

        image_file.stream.seek(0)
        result = cloudinary_uploader.upload(
            image_file.stream,
            folder='nexacart/products',
            resource_type='image'
        )
        image_url = result.get('secure_url')
        public_id = result.get('public_id')
        if not image_url or not public_id:
            raise CloudinaryError("Cloudinary did not return an image URL and public ID.")
        return image_url, ('cloudinary', public_id)

    filename = f"{uuid.uuid4().hex}_{safe_filename}"
    product_images_path = os.path.join(app.static_folder, 'products')
    os.makedirs(product_images_path, exist_ok=True)
    image_path = os.path.join(product_images_path, filename)
    image_file.save(image_path)
    return filename, ('local', image_path)


def remove_stored_product_image(storage):
    storage_type, image_reference = storage
    try:
        if storage_type == 'cloudinary':
            cloudinary_uploader.destroy(image_reference, resource_type='image')
        else:
            os.remove(image_reference)
    except (CloudinaryError, OSError):
        app.logger.exception("Could not remove uploaded product image %s", image_reference)


# ============================================================
# 4. HOME PAGE
# ============================================================

@app.route('/')
def home():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT * FROM products")
        products = cursor.fetchall()

    finally:
        cursor.close()
        conn.close()

    return render_template("home.html", products=products)


# ============================================================
# 5. USER REGISTRATION
# ============================================================

@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if not name or not email or not password:
            return render_template(
                'register.html',
                error="Please provide name, email and password."
            )

        if get_user_by_email(email):
            return render_template(
                'register.html',
                error="Email already registered. Please login."
            )

        create_user(name, email, password)

        user = get_user_by_email(email)

        session.clear()
        session['user_id'] = user['id']
        session['user_name'] = user['name']
        session['email'] = user['email']
        session['is_admin'] = False

        flash("Welcome to NexaCart!", "success")
        return redirect(url_for('home'))

    return render_template('register.html')


# ============================================================
# 6. USER LOGIN
# ============================================================

@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        user = get_user_by_email(email)

        if user and verify_password(user['password'], password):
            session.clear()
            session['user_id'] = user['id']
            session['user_name'] = user['name']
            session['email'] = user['email']
            session['is_admin'] = user.get('is_admin') in (True, 1, '1')

            return redirect(url_for('home'))

        return render_template(
            'login.html',
            error="Invalid credentials. Try again."
        )

    return render_template('login.html')


# ============================================================
# 7. USER LOGOUT
# ============================================================

@app.route('/logout')
def logout():

    session.clear()

    return redirect(url_for('home'))


# ============================================================
# 8. PRODUCTS API
# ============================================================

@app.route('/api/products')
def api_products():

    products = get_all_products()

    return jsonify(products)


# ============================================================
# 9. ADD PRODUCT TO CART
# ============================================================

@app.route('/api/add-to-cart', methods=['POST'])
def api_add_to_cart():

    if 'user_id' not in session:
        return jsonify({
            'success': False,
            'error': 'not_logged_in'
        }), 401

    data = request.get_json() or {}

    product_id = data.get('product_id')

    try:
        quantity = int(data.get('quantity', 1))

        if quantity < 1:
            return jsonify({
                'success': False,
                'error': 'invalid_quantity'
            }), 400

    except (TypeError, ValueError):
        return jsonify({
            'success': False,
            'error': 'invalid_quantity'
        }), 400

    if not product_id:
        return jsonify({
            'success': False,
            'error': 'missing_product_id'
        }), 400

    try:
        add_to_cart_db(
            user_id=session['user_id'],
            product_id=product_id,
            quantity=quantity
        )

        return jsonify({'success': True})

    except Exception:
        app.logger.exception("Error adding product to cart")

        return jsonify({
            'success': False,
            'error': 'Could not add product to cart.'
        }), 500


# ============================================================
# 10. CART PAGE
# ============================================================

@app.route('/cart')
def cart_page():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    return render_template('cart.html')


# ============================================================
# 11. GET CART ITEMS API
# ============================================================

@app.route('/api/cart')
def api_get_cart():

    if 'user_id' not in session:
        return jsonify({
            'success': False,
            'error': 'not_logged_in'
        }), 401

    items = get_cart_items(session['user_id'])

    total = round(
        sum(item['subtotal'] for item in items),
        2
    )

    return jsonify({
        'success': True,
        'items': items,
        'total': total
    })


# ============================================================
# 12. UPDATE CART QUANTITY
# ============================================================

@app.route('/api/cart/update', methods=['POST'])
def api_update_cart():

    if 'user_id' not in session:
        return jsonify({
            'success': False,
            'error': 'not_logged_in'
        }), 401

    data = request.get_json() or {}

    product_id = data.get('product_id')

    if not product_id:
        return jsonify({
            'success': False,
            'error': 'missing_product_id'
        }), 400

    try:
        quantity = int(data.get('quantity', 0))

    except (TypeError, ValueError):
        return jsonify({
            'success': False,
            'error': 'invalid_quantity'
        }), 400

    if quantity < 0:
        return jsonify({
            'success': False,
            'error': 'invalid_quantity'
        }), 400

    update_cart_item(
        session['user_id'],
        product_id,
        quantity
    )

    return jsonify({'success': True})


# ============================================================
# 13. REMOVE ITEM FROM CART
# ============================================================

@app.route('/api/cart/remove', methods=['POST'])
def api_remove_cart():

    if 'user_id' not in session:
        return jsonify({
            'success': False,
            'error': 'not_logged_in'
        }), 401

    data = request.get_json() or {}

    product_id = data.get('product_id')

    if not product_id:
        return jsonify({
            'success': False,
            'error': 'missing_product_id'
        }), 400

    remove_cart_item(
        session['user_id'],
        product_id
    )

    return jsonify({'success': True})


# ============================================================
# 14. PRODUCT DETAILS PAGE
# ============================================================

@app.route('/product/<int:product_id>')
def product_page(product_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute(
            "SELECT * FROM products WHERE id = %s",
            (product_id,)
        )

        product = cursor.fetchone()

    finally:
        cursor.close()
        conn.close()

    if not product:
        return "Product not found", 404

    return render_template(
        'product.html',
        product=product
    )


# ============================================================
# 15. CHECKOUT PAGE
# ============================================================

@app.route('/checkout')
def checkout():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    cart_data = get_cart_items(session['user_id'])
    grand_total = round(sum(item['subtotal'] for item in cart_data), 2)

    return render_template(
        "checkout.html",
        cart=cart_data,
        grand_total=grand_total
    )


# ============================================================
# 16. PLACE ORDER
# ============================================================

@app.route('/place-order', methods=['POST'])
def place_order():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    user_id = session['user_id']

    full_name = request.form.get('full_name', '').strip()
    email = request.form.get('email', '').strip()
    phone = request.form.get('phone', '').strip()
    address = request.form.get('address', '').strip()
    payment = request.form.get('payment', '').strip()

    if not all([full_name, email, phone, address]) or payment not in {'COD', 'CARD'}:
        return "Please complete all checkout fields.", 400

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT
                c.product_id,
                c.quantity,
                p.price
            FROM cart c
            JOIN products p ON c.product_id = p.id
            WHERE c.user_id = %s
        """, (user_id,))

        cart_items = cursor.fetchall()

        if not cart_items:
            return "Cart is empty!", 400

        if any(item['price'] is None for item in cart_items):
            return "A product in your cart does not have a price.", 400

        total_amount = sum(
            (Decimal(item['price']) * item['quantity'] for item in cart_items),
            Decimal('0.00')
        )

        cursor.execute("""
            INSERT INTO orders
            (user_id, full_name, email, phone, address, payment_method, total_amount)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (
            user_id,
            full_name,
            email,
            phone,
            address,
            payment,
            total_amount
        ))

        order_id = cursor.lastrowid

        # Insert order items
        for item in cart_items:

            cursor.execute("""
                INSERT INTO order_items
                (order_id, product_id, quantity, price)
                VALUES (%s, %s, %s, %s)
            """, (
                order_id,
                item['product_id'],
                item['quantity'],
                item['price']
            ))

        # Clear shopping cart
        cursor.execute(
            "DELETE FROM cart WHERE user_id = %s",
            (user_id,)
        )

        conn.commit()

    except mysql.connector.Error:
        app.logger.exception("Database error placing order")
        if conn is not None:
            try:
                conn.rollback()
            except mysql.connector.Error:
                app.logger.exception("Database rollback failed after order error")
        return "We couldn't place your order. Please try again.", 500

    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()

    return render_template(
        'order_success.html',
        order_id=order_id
    )


# ============================================================
# 17. ADMIN - MANAGE PRODUCTS
# ============================================================

@app.route('/admin/products', methods=['GET', 'POST'])
def admin_products():

    if 'user_id' not in session or not session.get('is_admin'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        price = request.form.get('price', '').strip()
        description = request.form.get('description', '').strip()

        if not title or not price:
            flash("Enter a product title and price.", "error")
            return redirect(url_for('admin_products'))

        try:
            image, image_storage = store_product_image(request.files.get('image_file'))
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for('admin_products'))
        except CloudinaryError:
            app.logger.exception("Could not upload product image to Cloudinary")
            flash("The product image could not be uploaded. Please try again.", "error")
            return redirect(url_for('admin_products'))
        except OSError:
            app.logger.exception("Could not save product image locally")
            flash("The product image could not be saved. Please try again.", "error")
            return redirect(url_for('admin_products'))

        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO products
                (title, price, description, image)
                VALUES (%s, %s, %s, %s)
            """, (title, price, description, image))
            conn.commit()
        except mysql.connector.Error:
            if conn is not None:
                conn.rollback()
            remove_stored_product_image(image_storage)
            app.logger.exception("Could not add product")
            flash("The product could not be added. Please try again.", "error")
        else:
            flash("Product added successfully.", "success")
        finally:
            if cursor is not None:
                cursor.close()
            if conn is not None:
                conn.close()

        return redirect(url_for('admin_products'))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT * FROM products ORDER BY id DESC"
        )
        products = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return render_template(
        'admin_products.html',
        products=products
    )


@app.route('/admin')
def admin_dashboard():
    return redirect(url_for('admin_products'))


# ============================================================
# 18. ADMIN - DELETE PRODUCT
# ============================================================

@app.route(
    '/admin/delete-product/<int:product_id>',
    methods=['GET', 'POST']
)
def delete_product(product_id):

    if 'user_id' not in session or not session.get('is_admin'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM cart WHERE product_id = %s",
                (product_id,)
            )
            cursor.execute(
                "DELETE FROM products WHERE id = %s",
                (product_id,)
            )

            if cursor.rowcount == 0:
                conn.rollback()
                flash("Product not found.", "warning")
            else:
                conn.commit()
                flash("Product deleted successfully.", "success")

        except mysql.connector.IntegrityError:
            if conn is not None:
                conn.rollback()
            app.logger.exception(
                "Cannot delete product %s because it is referenced by an order",
                product_id
            )
            flash(
                "This product cannot be deleted because it is part of an existing order.",
                "error"
            )
        except mysql.connector.Error:
            if conn is not None:
                conn.rollback()
            app.logger.exception("Database error deleting product %s", product_id)
            flash("Could not delete the product. Please try again.", "error")

        finally:
            if cursor is not None:
                cursor.close()
            if conn is not None:
                conn.close()

        return redirect(url_for('admin_products'))

    return render_template(
        'admin_delete.html',
        product_id=product_id
    )


# ============================================================
# 19. ADMIN - VIEW ORDERS
# ============================================================

@app.route('/admin/orders')
def admin_orders():

    if 'user_id' not in session or not session.get('is_admin'):
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:

        cursor.execute("""
            SELECT
                o.id,
                o.full_name,
                o.email,
                o.phone,
                o.address,
                o.payment_method,
                o.created_at,
                GROUP_CONCAT(
                    CONCAT(p.title, ' x', oi.quantity)
                    SEPARATOR '<br>'
                ) AS products,
                SUM(oi.quantity * oi.price) AS total
            FROM orders o
            JOIN order_items oi ON o.id = oi.order_id
            JOIN products p ON oi.product_id = p.id
            GROUP BY
                o.id,
                o.full_name,
                o.email,
                o.phone,
                o.address,
                o.payment_method,
                o.created_at
            ORDER BY o.created_at DESC
        """)

        orders = cursor.fetchall()

    finally:
        cursor.close()
        conn.close()

    return render_template(
        'admin_orders.html',
        orders=orders
    )


# ============================================================
# 20. ALL PRODUCTS PAGE
# ============================================================

@app.route('/products')
def products_page():

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT * FROM products")
        products = cursor.fetchall()

    finally:
        cursor.close()
        conn.close()

    return render_template(
        "products.html",
        products=products
    )


# ============================================================
# 21. INFORMATION PAGES
# ============================================================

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


# ============================================================
# 22. RUN APPLICATION
# ============================================================

if __name__ == '__main__':

    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )