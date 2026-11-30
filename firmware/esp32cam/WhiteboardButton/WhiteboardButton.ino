// SmartBoard Retrofit - ESP32-S3 + ILI9341 TFT
// Persistent dashboard status display with button capture.
//
// Button State Machine:
//   READY/CAPTURE_SENT/NO_BROWSER -> Short press: capture, Long press: end session
//   FAILED                         -> Long press: retry processing
//   NO_SESSION                     -> Short press: re-check session
//   PROCESSING/ENDING/DONE/NO_WIFI/SERVER_*/AUTH_FAILED -> Buttons locked
//
// ESP32 responsibilities:
//   Physical button input, Wi-Fi communication with Django,
//   capture/end-session commands, TFT status display.
//   The ESP32 does NOT capture or upload images.
//
// Hardware:
//   ESP32-S3-WROOM-1 N16R8, 2.8" ILI9341 SPI TFT 320x240 landscape
//   Software SPI via Adafruit_ILI9341 constructor (preserved)
//   Physical button GPIO2 with INPUT_PULLUP (preserved)
//   Pins: CS 10, DC 14, MOSI 11, SCK 12, RESET 9, MISO 13 (preserved)

#include <WiFi.h>
#include <WiFiClient.h>
#include <HTTPClient.h>
#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>

// Include secrets (Wi-Fi credentials, Django host, device token).
// Create secrets.h from secrets.h.example - it is gitignored.
#include "secrets.h"

// =====================================================
// 2. BUTTON CONFIGURATION
// =====================================================

#define BUTTON_PIN 2
const unsigned long DEBOUNCE_MS = 50;
const unsigned long LONG_PRESS_MS = 1500;

// =====================================================
// 3. LCD CONFIGURATION (2.8" SPI TFT - ILI9341)
// =====================================================

#define TFT_CS     10
#define TFT_DC     14
#define TFT_MOSI   11
#define TFT_SCK    12
#define TFT_RST    9
#define TFT_MISO   13

Adafruit_ILI9341 tft = Adafruit_ILI9341(TFT_CS, TFT_DC, TFT_MOSI, TFT_SCK, TFT_RST, TFT_MISO);

// =====================================================
// 4. COLOR CONSTANTS (RGB565)
// =====================================================

const uint16_t COLOR_BLACK      = 0x0000;
const uint16_t COLOR_WHITE      = 0xFFFF;
const uint16_t COLOR_GRAY       = 0x8410;
const uint16_t COLOR_BLUE       = 0x001F;
const uint16_t COLOR_CYAN       = 0x07FF;
const uint16_t COLOR_GREEN      = 0x07E0;
const uint16_t COLOR_YELLOW     = 0xFFE0;
const uint16_t COLOR_ORANGE     = 0xFD20;
const uint16_t COLOR_RED        = 0xF800;
const uint16_t COLOR_AMBER      = 0xFFE0;

// =====================================================
// 5. SCREEN STATE MACHINE
// =====================================================

enum ScreenState {
  SCREEN_BOOT,
  SCREEN_READY,
  SCREEN_CAPTURE_SENT,
  SCREEN_ENDING,
  SCREEN_PROCESSING,
  SCREEN_DONE,
  SCREEN_FAILED,
  SCREEN_RETRYING,
  SCREEN_NO_WIFI,
  SCREEN_SERVER_OFFLINE,
  SCREEN_SERVER_ERROR,
  SCREEN_AUTH_FAILED,
  SCREEN_NO_SESSION,
  SCREEN_NO_BROWSER
};

ScreenState currentScreen = SCREEN_BOOT;
ScreenState prevScreen = SCREEN_BOOT;

// =====================================================
// 6. DISPLAY STATE
// =====================================================

bool lcdInitialized = false;
unsigned long lastLcdUpdate = 0;
const unsigned long LCD_UPDATE_INTERVAL_MS = 200;

// Progress bar geometry
const int BAR_X     = 40;
const int BAR_Y     = 120;
const int BAR_W     = 240;
const int BAR_H     = 20;
const int BAR_BG_X  = 40;
const int BAR_BG_Y  = 120;
const int BAR_BG_W  = 240;
const int BAR_BG_H  = 20;

