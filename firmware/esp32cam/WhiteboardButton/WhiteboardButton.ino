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

// Include secrets (Wi-Fi credentials, Django hosts, device token).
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
// 4. COLOR CONSTANTS (RGB565 - Dark Slate Theme)
// =====================================================

const uint16_t COLOR_BG         = 0x0841;
const uint16_t COLOR_PANEL      = 0x10A2;
const uint16_t COLOR_BORDER     = 0x39E7;
const uint16_t COLOR_BLACK      = 0x0000;
const uint16_t COLOR_WHITE      = 0xFFFF;
const uint16_t COLOR_GRAY       = 0x9CF3;
const uint16_t COLOR_BLUE       = 0x001F;
const uint16_t COLOR_CYAN       = 0x07FF;
const uint16_t COLOR_GREEN      = 0x07E0;
const uint16_t COLOR_YELLOW     = 0xFFE0;
const uint16_t COLOR_ORANGE     = 0xFD20;
const uint16_t COLOR_RED        = 0xF800;
const uint16_t COLOR_AMBER      = 0xFEA0;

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

// =====================================================
// 6. DISPLAY, HOST & POLLING STATE
// =====================================================

bool lcdInitialized = false;
unsigned long lastLcdUpdate = 0;
const unsigned long LCD_UPDATE_INTERVAL_MS = 100;

bool  wifiConnected = false;
bool  serverReachable = false;
bool  serverAuthFailed = false;
int   serverFailureCount = 0;

int activeHostIndex = 0;

String dashWifiStatus     = "Offline";
String dashServerStatus   = "Offline";
String dashSessionStatus  = "Idle";
String dashDeviceState    = "Boot";
String dashMainMessage    = "BOOTING";
String dashMainSubMessage = "Initializing...";

String prevHeaderBadge    = "";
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
bool  captureCommandPending = false;
bool  captureCommandUnresolved = false;
bool  captureCommandUnresolvedKnown = false;
bool  captureCommandUnresolvedPending = false;

String lastStageDetail = "";
String lastErrorSummary = "";
int    lastProgress = 0;

// Button state tracking
bool stableButtonState = HIGH;
bool lastRawButtonState = HIGH;
unsigned long lastDebounceTime = 0;
unsigned long pressStartTime = 0;
bool longPressHandled = false;
bool processingLock = false;

// =====================================================
// 6b. WI-FI CONNECTION STATE MACHINE (non-blocking, event-driven)
// =====================================================

enum WifiConnState {
  WIFI_STATE_IDLE,
  WIFI_STATE_CONNECTING,
  WIFI_STATE_CONNECTED,
  WIFI_STATE_FAILED
};

WifiConnState wifiState = WIFI_STATE_IDLE;
unsigned long wifiAttemptStart = 0;
unsigned long wifiRetryAt = 0;
const unsigned long WIFI_CONNECT_TIMEOUT_MS = 15000;
const unsigned long WIFI_RETRY_INTERVAL_MS  = 10000;

int activeWifiIndex = 0;
int wifiFailedAttempts = 0;

volatile bool     wifiGotIp        = false;
volatile bool     wifiDisconnected = false;
volatile bool     wifiStaStarted   = false;
volatile uint8_t  wifiLastReason   = 0;

static bool hasFallbackWifi() {
  return (WIFI_SSID_FALLBACK != nullptr && WIFI_SSID_FALLBACK[0] != '\0');
}

static const char* getActiveWifiSsid() {
  if (activeWifiIndex == 1 && hasFallbackWifi()) {
    return WIFI_SSID_FALLBACK;
  }
  return WIFI_SSID;
}

static const char* getActiveWifiPassword() {
  if (activeWifiIndex == 1 && hasFallbackWifi()) {
    return WIFI_PASSWORD_FALLBACK;
  }
  return WIFI_PASSWORD;
}

static void switchWifiNetwork() {
  if (!hasFallbackWifi()) {
    activeWifiIndex = 0;
    return;
  }
  activeWifiIndex = (activeWifiIndex == 0) ? 1 : 0;
  Serial.printf("[WiFi] Switching target SSID to: %s\n", getActiveWifiSsid());
}

