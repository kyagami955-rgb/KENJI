import os
from flask import Flask, request, jsonify
from flask_cors import CORS
import mysql.connector
from mysql.connector import Error
import bcrypt
import requests
from requests.auth import HTTPBasicAuth
from datetime import datetime
import base64

app = Flask(__name__)
CORS(app)

db_config = {
    'host': 'mysql-kyagami955-rgb.alwaysdata.net',
    'user': 'kyagami955-rgb',
    'password': 'kyagami955@7796', # Replace with your real alwaysdata DB pass
    'database': 'kyagami955-rgb_cars',
    'port': 3306
}

# Safaricom Daraja Sandbox Test Credentials
# Replace these with your production keys when moving live
CONSUMER_KEY = 'YOUR_DARAJA_CONSUMER_KEY'
CONSUMER_SECRET = 'YOUR_DARAJA_CONSUMER_SECRET'
BUSINESS_SHORTCODE = '174379'  # Standard test Paybill shortcode
PASSKEY = 'bfb279f9aa9bdbcf158e97dd71a467cd2e0c893059b10f78e6b72ada1ed2c919'

def get_db():
    return mysql.connector.connect(**db_config)

def get_mpesa_token():
    api_url = "https://safaricom.co.ke"
    r = requests.get(api_url, auth=HTTPBasicAuth(CONSUMER_KEY, CONSUMER_SECRET))
    return r.json()['access_token']

@app.route('/stkpush', methods=['POST'])
def stk_push():
    data = request.get_json() or {}
    phone = data.get('phone')
    price = data.get('price')

    if not phone or not price:
        return jsonify({"error": "Phone and price fields are required"}), 400

    try:
        access_token = get_mpesa_token()
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        password = base64.b64encode(f"{BUSINESS_SHORTCODE}{PASSKEY}{timestamp}".encode()).decode('utf-8')
        
        headers = { "Authorization": f"Bearer {access_token}", "Content-Type": "application/json" }
        payload = {
            "BusinessShortCode": BUSINESS_SHORTCODE,
            "Password": password,
            "Timestamp": timestamp,
            "TransactionType": "CustomerPayBillOnline",
            "Amount": 1,  # Kept at 1 Kes for safety testing your vehicle checkout flow
            "PartyA": phone,
            "PartyB": BUSINESS_SHORTCODE,
            "PhoneNumber": phone,
            "CallBackURL": "https://mydomain.com",  # Change when deploying publicly
            "AccountReference": "KenjiCars",
            "TransactionDesc": "Vehicle Downpayment"
        }
        
        response = requests.post("https://safaricom.co.ke", json=payload, headers=headers)
        res_data = response.json()
        
        if response.status_code == 200 and res_data.get('ResponseCode') == '0':
            return jsonify({"message": "STK Push initialized successfully"}), 200
        else:
            return jsonify({"error": res_data.get('CustomerMessage', 'STK failed')}), 400
            
    except Exception as e:
        print(f"Mpesa STK Error: {e}")
        return jsonify({"error": "Failed to communicate with Safaricom gateway"}), 500

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json() or {}
    name = data.get('fullName')
    email = data.get('email')
    phone = data.get('phone')
    password = data.get('password')

    if not all([name, email, phone, password]):
        return jsonify({"error": "All fields are required"}), 400

    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        # Check existing
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            return jsonify({"error": "Email is already registered"}), 400

        # Hash and insert
        salt = bcrypt.gensalt()
        hashed_pw = bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

        query = "INSERT INTO users (name, email, phone, password) VALUES (%s, %s, %s, %s)"
        cursor.execute(query, (name, email, phone, hashed_pw))
        conn.commit()
        
        return jsonify({"message": "User registered successfully"}), 201

    except Error as e:
        print(f"Registration Error: {e}")
        return jsonify({"error": "Internal server database failure"}), 500
    finally:
        if 'cursor' in locals(): cursor.close()
        if 'conn' in locals(): conn.close()

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT id, name, password FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()

        if not user or not bcrypt.checkpw(password.encode('utf-8'), user['password'].encode('utf-8')):
            return jsonify({"error": "Invalid login credentials"}), 401

        return jsonify({
            "message": "Login successful",
            "user": {"id": user['id'], "name": user['name']}
        }), 200

    except Error as e:
        print(f"Login Error: {e}")
        return jsonify({"error": "Internal server database failure"}), 500
    finally:
        if 'cursor' in locals(): cursor.close()
        if 'conn' in locals(): conn.close()

@app.route('/users', methods=['GET'])
def get_all_users():
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("SELECT id, name, email, phone, created_at FROM users ORDER BY id DESC")
        users = cursor.fetchall()
        
        for user in users:
            if user['created_at']:
                user['created_at'] = user['created_at'].isoformat()
                
        return jsonify(users), 200
    except Error as e:
        print(f"Fetch Users Error: {e}")
        return jsonify({"error": "Failed to retrieve users"}), 500
    finally:
        if 'cursor' in locals(): cursor.close()
        if 'conn' in locals(): conn.close()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
