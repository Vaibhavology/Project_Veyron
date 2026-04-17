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
#include <ESP_Mail_Client.h>

// Forward declaration of callback function
void sendCallback(SendStatus msg);

LiquidCrystal_I2C lcd(0x27, 16, 2);
HardwareSerial mySerial(2);  // RX=16, TX=17
Adafruit_Fingerprint finger(&mySerial);

#define GSM_TX 7
#define GSM_RX 6
#define GSM_PWR 4
HardwareSerial gsm(1);

#define SERVICE_UUID           "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
#define CHARACTERISTIC_UUID_RX "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"
#define CHARACTERISTIC_UUID_TX "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"

BLEServer* pServer = nullptr;
BLECharacteristic* pTxCharacteristic;
bool deviceConnected = false;
bool oldDeviceConnected = false;

const int accessPin = 10;
int failedAttempts = 3;
bool systemLocked = false;
unsigned long lockStartTime = 0;
const int lockoutDuration = 30000;

const char* ssid = "Galaxy12";
const char* password = "12345678";
WebServer server(80);
String bleCode = "";
const int drowsinessLedPin = accessPin;

// Email configuration
#define SMTP_HOST "smtp.gmail.com"
#define SMTP_PORT 587
#define AUTHOR_EMAIL "yeshwanth9750@gmail.com"
#define AUTHOR_PASSWORD "ofka udxv ogls qgal"
#define RECIPIENT_EMAIL "vaibhavsu24@gmail.com"

// Email sending timeout
#define EMAIL_TIMEOUT 10000  // 10 seconds timeout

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
      lcd.setCursor(0, 0);
      lcd.print("Welcome");
      delay(100);
      lcd.setCursor(0, 1);
      lcd.print("onboard");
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
      Serial.println("BLE Code Updated: " + bleCode);
      server.send(200, "text/plain", "BLE code set");
    } else {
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
      digitalWrite(accessPin, HIGH);
    } else if (state == "0") {
      digitalWrite(accessPin, LOW);
    }
    server.send(200, "text/plain", "State updated");
  } else {
    server.send(400, "text/plain", "Missing 'state' parameter");
  }
}

void sendSMS(String number, String message) {
  Serial.println("Sending SMS...");

  gsm.println("AT");
  delay(1000);
  while (gsm.available()) {
    Serial.write(gsm.read());
  }

  gsm.println("AT+CMGF=1");  // Text mode
  delay(1000);
  while (gsm.available()) {
    Serial.write(gsm.read());
  }

  gsm.print("AT+CMGS=\"");
  gsm.print(number);
  gsm.println("\"");
  delay(1000);
  while (gsm.available()) {
    Serial.write(gsm.read());
  }

  gsm.print(message);
  delay(500);
  gsm.write(26);  // Ctrl+Z to send
  delay(5000);

  while (gsm.available()) {
    Serial.write(gsm.read());
  }
  Serial.println("SMS send attempt finished.");
}

void sendEmailAlert() {
  // Disable watchdog timer for this operation
  disableCore0WDT();
  disableCore1WDT();
  
  SMTPData smtpData;
  
  // Set shorter timeouts
  smtpData.setLogin(SMTP_HOST, SMTP_PORT, AUTHOR_EMAIL, AUTHOR_PASSWORD);
  smtpData.setSender("Vehicle Security System", AUTHOR_EMAIL);
  smtpData.setPriority("High");
  smtpData.setSubject("Security Alert: Multiple Failed Access Attempts");
  
  String textMsg = "Security Alert Notification\n\n";
  textMsg += "Alert Type: Multiple Failed Access Attempts\n";
  textMsg += "Failed Attempts: " + String(failedAttempts) + "\n";
  textMsg += "Timestamp: " + String(millis()) + "\n\n";
  textMsg += "This is an automated security alert from your vehicle security system.\n";
  textMsg += "Multiple failed access attempts have been detected.\n\n";
  textMsg += "Please check your vehicle's security status.";
  
  smtpData.setMessage(textMsg, true);
  smtpData.addRecipient(RECIPIENT_EMAIL);
  
  // Set debug mode
  smtpData.setDebug(true);
  
  // Send email with timeout
  unsigned long startTime = millis();
  bool emailSent = false;
  
  while (!emailSent && (millis() - startTime < EMAIL_TIMEOUT)) {
    if (MailClient.sendMail(smtpData)) {
      Serial.println("Email sent successfully");
      emailSent = true;
    } else {
      Serial.println("Error sending email");
      Serial.println(MailClient.smtpErrorReason());
      delay(1000);  // Wait before retrying
    }
  }
  
  if (!emailSent) {
    Serial.println("Email sending timed out");
  }
  
  smtpData.empty();
  
  // Re-enable watchdog timer
  enableCore0WDT();
  enableCore1WDT();
}