static bool hasFallbackHost() {
  return (DJANGO_HOST_FALLBACK != nullptr && DJANGO_HOST_FALLBACK[0] != '\0');
}

static const char* getActiveDjangoHost() {
  if (activeWifiIndex == 1 && hasFallbackHost()) {
    return DJANGO_HOST_FALLBACK;
  }
  if (activeHostIndex == 1 && hasFallbackHost()) {
    return DJANGO_HOST_FALLBACK;
  }
  return DJANGO_HOST;
}

static void switchDjangoHost() {
  if (!hasFallbackHost()) {
    activeHostIndex = 0;
    return;
  }
  activeHostIndex = (activeHostIndex == 0) ? 1 : 0;
  Serial.printf("[HTTP] Switching Django host to: %s\n", getActiveDjangoHost());
}

static void applyIpConfigForActiveWifi() {
  if (activeWifiIndex == 1 && hasFallbackWifi()) {
    // Fallback network (e.g., 192.168.68.x subnet): use DHCP so IP and gateway match.
    WiFi.config(INADDR_NONE, INADDR_NONE, INADDR_NONE);
    Serial.println("[WiFi] Using DHCP for fallback network.");
  } else {
    // Primary network (192.168.0.x subnet): static IP for ESP32.
    IPAddress local_IP(192, 168, 0, 103);
    IPAddress gateway(192, 168, 0, 1);
    IPAddress subnet(255, 255, 255, 0);
    IPAddress primaryDNS(192, 168, 0, 1);
    if (WiFi.config(local_IP, gateway, subnet, primaryDNS)) {
      Serial.println("[WiFi] Static IP configured: 192.168.0.103 (gateway 192.168.0.1).");
    } else {
      Serial.println("[WiFi] ERROR: Static IP configuration failed.");
    }
  }
}

static const char* wifiReasonText(uint8_t reason) {
  switch (reason) {
    case 1:   return "UNSPECIFIED";
    case 2:   return "AUTH_EXPIRE";
    case 3:   return "AUTH_LEAVE";
    case 4:   return "ASSOC_EXPIRE";
    case 5:   return "ASSOC_TOOMANY";
    case 6:   return "NOT_AUTHED";
    case 7:   return "NOT_ASSOCED";
    case 8:   return "NO_AP_FOUND";
    case 9:   return "AUTH_FAIL";
    case 10:  return "ASSOC_FAIL";
    case 11:  return "HANDSHAKE_TIMEOUT";
    case 13:  return "BEACON_TIMEOUT";
    case 15:  return "NO_AP_FOUND";
    case 201: return "NO_AP_FOUND";
    case 202: return "AUTH_FAIL";
    case 203: return "ASSOC_FAIL";
    case 204: return "HANDSHAKE_TIMEOUT";
    case 205: return "CONNECTION_FAIL";
    default:  return "UNKNOWN";
  }
}

static void onWifiEvent(arduino_event_t *event) {
  if (!event) return;
  switch (event->event_id) {
    case ARDUINO_EVENT_WIFI_STA_START:
      wifiStaStarted = true;
      Serial.println("[WiFi] STA started (driver connecting).");
      break;
    case ARDUINO_EVENT_WIFI_STA_CONNECTED:
      Serial.println("[WiFi] STA associated with AP (link up).");
      break;
    case ARDUINO_EVENT_WIFI_STA_GOT_IP:
      wifiGotIp = true;
      Serial.print("[WiFi] GOT_IP: ");
      Serial.println(WiFi.localIP());
      break;
    case ARDUINO_EVENT_WIFI_STA_DISCONNECTED: {
      wifiLastReason = event->event_info.wifi_sta_disconnected.reason;
      wifiDisconnected = true;
      wifiGotIp = false;
      wifiConnected = false;
      serverReachable = false;
      Serial.print("[WiFi] DISCONNECTED reason=");
      Serial.print((unsigned int)wifiLastReason);
      Serial.print(" (");
      Serial.print(wifiReasonText(wifiLastReason));
      Serial.println(")");
      break;
    }
    default:
      break;
  }
}

