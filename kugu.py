from flask import Flask, render_template, request, redirect, flash, session, jsonify
import google.generativeai as genai
from datetime import datetime
import csv
import os
import psycopg2
import requests
import threading
import cv2
import dlib
import time
import pygame
import numpy as np
from scipy.spatial import distance as dist
from collections import deque
from werkzeug.utils import secure_filename
import logging  # Import the logging module

app = Flask(__name__)
app.secret_key = 'f9b3c7d1e5e54acb8d307d2e98db4c1d'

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

ESP32_IP = "192.168.11.47"  # Replace with your ESP32 IP
ESP32_PORT = 80

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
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
        return None  # Important: Return None on failure

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/index')
def index():
    user_data = None
    if 'user_email' in session:
        try:
            conn = get_connection()
            if conn: #check if connection was successful
                cur = conn.cursor()
                cur.execute("SELECT * FROM users1234 WHERE email = %s", (session['user_email'],))
                user_record = cur.fetchone()

                if user_record:
                    user_data = {
                        'username': user_record[0],
                        'engine_number': user_record[1],
                        'email': user_record[3],
                        'car_name': user_record[4] if len(user_record) > 4 else None,
                        'number_plate': user_record[5] if len(user_record) > 5 else None,
                        'photo_filename': user_record[6] if len(user_record) > 6 else None,
                    }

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
        username = request.form['username']
        v_id = request.form['v_id']
        password = request.form['password']
        email = request.form['email']
        car_name = request.form['car_name']
        number_plate = request.form['number_plate']

        photo_filename = None
        if 'vehicle_photo' in request.files:
            file = request.files['vehicle_photo']
            logging.debug(f"File received: {file.filename}")

            if file and file.filename != '':
                if allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    photo_filename = f"{username}_{filename}"
                    save_path = os.path.join(app.config['UPLOAD_FOLDER'], photo_filename)
                    logging.debug(f"Saving file to: {save_path}")

                    try:
                        file.save(save_path)
                        logging.info(f"File saved successfully: {photo_filename}")
                    except Exception as e:
                        logging.error(f"Error saving file: {e}")
                        flash(f"Error saving vehicle photo: {e}")
                        return render_template('signup.html')  # Return to form on error

                else:
                    logging.warning(f"File type not allowed: {file.filename}")
                    flash("Only image files (png, jpg, jpeg, gif) are allowed")
                    return render_template('signup.html') # Return to form on error
            else:
                logging.warning("No file selected or empty filename")
        else:
            logging.warning("No 'vehicle_photo' in request.files")

        conn = get_connection()
        if conn: # Check if connection was successful
            cur = conn.cursor()

            try:
                cur.execute("INSERT INTO users1234 (username, v_id, password, email, car_name, number_plate, photo_filename) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                            (username, v_id, password, email, car_name, number_plate, photo_filename))
                conn.commit()
                logging.info("User data inserted successfully.")
            except psycopg2.Error as e:
                conn.rollback()
                logging.error(f"Error inserting user data: {e}")

                try:
                    cur.execute("ALTER TABLE users1234 ADD COLUMN IF NOT EXISTS car_name VARCHAR(255)")
                    cur.execute("ALTER TABLE users1234 ADD COLUMN IF NOT EXISTS number_plate VARCHAR(50)")
                    cur.execute("ALTER TABLE users1234 ADD COLUMN IF NOT EXISTS photo_filename VARCHAR(255)")
                    conn.commit()
                    logging.info("Database table altered successfully (added columns).")

                    cur.execute("INSERT INTO users1234 (username, v_id, password, email, car_name, number_plate, photo_filename) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                                    (username, v_id, password, email, car_name, number_plate, photo_filename))
                    conn.commit()
                    logging.info("User data inserted successfully after altering table.")
                except Exception as ex:
                    flash(f"Database error: {ex}")
                    logging.error(f"Database error: {ex}")
                    cur.close()
                    conn.close()
                    return render_template('signup.html') # Return to form on error

            cur.close()
            conn.close()
            flash("Signup successful! Please login.")
            return redirect('/login')
        else:
            flash("Database connection failed. Please try again.")
            return render_template('signup.html') # Return to form on error

    return render_template('signup.html')

@app.route('/')
def home():
    return redirect('/login')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_connection()
        if conn: # Check if connection was successful
            cur = conn.cursor()
            cur.execute("SELECT * FROM users1234 WHERE email = %s AND password = %s", (email, password))
            user = cur.fetchone()
            cur.close()
            conn.close()

            if user:
                session['user_email'] = email
                flash("Login successful.")
                return redirect('/index')
            else:
                flash("Invalid credentials.")
                logging.warning(f"Invalid login attempt for email: {email}")
        else:
            flash("Database connection failed. Please try again.")
            logging.error("Failed to login because database connection was None")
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

        try:
            send_signal_to_esp32("1")
        except Exception as e:
            logging.warning(f"Could not communicate with ESP32: {e}")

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
    global detection_complete, analysis_result
    return jsonify({
        'status': 'complete' if detection_complete else 'running',
        'analysis': analysis_result if detection_complete else None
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
    pygame.mixer.music.load("C:\\Users\\Yeshwanth\\Downloads\\music.wav")
except pygame.error as e:
    logging.error(f"Error loading music file: {e}. Please ensure the path is correct. Error Details: {e}")

default_volume = 0.5
pygame.mixer.music.set_volume(default_volume)

def eye_aspect_ratio(eye):
    A = dist.euclidean(eye[1], eye[5])
    B = dist.euclidean(eye[2], eye[4])
    C = dist.euclidean(eye[0], eye[3])
    return (A + B) / (2.0 * C)

def mouth_aspect_ratio(mouth):
    A = dist.euclidean(mouth[2], mouth[10])
    B = dist.euclidean(mouth[0], mouth[6])
    return A / B

def get_head_pose(shape, frame):
    image_points = np.array([
        (shape.part(30).x, shape.part(30).y),
        (shape.part(8).x, shape.part(8).y),
        (shape.part(36).x, shape.part(36).y),
        (shape.part(45).x, shape.part(45).y),
        (shape.part(48).x, shape.part(48).y),
        (shape.part(54).x, shape.part(54).y)
    ], dtype="double")

    model_points = np.array([
        (0.0, 0.0, 0.0),
        (0.0, -330.0, -65.0),
        (-225.0, 170.0, -135.0),
        (225.0, 170.0, -135.0),
        (-150.0, -150.0, -125.0),
        (150.0, -150.0, -125.0)
    ])

    focal_length = frame.shape[1]
    center = (frame.shape[1]/2, frame.shape[0]/2)
    camera_matrix = np.array(
        [[focal_length, 0, center[0]],
         [0, focal_length, center[1]],
         [0, 0, 1]], dtype="double")

    dist_coeffs = np.zeros((4, 1))

    try:
        success, rotation_vector, translation_vector = cv2.solvePnP(
            model_points, image_points, camera_matrix, dist_coeffs)
    except Exception as e:
        logging.error(f"Error in solvePnP: {e}")
        return None, None, None  # Return None values to indicate failure

    if not success:
        logging.warning("solvePnP failed to find a solution.")
        return None, None, None

    rotation_matrix, _ = cv2.Rodrigues(rotation_vector)
    euler_angles = cv2.decomposeProjectionMatrix(np.hstack((rotation_matrix, translation_vector)))[6]

    pitch = euler_angles[0, 0]
    yaw = euler_angles[1, 0]
    roll = euler_angles[2, 0]

    return pitch, yaw, roll

detector = dlib.get_frontal_face_detector()
try:
    predictor = dlib.shape_predictor("C:\\dlib_models\\shape_predictor_68_face_landmarks.dat")
except FileNotFoundError:
    logging.error("Error: Shape predictor file not found.  Drowsiness detection will not function without this file.")
    predictor = None  # Set to None to prevent further errors

LEFT_EYE = list(range(42, 48))
RIGHT_EYE = list(range(36, 42))
MOUTH = list(range(48, 68))
EAR_THRESHOLD = 0.25
MAR_THRESHOLD = 0.6
DROWSY_DURATION = 2
SLEEP_DURATION = 5

eye_closed_start_time = None
alarm_on = False
sleeping = False
last_signal_sent = None

ear_history = deque(maxlen=10)

attention_level = 100
last_attention_update = time.time()

frame_count = 0
start_time = time.time()
fps = 0

def send_signal_to_esp32(state):
    try:
        response = requests.get(f"http://{ESP32_IP}:{ESP32_PORT}/led?state={state}", timeout=5)
        logging.info(f"Signal sent to ESP32 with state={state}. Response: {response.status_code}")
        return True
    except requests.exceptions.ConnectTimeout:
        logging.error(f"Connection to ESP32 at {ESP32_IP} timed out.")
        return False
    except requests.exceptions.ConnectionError:
        logging.error(f"Failed to connect to ESP32 at {ESP32_IP}.")
        return False
    except Exception as e:
        logging.error(f"Error sending signal to ESP32: {e}")
        return False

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
    logging.info("Drowsiness detection started.") # Add start log

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        error_message = "Error: Cannot open camera in drowsiness detection thread."
        logging.error(error_message)
        detection_complete = True
        analysis_result = error_message
        return

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                error_message = "Error: Could not read frame. Exiting detection loop."
                logging.error(error_message)
                break

            frame_count += 1
            elapsed_time = time.time() - start_time
            if elapsed_time > 1:
                fps = frame_count / elapsed_time
                frame_count = 0
                start_time = time.time()

            cv2.putText(frame, f"FPS: {fps:.2f}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

            cv2.putText(frame, f"Attention: {attention_level}%", (10, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                        (0, 255, 0) if attention_level > 70 else
                        (0, 165, 255) if attention_level > 40 else
                        (0, 0, 255), 2)

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.equalizeHist(gray)

            if predictor is not None: # Check if predictor is loaded
                faces = detector(gray)
                logging.debug(f"Number of faces detected: {len(faces)}") #log

                if len(faces) == 0:
                    detection_data.append({
                        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                        'event': 'No Face Detected',
                        'ear': 0,
                        'mar': 0,
                        'attention': attention_level
                    })
                    pygame.mixer.music.stop()
                    alarm_on = False
                    sleeping = False
                    eye_closed_start_time = None

                    cv2.putText(frame, "NO FACE DETECTED", (30, 150),
                                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)

                    if time.time() - face_last_detected > 5:
                        if last_signal_sent != "1":
                            send_signal_to_esp32("1")
                            last_signal_sent = "1"
                    elif last_signal_sent != "0":
                        send_signal_to_esp32("0")
                        last_signal_sent = "0"
                else:
                    face_last_detected = time.time()

                    for face in faces:
                        x, y, w, h = face.left(), face.top(), face.width(), face.height()
                        cv2.rectangle(frame, (x, y), (x + w, y + h), (255, 0, 0), 2)

                        landmarks = predictor(gray, face)
                        shape = np.array([(landmarks.part(i).x, landmarks.part(i).y) for i in range(68)])

                        left_eye = np.array([(landmarks.part(n).x, landmarks.part(n).y) for n in LEFT_EYE])
                        right_eye = np.array([(landmarks.part(n).x, landmarks.part(n).y) for n in RIGHT_EYE])
                        mouth = np.array([(landmarks.part(n).x, landmarks.part(n).y) for n in MOUTH])

                        left_ear = eye_aspect_ratio(left_eye)
                        right_ear = eye_aspect_ratio(right_eye)
                        avg_ear = (left_ear + right_ear) / 2.0
                        mar = mouth_aspect_ratio(mouth)

                        ear_history.append(avg_ear)
                        smoothed_ear = sum(ear_history) / len(ear_history)

                        pitch, yaw, roll = get_head_pose(landmarks, frame)

                        cv2.polylines(frame, [left_eye], True, (0, 255, 0), 1)
                        cv2.polylines(frame, [right_eye], True, (0, 255, 0), 1)
                        cv2.polylines(frame, [mouth], True, (0, 255, 0), 1)

                        cv2.putText(frame, f"EAR: {smoothed_ear:.2f}", (10, 90),
                                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                        cv2.putText(frame, f"MAR: {mar:.2f}", (10, 120),
                                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                        if pitch is not None and yaw is not None and roll is not None:
                            cv2.putText(frame, f"Pitch: {pitch:.0f}, Yaw: {yaw:.0f}, Roll: {roll:.0f}", (10, 150),
                                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

                        now = time.time()
                        time_factor = min(1.0, (now - last_attention_update) / 10.0)

                        if smoothed_ear < EAR_THRESHOLD:
                            attention_level = max(0, attention_level - 5)
                        if mar > MAR_THRESHOLD:
                            attention_level = max(0, attention_level - 3)

                        if smoothed_ear > EAR_THRESHOLD and mar < MAR_THRESHOLD:
                            attention_level = min(100, attention_level + (10 * time_factor))

                        last_attention_update = now

                        drowsy = False

                        if smoothed_ear < EAR_THRESHOLD:
                            if eye_closed_start_time is None:
                                eye_closed_start_time = time.time()

                            elapsed = time.time() - eye_closed_start_time
                            logging.debug(f"Eye closed for: {elapsed:.2f} seconds") #log

                            if elapsed >= SLEEP_DURATION:
                                sleeping = True
                                drowsy = True
                                cv2.putText(frame, "SLEEPING DETECTED!", (30, 180),
                                                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
                                pygame.mixer.music.set_volume(1.0)
                                if last_signal_sent != "1":
                                    send_signal_to_esp32("1")
                                    last_signal_sent = "1"
                            elif elapsed >= DROWSY_DURATION:
                                drowsy = True
                                cv2.putText(frame, "DROWSINESS ALERT!", (30, 180),
                                                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 3)
                                pygame.mixer.music.set_volume(default_volume)
                                if last_signal_sent != "1":
                                    send_signal_to_esp32("1")
                                    last_signal_sent = "1"
                        else:
                            eye_closed_start_time = None
                            sleeping = False
                            pygame.mixer.music.set_volume(default_volume)

                        if mar > MAR_THRESHOLD:
                            cv2.putText(frame, "YAWNING DETECTED", (30, 210),
                                            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                            drowsy = True
                            if last_signal_sent != "1":
                                send_signal_to_esp32("1")
                                last_signal_sent = "1"

                        if drowsy:
                            if not alarm_on:
                                pygame.mixer.music.play(-1)
                                alarm_on = True
                        else:
                            pygame.mixer.music.stop()
                            if alarm_on:
                                alarm_on = False
                                if last_signal_sent != "0":
                                    send_signal_to_esp32("0")
                                    last_signal_sent = "0"
                        detection_data.append({ # Moved inside the loop to capture every frame
                            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                            'event': 'Drowsy' if drowsy else 'Normal', # changed the event
                            'ear': smoothed_ear,
                            'mar': mar,
                            'attention': attention_level
                        })
            else:
                cv2.putText(frame, "Predictor Not Loaded", (30, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)

            cv2.imshow("Advanced Drowsiness Detection", frame)
            if cv2.waitKey(1) & 0xFF == ord('q') or cv2.waitKey(1) == 27:
                break
    except Exception as e:
        error_message = f"Error in drowsiness detection thread: {e}"
        logging.error(error_message)
        analysis_result = error_message # Store the error
    finally: #This will always execute.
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
        cap.release()
        cv2.destroyAllWindows()
    logging.info("Drowsiness detection thread finished.")

genai.configure(api_key='AIzaSyAODi_478H5y7_cR2ZVjep7ILECTFvESAA') # Replace with your API key
model = genai.GenerativeModel('gemini-1.5-flash')

def save_detection_data(data):
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f'driver_logs/driver_log_{timestamp}.csv'
    try:
        with open(filename, 'w', newline='') as file:
            writer = csv.writer(file)
            writer.writerow(['Timestamp', 'Event', 'EAR', 'MAR', 'Attention Level'])
            for entry in data:
                writer.writerow([entry['timestamp'], entry['event'],
                                    entry['ear'], entry['mar'], entry['attention']])
        logging.info(f"Detection data saved to {filename}")
        return filename
    except Exception as e:
        logging.error(f"Error saving detection data to CSV: {e}")
        return None

def analyze_detection_results(log_file):
    try:
        with open(log_file, 'r') as file:
            data = list(csv.DictReader(file))
    except Exception as e:
        logging.error(f"Error reading log file: {e}")
        return f"Error reading log file: {e}"

    total_records = len(data)
    if total_records == 0:
        return "No detection data was collected."

    drowsy_count = sum(1 for entry in data if entry['Event'] == 'Drowsy')
    sleeping_count = sum(1 for entry in data if entry['Event'] == 'Sleeping')
    yawning_count = sum(1 for entry in data if entry['Event'] == 'Yawning')

    avg_attention = sum(float(entry['Attention Level']) for entry in data) / total_records

    analysis_prompt = f"""
    Driver Drowsiness Analysis:
    - Total records: {total_records}
    - Drowsy episodes: {drowsy_count}
    - Sleeping episodes: {sleeping_count}
    - Yawning episodes: {yawning_count}
    - Average attention level: {avg_attention:.2f}%

    Please provide a safety assessment and recommendations based on this data.
    """
    try:
        response = model.generate_content(analysis_prompt)
        logging.info("Gemini API called for analysis.")
        return response.text
    except Exception as e:
        error_message = f"Error calling Gemini API: {e}"
        logging.error(error_message)
        return error_message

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

if __name__ == '__main__':
    app.run(debug=True)