int   lastProgress = -1;
char  lastDetail[96] = "";
int   lastCaptureCount = -1;

bool  wifiConnected = false;
bool  serverReachable = false;
bool  serverAuthFailed = false;
int   serverFailureCount = 0;

// Dashboard state (persistent 320x240 layout, partial updates)
String dashWifiStatus     = "Disconnected";
String dashServerStatus   = "Offline";
String dashSessionStatus  = "Idle";
String dashDeviceState    = "Ready";
String dashMainMessage    = "SmartBoard";
String dashMainSubMessage = "Waiting...";
String prevWifiStatus     = "";
String prevServerStatus   = "";
String prevSessionStatus  = "";
String prevDeviceState    = "";
String prevMainMessage    = "";
String prevMainSubMessage = "";
bool   dashboardStaticDrawn = false;

unsigned long lastStatusPoll = 0;
const unsigned long STATUS_POLL_INTERVAL_MS = 3000;
unsigned long lastProcessingPoll = 0;
const unsigned long PROCESSING_POLL_INTERVAL_MS = 2000;

int   captureCount = 0;
int   pendingCommandAgeSeconds = -1;
bool  captureCommandPending = false;  // true while a capture command is unresolved

// Button state tracking
bool stableButtonState = HIGH;
bool lastRawButtonState = HIGH;
unsigned long lastDebounceTime = 0;
unsigned long pressStartTime = 0;
bool longPressHandled = false;
bool processingLock = false;

// =====================================================
// 7. HELPER: TEXT WIDTH (for centering)
// =====================================================

static int textWidth(const char* str, uint8_t size) {
  int16_t x1, y1;
  uint16_t w, h;
  tft.setTextSize(size);
  tft.getTextBounds(str, 0, 0, &x1, &y1, &w, &h);
  return (int)w;
}

// =====================================================
// 8. DASHBOARD DRAWING (persistent 320x240 layout)
// =====================================================
//
// Layout:
//   HEADER:    y=0-40   SMARTBOARD title + STATE
//   STATUS:    y=40-118 Wi-Fi / Server / Session / Device
//   MAIN PANEL: y=122-240 large message + sub message
//
// Static elements drawn once; values updated via updateDashboard().

static void drawDashboardStatic() {
  tft.fillScreen(COLOR_BLACK);

  // Outer border
  tft.drawRect(0, 0, 320, 240, COLOR_WHITE);

  // --- HEADER (y=0-40) ---
  tft.drawRect(0, 0, 320, 40, COLOR_WHITE);
  tft.drawLine(0, 40, 320, 40, COLOR_WHITE);

  tft.setCursor(8, 8);
  tft.setTextSize(2);
  tft.setTextColor(COLOR_CYAN, COLOR_BLACK);
  tft.println("SMARTBOARD");

  tft.setCursor(200, 8);
  tft.setTextSize(1);
  tft.setTextColor(COLOR_WHITE, COLOR_BLACK);
  tft.print("STATE:");

  // --- STATUS PANEL (y=40-118) ---
  tft.drawRect(0, 40, 320, 78, COLOR_WHITE);
  tft.drawLine(0, 80, 320, 80, COLOR_WHITE);
  tft.drawLine(0, 118, 320, 118, COLOR_WHITE);

  const char* labels[4] = { "Wi-Fi:", "Server:", "Session:", "Device:" };
  for (int i = 0; i < 4; i++) {
    int y = 52 + i * 20;
    tft.setCursor(10, y);
    tft.setTextSize(1);
    tft.setTextColor(COLOR_GRAY, COLOR_BLACK);
    tft.println(labels[i]);
  }

  // --- MAIN PANEL (y=122-240) ---
  tft.drawRect(0, 122, 320, 118, COLOR_WHITE);

  dashboardStaticDrawn = true;
}

static void drawDashboardValue(int row, const String& value, uint16_t color) {
  int y = 52 + row * 20;
  tft.fillRect(110, y - 2, 200, 18, COLOR_BLACK);
  tft.setCursor(110, y);
  tft.setTextSize(1);
  tft.setTextColor(color, COLOR_BLACK);
  tft.print(value);
}


