#include <WiFi.h>
#include <WebServer.h>

// WiFi credentials
const char* ssid = "YOUR_WIFI_SSID";  // Replace with your WiFi SSID
const char* password = "YOUR_WIFI_PASSWORD";  // Replace with your WiFi password

// ESP32 IP address
IPAddress local_IP(192, 168, 11, 47);  // Set your desired IP address
IPAddress gateway(192, 168, 11, 1);    // Set your gateway IP
IPAddress subnet(255, 255, 255, 0);    // Set your subnet mask

// LED pin
const int ledPin = 2;  // Built-in LED on most ESP32 boards

// Create web server instance
WebServer server(80);

// BLE code storage
String bleCode = "";

void setup() {
  Serial.begin(115200);
  
  // Configure LED pin
  pinMode(ledPin, OUTPUT);
  digitalWrite(ledPin, LOW);  // Start with LED off
  
  // Configure static IP
  if (!WiFi.config(local_IP, gateway, subnet)) {
    Serial.println("Static IP configuration failed!");
  }
  
  // Connect to WiFi
  WiFi.begin(ssid, password);
  Serial.print("Connecting to WiFi");
  
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  
  Serial.println("\nConnected to WiFi");
  Serial.print("IP address: ");
  Serial.println(WiFi.localIP());
  
  // Set up server routes
  server.on("/", HTTP_GET, handleRoot);
  server.on("/led", HTTP_GET, handleLED);
  server.on("/set_blecode", HTTP_POST, handleSetBLECode);
  
  // Start server
  server.begin();
  Serial.println("HTTP server started");
}

void loop() {
  server.handleClient();
}

// Handle root path
void handleRoot() {
  String response = "ESP32 Drowsiness Detection Server\n";
  response += "LED Status: " + String(digitalRead(ledPin) ? "ON" : "OFF") + "\n";
  response += "BLE Code: " + bleCode;
  server.send(200, "text/plain", response);
}

// Handle LED control
void handleLED() {
  if (server.hasArg("state")) {
    String state = server.arg("state");
    if (state == "1") {
      digitalWrite(ledPin, HIGH);
      Serial.println("LED turned ON");
    } else if (state == "0") {
      digitalWrite(ledPin, LOW);
      Serial.println("LED turned OFF");
    }
    server.send(200, "text/plain", "LED state updated");
  } else {
    server.send(400, "text/plain", "Missing state parameter");
  }
}

// Handle BLE code setting
void handleSetBLECode() {
  if (server.hasArg("blecode")) {
    bleCode = server.arg("blecode");
    Serial.print("BLE Code updated to: ");
    Serial.println(bleCode);
    server.send(200, "text/plain", "BLE Code updated successfully");
  } else {
    server.send(400, "text/plain", "Missing blecode parameter");
  }
} 