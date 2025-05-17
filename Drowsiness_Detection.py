from flask import Flask, render_template, request, redirect, url_for, session
import psycopg2
import os
from werkzeug.utils import secure_filename
import threading
import cv2
import dlib
import numpy as np
import pygame
import requests
from collections import deque
import time

app = Flask(__name__)
app.secret_key = 'mysecretkey'

# PostgreSQL connection
conn = psycopg2.connect(database="face_db", user="postgres", password="1234", host="localhost", port="5432")
cur = conn.cursor()
cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY,
        username TEXT,
        password TEXT,
        vehicle_number TEXT,
        photo_filename TEXT
    )
""")
conn.commit()

# Allowed extensions
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

# ESP32 config
ESP32_IP = '192.168.147.66'
esp32_led_url = f'http://{ESP32_IP}/led_on'
esp32_ble_url = f'http://{ESP32_IP}/set_blecode'

# Drowsiness detection setup
predictor_path = os.path.join("static", "shape_predictor_68_face_landmarks.dat")
music_path = os.path.join("static", "music.wav")
pygame.mixer.init()
pygame.mixer.music.load(music_path)

detector = dlib.get_frontal_face_detector()
predictor = dlib.shape_predictor(predictor_path)
cap = cv2.VideoCapture(0)

EYE_AR_THRESH = 0.25
MOUTH_AR_THRESH = 0.79
EYE_AR_CONSEC_FRAMES = 15
MOUTH_AR_CONSEC_FRAMES = 15
VOTE_CONSEC_FRAMES = 20

ear_counter = 0
mar_counter = 0
vote_counter = 0
face_last_detected = time.time()
detection_result = None

ear_history = deque(maxlen=5)
mar_history = deque(maxlen=5)

def eye_aspect_ratio(eye):
    A = np.linalg.norm(eye[1] - eye[5])
    B = np.linalg.norm(eye[2] - eye[4])
    C = np.linalg.norm(eye[0] - eye[3])
    return (A + B) / (2.0 * C)

def mouth_aspect_ratio(mouth):
    A = np.linalg.norm(mouth[13] - mouth[19])
    B = np.linalg.norm(mouth[14] - mouth[18])
    C = np.linalg.norm(mouth[15] - mouth[17])
    D = np.linalg.norm(mouth[12] - mouth[16])
    return (A + B + C) / (3.0 * D)

def drowsiness_detection():
    global detection_result, ear_counter, mar_counter, vote_counter, face_last_detected

    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = detector(gray)

        if len(faces) > 0:
            face_last_detected = time.time()
            for face in faces:
                shape = predictor(gray, face)
                shape_np = np.array([[p.x, p.y] for p in shape.parts()])

                left_eye = shape_np[42:48]
                right_eye = shape_np[36:42]
                mouth = shape_np[48:68]

                left_ear = eye_aspect_ratio(left_eye)
                right_ear = eye_aspect_ratio(right_eye)
                ear = (left_ear + right_ear) / 2.0
                mar = mouth_aspect_ratio(mouth)

                ear_history.append(ear)
                mar_history.append(mar)

                avg_ear = np.mean(ear_history)
                avg_mar = np.mean(mar_history)

                is_drowsy = False
                if avg_ear < EYE_AR_THRESH:
                    ear_counter += 1
                else:
                    ear_counter = 0

                if avg_mar > MOUTH_AR_THRESH:
                    mar_counter += 1
                else:
                    mar_counter = 0

                if ear_counter >= EYE_AR_CONSEC_FRAMES or mar_counter >= MOUTH_AR_CONSEC_FRAMES:
                    vote_counter += 1
                else:
                    vote_counter = 0

                if vote_counter >= VOTE_CONSEC_FRAMES:
                    detection_result = "DROWSY"
                    if not pygame.mixer.music.get_busy():
                        pygame.mixer.music.play()
                    try:
                        requests.get(esp32_led_url, timeout=1)
                    except requests.exceptions.RequestException:
                        pass
                else:
                    detection_result = "NOT DROWSY"

        else:
            if time.time() - face_last_detected > 3:
                detection_result = "FACE NOT DETECTED"
                pygame.mixer.music.stop()

@app.route('/', methods=['GET', 'POST'])
def index():
    if 'username' in session:
        username = session['username']
        cur.execute("SELECT * FROM users WHERE username = %s", (username,))
        user_data = cur.fetchone()
        detection_message = detection_result or ""
        return render_template('index.html', user_data=user_data, detection_message=detection_message)
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username, password = request.form['username'], request.form['password']
        cur.execute("SELECT * FROM users WHERE username = %s AND password = %s", (username, password))
        if cur.fetchone():
            session['username'] = username
            return redirect(url_for('index'))
        return render_template('login.html', error='Invalid credentials')
    return render_template('login.html')

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username, password = request.form['username'], request.form['password']
        cur.execute("SELECT * FROM users WHERE username = %s", (username,))
        if cur.fetchone():
            return render_template('signup.html', error='Username already exists')
        cur.execute("INSERT INTO users (username, password) VALUES (%s, %s)", (username, password))
        conn.commit()
        return redirect(url_for('login'))
    return render_template('signup.html')

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))

@app.route('/upload', methods=['POST'])
def upload_photo():
    if 'photo' not in request.files or 'username' not in session:
        return redirect(url_for('index'))

    photo = request.files['photo']
    if photo and '.' in photo.filename and photo.filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS:
        filename = secure_filename(photo.filename)
        filepath = os.path.join('static', 'vehicle_photos', filename)
        photo.save(filepath)

        vehicle_number = request.form.get('vehicle_number')
        cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS vehicle_number TEXT")
        cur.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS photo_filename TEXT")
        cur.execute("UPDATE users SET vehicle_number = %s, photo_filename = %s WHERE username = %s",
                    (vehicle_number, filename, session['username']))
        conn.commit()
    return redirect(url_for('index'))

@app.route('/set_blecode', methods=['POST'])
def set_blecode():
    code = request.form.get('blecode')
    if code:
        try:
            requests.post(esp32_ble_url, data={'blecode': code}, timeout=1)
        except requests.exceptions.RequestException:
            pass
    return redirect(url_for('index'))

if __name__ == '__main__':
    t = threading.Thread(target=drowsiness_detection)
    t.daemon = True
    t.start()
    app.run(debug=True)