// =====================================================
// 7. HELPER: TEXT CENTERING & SCALING
// =====================================================

static int centeredX(const char* str, uint8_t size, int boxLeft, int boxWidth) {
  int16_t x1, y1;
  uint16_t w, h;
  tft.setTextSize(size);
  tft.getTextBounds(str, 0, 0, &x1, &y1, &w, &h);
  int x = boxLeft + (boxWidth - (int)w) / 2;
  return (x < boxLeft + 4) ? (boxLeft + 4) : x;
}

static uint8_t fitHeadlineSize(const String& msg, int maxWidth) {
  if (msg.length() <= 11) {
    int16_t x1, y1;
    uint16_t w, h;
    tft.setTextSize(3);
    tft.getTextBounds(msg.c_str(), 0, 0, &x1, &y1, &w, &h);
    if ((int)w <= maxWidth) return 3;
  }
  return 2;
}

// =====================================================
// 8. DASHBOARD DRAWING (persistent 320x240 layout)
// =====================================================

static void drawDashboardStatic() {
  tft.fillScreen(COLOR_BG);

  tft.fillRect(4, 4, 312, 30, COLOR_PANEL);
  tft.drawRoundRect(4, 4, 312, 30, 4, COLOR_BORDER);

  tft.setCursor(12, 12);
  tft.setTextSize(2);
  tft.setTextColor(COLOR_CYAN, COLOR_PANEL);
  tft.print("SMARTBOARD");

  tft.fillRect(4, 40, 312, 84, COLOR_PANEL);
  tft.drawRoundRect(4, 40, 312, 84, 4, COLOR_BORDER);
  tft.drawFastHLine(6, 82, 308, COLOR_BORDER);
  tft.drawFastVLine(160, 42, 80, COLOR_BORDER);

  const char* cellLabels[4] = { "WI-FI", "SERVER", "SESSION", "DEVICE" };
  const int cellX[4] = { 12, 168, 12, 168 };
  const int cellY[4] = { 46, 46, 88, 88 };

  for (int i = 0; i < 4; i++) {
    tft.setCursor(cellX[i], cellY[i]);
    tft.setTextSize(1);
    tft.setTextColor(COLOR_GRAY, COLOR_PANEL);
    tft.print(cellLabels[i]);
  }

  tft.fillRect(4, 130, 312, 106, COLOR_PANEL);
  tft.drawRoundRect(4, 130, 312, 106, 4, COLOR_BORDER);
  tft.drawFastHLine(16, 194, 288, COLOR_BORDER);

  prevHeaderBadge    = "";
  prevWifiStatus     = "";
  prevServerStatus   = "";
  prevSessionStatus  = "";
  prevDeviceState    = "";
  prevMainMessage    = "";
  prevMainSubMessage = "";
  dashboardStaticDrawn = true;
}

static void drawCellValue(int cellIdx, const String& value, uint16_t color) {
  const int valX[4] = { 12, 168, 12, 168 };
  const int valY[4] = { 60, 60, 102, 102 };
  const int valW[4] = { 142, 142, 142, 142 };

  tft.fillRect(valX[cellIdx], valY[cellIdx], valW[cellIdx], 16, COLOR_PANEL);
  tft.setCursor(valX[cellIdx], valY[cellIdx]);
  tft.setTextSize(2);
  tft.setTextColor(color, COLOR_PANEL);

  String shown = value;
  if (shown.length() > 11) {
    shown = shown.substring(0, 11);
  }
  tft.print(shown);
}

// =====================================================
// 9. STATE SYNC & RENDERER
// =====================================================

