# Project Veyron - Driver Drowsiness Detection System

<div align="center">

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Latest-green.svg)](https://fastapi.tiangolo.com/)
[![Flask](https://img.shields.io/badge/Flask-Latest-red.svg)](https://flask.palletsprojects.com/)
[![OpenCV](https://img.shields.io/badge/OpenCV-4.0+-orange.svg)](https://opencv.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**A comprehensive IoT-based solution for real-time driver drowsiness detection and alert system**

[Features](#features) • [Tech Stack](#tech-stack) • [Installation](#installation) • [Usage](#usage) • [Architecture](#architecture) • [Contributing](#contributing)

</div>

---

## 📋 Overview

**Project Veyron** is an intelligent driver monitoring system that uses computer vision and IoT technologies to detect driver drowsiness in real-time. The system analyzes facial features to identify signs of fatigue, such as prolonged eye closure and yawning, and triggers immediate alerts via audio and visual indicators connected to an ESP32 microcontroller.

This system aims to prevent accidents caused by driver fatigue by providing timely warnings and logging driver behavioral patterns for further analysis.

---

## ✨ Features

### Core Detection Features
- 🚗 **Real-time Drowsiness Detection**: Analyzes eye aspect ratio and mouth movements using computer vision
- 👁️ **Eye Tracking**: Detects prolonged eye closure and blink patterns
- 😴 **Yawn Detection**: Identifies yawning behavior as a fatigue indicator
- 📊 **Behavioral Logging**: Records driver statistics and drowsiness incidents
- 🔔 **Multi-Modal Alerts**: Audio warnings and visual LED indicators

### System Features
- 🌐 **Web Dashboard**: Monitor driver status and view analytics
- 📱 **REST API**: FastAPI-based backend for integration
- 💾 **PostgreSQL Database**: Secure user and incident data storage
- 📝 **Comprehensive Logging**: Detailed CSV logs and detection records
- 🔗 **IoT Integration**: ESP32 microcontroller for hardware control
- 🛡️ **CORS Support**: Cross-origin resource sharing for flexibility

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────┐
│           Web Application (Frontend)             │
│        (Flask Templates + Static Files)          │
└────────────────┬────────────────────────────────┘
                 │
        ┌────────▼────────┐
        │  Flask/FastAPI  │
        │    Backend      │
        └────────┬────────┘
         ┌───────┴────────┐
         │                │
    ┌────▼────┐    ┌─────▼─────┐
    │ OpenCV  │    │ PostgreSQL │
    │ + dlib  │    │ Database   │
    │Detection│    │ (Users,    │
    │Engine   │    │  Incidents)│
    └────┬────┘    └───────────┘
         │
    ┌────▼──────────┐
    │   ESP32 IoT   │
    │ (LEDs, WiFi)  │
    └───────────────┘
```

---

## 🛠️ Tech Stack

### Backend
- **FastAPI**: Modern, fast web framework for building APIs
- **Flask**: Web application framework for frontend
- **Python 3.8+**: Core programming language

### Computer Vision & AI
- **OpenCV**: Real-time computer vision processing
- **dlib**: Face detection and facial landmark detection
- **NumPy**: Numerical computing

### Database
- **PostgreSQL**: Relational database for user management and logs

### IoT & Hardware
- **ESP32**: Microcontroller for LED control and WiFi connectivity
- **Arduino IDE**: Firmware development for ESP32

### Frontend
- **HTML/CSS/JavaScript**: Web interface
- **Static Files**: CSS, JS, images
- **Templates**: Jinja2 templated HTML

### Audio
- **Pygame**: Audio playback for alarm sounds

### Utilities
- **requests**: HTTP library for API calls
- **uvicorn**: ASGI server for FastAPI
- **psycopg2**: PostgreSQL adapter for Python

---

## 📋 Prerequisites

Before you begin, ensure you have the following installed:

- Python 3.8 or higher
- PostgreSQL 12 or higher
- OpenCV (with all dependencies)
- dlib (face detection library)
- ESP32 development environment (Arduino IDE optional)

### System Requirements
- Webcam or camera for video input
- WiFi connectivity for ESP32
- Minimum 2GB RAM
- Windows 10+ / macOS / Linux

---

## 🚀 Installation

### 1. Clone the Repository
```bash
git clone https://github.com/yourusername/project-veyron.git
cd project-veyron
```

### 2. Create Virtual Environment
```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS/Linux
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Python Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure PostgreSQL Database
```bash
# Create database
createdb face_db

# Update database connection in Drowsiness_Detection.py
# Line: conn = psycopg2.connect(database="face_db", user="postgres", password="YOUR_PASSWORD", host="localhost", port="5432")
```

### 5. Download Required Models
```bash
# Download dlib's face shape predictor model and place in static folder
# https://github.com/davisking/dlib-models
```

### 6. Configure ESP32
- Update WiFi credentials in `esp32_drowsiness.ino`:
  ```cpp
  const char* ssid = "YOUR_WIFI_SSID";
  const char* password = "YOUR_WIFI_PASSWORD";
  ```
- Upload the sketch to your ESP32 using Arduino IDE

### 7. Place Audio File
- Add alarm audio file as `static/music.wav`

---

## 📖 Usage

### Running the Web Application
```bash
# Run Flask app with drowsiness detection
python Drowsiness_Detection.py
# Access at http://localhost:5000
```

### Running the FastAPI Backend
```bash
# Run modern API server
python app.py
# Access at http://localhost:8000
# API documentation at http://localhost:8000/docs
```

### Command Line Tools
```bash
# Run route optimization (shortest path finding)
python dms.py
```

---

## 📁 Project Structure

```
project_veyron/
│
├── app.py                          # FastAPI application
├── Drowsiness_Detection.py         # Flask app with detection logic
├── dms.py                          # Route optimization utilities
├── kugu.py                         # Utility functions
├── esp32_drowsiness.ino            # ESP32 firmware
│
├── static/                         # Static files
│   ├── shape_predictor_68_face_landmarks.dat
│   ├── music.wav
│   ├── css/                        # Stylesheets
│   ├── js/                         # JavaScript files
│   └── images/                     # Images
│
├── templates/                      # HTML templates
│   ├── index.html
│   ├── login.html
│   └── dashboard.html
│
├── driver_logs/                    # CSV logs of driver sessions
│   └── driver_log_*.csv
│
├── logs/                           # Detection logs
│   └── detection_log_*.txt
│
├── database.py                     # Database configuration and utilities
├── file_processor.py               # File processing utilities
│
├── py_esp_mac/                     # ESP32 MAC address utilities
│
├── README.md                       # This file
└── requirements.txt                # Python dependencies
```

---

## 🔌 API Endpoints

### FastAPI Endpoints
```
GET  /                                 # Root endpoint
GET  /docs                             # Swagger API documentation
GET  /redoc                            # ReDoc documentation
POST /upload                           # File upload endpoint
GET  /logs                             # Retrieve logs
```

### Flask Endpoints
```
GET  /                                 # Home page
POST /login                            # User login
POST /register                         # User registration
GET  /dashboard                        # Dashboard
GET  /detect                           # Start detection
```

---

## 🔧 Configuration

### ESP32 Configuration
- **WiFi SSID**: Update in `esp32_drowsiness.ino`
- **WiFi Password**: Update in `esp32_drowsiness.ino`
- **Static IP**: Configurable (default: 192.168.11.47)
- **LED Pin**: GPIO 2

### Detection Thresholds
Edit in `Drowsiness_Detection.py`:
```python
EYE_AR_THRESH = 0.25          # Eye aspect ratio threshold
MOUTH_AR_THRESH = 0.79        # Mouth aspect ratio threshold
```

### Database Connection
Update connection string in relevant files:
```python
psycopg2.connect(
    database="face_db",
    user="postgres",
    password="YOUR_PASSWORD",
    host="localhost",
    port="5432"
)
```

---

## 📊 Data Logging

### Driver Logs
- **Location**: `driver_logs/` directory
- **Format**: CSV files with timestamp-based naming
- **Contains**: Driver behavioral data, detection timestamps

### Detection Logs
- **Location**: `logs/` directory
- **Format**: Text files with detailed detection events
- **Contains**: Drowsiness incidents, alerts triggered

Example log entry:
```
2025-05-17 11:13:27 - DROWSINESS DETECTED - Eye Aspect Ratio: 0.18
2025-05-17 11:13:28 - ALARM TRIGGERED - Audio and LED activated
2025-05-17 11:13:35 - USER ALERT ACKNOWLEDGED
```

---

## 🔐 Security Considerations

- ⚠️ Change default passwords in `.ino` and database configs
- 🔒 Use environment variables for sensitive credentials
- 🛡️ Enable HTTPS in production
- 📝 Implement proper authentication/authorization
- 🚫 Validate and sanitize all user inputs

---

## 🚨 Troubleshooting

### Issue: Camera not detected
```bash
# Check if camera is available
python -c "import cv2; cap = cv2.VideoCapture(0); print(cap.isOpened())"
```

### Issue: PostgreSQL connection failed
```bash
# Verify PostgreSQL is running and connection parameters are correct
psql -U postgres -d face_db -h localhost
```

### Issue: ESP32 WiFi connection fails
- Verify WiFi credentials in sketch
- Ensure ESP32 is within WiFi range
- Check WiFi network is 2.4GHz (not 5GHz)

### Issue: dlib model not found
- Download shape predictor model
- Place in `static/` directory
- Verify path in code

---

## 🤝 Contributing

Contributions are welcome! Here's how you can help:

1. **Fork the repository**
2. **Create a feature branch** (`git checkout -b feature/AmazingFeature`)
3. **Commit your changes** (`git commit -m 'Add some AmazingFeature'`)
4. **Push to the branch** (`git push origin feature/AmazingFeature`)
5. **Open a Pull Request**

### Development Guidelines
- Follow PEP 8 style guidelines
- Add comments for complex logic
- Update documentation for new features
- Test thoroughly before submitting PR

---

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## 👨‍💻 Authors

- **Your Name** - *Initial work* - [GitHub Profile](https://github.com/yourusername)

---

## 📞 Support & Contact

- 📧 Email: your.email@example.com
- 🐛 Issues: [GitHub Issues](https://github.com/yourusername/project-veyron/issues)
- 💬 Discussions: [GitHub Discussions](https://github.com/yourusername/project-veyron/discussions)

---

## 🙏 Acknowledgments

- OpenCV community for computer vision libraries
- dlib for face detection and landmark detection
- FastAPI and Flask communities
- ESP32 ecosystem and developers

---

## 📈 Future Enhancements

- [ ] Machine learning model for improved drowsiness detection
- [ ] Mobile app integration
- [ ] Real-time cloud analytics dashboard
- [ ] Driver performance analytics
- [ ] Integration with vehicle CAN bus
- [ ] Multi-camera support
- [ ] Advanced alerting mechanisms
- [ ] Driver behavior prediction

---

## ⚖️ Disclaimer

This project is for educational and research purposes. Users assume full responsibility for the accuracy and reliability of the drowsiness detection system. This system should **NOT** be used as the sole means of accident prevention. Always follow traffic regulations and best driving practices.

---

**Last Updated**: 2025-05-18
**Version**: 1.0.0 
