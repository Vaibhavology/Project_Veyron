from flask import Flask, render_template, request, redirect, flash, session, jsonify
import google.generativeai as genai
from datetime import datetime
import csv
import dlib
import os
import psycopg2
import requests
import threading
import cv2
import time
import pygame
import numpy as np
from scipy.spatial import distance as dist
from collections import deque
from werkzeug.utils import secure_filename
import logging  # Import the logging module
import csv
import logging
import mediapipe as mp

app = Flask(__name__)
app.secret_key = 'f9b3c7d1e5e54acb8d307d2e98db4c1d'

# Global variables
current_camera_index = 0  # Default camera index
current_camera_backend = None  # Default camera backend

# Configure logging (important for debugging)
logging.basicConfig(level=logging.DEBUG,  # Set the logging level to DEBUG
                    format='%(asctime)s - %(levelname)s - %(message)s')

# Database connection details
DATABASE = {
    'dbname': 'postgres',
    'user': 'postgres',
    'password': '1234',
    'host': 'localhost',
    'port': '5432'
}

ESP32_IP = "192.168.11.201"  # Replace with your ESP32 IP
ESP32_PORT = 80

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
UPLOAD_FOLDER = os.path.join('static', 'vehicle_photos')
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Function to establish database connection
def get_connection():
    try:
        conn = psycopg2.connect(**DATABASE)
        logging.info("Successfully connected to the database.")
        return conn
    except psycopg2.Error as e:
        logging.error(f"Database connection error: {e}")
        return None

def drop_tables():
    try:
        conn = get_connection()
        if conn:
            cur = conn.cursor()
            try:
                # Drop tables in correct order (due to foreign key constraints)
                cur.execute("DROP TABLE IF EXISTS vehicle_locations")
                cur.execute("DROP TABLE IF EXISTS vehicles")
                cur.execute("DROP TABLE IF EXISTS admins")
                cur.execute("DROP TABLE IF EXISTS users")
                conn.commit()
                logging.info("Tables dropped successfully")
            except Exception as e:
                logging.error(f"Error dropping tables: {e}")
                conn.rollback()
            finally:
                cur.close()
                conn.close()
        else:
            logging.error("Failed to establish database connection during table drop")
    except Exception as e:
        logging.error(f"Error in drop_tables: {e}")
        if conn:
            conn.rollback()
            conn.close()

