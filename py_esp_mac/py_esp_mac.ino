// draft code:
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <Adafruit_Fingerprint.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include <HardwareSerial.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ArduinoJson.h>

// LCD setup
LiquidCrystal_I2C lcd(0x27, 16, 2);

// Fingerprint setup
HardwareSerial mySerial(2);  // RX=16, TX=17
Adafruit_Fingerprint finger(&mySerial);

// GSM setup
#define GSM_TX 7
#define GSM_RX 6
#define GSM_PWR 4
HardwareSerial gsm(1);
String gsm_response = "";

// BLE setup
#define SERVICE_UUID           "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
#define CHARACTERISTIC_UUID_RX "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"
#define CHARACTERISTIC_UUID_TX "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"

BLEServer* pServer = nullptr;
BLECharacteristic* pTxCharacteristic;
bool deviceConnected = false;
bool oldDeviceConnected = false;

// Access control
const int accessPin = 10;
int failedAttempts = 3;
bool systemLocked = false;
unsigned long lockStartTime = 0;
const int lockoutDuration = 30000;

// WiFi and Web Server setup
const char* ssid = "Galaxy12";
const char* password = "12345678";
WebServer server(80);
String bleCode = "";  // Default BLE password

class SimpleServerCallbacks : public BLEServerCallbacks {
  void onConnect(BLEServer*) { deviceConnected = true; }
  void onDisconnect(BLEServer*) { deviceConnected = false; }
};

void denyAccess() {
  failedAttempts--;
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Access denied");
  delay(1000);

  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Try again");
  lcd.setCursor(0, 1);
  lcd.print(failedAttempts);
  lcd.print(" attempts left");
  delay(1500);

  if (failedAttempts <= 0) {
    systemLocked = true;
    lockStartTime = millis();
    handleLockoutAlert();
  }
}

class SimpleCallbacks : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic* characteristic) {
    String value = String(characteristic->getValue().c_str());
    value.trim();
    String reply;

    if (value == bleCode) {
      digitalWrite(accessPin, HIGH);
      reply = "Access granted via BLE";
      lcd.clear();
      lcd.setCursor(0, 0);
      lcd.print("Access granted");
      lcd.setCursor(0, 1);
      lcd.print("via BLE");
      delay(3000);
      lcd.clear();
      lcd.setCursor(0,0);
      lcd.print("Welcome");
      delay(100);
      lcd.setCursor(0,1);
      lcd.print("onboard");


      digitalWrite(accessPin, HIGH);
      // delay(1000000);
    } else {
      reply = "Wrong password";
      denyAccess();
    }

    pTxCharacteristic->setValue(reply.c_str());
    pTxCharacteristic->notify();
  }
};

void handleSetBleCode() {
  if (server.method() == HTTP_POST && server.hasArg("plain")) {
    String body = server.arg("plain");
    StaticJsonDocument<200> doc;
    DeserializationError error = deserializeJson(doc, body);

    if (!error && doc.containsKey("blecode")) {
      bleCode = doc["blecode"].as<String>();
      Serial.println("\u2705 BLE Code Updated: " + bleCode);
      server.send(200, "text/plain", "BLE code set");
    } else {
      Serial.println("\u274C Invalid JSON received.");
      server.send(400, "text/plain", "Invalid JSON");
    }
  } else {
    server.send(405, "text/plain", "Method Not Allowed");
  }
}

void handleLEDRequest() {
  if (server.hasArg("state")) {
    String state = server.arg("state");
    if (state == "1") {
      digitalWrite(accessPin, HIGH);  // Abnormal state: Activate device
      Serial.println("Received state=1 -> accessPin ON");
    } else if (state == "0") {
      digitalWrite(accessPin, LOW);   // Normal state: Deactivate device
      Serial.println("Received state=0 -> accessPin OFF");
    } else {
      Serial.println("Invalid state received");
    }
    server.send(200, "text/plain", "State updated");
  } else {
    server.send(400, "text/plain", "Missing 'state' parameter");
  }
}


void powerOnEC200U() {
  digitalWrite(GSM_PWR, HIGH);
  delay(1000);
  digitalWrite(GSM_PWR, LOW);
}