static void syncDashboardFromState() {
  dashWifiStatus = wifiConnected ? "Connected" : "Offline";

  if (!wifiConnected) {
    dashServerStatus = "Offline";
  } else if (serverAuthFailed || currentScreen == SCREEN_AUTH_FAILED) {
    dashServerStatus = "Auth Err";
  } else if (currentScreen == SCREEN_SERVER_ERROR) {
    dashServerStatus = "5xx Err";
  } else if (!serverReachable || currentScreen == SCREEN_SERVER_OFFLINE) {
    dashServerStatus = "Unreach";
  } else {
    dashServerStatus = "Online";
  }

  switch (currentScreen) {
    case SCREEN_BOOT:
      dashDeviceState    = "Boot";
      dashSessionStatus  = "Init";
      dashMainMessage    = "BOOTING";
      dashMainSubMessage = "Initializing display and Wi-Fi...";
      break;

    case SCREEN_NO_WIFI:
      dashDeviceState    = "No Wi-Fi";
      dashSessionStatus  = "--";
      dashMainMessage    = "NO WI-FI";
      dashMainSubMessage = String("Trying ") + getActiveWifiSsid() + "...";
      break;

    case SCREEN_SERVER_OFFLINE:
      dashDeviceState    = "Srv Down";
      dashSessionStatus  = "--";
      dashMainMessage    = "SERVER OFFLINE";
      dashMainSubMessage = String("Host ") + getActiveDjangoHost() + " unreachable";
      break;

    case SCREEN_SERVER_ERROR:
      dashDeviceState    = "Srv Err";
      dashSessionStatus  = "--";
      dashMainMessage    = "SERVER ERROR";
      dashMainSubMessage = "Backend returned 5xx error";
      break;

    case SCREEN_AUTH_FAILED:
      dashDeviceState    = "Auth Err";
      dashSessionStatus  = "--";
      dashMainMessage    = "AUTH FAILED";
      dashMainSubMessage = "Check DEVICE_TOKEN in secrets.h";
      break;

    case SCREEN_NO_SESSION:
      dashDeviceState    = "Idle";
      dashSessionStatus  = "None";
      dashMainMessage    = "NO SESSION";
      dashMainSubMessage = "Short press to re-check session";
      break;

    case SCREEN_NO_BROWSER:
      dashDeviceState    = "No View";
      dashSessionStatus  = "Active";
      dashMainMessage    = "NO BROWSER";
      dashMainSubMessage = "Short: capture | Long: end session";
      break;

    case SCREEN_CAPTURE_SENT:
      dashDeviceState    = "Queued";
      dashSessionStatus  = "Active";
      dashMainMessage    = "CAPTURE SENT";
      dashMainSubMessage = "Waiting for capture completion...";
      break;

    case SCREEN_ENDING:
      dashDeviceState    = "Ending";
      dashSessionStatus  = "Closing";
      dashMainMessage    = "ENDING...";
      dashMainSubMessage = "Closing session and starting job";
      break;

    case SCREEN_PROCESSING:
      dashDeviceState    = "Busy";
      dashSessionStatus  = "OCR/PDF";
      dashMainMessage    = "PROCESSING";
      dashMainSubMessage = (lastStageDetail.length() > 0)
                             ? lastStageDetail
                             : "Running OCR and PDF generation...";
      break;

    case SCREEN_RETRYING:
      dashDeviceState    = "Retry";
      dashSessionStatus  = "Queue";
      dashMainMessage    = "RETRYING";
      dashMainSubMessage = "Re-queuing failed processing...";
      break;

    case SCREEN_DONE:
      dashDeviceState    = "Done";
      dashSessionStatus  = "Complete";
      dashMainMessage    = "COMPLETED";
      dashMainSubMessage = "PDF ready in archive";
      break;

    case SCREEN_FAILED:
      dashDeviceState    = "Failed";
      dashSessionStatus  = "Error";
      dashMainMessage    = "FAILED";
      dashMainSubMessage = (lastErrorSummary.length() > 0)
                             ? lastErrorSummary
                             : "Long press to retry processing";
      break;

    case SCREEN_READY:
    default:
      dashDeviceState    = "Ready";
      dashSessionStatus  = (captureCount > 0) ? ("Cap:" + String(captureCount)) : "Ready";
      dashMainMessage    = "READY";
      dashMainSubMessage = "Short: capture | Long: end session";
      break;
  }
}