// =====================================================
// 9. SCREEN RENDERER
// =====================================================

static void updateDashboard() {
  if (!dashboardStaticDrawn) {
    drawDashboardStatic();
  }

  // Header STATE value
  if (dashDeviceState != prevDeviceState) {
    tft.fillRect(245, 6, 70, 18, COLOR_BLACK);
    tft.setCursor(245, 6);
    tft.setTextSize(1);
    tft.setTextColor(COLOR_YELLOW, COLOR_BLACK);
    tft.print(dashDeviceState);
    prevDeviceState = dashDeviceState;
  }

  // Wi-Fi status
  uint16_t wifiColor = (dashWifiStatus == "Connected") ? COLOR_GREEN : COLOR_RED;
  if (dashWifiStatus != prevWifiStatus) {
    drawDashboardValue(0, dashWifiStatus, wifiColor);
    prevWifiStatus = dashWifiStatus;
  }

  // Server status
  uint16_t serverColor = COLOR_GRAY;
  if (dashServerStatus == "Online") serverColor = COLOR_GREEN;
  else if (dashServerStatus == "Offline") serverColor = COLOR_RED;
  else if (dashServerStatus == "Auth Failed") serverColor = COLOR_RED;
  else if (dashServerStatus == "Error") serverColor = COLOR_AMBER;
  if (dashServerStatus != prevServerStatus) {
    drawDashboardValue(1, dashServerStatus, serverColor);
    prevServerStatus = dashServerStatus;
  }

  // Session status
  if (dashSessionStatus != prevSessionStatus) {
    drawDashboardValue(2, dashSessionStatus, COLOR_CYAN);
    prevSessionStatus = dashSessionStatus;
  }

  // Device state (status panel row 3)
  if (dashDeviceState != prevDeviceState) {
    drawDashboardValue(3, dashDeviceState, COLOR_YELLOW);
    prevDeviceState = dashDeviceState;
  }

  // Main panel message
  if (dashMainMessage != prevMainMessage) {
    tft.fillRect(10, 134, 300, 22, COLOR_BLACK);
    int w = textWidth(dashMainMessage.c_str(), 3);
    tft.setCursor(160 - w / 2, 134);
    tft.setTextSize(3);
    tft.setTextColor(COLOR_WHITE, COLOR_BLACK);
    tft.print(dashMainMessage);
    prevMainMessage = dashMainMessage;
  }

  // Main panel sub message
  if (dashMainSubMessage != prevMainSubMessage) {
    tft.fillRect(10, 162, 300, 16, COLOR_BLACK);
    tft.setCursor(10, 162);
    tft.setTextSize(1);
    tft.setTextColor(COLOR_GRAY, COLOR_BLACK);
    tft.print(dashMainSubMessage);
    prevMainSubMessage = dashMainSubMessage;
  }
}

// =====================================================
// 9. SCREEN RENDERER (deprecated - replaced by updateDashboard)
// =====================================================


// =====================================================
// 10. NETWORK MONITORING (non-blocking)
// =====================================================

static bool checkWiFiStatus() {
  bool nowConnected = (WiFi.status() == WL_CONNECTED);
  if (nowConnected != wifiConnected) {
    wifiConnected = nowConnected;
    if (nowConnected) {
      Serial.println("Wi-Fi connected.");
    } else {
      Serial.println("Wi-Fi disconnected.");
      serverReachable = false;
      serverAuthFailed = false;
      serverFailureCount = 0;
    }
  }
  return wifiConnected;
}

static void attemptWiFiReconnect() {
  static unsigned long lastAttempt = 0;
  const unsigned long RECONNECT_INTERVAL_MS = 5000;
  if (wifiConnected) return;
  if (millis() - lastAttempt < RECONNECT_INTERVAL_MS) return;
  lastAttempt = millis();
  Serial.println("Reconnecting to Wi-Fi...");
  WiFi.reconnect();
}

