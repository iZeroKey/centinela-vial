// ESP32-S3: LED de alerta por comandos seriales (115200).
// LED externo + resistencia en GPIO2 (cambia LED_PIN si usas otro).
// Protocolo: "ALERT\n" enciende, "CLEAR\n" apaga. Responde "OK <cmd>".
#define LED_PIN 2

String buf;

void setup() {
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  Serial.begin(115200);
}

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      buf.trim();
      if (buf == "ALERT") {
        digitalWrite(LED_PIN, HIGH);
        Serial.println("OK ALERT");
      } else if (buf == "CLEAR") {
        digitalWrite(LED_PIN, LOW);
        Serial.println("OK CLEAR");
      }
      buf = "";
    } else if (c != '\r') {
      buf += c;
    }
  }
}
