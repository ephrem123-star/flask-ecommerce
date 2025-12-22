# models/user_model.py
from config import get_db_connection
from werkzeug.security import generate_password_hash, check_password_hash

def create_user(name, email, password):
    conn = get_db_connection()
    cursor = conn.cursor()
    hashed_pw = generate_password_hash(password)
    sql = "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)"
    cursor.execute(sql, (name, email, hashed_pw))
    conn.commit()
    cursor.close()
    conn.close()

def get_user_by_email(email):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    sql = "SELECT * FROM users WHERE email = %s"
    cursor.execute(sql, (email,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()
    return user

def verify_password(hashed_password, plain_password):
    return check_password_hash(hashed_password, plain_password)