bool getResponse(String cmd, String expected, int timeout) {
  Serial.println("Sending: " + cmd);
  unsigned long t = millis();
  gsm_response = "";
  gsm.println(cmd);

  while (millis() - t < timeout) {
    while (gsm.available()) {
      gsm_response += gsm.readStringUntil('\n');
      gsm_response.trim();
      Serial.println("Received: " + gsm_response);
      if (gsm_response.indexOf(expected) != -1) return true;
    }
  }
  Serial.println("Timeout or unexpected response.");
  return false;
}

bool initializeGSM() {
  return getResponse("AT", "OK", 2000) &&
         getResponse("ATE0", "OK", 2000) &&
         getResponse("AT+CMGF=1", "OK", 2000) &&
         getResponse("AT+CSCS=\"GSM\"", "OK", 2000) &&
         getResponse("AT+CLIP=1", "OK", 2000) &&
         getResponse("AT+CVHU=0", "OK", 2000) &&
         getResponse("AT+CTZU=1", "OK", 2000) &&
         getResponse("AT+CSQ", "OK", 2000) &&
         getResponse("AT+CREG?", "OK", 2000) &&
         getResponse("AT+CGREG?", "OK", 2000) &&
         getResponse("AT+CMGD=1,4", "OK", 2000) &&
         getResponse("AT+QURCCFG=\"urcport\",\"uart1\"", "OK", 2000);
}

void sendSMS(String number, String message) {
  Serial.println("Sending SMS to " + number);
  if (!getResponse("AT+CMGF=1", "OK", 2000)) return;
  if (!getResponse("AT+CMGS=\"" + number + "\"", ">", 5000)) return;
  gsm.print(message);
  delay(1000);
  gsm.write(26);
  delay(10000);
  Serial.println("Message sent.");
}

float convertToDecimalDegrees(String coord, bool isLat) {
  int degLen = isLat ? 2 : 3;
  float deg = coord.substring(0, degLen).toFloat();
  float min = coord.substring(degLen).toFloat();
  return deg + (min / 60.0);
}

String getGPSLocation() {
  for (int attempt = 0; attempt < 5; attempt++) {
    Serial.println("Attempt " + String(attempt + 1) + ": Getting GPS location...");
    gsm.println("AT+QGPSLOC=1");
    unsigned long t = millis();
    gsm_response = "";

    while (millis() - t < 3000) {
      if (gsm.available()) {
        gsm_response += gsm.readStringUntil('\n');
        gsm_response.trim();
        if (gsm_response.startsWith("+QGPSLOC:")) {
          gsm_response.replace("+QGPSLOC: ", "");
          int idx = 0;
          String parts[15];
          while (gsm_response.length() > 0 && idx < 14) {
            int comma = gsm_response.indexOf(',');
            if (comma == -1) break;
            parts[idx++] = gsm_response.substring(0, comma);
            gsm_response = gsm_response.substring(comma + 1);
          }
          parts[idx] = gsm_response;

          String latStr = parts[1];
          String latDir = parts[2];
          String lonStr = parts[3];
          String lonDir = parts[4];

          float lat = convertToDecimalDegrees(latStr, true);
          float lon = convertToDecimalDegrees(lonStr, false);
          if (latDir == "S") lat = -lat;
          if (lonDir == "W") lon = -lon;

          return "https://www.google.com/maps?q=" + String(lat, 6) + "," + String(lon, 6);
        }
      }
    }
  }

  return "";
}

void handleLockoutAlert() {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Lockout! SMS...");

  String location = getGPSLocation();
  String message;

  if (location.startsWith("https://www.google.com/maps?q=")) {
    message = "ALERT! Access denied 3 times.\nLocation: " + location;
  } else {
    message = "ALERT! Access denied 3 times.\nLocation not found.";
  }

  sendSMS("+918105747528", message);
  delay(2000);
}

void grantAccess() {
  digitalWrite(accessPin, HIGH);
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Access granted");
  lcd.setCursor(0, 1);
  lcd.print("via fingerprint");
  delay(3000);
  digitalWrite(accessPin, HIGH);
  lcd.clear();
  lcd.setCursor(0,0);
      lcd.print("Welcome");
      delay(100);
      lcd.setCursor(0,1);
      lcd.print("onboard");
}

