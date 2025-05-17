#include <WiFi.h>
#include <WebServer.h>
#include <Arduino.h>

// WiFi credentials
const char* ssid = "Galaxy12";
const char* password = "12345678";

// LED Pin
const int LED_PIN = 2;  // Built-in LED on most ESP32 boards

// Web server running on port 80
WebServer server(80);

// Variables to track connection and signal status
bool isConnected = false;
unsigned long lastSignalTime = 0;
const unsigned long SIGNAL_TIMEOUT = 10000;  // 10 seconds timeout

void setup() {
  Serial.begin(115200);
  
  // Initialize LED pin
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  
  // Connect to WiFi
  WiFi.begin(ssid, password);
  Serial.print("Connecting to WiFi");
  
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  
  Serial.println("\nConnected to WiFi");
  Serial.print("IP Address: ");
  Serial.println(WiFi.localIP());
  isConnected = true;
  
  // Setup server endpoints
  server.on("/led", HTTP_GET, handleLED);
  server.on("/status", HTTP_GET, handleStatus);
  server.begin();
}

void loop() {
  server.handleClient();
  
  // Check WiFi connection
  if (WiFi.status() != WL_CONNECTED && isConnected) {
    Serial.println("WiFi connection lost!");
    isConnected = false;
    digitalWrite(LED_PIN, LOW);
  } else if (WiFi.status() == WL_CONNECTED && !isConnected) {
    Serial.println("WiFi reconnected!");
    Serial.println(WiFi.localIP());
    isConnected = true;
  }
  
  // Check for signal timeout
  if (millis() - lastSignalTime > SIGNAL_TIMEOUT) {
    digitalWrite(LED_PIN, LOW);  // Turn off LED if no signals received
  }
}

void handleLED() {
  if (!server.hasArg("state")) {
    server.send(400, "text/plain", "Missing state parameter");
    return;
  }
  
  String state = server.arg("state");
  lastSignalTime = millis();  // Update last signal time
  
  if (state == "1") {
    digitalWrite(LED_PIN, HIGH);
    server.send(200, "text/plain", "LED ON");
    Serial.println("Signal received: LED ON");
  } else if (state == "0") {
    digitalWrite(LED_PIN, LOW);
    server.send(200, "text/plain", "LED OFF");
    Serial.println("Signal received: LED OFF");
  } else {
    server.send(400, "text/plain", "Invalid state value");
  }
}

void handleStatus() {
  String status = "{"
    "\"connected\": " + String(isConnected) + ","
    "\"ip\": \"" + WiFi.localIP().toString() + "\","
    "\"rssi\": " + String(WiFi.RSSI()) + ","
    "\"last_signal\": " + String((millis() - lastSignalTime) / 1000) + ""
    "}";
    
  server.send(200, "application/json", status);
}