void handleLockoutAlert() {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Lockout! Alert...");
  
  // Send email alert
  sendEmailAlert();
  
  lcd.setCursor(0, 1);
  lcd.print("Alert Sent!");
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
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Welcome");
  delay(100);
  lcd.setCursor(0, 1);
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

void handleDrowsinessLED() {
  if (server.hasArg("state")) {
    String state = server.arg("state");
    if (state == "1") {
      digitalWrite(drowsinessLedPin, HIGH);
      lcd.clear();
      lcd.setCursor(0, 0);
      lcd.print("Drowsiness");
      lcd.setCursor(0, 1);
      lcd.print("Alert!");
    } else if (state == "0") {
      digitalWrite(drowsinessLedPin, LOW);
      lcd.clear();
      lcd.setCursor(0, 0);
      lcd.print("System");
      lcd.setCursor(0, 1);
      lcd.print("Normal");
    }
    server.send(200, "text/plain", "Drowsiness LED state updated");
  } else {
    server.send(400, "text/plain", "Missing state parameter");
  }
}
void handleVehicleControl() {
  if (!server.hasArg("plain")) {
    server.send(400, "application/json", "{\"error\":\"No data received\"}");
    return;
  }

  String jsonData = server.arg("plain");
  StaticJsonDocument<200> doc;
  DeserializationError error = deserializeJson(doc, jsonData);

  if (error) {
    server.send(400, "application/json", "{\"error\":\"Invalid JSON\"}");
    return;
  }

  int state = doc["state"];
  digitalWrite(accessPin, state);
  
  // Update LCD display
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Vehicle Status:");
  lcd.setCursor(0, 1);
  lcd.print(state ? "ON" : "OFF");

  // Send response
  server.send(200, "application/json", "{\"status\":\"success\",\"message\":\"Vehicle " + String(state ? "turned on" : "turned off") + "\"}");
}


void setup() {
  pinMode(accessPin, OUTPUT);
  pinMode(GSM_PWR, OUTPUT);
  pinMode(drowsinessLedPin, OUTPUT);
  digitalWrite(accessPin, LOW);
  digitalWrite(drowsinessLedPin, LOW);

  Serial.begin(115200);
  delay(1000);

  gsm.begin(9600, SERIAL_8N1, GSM_RX, GSM_TX);

  Serial.println("Powering on GSM module...");
  digitalWrite(GSM_PWR, HIGH);
  delay(1000);
  digitalWrite(GSM_PWR, LOW);
  delay(10000);

  Serial.println("Checking GSM module...");
  gsm.println("AT");
  delay(1000);
  while (gsm.available()) {
    Serial.write(gsm.read());
  }

  Serial.println("Checking network registration...");
  gsm.println("AT+CREG?");
  delay(1000);
  while (gsm.available()) {
    Serial.write(gsm.read());
  }

  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("Project");
  delay(500);
  lcd.setCursor(7, 1);
  lcd.print("Veyron");
  delay(1000);

  WiFi.begin(ssid, password);
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("Connecting WiFi...");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
  }
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print("WiFi Connected");
  delay(1000);

  server.on("/set_blecode", HTTP_POST, handleSetBleCode);
  server.on("/vehicle", HTTP_POST, handleVehicleControl);
  server.on("/led", handleLEDRequest);
  server.on("/drowsiness", HTTP_GET, handleDrowsinessLED);
  server.begin();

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