static void updateDashboard() {
  if (!dashboardStaticDrawn) {
    drawDashboardStatic();
  }

  if (dashDeviceState != prevHeaderBadge) {
    tft.fillRect(196, 8, 114, 22, COLOR_PANEL);
    uint16_t badgeColor = COLOR_YELLOW;
    if (dashDeviceState == "Ready") badgeColor = COLOR_GREEN;
    else if (!wifiConnected || dashDeviceState == "Auth Err" || dashDeviceState == "Failed") badgeColor = COLOR_RED;
    else if (dashDeviceState == "Busy" || dashDeviceState == "Queued" || dashDeviceState == "Ending") badgeColor = COLOR_CYAN;

    tft.setCursor(200, 12);
    tft.setTextSize(2);
    tft.setTextColor(badgeColor, COLOR_PANEL);
    String badge = dashDeviceState;
    if (badge.length() > 9) badge = badge.substring(0, 9);
    tft.print(badge);
    prevHeaderBadge = dashDeviceState;
  }

  if (dashWifiStatus != prevWifiStatus) {
    drawCellValue(0, dashWifiStatus, wifiConnected ? COLOR_GREEN : COLOR_RED);
    prevWifiStatus = dashWifiStatus;
  }

  if (dashServerStatus != prevServerStatus) {
    uint16_t sColor = COLOR_GRAY;
    if (dashServerStatus == "Online") sColor = COLOR_GREEN;
    else if (dashServerStatus == "5xx Err") sColor = COLOR_AMBER;
    else if (dashServerStatus == "Offline" || dashServerStatus == "Unreach" || dashServerStatus == "Auth Err") sColor = COLOR_RED;
    drawCellValue(1, dashServerStatus, sColor);
    prevServerStatus = dashServerStatus;
  }

  if (dashSessionStatus != prevSessionStatus) {
    drawCellValue(2, dashSessionStatus, COLOR_CYAN);
    prevSessionStatus = dashSessionStatus;
  }

  if (dashDeviceState != prevDeviceState) {
    drawCellValue(3, dashDeviceState, COLOR_YELLOW);
    prevDeviceState = dashDeviceState;
  }

  if (dashMainMessage != prevMainMessage) {
    tft.fillRect(10, 138, 300, 48, COLOR_PANEL);
    uint8_t sz = fitHeadlineSize(dashMainMessage, 292);
    int x = centeredX(dashMainMessage.c_str(), sz, 10, 300);
    int y = (sz == 3) ? 150 : 154;
    tft.setCursor(x, y);
    tft.setTextSize(sz);
    tft.setTextColor(COLOR_WHITE, COLOR_PANEL);
    tft.print(dashMainMessage);
    prevMainMessage = dashMainMessage;
  }

  if (dashMainSubMessage != prevMainSubMessage) {
    tft.fillRect(10, 198, 300, 32, COLOR_PANEL);
    tft.setCursor(14, 208);
    tft.setTextSize(1);
    tft.setTextColor(COLOR_GRAY, COLOR_PANEL);
    String sub = dashMainSubMessage;
    if (sub.length() > 46) sub = sub.substring(0, 46);
    tft.print(sub);
    prevMainSubMessage = dashMainSubMessage;
  }
}

// =====================================================
// 10. NETWORK MONITORING (non-blocking)
// =====================================================

static const char* wifiAuthText(wifi_auth_mode_t auth) {
  switch (auth) {
    case WIFI_AUTH_OPEN:            return "OPEN";
    case WIFI_AUTH_WEP:             return "WEP";
    case WIFI_AUTH_WPA_PSK:         return "WPA_PSK";
    case WIFI_AUTH_WPA2_PSK:        return "WPA2_PSK";
    case WIFI_AUTH_WPA_WPA2_PSK:    return "WPA_WPA2_PSK";
    case WIFI_AUTH_WPA2_ENTERPRISE: return "WPA2_ENTERPRISE";
    case WIFI_AUTH_WPA3_PSK:        return "WPA3_PSK";
    case WIFI_AUTH_WPA2_WPA3_PSK:   return "WPA2_WPA3_PSK";
    default:                        return "UNKNOWN";
  }
}