// Returns: 0 = ok/reachable, 1 = timeout/refused, 2 = auth failed, 3 = server error
static int pollDeviceStatus(int& outCaptureCount, int& outPendingAgeSeconds) {
  if (!wifiConnected) return 1;

  HTTPClient http;
  String url = "http://" + String(DJANGO_HOST) + ":" + String(DJANGO_PORT) +
               String(API_BASE_PATH) + "/device/status/";
  http.begin(url);
  http.addHeader("Authorization", String("Token ") + DEVICE_TOKEN);
  http.setConnectTimeout(1500);
  http.setTimeout(2000);

  int statusCode = http.GET();
  String response = (statusCode > 0) ? http.getString() : "";
  http.end();

  if (statusCode <= 0) {
    return 1; // timeout / refused
  }

  serverReachable = true;
  serverFailureCount = 0;

  if (statusCode == 401) {
    serverAuthFailed = true;
    return 2;
  }
  if (statusCode >= 500) {
    serverReachable = false;
    return 3;
  }

  outCaptureCount = 0;
  outPendingAgeSeconds = -1;

  int ccIdx = response.indexOf("\"capture_count\":");
  if (ccIdx >= 0) {
    int numStart = ccIdx + 16;
    String numStr = "";
    while (numStart < (int)response.length()) {
      char c = response[numStart];
      if (c < '0' || c > '9') break;
      numStr += c;
      numStart++;
    }
    outCaptureCount = numStr.toInt();
  }

  int paIdx = response.indexOf("\"pending_command_age_seconds\":");
  if (paIdx >= 0) {
    int numStart = paIdx + 30;
    if (numStart < (int)response.length() && response[numStart] == 'n') {
      outPendingAgeSeconds = -1;
    } else {
      String numStr = "";
      while (numStart < (int)response.length()) {
        char c = response[numStart];
        if (c < '0' || c > '9') break;
        numStr += c;
        numStart++;
      }
      outPendingAgeSeconds = numStr.toInt();
    }
  }

  return 0;
}

static void pollProcessingStatus(String& outStageDetail, String& outErrorSummary, int& outProgress) {
  if (!wifiConnected) return;

  HTTPClient http;
  String url = "http://" + String(DJANGO_HOST) + ":" + String(DJANGO_PORT) +
               String(API_BASE_PATH) + "/device/processing-status/";
  http.begin(url);
  http.addHeader("Authorization", String("Token ") + DEVICE_TOKEN);
  http.setConnectTimeout(1500);
  http.setTimeout(2000);

  int statusCode = http.GET();
  String response = (statusCode > 0) ? http.getString() : "";
  http.end();

  if (statusCode <= 0) return;

  int sdIdx = response.indexOf("\"stage_detail\":");
  if (sdIdx >= 0) {
    int q1 = response.indexOf('"', sdIdx + 15);
    int q2 = response.indexOf('"', q1 + 1);
    if (q1 >= 0 && q2 > q1) {
      outStageDetail = response.substring(q1 + 1, q2);
    }
  }

  int esIdx = response.indexOf("\"error_summary\":");
  if (esIdx >= 0) {
    int q1 = response.indexOf('"', esIdx + 16);
    int q2 = response.indexOf('"', q1 + 1);
    if (q1 >= 0 && q2 > q1) {
      outErrorSummary = response.substring(q1 + 1, q2);
    }
  }

  int prIdx = response.indexOf("\"progress\":");
  if (prIdx >= 0) {
    int numStart = prIdx + 11;
    String numStr = "";
    while (numStart < (int)response.length()) {
      char c = response[numStart];
      if (c < '0' || c > '9') break;
      numStr += c;
      numStart++;
    }
    outProgress = numStr.toInt();
  }
}

static void sendCaptureRequest() {
  if (!wifiConnected || !serverReachable) return;

  HTTPClient http;
  String url = "http://" + String(DJANGO_HOST) + ":" + String(DJANGO_PORT) +
               String(API_BASE_PATH) + "/device/capture-request/";
  http.begin(url);
  http.addHeader("Authorization", String("Token ") + DEVICE_TOKEN);

  Serial.println("POST /api/device/capture-request/");
  int statusCode = http.POST(String(""));
  Serial.printf("Capture request HTTP status: %d\n", statusCode);

  if (statusCode == 201) {
    Serial.println("SUCCESS: Capture command queued.");
    currentScreen = SCREEN_CAPTURE_SENT;
    captureCommandPending = true;
  } else if (statusCode == 401) {
    currentScreen = SCREEN_AUTH_FAILED;
    captureCommandPending = false;
  } else if (statusCode == 409) {
    currentScreen = SCREEN_NO_SESSION;
    captureCommandPending = false;
  } else if (statusCode >= 500) {
    currentScreen = SCREEN_SERVER_ERROR;
  } else {
    currentScreen = SCREEN_FAILED;
  }
  http.end();
}