def init_db():
    try:
        conn = get_connection()
        if conn:
            cur = conn.cursor()
            
            # Create users table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    email TEXT NOT NULL UNIQUE,
                    password TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Create admins table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS admins (
                    id SERIAL PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    email TEXT NOT NULL UNIQUE,
                    password TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Create vehicles table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS vehicles (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id),
                    v_id TEXT UNIQUE NOT NULL,
                    car_name TEXT NOT NULL,
                    number_plate TEXT NOT NULL,
                    photo_filename TEXT,
                    vehicle_type TEXT,
                    vehicle_price DECIMAL(12,2),
                    vehicle_location TEXT,
                    vehicle_color TEXT,
                    vehicle_year INTEGER,
                    vehicle_mileage INTEGER,
                    vehicle_condition TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Create vehicle_locations table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS vehicle_locations (
                    id SERIAL PRIMARY KEY,
                    vehicle_id TEXT REFERENCES vehicles(v_id),
                    location TEXT NOT NULL,
                    latitude DECIMAL(10,8),
                    longitude DECIMAL(11,8),
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Create drowsiness_analysis table
            cur.execute("""
                CREATE TABLE IF NOT EXISTS drowsiness_analysis (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id),
                    alertness_score INTEGER,
                    key_findings TEXT[],
                    recommendations TEXT[],
                    safety_status TEXT,
                    analysis_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    session_duration DECIMAL(10,2),
                    average_ear DECIMAL(10,4),
                    average_mar DECIMAL(10,4),
                    blink_count INTEGER,
                    drowsy_events INTEGER,
                    sleeping_events INTEGER
                )
            """)
            
            conn.commit()
            logging.info("Database initialized successfully with new schema")
            cur.close()
            conn.close()
        else:
            logging.error("Failed to establish database connection during initialization")
    except Exception as e:
        logging.error(f"Error initializing database: {e}")
        if conn:
            conn.rollback()
            conn.close()

# Initialize database on startup
init_db()

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/index')
def index():
    user_data = None
    if 'user_email' in session:
        try:
            conn = get_connection()
            if conn:
                cur = conn.cursor()
                # Get user and their vehicle information
                cur.execute("""
                    SELECT u.username, v.v_id, u.email, v.car_name, v.number_plate, v.photo_filename 
                    FROM users u
                    JOIN vehicles v ON u.id = v.user_id
                    WHERE u.email = %s
                """, (session['user_email'],))
                user_record = cur.fetchone()

                if user_record:
                    user_data = {
                        'username': user_record[0],
                        'engine_number': user_record[1],
                        'email': user_record[2],
                        'car_name': user_record[3],
                        'number_plate': user_record[4],
                        'photo_filename': user_record[5]
                    }
                    logging.info(f"User data retrieved successfully: {user_data}")

                    # Insert test location for the vehicle
                    try:
                        cur.execute("""
                            INSERT INTO vehicle_locations (vehicle_id, location, latitude, longitude)
                            VALUES (%s, %s, %s, %s)
                            ON CONFLICT (vehicle_id) DO UPDATE 
                            SET location = EXCLUDED.location,
                                latitude = EXCLUDED.latitude,
                                longitude = EXCLUDED.longitude,
                                timestamp = CURRENT_TIMESTAMP
                        """, (user_record[1], 'https://maps.app.goo.gl/BesKCkGs5Q28Wzda8', 0.0, 0.0))
                        conn.commit()
                        logging.info(f"Test location inserted for vehicle {user_record[1]}")
                    except Exception as e:
                        logging.error(f"Error inserting test location: {e}")
                        conn.rollback()

                cur.close()
                conn.close()
            else:
                logging.error("Failed to retrieve user data because database connection was None")
        except Exception as e:
            logging.error(f"Error fetching user data: {e}")

    return render_template('index.html', user_data=user_data)

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        try:
            # Log form data
            logging.info("Received signup form data:")
            logging.info(f"Username: {request.form.get('username')}")
            logging.info(f"Email: {request.form.get('email')}")
            
            # Get user information
            username = request.form.get('username')
            email = request.form.get('email')
            password = request.form.get('password')
            
            # Get vehicle information
            v_id = request.form.get('v_id')
            car_name = request.form.get('car_name')
            number_plate = request.form.get('number_plate')
            vehicle_type = request.form.get('vehicle_type', '')
            vehicle_price = request.form.get('vehicle_price', '0')
            vehicle_location = request.form.get('vehicle_location', '')
            vehicle_color = request.form.get('vehicle_color', '')
            vehicle_year = request.form.get('vehicle_year', '0')
            vehicle_mileage = request.form.get('vehicle_mileage', '0')
            vehicle_condition = request.form.get('vehicle_condition', '')

            # Validate required fields
            required_fields = {
                'username': username,
                'email': email,
                'password': password,
                'v_id': v_id,
                'car_name': car_name,
                'number_plate': number_plate,
                'vehicle_location': vehicle_location
            }
            
            missing_fields = [field for field, value in required_fields.items() if not value]
            
            if missing_fields:
                error_msg = f"Missing required fields: {', '.join(missing_fields)}"
                logging.error(error_msg)
                flash(error_msg)
                return render_template('signup.html')

            # Handle vehicle photo upload
            photo_filename = None
            if 'vehicle_photo' in request.files:
                file = request.files['vehicle_photo']
                if file and file.filename != '':
                    if allowed_file(file.filename):
                        file_ext = file.filename.rsplit('.', 1)[1].lower()
                        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                        photo_filename = f"{username}_{timestamp}.{file_ext}"
                        save_path = os.path.join(app.config['UPLOAD_FOLDER'], photo_filename)
                        
                        try:
                            os.makedirs(os.path.dirname(save_path), exist_ok=True)
                            file.save(save_path)
                            logging.info(f"File saved successfully: {photo_filename}")
                        except Exception as e:
                            logging.error(f"Error saving file: {e}")
                            flash(f"Error saving vehicle photo: {e}")
                            return render_template('signup.html')
                    else:
                        flash("Only image files (png, jpg, jpeg, gif, webp) are allowed")
                        return render_template('signup.html')

            # Database operations
            conn = get_connection()
            if conn:
                cur = conn.cursor()
                try:
                    # Check if username or email already exists
                    cur.execute("SELECT * FROM users WHERE username = %s OR email = %s", (username, email))
                    existing_user = cur.fetchone()
                    if existing_user:
                        if existing_user[1] == username:  # username is at index 1
                            flash("Username already exists")
                        else:
                            flash("Email already exists")
                        return render_template('signup.html')

                    # Convert numeric fields
                    try:
                        vehicle_price = float(vehicle_price) if vehicle_price else 0
                        vehicle_year = int(vehicle_year) if vehicle_year else 0
                        vehicle_mileage = int(vehicle_mileage) if vehicle_mileage else 0
                    except ValueError as e:
                        logging.error(f"Error converting numeric fields: {e}")
                        flash("Invalid numeric values provided")
                        return render_template('signup.html')

                    # Insert new user
                    cur.execute("""
                        INSERT INTO users (username, email, password)
                        VALUES (%s, %s, %s)
                        RETURNING id
                    """, (username, email, password))
                    
                    user_id = cur.fetchone()[0]
                    
                    # Insert vehicle details
                    cur.execute("""
                        INSERT INTO vehicles (
                            user_id, v_id, car_name, number_plate, photo_filename,
                            vehicle_type, vehicle_price, vehicle_location, vehicle_color,
                            vehicle_year, vehicle_mileage, vehicle_condition
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (
                        user_id, v_id, car_name, number_plate, photo_filename,
                        vehicle_type, vehicle_price, vehicle_location, vehicle_color,
                        vehicle_year, vehicle_mileage, vehicle_condition
                    ))
                    
                    conn.commit()
                    logging.info("User and vehicle data inserted successfully")
                    flash("Signup successful! Please login.")
                    return redirect('/login')
                    
                except psycopg2.Error as e:
                    conn.rollback()
                    logging.error(f"Database error during signup: {e}")
                    flash(f"Database error: {e}")
                    return render_template('signup.html')
                finally:
                    cur.close()
                    conn.close()
            else:
                logging.error("Failed to establish database connection during signup")
                flash("Database connection failed. Please try again.")
                return render_template('signup.html')
                
        except Exception as e:
            logging.error(f"Unexpected error during signup: {e}")
            flash(f"An unexpected error occurred: {e}")
            return render_template('signup.html')

    return render_template('signup.html')


@app.route('/vehicle_on', methods=['POST'])
def vehicle_on():
    try:
        # Send signal to ESP32 to turn on the access pin
        response = requests.post(f'http://{ESP32_IP}/vehicle', json={'state': 1})
        if response.status_code == 200:
            return jsonify({'status': 'success', 'message': 'Vehicle turned on successfully'})
        else:
            return jsonify({'status': 'error', 'message': 'Failed to turn on vehicle'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)})

@app.route('/vehicle_off', methods=['POST'])
def vehicle_off():
    try:
        # Send signal to ESP32 to turn off the access pin
        response = requests.post(f'http://{ESP32_IP}/vehicle', json={'state': 0})
        if response.status_code == 200:
            return jsonify({'status': 'success', 'message': 'Vehicle turned off successfully'})
        else:
            return jsonify({'status': 'error', 'message': 'Failed to turn off vehicle'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)})

@app.route('/')
def home():
    return redirect('/login')

# Add CSS styles for analysis report
ANALYSIS_STYLES = """
<style>
.analysis-report {
    max-width: 800px;
    margin: 20px auto;
    padding: 20px;
    background: #fff;
    border-radius: 8px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
}

.analysis-section {
    margin-bottom: 20px;
    padding: 15px;
    background: #f8f9fa;
    border-radius: 6px;
}

.analysis-section h5 {
    color: #2c3e50;
    margin-bottom: 10px;
    font-size: 1.1em;
}

.score-display {
    font-size: 2em;
    font-weight: bold;
    text-align: center;
    padding: 10px;
    border-radius: 4px;
    margin: 10px 0;
}

.score-display.safe {
    background: #d4edda;
    color: #155724;
}

.score-display.at-risk {
    background: #f8d7da;
    color: #721c24;
}

.status-badge {
    display: inline-block;
    padding: 5px 15px;
    border-radius: 20px;
    font-weight: bold;
    text-align: center;
}

.status-badge.safe {
    background: #d4edda;
    color: #155724;
}

.status-badge.at-risk {
    background: #f8d7da;
    color: #721c24;
}

.stats-table {
    width: 100%;
    border-collapse: collapse;
    margin-top: 10px;
}

.stats-table td {
    padding: 8px;
    border-bottom: 1px solid #dee2e6;
}

.stats-table td:first-child {
    font-weight: bold;
    width: 40%;
}

.analysis-timestamp {
    text-align: right;
    color: #6c757d;
    font-size: 0.9em;
    margin-top: 20px;
}

.analysis-error {
    background: #f8d7da;
    color: #721c24;
    padding: 15px;
    border-radius: 4px;
    margin: 20px 0;
}
</style>
"""

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        try:
            # Log login attempt (without password for security)
            logging.info("Login attempt received:")
            logging.info(f"Email: {request.form.get('email')}")
            
            email = request.form['email']
            password = request.form['password']

            # Validate required fields
            if not email or not password:
                missing_fields = []
                if not email: missing_fields.append('email')
                if not password: missing_fields.append('password')
                error_msg = f"Missing required fields: {', '.join(missing_fields)}"
                logging.error(error_msg)
                flash(error_msg)
                return render_template('login.html')

            # Check for admin login
            conn = get_connection()
            if conn:
                try:
                    cur = conn.cursor()
                    # Check admin table first
                    cur.execute("SELECT * FROM admins WHERE email = %s AND password = %s", (email, password))
                    admin = cur.fetchone()
                    
                    if admin:
                        session['admin'] = True
                        session['admin_email'] = email
                        logging.info("Admin login successful")
                        flash("Admin login successful.")
                        return redirect('/admin/dashboard')

                    # If not admin, check user table
                    cur.execute("SELECT * FROM users WHERE email = %s AND password = %s", (email, password))
                    user = cur.fetchone()
                    
                    if user:
                        session['user_email'] = email
                        session['user_id'] = user[0]  # Store user ID in session
                        logging.info(f"Login successful for email: {email}")
                        flash("Login successful.")
                        return redirect('/index')
                    else:
                        logging.warning(f"Login failed: Invalid credentials for email {email}")
                        flash("Invalid email or password. Please try again.")
                        return render_template('login.html')
                except psycopg2.Error as e:
                    logging.error(f"Database error during login: {e}")
                    flash("Database error occurred. Please try again.")
                    return render_template('login.html')
                finally:
                    cur.close()
                    conn.close()
            else:
                logging.error("Failed to establish database connection during login")
                flash("Database connection failed. Please try again.")
                return render_template('login.html')
        except Exception as e:
            logging.error(f"Unexpected error during login: {e}")
            flash(f"An unexpected error occurred: {e}")
            return render_template('login.html')
            
    return render_template('login.html')

detection_complete = False
analysis_result = None
detection_data = []

@app.route('/start_detection', methods=['POST'])
def start_detection():
    try:
        global detection_data, detection_complete, analysis_result
        detection_data = []
        detection_complete = False
        analysis_result = None
        
        # Initialize camera
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            error_message = "Error: Cannot open camera"
            logging.error(error_message)
            return jsonify({
                'status': 'error',
                'message': error_message
            })
        
        ret, frame = cap.read()
        if not ret:
            error_message = "Error: Cannot read from camera"
            logging.error(error_message)
            cap.release()
            return jsonify({
                'status': 'error',
                'message': error_message
            })
        
        cap.release()
        
        # Start detection thread
        detection_thread = threading.Thread(target=drowsiness_detection)
        detection_thread.daemon = True
        detection_thread.start()
        
        return jsonify({
            'status': 'success',
            'message': 'Detection started successfully'
        })
        
    except Exception as e:
        error_message = f'Failed to start detection: {str(e)}'
        logging.error(error_message)
        return jsonify({
            'status': 'error',
            'message': error_message
        })

@app.route('/check_detection_status')
def check_detection_status():
    if detection_complete:
        return jsonify({
            'status': 'complete',
            'message': 'Detection completed',
            'analysis': analysis_result
        })
    return jsonify({
        'status': 'running',
        'message': 'Detection in progress'
    })

@app.route('/get_location/<vehicle_id>')
def get_location(vehicle_id):
    try:
        logging.info(f"Fetching location for vehicle_id: {vehicle_id}")
        conn = get_connection()
        if conn:
            cur = conn.cursor()
            # Query the location from the database
            cur.execute("""
                SELECT location 
                FROM vehicle_locations 
                WHERE vehicle_id = %s 
                ORDER BY timestamp DESC 
                LIMIT 1
            """, (vehicle_id,))
            location_record = cur.fetchone()
            
            logging.info(f"Location record found: {location_record}")
            
            if location_record and location_record[0]:
                return jsonify({
                    'status': 'success',
                    'location': location_record[0]
                })
            else:
                # If no location found, try to insert the test location
                try:
                    cur.execute("""
                        INSERT INTO vehicle_locations (vehicle_id, location)
                        VALUES (%s, %s)
                        ON CONFLICT (vehicle_id) DO UPDATE 
                        SET location = EXCLUDED.location,
                            timestamp = CURRENT_TIMESTAMP
                    """, (vehicle_id, 'https://maps.app.goo.gl/BesKCkGs5Q28Wzda8'))
                    conn.commit()
                    logging.info(f"Test location inserted for vehicle {vehicle_id}")
                    return jsonify({
                        'status': 'success',
                        'location': 'https://maps.app.goo.gl/BesKCkGs5Q28Wzda8'
                    })
                except Exception as e:
                    logging.error(f"Error inserting test location: {e}")
                    conn.rollback()
                    return jsonify({
                        'status': 'error',
                        'message': 'Location not found and could not insert test location'
                    })
            
            cur.close()
            conn.close()
        else:
            logging.error("Database connection failed in get_location")
            return jsonify({
                'status': 'error',
                'message': 'Database connection failed'
            })
    except Exception as e:
        logging.error(f"Error fetching location: {e}")
        return jsonify({
            'status': 'error',
            'message': 'Error fetching location'
        })

@app.route('/set_blecode', methods=['POST'])
def set_blecode():
    blecode = request.form['blecode']

    try:
        response = requests.post(f"http://{ESP32_IP}:{ESP32_PORT}/set_blecode", json={"blecode": blecode}, timeout=10)
        if response.status_code == 200:
            message = "✅ BLE Code updated successfully."
            logging.info(message)
        else:
            message = f"❌ Failed to update BLE Code. ESP32 responded with {response.status_code}"
            logging.error(message)
    except Exception as e:
        message = f"❌ Could not reach ESP32: {e}"
        logging.error(message)

    return jsonify({"message": message})

pygame.mixer.init()
try:
    pygame.mixer.music.load("D:\Veyron Files\Veyron 3.0\car seatbelt alarm Sound Effect - All Sounds.mp3")
except pygame.error as e:
    logging.error(f"Error loading music file: {e}. Please ensure the path is correct. Error Details: {e}")

default_volume = 0.5
pygame.mixer.music.set_volume(default_volume)

# Initialize MediaPipe Face Mesh
mp_face_mesh = mp.solutions.face_mesh
face_mesh = mp_face_mesh.FaceMesh(
    max_num_faces=1,
    refine_landmarks=True,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
)

def calculate_eye_aspect_ratio(eye_landmarks):
    # MediaPipe eye landmarks indices
    # Left eye: [33, 160, 158, 133, 153, 144]
    # Right eye: [362, 385, 387, 263, 373, 380]
    left_eye = np.array([(eye_landmarks[33].x, eye_landmarks[33].y),
                         (eye_landmarks[160].x, eye_landmarks[160].y),
                         (eye_landmarks[158].x, eye_landmarks[158].y),
                         (eye_landmarks[133].x, eye_landmarks[133].y),
                         (eye_landmarks[153].x, eye_landmarks[153].y),
                         (eye_landmarks[144].x, eye_landmarks[144].y)])
    
    right_eye = np.array([(eye_landmarks[362].x, eye_landmarks[362].y),
                          (eye_landmarks[385].x, eye_landmarks[385].y),
                          (eye_landmarks[387].x, eye_landmarks[387].y),
                          (eye_landmarks[263].x, eye_landmarks[263].y),
                          (eye_landmarks[373].x, eye_landmarks[373].y),
                          (eye_landmarks[380].x, eye_landmarks[380].y)])
    
    # Calculate EAR for both eyes
    left_ear = eye_aspect_ratio(left_eye)
    right_ear = eye_aspect_ratio(right_eye)
    
    return (left_ear + right_ear) / 2.0

def calculate_mouth_aspect_ratio(face_landmarks):
    # MediaPipe mouth landmarks indices
    mouth = np.array([(face_landmarks[61].x, face_landmarks[61].y),
                      (face_landmarks[291].x, face_landmarks[291].y),
                      (face_landmarks[0].x, face_landmarks[0].y),
                      (face_landmarks[17].x, face_landmarks[17].y)])
    
    return mouth_aspect_ratio(mouth)

def eye_aspect_ratio(eye):
    A = dist.euclidean(eye[1], eye[5])
    B = dist.euclidean(eye[2], eye[4])
    C = dist.euclidean(eye[0], eye[3])
    return (A + B) / (2.0 * C)

def mouth_aspect_ratio(mouth):
    A = dist.euclidean(mouth[2], mouth[0])
    B = dist.euclidean(mouth[1], mouth[3])
    return A / B

def drowsiness_detection():
    global detection_data, frame_count, start_time, fps, face_last_detected, alarm_on, sleeping, eye_closed_start_time, attention_level, last_attention_update, last_signal_sent, detection_complete, analysis_result

    detection_data = []
    frame_count = 0
    start_time = time.time()
    fps = 0
    face_last_detected = time.time()
    alarm_on = False
    sleeping = False
    eye_closed_start_time = None
    attention_level = 100
    last_attention_update = time.time()
    last_signal_sent = None
    
    # Add new variables for blink tracking
    blink_count = 0
    session_start_time = time.time()
    last_blink_time = time.time()
    blink_events = []
    logging.info("Drowsiness detection started.")

    try:
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            error_message = "Error: Could not open camera"
            logging.error(error_message)
            detection_complete = True
            analysis_result = error_message
            return

        # Set camera properties
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)

        # Wait for camera to initialize
        time.sleep(2)
        
        logging.info("Camera initialized successfully")

        while True:
            ret, frame = cap.read()
            if not ret or frame is None:
                error_message = "Error: Could not read frame"
                logging.error(error_message)
                break

            try:
                # Convert to RGB for MediaPipe
                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                
                # Process frame with MediaPipe
                results = face_mesh.process(rgb_frame)
                
                if results.multi_face_landmarks:
                    face_last_detected = time.time()
                    
                    for face_landmarks in results.multi_face_landmarks:
                        # Calculate metrics
                        ear = calculate_eye_aspect_ratio(face_landmarks.landmark)
                        mar = calculate_mouth_aspect_ratio(face_landmarks.landmark)
                        
                        # Update attention level
                        now = time.time()
                        time_factor = min(1.0, (now - last_attention_update) / 10.0)
                        
                        if ear < EAR_THRESHOLD:
                            attention_level = max(0, attention_level - 5)
                        if mar > MAR_THRESHOLD:
                            attention_level = max(0, attention_level - 3)
                        
                        if ear > EAR_THRESHOLD and mar < MAR_THRESHOLD:
                            attention_level = min(100, attention_level + (10 * time_factor))
                        
                        last_attention_update = now
                        
                        # Draw landmarks
                        for landmark in face_landmarks.landmark:
                            x = int(landmark.x * frame.shape[1])
                            y = int(landmark.y * frame.shape[0])
                            cv2.circle(frame, (x, y), 1, (0, 255, 0), -1)
                        
                        # Display metrics
                        cv2.putText(frame, f"EAR: {ear:.2f}", (10, 30),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                        cv2.putText(frame, f"MAR: {mar:.2f}", (10, 60),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                        cv2.putText(frame, f"Attention: {attention_level}%", (10, 90),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                                    (0, 255, 0) if attention_level > 70 else
                                    (0, 165, 255) if attention_level > 40 else
                                    (0, 0, 255), 2)
                        
                        # Check for drowsiness
                        if ear < EAR_THRESHOLD:
                            if eye_closed_start_time is None:
                                eye_closed_start_time = time.time()
                            
                            elapsed = time.time() - eye_closed_start_time
                            if elapsed >= SLEEP_DURATION:
                                sleeping = True
                                cv2.putText(frame, "SLEEPING DETECTED!", (30, 150),
                                            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
                                if not alarm_on:
                                    pygame.mixer.music.play(-1)
                                    alarm_on = True
                            elif elapsed >= DROWSY_DURATION:
                                cv2.putText(frame, "DROWSINESS ALERT!", (30, 150),
                                            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
                                if not alarm_on:
                                    pygame.mixer.music.play(-1)
                                    alarm_on = True
                        else:
                            eye_closed_start_time = None
                            sleeping = False
                            if alarm_on:
                                pygame.mixer.music.stop()
                                alarm_on = False
                        
                        # Record detection data
                        detection_data.append({
                            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                            'event': 'Sleeping' if sleeping else 'Drowsy' if ear < EAR_THRESHOLD else 'Normal',
                            'ear': ear,
                            'mar': mar,
                            'attention': attention_level,
                            'blink_count': blink_count,
                            'session_duration': time.time() - session_start_time
                        })
                else:
                    cv2.putText(frame, "NO FACE DETECTED", (30, 150),
                                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
                    if alarm_on:
                        pygame.mixer.music.stop()
                        alarm_on = False
                
                # Display FPS
                frame_count += 1
                elapsed_time = time.time() - start_time
                if elapsed_time > 1:
                    fps = frame_count / elapsed_time
                    frame_count = 0
                    start_time = time.time()
                
                cv2.putText(frame, f"FPS: {fps:.2f}", (10, 120),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                
                cv2.imshow("Drowsiness Detection", frame)
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q') or key == 27:  # 'q' or ESC
                    break
                
            except Exception as e:
                logging.error(f"Error processing frame: {e}")
                continue
                
    except Exception as e:
        error_message = f"Error in drowsiness detection thread: {e}"
        logging.error(error_message)
        analysis_result = error_message
    finally:
        if len(detection_data) > 0:
            try:
                log_file = save_detection_data(detection_data)
                analysis_result = analyze_detection_results(log_file)
            except Exception as e:
                error_message = f"Error generating analysis: {e}"
                logging.error(error_message)
                analysis_result = error_message
        else:
            analysis_result = "No detection data was collected."
        detection_complete = True
        if 'cap' in locals():
            cap.release()
        cv2.destroyAllWindows()
    logging.info("Drowsiness detection thread finished.")

# Constants for drowsiness detection
EAR_THRESHOLD = 0.25
MAR_THRESHOLD = 0.6
DROWSY_DURATION = 2
SLEEP_DURATION = 5

GOOGLE_API_KEY = "AIzaSyDziqwfXfFzsHhQVkUy2dSgjujSu0mkrSQ"  # Replace with your actual API key
genai.configure(api_key=GOOGLE_API_KEY)
model = genai.GenerativeModel('gemini-1.5-flash')

def analyze_detection_results(log_file):
    try:
        # Read the log file
        with open(log_file, 'r') as f:
            log_data = f.read()
        
        # Calculate statistics from detection data
        total_ear = 0
        total_mar = 0
        drowsy_count = 0
        sleeping_count = 0
        blink_count = 0
        session_duration = 0
        data_points = 0

        for entry in detection_data:
            total_ear += entry['ear']
            total_mar += entry['mar']
            if entry['event'] == 'Drowsy':
                drowsy_count += 1
            elif entry['event'] == 'Sleeping':
                sleeping_count += 1
            blink_count = entry['blink_count']
            session_duration = entry['session_duration']
            data_points += 1

        average_ear = total_ear / data_points if data_points > 0 else 0
        average_mar = total_mar / data_points if data_points > 0 else 0
        
        # Prepare prompt for Gemini Flash
        prompt = f"""
        Analyze this drowsiness detection data and provide a concise report:
        
        {log_data}
        
        Format your response in these sections:
        1. Alertness Score (0-100)
        2. Key Findings (max 3 points)
        3. Recommendations (max 2 points)
        4. Safety Status (Safe/At Risk)
        """
        
        # Get analysis from Gemini Flash
        response = model.generate_content(prompt)
        
        # Parse the response to extract structured data
        response_text = response.text
        sections = response_text.split('\n\n')
        
        alertness_score = 0
        key_findings = []
        recommendations = []
        safety_status = "Unknown"
        
        for section in sections:
            if "Alertness Score" in section:
                try:
                    alertness_score = int(section.split(':')[1].strip().split('-')[0])
                except:
                    alertness_score = 50  # Default value if parsing fails
            elif "Key Findings" in section:
                key_findings = [point.strip('- ').strip() for point in section.split('\n')[1:] if point.strip()]
            elif "Recommendations" in section:
                recommendations = [point.strip('- ').strip() for point in section.split('\n')[1:] if point.strip()]
            elif "Safety Status" in section:
                safety_status = section.split(':')[1].strip()

        # Store results in database
        user_id = session.get('user_id')
        if not user_id:
            logging.warning("No user_id found in session, skipping database insertion")
        else:
            conn = get_connection()
            if conn:
                cur = conn.cursor()
                try:
                    # Log the data we're about to insert
                    logging.info(f"Attempting to insert analysis data for user_id: {user_id}")
                    logging.info(f"Data to insert: alertness_score={alertness_score}, "
                               f"key_findings={key_findings}, recommendations={recommendations}, "
                               f"safety_status={safety_status}, session_duration={session_duration}, "
                               f"average_ear={average_ear}, average_mar={average_mar}, "
                               f"blink_count={blink_count}, drowsy_count={drowsy_count}, "
                               f"sleeping_count={sleeping_count}")

                    cur.execute("""
                        INSERT INTO drowsiness_analysis (
                            user_id, alertness_score, key_findings, recommendations,
                            safety_status, session_duration, average_ear, average_mar,
                            blink_count, drowsy_events, sleeping_events
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING id
                    """, (
                        user_id,
                        alertness_score,
                        key_findings,
                        recommendations,
                        safety_status,
                        session_duration,
                        average_ear,
                        average_mar,
                        blink_count,
                        drowsy_count,
                        sleeping_count
                    ))
                    analysis_id = cur.fetchone()[0]
                    conn.commit()
                    logging.info(f"Successfully inserted analysis results with ID: {analysis_id}")
                except Exception as e:
                    logging.error(f"Error storing analysis results: {e}")
                    logging.error(f"SQL State: {e.pgcode if hasattr(e, 'pgcode') else 'N/A'}")
                    logging.error(f"Error Message: {e.pgerror if hasattr(e, 'pgerror') else str(e)}")
                    conn.rollback()
                finally:
                    cur.close()
                    conn.close()
            else:
                logging.error("Failed to establish database connection for analysis storage")

        # Format the response as HTML with better styling
        analysis_html = f"""
        {ANALYSIS_STYLES}
        <div class="analysis-report">
            <h4>Drowsiness Analysis Report</h4>
            <div class="analysis-content">
                <div class="analysis-section">
                    <h5>Alertness Score</h5>
                    <div class="score-display {safety_status.lower()}">
                        {alertness_score}/100
                    </div>
                </div>
                
                <div class="analysis-section">
                    <h5>Key Findings</h5>
                    <ul>
                        {''.join(f'<li>{finding}</li>' for finding in key_findings)}
                    </ul>
                </div>
                
                <div class="analysis-section">
                    <h5>Recommendations</h5>
                    <ul>
                        {''.join(f'<li>{rec}</li>' for rec in recommendations)}
                    </ul>
                </div>
                
                <div class="analysis-section">
                    <h5>Safety Status</h5>
                    <div class="status-badge {safety_status.lower()}">
                        {safety_status}
                    </div>
                </div>
                
                <div class="analysis-section">
                    <h5>Session Statistics</h5>
                    <table class="stats-table">
                        <tr>
                            <td>Session Duration:</td>
                            <td>{session_duration:.2f} seconds</td>
                        </tr>
                        <tr>
                            <td>Average EAR:</td>
                            <td>{average_ear:.4f}</td>
                        </tr>
                        <tr>
                            <td>Average MAR:</td>
                            <td>{average_mar:.4f}</td>
                        </tr>
                        <tr>
                            <td>Blink Count:</td>
                            <td>{blink_count}</td>
                        </tr>
                        <tr>
                            <td>Drowsy Events:</td>
                            <td>{drowsy_count}</td>
                        </tr>
                        <tr>
                            <td>Sleeping Events:</td>
                            <td>{sleeping_count}</td>
                        </tr>
                    </table>
                </div>
            </div>
            <p class="analysis-timestamp"><em>Analysis generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</em></p>
        </div>
        """
        
        return analysis_html
        
    except Exception as e:
        logging.error(f"Error in analysis: {e}")
        return f"""
        {ANALYSIS_STYLES}
        <div class="analysis-error">
            <h4>Error Generating Analysis</h4>
            <p>An error occurred while analyzing the detection data: {str(e)}</p>
            <p>Please try again or check the system logs for more details.</p>
        </div>
        """

def save_detection_data(data):
    try:
        # Create logs directory if it doesn't exist
        os.makedirs('logs', exist_ok=True)
        
        # Generate log filename with timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        log_file = f'logs/detection_log_{timestamp}.txt'
        
        # Write data to log file
        with open(log_file, 'w') as f:
            for entry in data:
                f.write(f"Timestamp: {entry['timestamp']}\n")
                f.write(f"Event: {entry['event']}\n")
                f.write(f"EAR: {entry['ear']:.2f}\n")
                f.write(f"MAR: {entry['mar']:.2f}\n")
                f.write(f"Attention Level: {entry['attention']}%\n")
                f.write(f"Blink Count: {entry['blink_count']}\n")
                f.write(f"Session Duration: {entry['session_duration']:.2f}s\n")
                f.write("-" * 50 + "\n")
        
        return log_file
        
    except Exception as e:
        logging.error(f"Error saving detection data: {e}")
        return None

@app.route('/stop_detection', methods=['POST'])
def stop_detection():
    global detection_data

    if 'detection_data' not in globals():
        return jsonify({'error': 'No detection data available'})

    log_file = save_detection_data(detection_data)
    analysis = analyze_detection_results(log_file)

    detection_data = []

    return jsonify({
        'message': 'Detection stopped successfully',
        'analysis': analysis
    })

@app.route('/update_location')
def update_location():
    try:
        vehicle_id = request.args.get('vehicle_id')
        lat = request.args.get('lat')
        lng = request.args.get('lng')
        
        if not all([vehicle_id, lat, lng]):
            return jsonify({
                'status': 'error',
                'message': 'Missing required parameters'
            }), 400
            
        # Create Google Maps URL
        location_url = f'https://www.google.com/maps?q={lat},{lng}'
        
        conn = get_connection()
        if conn:
            cur = conn.cursor()
            try:
                # Update location in database
                cur.execute("""
                    INSERT INTO vehicle_locations (vehicle_id, location)
                    VALUES (%s, %s)
                    ON CONFLICT (vehicle_id) DO UPDATE 
                    SET location = EXCLUDED.location,
                        timestamp = CURRENT_TIMESTAMP
                """, (vehicle_id, location_url))
                conn.commit()
                logging.info(f"Location updated for vehicle {vehicle_id}: {location_url}")
                return jsonify({
                    'status': 'success',
                    'message': 'Location updated successfully'
                })
            except Exception as e:
                logging.error(f"Error updating location: {e}")
                conn.rollback()
                return jsonify({
                    'status': 'error',
                    'message': 'Error updating location'
                }), 500
            finally:
                cur.close()
                conn.close()
        else:
            return jsonify({
                'status': 'error',
                'message': 'Database connection failed'
            }), 500
    except Exception as e:
        logging.error(f"Error in update_location: {e}")
        return jsonify({
            'status': 'error',
            'message': 'Internal server error'
        }), 500

@app.route('/check_locations')
def check_locations():
    try:
        conn = get_connection()
        if conn:
            cur = conn.cursor()
            cur.execute("""
                SELECT vehicle_id, location, timestamp 
                FROM vehicle_locations 
                ORDER BY timestamp DESC
            """)
            locations = cur.fetchall()
            cur.close()
            conn.close()
            
            result = []
            for loc in locations:
                result.append({
                    'vehicle_id': loc[0],
                    'location': loc[1],
                    'timestamp': loc[2].strftime('%Y-%m-%d %H:%M:%S')
                })
            
            return jsonify({
                'status': 'success',
                'locations': result
            })
    except Exception as e:
        logging.error(f"Error checking locations: {e}")
        return jsonify({
            'status': 'error',
            'message': str(e)
        }), 500

@app.route('/test_camera')
def test_camera():
    try:
        # Try to open camera
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return jsonify({
                'status': 'error',
                'message': 'Could not open camera'
            })
        
        # Try to read a frame
        ret, frame = cap.read()
        if not ret:
            cap.release()
            return jsonify({
                'status': 'error',
                'message': 'Could not read frame from camera'
            })
        
        # If we get here, camera is working
        cap.release()
        return jsonify({
            'status': 'success',
            'message': 'Camera is working'
        })
    except Exception as e:
        logging.error(f"Camera test error: {e}")
        return jsonify({
            'status': 'error',
            'message': f'Camera test failed: {str(e)}'
        })

@app.route('/admin/dashboard')
def admin_dashboard():
    if not session.get('admin'):
        return redirect('/login')
        
    try:
        conn = get_connection()
        if not conn:
            logging.error("Failed to establish database connection in admin dashboard")
            flash("Database connection failed. Please try again.")
            return redirect('/login')

        cur = conn.cursor()
        
        try:
            # Get filter parameters with empty defaults
            location = request.args.get('location', '')
            vehicle_type = request.args.get('vehicle_type', '')
            min_price = request.args.get('min_price', '')
            max_price = request.args.get('max_price', '')
            condition = request.args.get('condition', '')
            year = request.args.get('year', '')
            
            # Base query to get all vehicles with user information
            query = """
                SELECT u.username, u.email, v.car_name, v.number_plate, v.photo_filename,
                       v.vehicle_type, v.vehicle_price, v.vehicle_location, v.vehicle_color,
                       v.vehicle_year, v.vehicle_mileage, v.vehicle_condition
                FROM users u
                JOIN vehicles v ON u.id = v.user_id
                WHERE 1=1
            """
            params = []
            
            # Add filters only if they are provided
            if location:
                query += " AND v.vehicle_location ILIKE %s"
                params.append(f'%{location}%')
            if vehicle_type:
                query += " AND v.vehicle_type = %s"
                params.append(vehicle_type)
            if min_price:
                query += " AND v.vehicle_price >= %s"
                params.append(float(min_price))
            if max_price:
                query += " AND v.vehicle_price <= %s"
                params.append(float(max_price))
            if condition:
                query += " AND v.vehicle_condition = %s"
                params.append(condition)
            if year:
                query += " AND v.vehicle_year = %s"
                params.append(int(year))
                
            # Order by username for consistent display
            query += " ORDER BY u.username"
            
            logging.info(f"Executing query: {query}")
            logging.info(f"With parameters: {params}")
            
            cur.execute(query, params)
            users = cur.fetchall()
            logging.info(f"Found {len(users)} users")
            
            # Get unique values for filter dropdowns
            cur.execute("SELECT DISTINCT vehicle_type FROM vehicles WHERE vehicle_type IS NOT NULL ORDER BY vehicle_type")
            vehicle_types = [row[0] for row in cur.fetchall()]
            
            cur.execute("SELECT DISTINCT vehicle_condition FROM vehicles WHERE vehicle_condition IS NOT NULL ORDER BY vehicle_condition")
            conditions = [row[0] for row in cur.fetchall()]
            
            cur.execute("SELECT DISTINCT vehicle_location FROM vehicles WHERE vehicle_location IS NOT NULL ORDER BY vehicle_location")
            locations = [row[0] for row in cur.fetchall()]
            
            return render_template('admin_dashboard.html', 
                                 users=users,
                                 vehicle_types=vehicle_types,
                                 conditions=conditions,
                                 locations=locations,
                                 current_filters={
                                     'location': location,
                                     'vehicle_type': vehicle_type,
                                     'min_price': min_price,
                                     'max_price': max_price,
                                     'condition': condition,
                                     'year': year
                                 })
        except Exception as e:
            logging.error(f"Error executing database queries: {e}")
            flash(f"Error loading data: {str(e)}")
            return redirect('/login')
        finally:
            cur.close()
            conn.close()
    except Exception as e:
        logging.error(f"Error in admin dashboard: {e}")
        flash(f"Error loading dashboard data: {str(e)}")
        return redirect('/login')

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin', None)
    return redirect('/login')

def generate_dummy_vehicle_image(car_name, color, save_path):
    try:
        # Create a blank image with a gradient background
        img = np.zeros((400, 600, 3), dtype=np.uint8)
        
        # Create a gradient background
        for i in range(400):
            color_value = int(255 * (1 - i/400))
            img[i, :] = [color_value, color_value, color_value]
        
        # Add car name text
        font = cv2.FONT_HERSHEY_SIMPLEX
        text = f"{car_name}"
        text_size = cv2.getTextSize(text, font, 1, 2)[0]
        text_x = (600 - text_size[0]) // 2
        text_y = 200
        cv2.putText(img, text, (text_x, text_y), font, 1, (0, 0, 0), 2)
        
        # Add color text
        color_text = f"Color: {color}"
        color_text_size = cv2.getTextSize(color_text, font, 0.7, 2)[0]
        color_text_x = (600 - color_text_size[0]) // 2
        cv2.putText(img, color_text, (color_text_x, text_y + 50), font, 0.7, (0, 0, 0), 2)
        
        # Save the image
        cv2.imwrite(save_path, img)
        return True
    except Exception as e:
        logging.error(f"Error generating dummy image: {e}")
        return False

def create_admin_user(username, email, password):
    try:
        conn = get_connection()
        if conn:
            cur = conn.cursor()
            try:
                # Check if admin already exists
                cur.execute("SELECT * FROM admins WHERE email = %s", (email,))
                if cur.fetchone():
                    logging.warning(f"Admin with email {email} already exists")
                    return False

                # Insert new admin
                cur.execute("""
                    INSERT INTO admins (username, email, password)
                    VALUES (%s, %s, %s)
                """, (username, email, password))
                
                conn.commit()
                logging.info(f"Admin user created successfully: {username}")
                return True
            except Exception as e:
                logging.error(f"Error creating admin user: {e}")
                conn.rollback()
                return False
            finally:
                cur.close()
                conn.close()
        else:
            logging.error("Failed to establish database connection")
            return False
    except Exception as e:
        logging.error(f"Unexpected error in create_admin_user: {e}")
        return False

@app.route('/create_admin', methods=['GET', 'POST'])
def create_admin():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        if not all([username, email, password]):
            flash("All fields are required")
            return render_template('create_admin.html')
            
        if create_admin_user(username, email, password):
            flash("Admin user created successfully!")
            return redirect('/login')
        else:
            flash("Failed to create admin user")
            return render_template('create_admin.html')
            
    return render_template('create_admin.html')

# Create a default admin user when the application starts
def create_default_admin():
    default_admin = {
        'username': 'admin',
        'email': 'admin@veyron.com',
        'password': 'admin123'  # You should change this password
    }
    create_admin_user(**default_admin)

def insert_sample_analysis_data():
    try:
        conn = get_connection()
        if conn:
            cur = conn.cursor()
            try:
                # Sample data for different scenarios
                sample_data = [
                    {
                        'user_id': 1,  # Assuming user_id 1 exists
                        'alertness_score': 85,
                        'key_findings': [
                            'Good alertness levels maintained throughout the session',
                            'Regular blinking pattern observed',
                            'No signs of drowsiness detected'
                        ],
                        'recommendations': [
                            'Continue maintaining good driving habits',
                            'Take regular breaks every 2 hours'
                        ],
                        'safety_status': 'Safe',
                        'session_duration': 1800.0,  # 30 minutes
                        'average_ear': 0.2850,
                        'average_mar': 0.3500,
                        'blink_count': 45,
                        'drowsy_events': 0,
                        'sleeping_events': 0
                    },
                    {
                        'user_id': 1,
                        'alertness_score': 65,
                        'key_findings': [
                            'Moderate alertness levels with some fluctuations',
                            'Increased blink rate detected',
                            'Occasional signs of fatigue'
                        ],
                        'recommendations': [
                            'Consider taking a short break',
                            'Ensure proper ventilation in vehicle'
                        ],
                        'safety_status': 'At Risk',
                        'session_duration': 2400.0,  # 40 minutes
                        'average_ear': 0.2500,
                        'average_mar': 0.4200,
                        'blink_count': 60,
                        'drowsy_events': 3,
                        'sleeping_events': 0
                    },
                    {
                        'user_id': 1,
                        'alertness_score': 45,
                        'key_findings': [
                            'Significant decrease in alertness',
                            'Frequent eye closures detected',
                            'Multiple drowsiness warnings triggered'
                        ],
                        'recommendations': [
                            'Immediate rest required',
                            'Consider alternative transportation'
                        ],
                        'safety_status': 'At Risk',
                        'session_duration': 3600.0,  # 60 minutes
                        'average_ear': 0.2200,
                        'average_mar': 0.4800,
                        'blink_count': 75,
                        'drowsy_events': 8,
                        'sleeping_events': 2
                    },
                    {
                        'user_id': 1,
                        'alertness_score': 90,
                        'key_findings': [
                            'Excellent alertness maintained',
                            'Optimal blinking pattern',
                            'No signs of fatigue'
                        ],
                        'recommendations': [
                            'Continue current driving practices',
                            'Maintain regular sleep schedule'
                        ],
                        'safety_status': 'Safe',
                        'session_duration': 1200.0,  # 20 minutes
                        'average_ear': 0.2950,
                        'average_mar': 0.3200,
                        'blink_count': 30,
                        'drowsy_events': 0,
                        'sleeping_events': 0
                    },
                    {
                        'user_id': 1,
                        'alertness_score': 55,
                        'key_findings': [
                            'Declining alertness levels',
                            'Irregular blinking pattern',
                            'Multiple drowsiness warnings'
                        ],
                        'recommendations': [
                            'Take immediate break',
                            'Consider shorter driving sessions'
                        ],
                        'safety_status': 'At Risk',
                        'session_duration': 3000.0,  # 50 minutes
                        'average_ear': 0.2300,
                        'average_mar': 0.4500,
                        'blink_count': 65,
                        'drowsy_events': 5,
                        'sleeping_events': 1
                    }
                ]

                # Insert sample data
                for data in sample_data:
                    cur.execute("""
                        INSERT INTO drowsiness_analysis (
                            user_id, alertness_score, key_findings, recommendations,
                            safety_status, session_duration, average_ear, average_mar,
                            blink_count, drowsy_events, sleeping_events
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (
                        data['user_id'],
                        data['alertness_score'],
                        data['key_findings'],
                        data['recommendations'],
                        data['safety_status'],
                        data['session_duration'],
                        data['average_ear'],
                        data['average_mar'],
                        data['blink_count'],
                        data['drowsy_events'],
                        data['sleeping_events']
                    ))
                
                conn.commit()
                logging.info("Sample analysis data inserted successfully")
            except Exception as e:
                logging.error(f"Error inserting sample data: {e}")
                conn.rollback()
            finally:
                cur.close()
                conn.close()
        else:
            logging.error("Failed to establish database connection for sample data insertion")
    except Exception as e:
        logging.error(f"Unexpected error in sample data insertion: {e}")

# Call this after database initialization
create_default_admin()
insert_sample_analysis_data()  # Add sample data

@app.route('/analysis_history')
def analysis_history():
    if 'user_id' not in session:
        flash('Please login to view analysis history')
        return redirect('/login')
        
    try:
        conn = get_connection()
        if conn:
            cur = conn.cursor()
            try:
                # Get all analysis records for the current user
                cur.execute("""
                    SELECT id, alertness_score, key_findings, recommendations,
                           safety_status, analysis_timestamp, session_duration,
                           average_ear, average_mar, blink_count, drowsy_events,
                           sleeping_events
                    FROM drowsiness_analysis
                    WHERE user_id = %s
                    ORDER BY analysis_timestamp DESC
                """, (session['user_id'],))
                
                analyses = cur.fetchall()
                
                # Format the data for display
                formatted_analyses = []
                for analysis in analyses:
                    formatted_analyses.append({
                        'id': analysis[0],
                        'alertness_score': analysis[1],
                        'key_findings': analysis[2],
                        'recommendations': analysis[3],
                        'safety_status': analysis[4],
                        'timestamp': analysis[5].strftime('%Y-%m-%d %H:%M:%S'),
                        'session_duration': f"{analysis[6]:.2f} seconds",
                        'average_ear': f"{analysis[7]:.4f}",
                        'average_mar': f"{analysis[8]:.4f}",
                        'blink_count': analysis[9],
                        'drowsy_events': analysis[10],
                        'sleeping_events': analysis[11]
                    })
                
                return render_template('analysis_history.html', analyses=formatted_analyses)
                
            except Exception as e:
                logging.error(f"Error fetching analysis history: {e}")
                flash('Error loading analysis history')
                return redirect('/index')
            finally:
                cur.close()
                conn.close()
        else:
            flash('Database connection failed')
            return redirect('/index')
    except Exception as e:
        logging.error(f"Error in analysis history: {e}")
        flash('An error occurred')
        return redirect('/index')

# Add CSS for analysis history
ANALYSIS_HISTORY_STYLES = """
<style>
.analysis-history {
    max-width: 1200px;
    margin: 20px auto;
    padding: 20px;
}

.analysis-card {
    background: #fff;
    border-radius: 8px;
    box-shadow: 0 2px 4px rgba(0,0,0,0.1);
    margin-bottom: 20px;
    padding: 20px;
}

.analysis-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 15px;
    padding-bottom: 10px;
    border-bottom: 1px solid #eee;
}

.analysis-timestamp {
    color: #666;
    font-size: 0.9em;
}

.analysis-score {
    font-size: 1.5em;
    font-weight: bold;
    text-align: center;
    padding: 10px;
    border-radius: 4px;
    margin: 10px 0;
}

.analysis-score.safe {
    background: #d4edda;
    color: #155724;
}

.analysis-score.at-risk {
    background: #f8d7da;
    color: #721c24;
}

.analysis-stats {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 15px;
    margin-top: 15px;
}

.stat-item {
    background: #f8f9fa;
    padding: 10px;
    border-radius: 4px;
}

.stat-label {
    font-weight: bold;
    color: #495057;
}

.stat-value {
    color: #212529;
    margin-top: 5px;
}

.no-analyses {
    text-align: center;
    padding: 40px;
    color: #666;
}
</style>
"""

if __name__ == '__main__':
    app.run(host='0.0.0.0', debug=True)