static void scanWifiNetworks() {
  Serial.println("[WiFi] Scanning for 2.4 GHz networks...");
  int n = WiFi.scanNetworks();
  if (n <= 0) {
    Serial.println("[WiFi] Scan found no networks (none in range, or scan failed).");
    return;
  }
  Serial.printf("[WiFi] Detected %d network(s):\n", n);
  bool primaryFound = false;
  bool fallbackFound = false;
  for (int i = 0; i < n; i++) {
    String ssid    = WiFi.SSID(i);
    int32_t rssi   = WiFi.RSSI(i);
    int32_t channel = WiFi.channel(i);
    wifi_auth_mode_t auth = WiFi.encryptionType(i);
    Serial.printf("  %d) \"%s\"  RSSI=%d dBm  ch=%d  auth=%s\n",
                  i + 1, ssid.c_str(), (int)rssi, (int)channel, wifiAuthText(auth));
    if (ssid == WIFI_SSID) primaryFound = true;
    if (hasFallbackWifi() && ssid == WIFI_SSID_FALLBACK) fallbackFound = true;
  }
  WiFi.scanDelete();

  Serial.printf("[WiFi] Primary SSID \"%s\": %s\n",
                WIFI_SSID, primaryFound ? "FOUND" : "NOT FOUND");
  if (hasFallbackWifi()) {
    Serial.printf("[WiFi] Fallback SSID \"%s\": %s\n",
                  WIFI_SSID_FALLBACK, fallbackFound ? "FOUND" : "NOT FOUND");
  }
}

static void wifiBeginAttempt() {
  wifiGotIp = false;
  wifiDisconnected = false;
  wifiStaStarted = false;
  wifiLastReason = 0;

  applyIpConfigForActiveWifi();

  const char* ssid = getActiveWifiSsid();
  const char* pass = getActiveWifiPassword();
  Serial.printf("Starting Wi-Fi attempt to \"%s\"...\n", ssid);

  WiFi.begin(ssid, pass);
  wifiState = WIFI_STATE_CONNECTING;
  wifiAttemptStart = millis();
}

static void maintainWiFi() {
  switch (wifiState) {
    case WIFI_STATE_CONNECTING:
      if (wifiGotIp) {
        wifiState = WIFI_STATE_CONNECTED;
        wifiConnected = true;
        wifiFailedAttempts = 0;
        Serial.println("Wi-Fi connected.");
        Serial.print("ESP32 IP: ");
        Serial.println(WiFi.localIP());
        Serial.print("Gateway:  ");
        Serial.println(WiFi.gatewayIP());
      } else if (wifiDisconnected) {
        wifiDisconnected = false;
        wifiConnected = false;
        wifiFailedAttempts++;
        if (wifiFailedAttempts >= 2) {
          switchWifiNetwork();
          wifiFailedAttempts = 0;
        }
        wifiState = WIFI_STATE_FAILED;
        wifiRetryAt = millis() + WIFI_RETRY_INTERVAL_MS;
      } else if (millis() - wifiAttemptStart >= WIFI_CONNECT_TIMEOUT_MS) {
        Serial.println("Wi-Fi connection timeout; stopping driver.");
        WiFi.disconnect();
        wifiConnected = false;
        wifiFailedAttempts++;
        if (wifiFailedAttempts >= 2) {
          switchWifiNetwork();
          wifiFailedAttempts = 0;
        }
        wifiState = WIFI_STATE_FAILED;
        wifiRetryAt = millis() + WIFI_RETRY_INTERVAL_MS;
      }
      break;

    case WIFI_STATE_FAILED:
      if (millis() >= wifiRetryAt) {
        Serial.println("Retrying Wi-Fi connection...");
        wifiBeginAttempt();
      }
      break;

    case WIFI_STATE_CONNECTED:
      if (!wifiConnected) {
        serverReachable = false;
        serverAuthFailed = false;
        serverFailureCount = 0;
        wifiState = WIFI_STATE_FAILED;
        wifiRetryAt = millis() + WIFI_RETRY_INTERVAL_MS;
      }
      break;

    case WIFI_STATE_IDLE:
    default:
      break;
  }
}

static String buildApiUrl(const char* endpoint) {
  return "http://" + String(getActiveDjangoHost()) + ":" + String(DJANGO_PORT) +
         String(API_BASE_PATH) + String(endpoint);
}