void checkFingerprint() {
  int p = finger.getImage();
  if (p != FINGERPRINT_OK) return;
  p = finger.image2Tz();
  if (p != FINGERPRINT_OK) return;
  p = finger.fingerSearch();
  if (p == FINGERPRINT_OK) {
    grantAccess();
  } else {
    denyAccess();
  }
  while (finger.getImage() != FINGERPRINT_NOFINGER) {
    delay(10);
  }
}

void showCountdown(unsigned long secondsRemaining) {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("System Locked");
  lcd.setCursor(0, 1);
  lcd.print("Wait: ");
  lcd.print(secondsRemaining);
  lcd.print(" secs");
}

void setup() {
  pinMode(accessPin, OUTPUT);
  pinMode(GSM_PWR, OUTPUT);
  digitalWrite(accessPin, LOW);

  Serial.begin(115200);
  gsm.begin(115200, SERIAL_8N1, GSM_RX, GSM_TX);
  delay(1000);
  powerOnEC200U();
  delay(10000);

  gsm.println("AT+IPR=9600");
  delay(3000);
  gsm.updateBaudRate(9600);
  delay(2000);

  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0); lcd.print("Project");
  delay(500);
  lcd.setCursor(7, 1); lcd.print("Veyron");
  delay(1000);

  WiFi.begin(ssid, password);
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Connecting WiFi...");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\n✅ WiFi Connected");
  Serial.println("IP Address: " + WiFi.localIP().toString());
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("WiFi Connected");
  delay(1000);

  server.on("/set_blecode", HTTP_POST, handleSetBleCode);
  server.on("/led", handleLEDRequest);
  server.begin();

  Serial.println("Initializing GSM...");
  if (initializeGSM()) {
    Serial.println("✅ GSM Initialized");
  } else {
    Serial.println("❌ GSM Init Failed");
  }

  Serial.println("Turning on GPS...");
  if (getResponse("AT+QGPSEND", "OK", 2000) && getResponse("AT+QGPS=1", "OK", 5000)) {
    Serial.println("✅ GPS Initialized");
  } else {
    Serial.println("❌ GPS Init Failed");
  }

  lcd.clear();
  lcd.setCursor(0, 0); lcd.print("by");
  delay(500);
  lcd.setCursor(3, 1); lcd.print("Team elevate");
  delay(1000);
  lcd.clear();

  mySerial.begin(57600, SERIAL_8N1, 16, 17);
  finger.begin(57600);
  delay(1000);

  if (finger.verifyPassword()) {
    lcd.setCursor(0, 0);
    lcd.print("Place finger or");
    lcd.setCursor(0, 1);
    lcd.print("access via BLE");
  } else {
    lcd.setCursor(0, 1);
    lcd.print("Sensor Error");
    while (1) delay(1);
  }

  BLEDevice::init("ESP32S3-LED");
  pServer = BLEDevice::createServer();
  pServer->setCallbacks(new SimpleServerCallbacks());
  BLEService* pService = pServer->createService(SERVICE_UUID);
  pTxCharacteristic = pService->createCharacteristic(CHARACTERISTIC_UUID_TX, BLECharacteristic::PROPERTY_NOTIFY);
  pTxCharacteristic->addDescriptor(new BLE2902());
  BLECharacteristic* pRxCharacteristic = pService->createCharacteristic(CHARACTERISTIC_UUID_RX, BLECharacteristic::PROPERTY_WRITE);
  pRxCharacteristic->setCallbacks(new SimpleCallbacks());
  pService->start();
  BLEDevice::getAdvertising()->addServiceUUID(SERVICE_UUID);
  BLEDevice::getAdvertising()->start();
}

void loop() {
  server.handleClient();
  if (!deviceConnected && oldDeviceConnected) {
    delay(500);
    pServer->startAdvertising();
    oldDeviceConnected = false;
  }
  if (deviceConnected && !oldDeviceConnected) {
    oldDeviceConnected = true;
  }
  if (systemLocked) {
    unsigned long elapsed = millis() - lockStartTime;
    if (elapsed < lockoutDuration) {
      showCountdown((lockoutDuration - elapsed) / 1000);
      delay(500);
      return;
    } else {
      ESP.restart();
    }
  }
  checkFingerprint();
}