static void sendEndSession() {
  if (!wifiConnected || !serverReachable) return;

  HTTPClient http;
  String url = "http://" + String(DJANGO_HOST) + ":" + String(DJANGO_PORT) +
               String(API_BASE_PATH) + "/device/end-session/";
  http.begin(url);
  http.addHeader("Authorization", String("Token ") + DEVICE_TOKEN);

  Serial.println("POST /api/device/end-session/");
  int statusCode = http.POST(String(""));
  Serial.printf("End-session HTTP status: %d\n", statusCode);

  if (statusCode == 200) {
    Serial.println("SUCCESS: Capture session ended.");
    currentScreen = SCREEN_ENDING;
    processingLock = true;
  } else if (statusCode == 401) {
    currentScreen = SCREEN_AUTH_FAILED;
  } else if (statusCode == 409) {
    currentScreen = SCREEN_NO_SESSION;
  } else if (statusCode >= 500) {
    currentScreen = SCREEN_SERVER_ERROR;
  } else {
    currentScreen = SCREEN_FAILED;
  }
  http.end();
}

static void sendRetryProcessing() {
  if (!wifiConnected || !serverReachable) return;

  HTTPClient http;
  String url = "http://" + String(DJANGO_HOST) + ":" + String(DJANGO_PORT) +
               String(API_BASE_PATH) + "/device/retry-processing/";
  http.begin(url);
  http.addHeader("Authorization", String("Token ") + DEVICE_TOKEN);

  Serial.println("POST /api/device/retry-processing/");
  int statusCode = http.POST(String(""));
  Serial.printf("Retry processing HTTP status: %d\n", statusCode);

  if (statusCode == 200 || statusCode == 202) {
    currentScreen = SCREEN_RETRYING;
  } else if (statusCode == 401) {
    currentScreen = SCREEN_AUTH_FAILED;
  } else if (statusCode >= 500) {
    currentScreen = SCREEN_SERVER_ERROR;
  } else {
    currentScreen = SCREEN_FAILED;
  }
  http.end();
}

// =====================================================
// 11. SETUP
// =====================================================

void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println();
  Serial.println("================================");
  Serial.println(" SMARTBOARD ESP32 FIRMWARE");
  Serial.println("================================");

  tft.begin();
  tft.setRotation(1);
  drawDashboardStatic();
  lcdInitialized = true;

  pinMode(BUTTON_PIN, INPUT_PULLUP);
  Serial.println("Physical button enabled on GPIO2.");

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.println("Wi-Fi connection started (non-blocking).");

  Serial.println("Firmware setup completed.");
}

// =====================================================
// 12. MAIN LOOP
// =====================================================