// Returns: 0 = ok/reachable, 1 = timeout/refused, 2 = auth failed, 3 = server error
static int pollDeviceStatus(int& outCaptureCount, int& outPendingAgeSeconds) {
  if (!wifiConnected) return 1;

  HTTPClient http;
  String url = buildApiUrl("/device/status/");
  if (!http.begin(url)) return 1;
  http.addHeader("Authorization", String("Token ") + DEVICE_TOKEN);
  http.setConnectTimeout(2000);
  http.setTimeout(2500);

  int statusCode = http.GET();
  String response = (statusCode > 0) ? http.getString() : "";
  http.end();

  if (statusCode <= 0) {
    return 1;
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

  captureCommandUnresolved = false;
  captureCommandUnresolvedKnown = false;
  captureCommandUnresolvedPending = false;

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

  int ucIdx = response.indexOf("\"unresolved_command\":");
  if (ucIdx >= 0) {
    captureCommandUnresolvedKnown = true;
    int v = ucIdx + 21;
    while (v < (int)response.length() && response[v] == ' ') v++;
    captureCommandUnresolved = (v < (int)response.length() && response[v] == 't');
  }

  int usIdx = response.indexOf("\"unresolved_command_status\":");
  if (usIdx >= 0) {
    int v = usIdx + 28;
    while (v < (int)response.length() && response[v] == ' ') v++;
    captureCommandUnresolvedPending =
        (v < (int)response.length() && response[v] == '"' &&
         response.indexOf("\"pending\"", v) >= 0 &&
         response.indexOf("\"pending\"", v) < v + 12);
  }

  return 0;
}

static void pollProcessingStatus(String& outStageDetail, String& outErrorSummary, int& outProgress) {
  if (!wifiConnected) return;

  HTTPClient http;
  String url = buildApiUrl("/device/processing-status/");
  if (!http.begin(url)) return;
  http.addHeader("Authorization", String("Token ") + DEVICE_TOKEN);
  http.setConnectTimeout(2000);
  http.setTimeout(2500);

  int statusCode = http.GET();
  String response = (statusCode > 0) ? http.getString() : "";
  http.end();

  if (statusCode <= 0) return;

  int sdIdx = response.indexOf("\"stage_detail\":");
  if (sdIdx >= 0) {
    int q1 = response.indexOf('"', sdIdx + 15);
    if (q1 >= 0) {
      int q2 = response.indexOf('"', q1 + 1);
      if (q2 > q1) outStageDetail = response.substring(q1 + 1, q2);
    }
  }

  int esIdx = response.indexOf("\"error_summary\":");
  if (esIdx >= 0) {
    int q1 = response.indexOf('"', esIdx + 16);
    if (q1 >= 0) {
      int q2 = response.indexOf('"', q1 + 1);
      if (q2 > q1) outErrorSummary = response.substring(q1 + 1, q2);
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
  String url = buildApiUrl("/device/capture-request/");
  if (!http.begin(url)) return;
  http.addHeader("Authorization", String("Token ") + DEVICE_TOKEN);

  Serial.printf("POST %s\n", url.c_str());
  int statusCode = http.POST(String(""));
  Serial.printf("Capture request HTTP status: %d\n", statusCode);

  if (statusCode == 201) {
    Serial.println("SUCCESS: Capture command queued.");
    currentScreen = SCREEN_CAPTURE_SENT;
    captureCommandPending = true;
  } else if (statusCode == 200) {
    Serial.println("Capture already in progress; waiting for it to finish.");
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
  String url = buildApiUrl("/device/end-session/");
  if (!http.begin(url)) return;
  http.addHeader("Authorization", String("Token ") + DEVICE_TOKEN);

  Serial.printf("POST %s\n", url.c_str());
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
  String url = buildApiUrl("/device/retry-processing/");
  if (!http.begin(url)) return;
  http.addHeader("Authorization", String("Token ") + DEVICE_TOKEN);

  Serial.printf("POST %s\n", url.c_str());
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
  syncDashboardFromState();
  updateDashboard();

  pinMode(BUTTON_PIN, INPUT_PULLUP);
  Serial.println("Physical button enabled on GPIO2.");

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.setAutoReconnect(false);
  WiFi.onEvent(onWifiEvent);

  scanWifiNetworks();
  wifiBeginAttempt();

  Serial.println("Firmware setup completed.");
}

// =====================================================
// 12. MAIN LOOP
// =====================================================

void loop() {
  maintainWiFi();

  if (wifiConnected &&
      (currentScreen == SCREEN_NO_WIFI || currentScreen == SCREEN_BOOT)) {
    currentScreen = SCREEN_READY;
  }

  if (!wifiConnected) {
    currentScreen = SCREEN_NO_WIFI;
    syncDashboardFromState();
    if (millis() - lastLcdUpdate >= LCD_UPDATE_INTERVAL_MS) {
      lastLcdUpdate = millis();
      updateDashboard();
    }
    delay(5);
    return;
  }

  // --- Button handling FIRST (non-blocking) ---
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
            if (!processingLock) {
              if (currentScreen == SCREEN_READY || currentScreen == SCREEN_NO_BROWSER ||
                  currentScreen == SCREEN_CAPTURE_SENT) {
                if (currentScreen == SCREEN_CAPTURE_SENT || !captureCommandPending) {
                  sendCaptureRequest();
                }
              } else if (currentScreen == SCREEN_NO_SESSION) {
                lastStatusPoll = 0;
              }
            }
          }
        }
        Serial.println("Button released.");
      }
    }
  }

  // Long press detection
  if (stableButtonState == LOW && !longPressHandled &&
      millis() - pressStartTime >= LONG_PRESS_MS) {
    longPressHandled = true;

    if (!processingLock) {
      if (currentScreen == SCREEN_READY || currentScreen == SCREEN_CAPTURE_SENT ||
          currentScreen == SCREEN_NO_BROWSER) {
        Serial.println("Long press detected - ending session.");
        sendEndSession();
      } else if (currentScreen == SCREEN_FAILED) {
        Serial.println("Long press detected - retry processing.");
        sendRetryProcessing();
      }
    }
  }

  if (processingLock && (currentScreen == SCREEN_FAILED || currentScreen == SCREEN_DONE)) {
    processingLock = false;
  }

  // --- Periodic device status polling (every 3s) ---
  if (millis() - lastStatusPoll >= STATUS_POLL_INTERVAL_MS) {
    lastStatusPoll = millis();
    int statusResult = pollDeviceStatus(captureCount, pendingCommandAgeSeconds);

    if (statusResult == 1) {
      serverFailureCount++;
      if (serverFailureCount >= 3) {
        serverReachable = false;
        if (currentScreen != SCREEN_SERVER_OFFLINE) {
          currentScreen = SCREEN_SERVER_OFFLINE;
        }
        switchDjangoHost();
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

      if (captureCommandUnresolvedKnown && !captureCommandUnresolved) {
        captureCommandPending = false;
        if (currentScreen == SCREEN_CAPTURE_SENT) {
          currentScreen = SCREEN_READY;
        }
      } else if (captureCommandUnresolved) {
        captureCommandPending = true;
        if (currentScreen == SCREEN_READY) {
          currentScreen = SCREEN_CAPTURE_SENT;
        }
      }

      if (currentScreen == SCREEN_SERVER_OFFLINE ||
          currentScreen == SCREEN_SERVER_ERROR ||
          currentScreen == SCREEN_AUTH_FAILED) {
        currentScreen = captureCommandPending ? SCREEN_CAPTURE_SENT : SCREEN_READY;
      }
    }
  }

  // --- Periodic processing status polling when ending/processing/retrying ---
  if ((currentScreen == SCREEN_ENDING || currentScreen == SCREEN_PROCESSING ||
       currentScreen == SCREEN_RETRYING) &&
      (millis() - lastProcessingPoll >= PROCESSING_POLL_INTERVAL_MS)) {
    lastProcessingPoll = millis();
    pollProcessingStatus(lastStageDetail, lastErrorSummary, lastProgress);
  }

  syncDashboardFromState();
  if (millis() - lastLcdUpdate >= LCD_UPDATE_INTERVAL_MS) {
    lastLcdUpdate = millis();
    updateDashboard();
  }
}