void loop() {
  checkWiFiStatus();

  // Transition out of NO_WIFI/BOOT when Wi-Fi connects
  if (wifiConnected &&
      (currentScreen == SCREEN_NO_WIFI || currentScreen == SCREEN_BOOT)) {
    currentScreen = SCREEN_READY;
  }

  if (!wifiConnected) {
    attemptWiFiReconnect();
    if (currentScreen != SCREEN_NO_WIFI) {
      currentScreen = SCREEN_NO_WIFI;
    }
    dashWifiStatus = "Disconnected";
    dashServerStatus = "Offline";
    dashDeviceState = "No Wi-Fi";
    dashMainMessage = "NO WI-FI";
    dashMainSubMessage = "Searching network";
    updateDashboard();
    delay(5);
    return;
  }

  // --- Button handling FIRST (non-blocking, before any blocking HTTP call) ---
  // This ensures short button presses are never missed, even when an HTTP
  // request below blocks for up to 2 seconds waiting for a timeout.
  bool rawState = digitalRead(BUTTON_PIN);

  if (rawState != lastRawButtonState) {
    lastDebounceTime = millis();
    lastRawButtonState = rawState;
  }

  if (millis() - lastDebounceTime >= DEBOUNCE_MS) {
    if (rawState != stableButtonState) {
      stableButtonState = rawState;

      if (stableButtonState == LOW) {
        pressStartTime = millis();
        longPressHandled = false;
        Serial.println("Button pressed.");
      } else {
        if (!longPressHandled) {
          unsigned long pressDuration = millis() - pressStartTime;
          if (pressDuration < LONG_PRESS_MS) {
            if (currentScreen == SCREEN_READY || currentScreen == SCREEN_NO_BROWSER) {
              if (!captureCommandPending) {
                sendCaptureRequest();
              }
            } else if (currentScreen == SCREEN_NO_SESSION) {
              lastStatusPoll = 0;  // force immediate re-poll on next loop
            }
          }
        }
        Serial.println("Button released.");
      }
    }
  }

  // Long press detection (before HTTP polling so it's not delayed by timeouts)
  if (stableButtonState == LOW && !longPressHandled &&
      millis() - pressStartTime >= LONG_PRESS_MS) {
    longPressHandled = true;

    if (currentScreen == SCREEN_READY || currentScreen == SCREEN_CAPTURE_SENT ||
        currentScreen == SCREEN_NO_BROWSER) {
      Serial.println("Long press detected - ending session.");
      sendEndSession();
    } else if (currentScreen == SCREEN_FAILED) {
      Serial.println("Long press detected - retry processing.");
      sendRetryProcessing();
    }
  }

  // Processing lock releases on FAILED or DONE
  if (processingLock && (currentScreen == SCREEN_FAILED || currentScreen == SCREEN_DONE)) {
    processingLock = false;
  }

  // --- Periodic device status polling (every 3s) ---
  if (millis() - lastStatusPoll >= STATUS_POLL_INTERVAL_MS) {
    lastStatusPoll = millis();
    int statusResult = pollDeviceStatus(captureCount, pendingCommandAgeSeconds);

    if (statusResult == 1) {
      serverFailureCount++;
      if (serverFailureCount >= 2) {
        serverReachable = false;
        if (currentScreen != SCREEN_SERVER_OFFLINE) {
          currentScreen = SCREEN_SERVER_OFFLINE;
        }
      }
    } else if (statusResult == 2) {
      serverAuthFailed = true;
      serverReachable = false;
      if (currentScreen != SCREEN_AUTH_FAILED) {
        currentScreen = SCREEN_AUTH_FAILED;
      }
    } else if (statusResult == 3) {
      serverReachable = false;
      if (currentScreen != SCREEN_SERVER_ERROR) {
        currentScreen = SCREEN_SERVER_ERROR;
      }
    } else {
      serverReachable = true;
      serverAuthFailed = false;

      // Recovery transition: when the server becomes reachable again,
      // exit any error screen state back to READY so the dashboard refreshes.
      if (currentScreen == SCREEN_SERVER_OFFLINE ||
          currentScreen == SCREEN_AUTH_FAILED ||
          currentScreen == SCREEN_SERVER_ERROR) {
        currentScreen = SCREEN_READY;
      }

      // Transition out of CAPTURE_SENT when the command is resolved
      // (no pending commands remain). pending_command_age_seconds is null
      // (-1) when no pending commands exist.
      if (captureCommandPending && pendingCommandAgeSeconds < 0) {
        captureCommandPending = false;
        if (currentScreen == SCREEN_CAPTURE_SENT) {
          currentScreen = SCREEN_READY;
        }
      }

      if (pendingCommandAgeSeconds > 10) {
        if (currentScreen != SCREEN_NO_BROWSER) {
          currentScreen = SCREEN_NO_BROWSER;
        }
      }
    }
  }

  // --- Periodic processing status polling (every 2s during processing) ---
  if (currentScreen == SCREEN_PROCESSING || currentScreen == SCREEN_DONE ||
      currentScreen == SCREEN_FAILED || currentScreen == SCREEN_RETRYING) {
    if (millis() - lastProcessingPoll >= PROCESSING_POLL_INTERVAL_MS) {
      lastProcessingPoll = millis();
      String stageDetail = "";
      String errorSummary = "";
      int progress = -1;
      pollProcessingStatus(stageDetail, errorSummary, progress);

      if (progress >= 0) {
        lastProgress = progress;
      }
      if (stageDetail.length() > 0) {
        stageDetail.toCharArray(lastDetail, sizeof(lastDetail));
      }
      if (errorSummary.length() > 0) {
        if (errorSummary.length() > 60) errorSummary = errorSummary.substring(0, 60);
        errorSummary.toCharArray(lastDetail, sizeof(lastDetail));
      }

      if (currentScreen == SCREEN_PROCESSING && lastProgress >= 100) {
        currentScreen = SCREEN_DONE;
        processingLock = false;
      } else if (currentScreen == SCREEN_RETRYING && lastProgress > 0) {
        currentScreen = SCREEN_PROCESSING;
      }
    }
  }

  // Map screen state to dashboard values for persistent display
  switch (currentScreen) {
    case SCREEN_BOOT:
      dashWifiStatus = "Disconnected";
      dashServerStatus = "Offline";
      dashSessionStatus = "Idle";
      dashDeviceState = "Booting";
      dashMainMessage = "SMARTBOARD";
      dashMainSubMessage = "Connecting...";
      break;
    case SCREEN_READY:
      dashWifiStatus = "Connected";
      dashServerStatus = "Online";
      dashSessionStatus = "Armed";
      dashDeviceState = "Ready";
      dashMainMessage = "READY";
      dashMainSubMessage = "Press: capture | Hold: end";
      break;
    case SCREEN_CAPTURE_SENT:
      dashDeviceState = "Capturing";
      dashMainMessage = "CAPTURE SENT";
      dashMainSubMessage = "Waiting for browser...";
      break;
    case SCREEN_ENDING:
      dashDeviceState = "Ending";
      dashMainMessage = "ENDING SESSION";
      dashMainSubMessage = "Please wait";
      break;
    case SCREEN_PROCESSING:
      dashDeviceState = "Processing";
      dashMainMessage = "PROCESSING";
      dashMainSubMessage = lastProgress >= 0 ? String(lastProgress) + "%" : "";
      break;
    case SCREEN_DONE:
      dashDeviceState = "Done";
      dashMainMessage = "PDF READY";
      dashMainSubMessage = "Start next on website";
      break;
    case SCREEN_FAILED:
      dashDeviceState = "Failed";
      dashMainMessage = "FAILED";
      dashMainSubMessage = lastDetail;
      break;
    case SCREEN_RETRYING:
      dashDeviceState = "Retrying";
      dashMainMessage = "RETRYING";
      dashMainSubMessage = "Please wait";
      break;
    case SCREEN_NO_WIFI:
      dashWifiStatus = "Disconnected";
      dashServerStatus = "Offline";
      dashDeviceState = "No Wi-Fi";
      dashMainMessage = "NO WI-FI";
      dashMainSubMessage = "Searching network";
      break;
    case SCREEN_SERVER_OFFLINE:
      dashServerStatus = "Offline";
      dashDeviceState = "Server Offline";
      dashMainMessage = "SERVER OFFLINE";
      dashMainSubMessage = "Check PC and Django";
      break;
    case SCREEN_SERVER_ERROR:
      dashServerStatus = "Error";
      dashDeviceState = "Server Error";
      dashMainMessage = "SERVER ERROR";
      dashMainSubMessage = "Check Django logs";
      break;
    case SCREEN_AUTH_FAILED:
      dashServerStatus = "Auth Failed";
      dashDeviceState = "Auth Failed";
      dashMainMessage = "AUTH FAILED";
      dashMainSubMessage = "Reflash firmware";
      break;
    case SCREEN_NO_SESSION:
      dashSessionStatus = "No Session";
      dashDeviceState = "No Session";
      dashMainMessage = "NO SESSION";
      dashMainSubMessage = "Press to retry";
      break;
    case SCREEN_NO_BROWSER:
      dashSessionStatus = "No Browser";
      dashDeviceState = "No Browser";
      dashMainMessage = "NO BROWSER";
      dashMainSubMessage = "Press: capture again";
      break;
  }

  updateDashboard();

  delay(5);
}
