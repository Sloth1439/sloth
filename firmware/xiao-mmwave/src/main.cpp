#include <stdio.h>
#include <string.h>
#include <inttypes.h>
#include <vector>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "esp_err.h"

// ===== Protocol  =====
#define SOF_BYTE            0x01
#define SIZE_SOF            1
#define SIZE_ID             2
#define SIZE_LEN            2
#define SIZE_TYPE           2
#define SIZE_HEAD_CKSUM     1
#define SIZE_FRAME_HEADER   (SIZE_SOF + SIZE_ID + SIZE_LEN + SIZE_TYPE + SIZE_HEAD_CKSUM)
#define SIZE_DATA_CKSUM     1
#define FRAME_BUFFER_SIZE   512

// ===== UART wiring candidates (sensor <-> ESP32C6) =====
// We will auto-scan these common mappings and lock onto the first that receives bytes.
struct UartMap { uart_port_t port; int tx; int rx; const char* name; };
static UartMap kCandidates[] = {
    // XIAO ESP32C6 default UART0 on D6/D7 -> GPIO16 (TX), GPIO17 (RX)
    { UART_NUM_0, 16, 17, "UART0 TX16/RX17 (D6/D7)" },
    { UART_NUM_0, 17, 16, "UART0 TX17/RX16 (swap)" },

    // Other community-documented mappings sometimes used on shields / variants:
    { UART_NUM_0, 21, 20, "UART0 TX21/RX20" },
    { UART_NUM_0, 20, 21, "UART0 TX20/RX21" },

    // Fallbacks if someone rewired to UART1:
    { UART_NUM_1,  6,  7, "UART1 TX6/RX7" },
    { UART_NUM_1,  7,  6, "UART1 TX7/RX6" },
};
static const int kNumCandidates = sizeof(kCandidates)/sizeof(kCandidates[0]);

#define UART_BAUD           115200
#define RX_BUF_SZ           2048
#define TX_BUF_SZ           256

static const char* TAG = "mmw_uart";


static uart_port_t g_uart = UART_NUM_MAX;

// ===== Logging & output tuning =====
static const bool kLogChecksumWarnings = false;   // quiet noisy checksum advisories
static const bool kLogFrameSummary     = false;   // per-frame header logs
static const bool kLogImmediateRates   = false;   // log each parsed metric immediately
static const uint32_t kRateEmitPeriodMs = 1000;   // min period between summary lines

// Heartbeat verbosity and HR smoothing
static const bool kPrintHeartbeat = false;    // quiet the alive messages
static const int  kHRWindow = 10;             // moving average window for HR
static const int  kBRWindow = 10;             // moving average window for Breath Rate



// Heart-rate moving average state
static float s_hr_window[kHRWindow] = {0};
static int   s_hr_count = 0;
static int   s_hr_idx   = 0;
static float s_hr_sum   = 0.0f;
static volatile float g_heart_avg = -1.0f;    // exposed averaged HR

// Breath-rate moving average state
static float s_br_window[kBRWindow] = {0};
static int   s_br_count = 0;
static int   s_br_idx   = 0;
static float s_br_sum   = 0.0f;
static volatile float g_breath_avg = -1.0f;   // exposed averaged Breath Rate



// Shared latest metrics (updated by parser)
static volatile float g_last_breath = -1.0f;
static volatile float g_last_heart  = -1.0f;
static volatile bool  g_breath_updated = false;
static volatile bool  g_heart_updated  = false;

static esp_err_t uart_sensor_init(uart_port_t port, int tx, int rx) {
    // If a driver is already installed on another port, delete it first
    if (g_uart != UART_NUM_MAX) {
        uart_driver_delete(g_uart);
        g_uart = UART_NUM_MAX;
    }

    uart_config_t cfg = {};
    cfg.baud_rate = UART_BAUD;
    cfg.data_bits = UART_DATA_8_BITS;
    cfg.parity    = UART_PARITY_DISABLE;
    cfg.stop_bits = UART_STOP_BITS_1;
    cfg.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
    cfg.rx_flow_ctrl_thresh = 0;
    cfg.source_clk = UART_SCLK_DEFAULT;

    esp_err_t err;
    err = uart_param_config(port, &cfg);
    if (err != ESP_OK) { ESP_LOGE(TAG, "uart_param_config failed: %d", (int)err); return err; }

    err = uart_set_pin(port, tx, rx, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE);
    if (err != ESP_OK) { ESP_LOGE(TAG, "uart_set_pin(%d,%d) failed: %d", tx, rx, (int)err); return err; }

    err = uart_driver_install(port, RX_BUF_SZ, TX_BUF_SZ, 0, NULL, 0);
    if (err != ESP_OK) { ESP_LOGE(TAG, "uart_driver_install failed: %d", (int)err); return err; }

    g_uart = port;
    return ESP_OK;
}

static uint8_t checksum_sum(const uint8_t* p, size_t n) {
    uint32_t s = 0;
    for (size_t i = 0; i < n; ++i) s += p[i];
    return (uint8_t)(s & 0xFF); // simple 8-bit sum (tolerant; spec unknown)
}

static int hexstr(char* out, size_t out_sz, const uint8_t* in, size_t n) {
    static const char* H = "0123456789ABCDEF";
    if (out_sz < n * 2 + 1) return -1;
    for (size_t i = 0; i < n; ++i) { out[2*i] = H[in[i] >> 4]; out[2*i+1] = H[in[i] & 0xF]; }
    out[n*2] = '\0';
    return (int)(n*2);
}

// === Helpers for frame parsing and metrics extraction ===
static uint8_t checksum_sum8(const uint8_t* p, size_t n) {
    uint32_t s = 0; for (size_t i = 0; i < n; ++i) s += p[i]; return (uint8_t)(s & 0xFF);
}

// find pattern in arbitrary binary (not NUL-terminated)
static const uint8_t* memmem8(const uint8_t* hay, size_t hlen, const char* needle) {
    size_t nlen = strlen(needle);
    if (nlen == 0 || hlen < nlen) return nullptr;
    for (size_t i = 0; i + nlen <= hlen; ++i) {
        if (memcmp(hay + i, needle, nlen) == 0) return hay + i;
    }
    return nullptr;
}

// CRC-8 Dallas/Maxim (poly 0x31, reflected 0x8C), init 0x00
static uint8_t crc8_dallas(const uint8_t* p, size_t n) {
    uint8_t crc = 0x00;
    for (size_t i = 0; i < n; ++i) {
        uint8_t inbyte = p[i];
        for (uint8_t j = 0; j < 8; j++) {
            uint8_t mix = (crc ^ inbyte) & 0x01;
            crc >>= 1;
            if (mix) crc ^= 0x8C; // reversed 0x31
            inbyte >>= 1;
        }
    }
    return crc;
}

static void parse_metrics_from_payload(const uint8_t* data, size_t len) {
    const uint8_t* p;
    if ((p = memmem8(data, len, "breath rate = "))) {
        float val = 0.0f;
        char tmp[32]; size_t i = 0; p += strlen("breath rate = ");
        while (i < sizeof(tmp) - 1 && (size_t)(p - data) < len && (((*p) >= '0' && (*p) <= '9') || (*p) == '.')) { tmp[i++] = (char)*p++; }
        tmp[i] = '\0';
        if (i > 0) {
            g_last_breath = strtof(tmp, nullptr);
            g_breath_updated = true;
            // Update breath-rate moving average (last kBRWindow readings)
            float v = g_last_breath;
            if (s_br_count < kBRWindow) {
                s_br_window[s_br_idx] = v;
                s_br_sum += v;
                s_br_count++;
            } else {
                s_br_sum -= s_br_window[s_br_idx];
                s_br_window[s_br_idx] = v;
                s_br_sum += v;
            }
            s_br_idx = (s_br_idx + 1) % kBRWindow;
            g_breath_avg = (s_br_count > 0) ? (s_br_sum / s_br_count) : v;
            if (kLogImmediateRates) {
                ESP_LOGI(TAG, "BREATH_RATE %.3f", (double)g_last_breath);
            }
        }
    }
    if ((p = memmem8(data, len, "heart rate = "))) {
        float val = 0.0f;
        char tmp[32]; size_t i = 0; p += strlen("heart rate = ");
        while (i < sizeof(tmp) - 1 && (size_t)(p - data) < len && (((*p) >= '0' && (*p) <= '9') || (*p) == '.')) { tmp[i++] = (char)*p++; }
        tmp[i] = '\0';
        if (i > 0) {
            g_last_heart = strtof(tmp, nullptr);
            g_heart_updated = true;
            // Update heart-rate moving average (last kHRWindow readings)
            float v = g_last_heart;
            if (s_hr_count < kHRWindow) {
                s_hr_window[s_hr_idx] = v;
                s_hr_sum += v;
                s_hr_count++;
            } else {
                s_hr_sum -= s_hr_window[s_hr_idx];
                s_hr_window[s_hr_idx] = v;
                s_hr_sum += v;
            }
            s_hr_idx = (s_hr_idx + 1) % kHRWindow;
            g_heart_avg = (s_hr_count > 0) ? (s_hr_sum / s_hr_count) : v;
            if (kLogImmediateRates) {
                ESP_LOGI(TAG, "HEART_RATE %.3f", (double)g_last_heart);
            }
        }
    }
}

// --- Plausibility helpers ---
static inline bool is_type_pair(uint16_t t, uint16_t a, uint16_t b) { return (t == a) || (t == b); }

static bool typical_len_ok(uint16_t type, uint16_t len) {
    if (len == 0) return false;
    // Small control/param frames
    if (is_type_pair(type, 0x0A16, 0x160A) || // seen len ~4
        is_type_pair(type, 0x0A14, 0x140A))   // seen len ~4
        return len <= 8;
    if (is_type_pair(type, 0x0A13, 0x130A))   // seen len ~12
        return len <= 16;
    if (is_type_pair(type, 0x0100, 0x0001))   // seen len ~23/24
        return (len >= 20 && len <= 32);
    // Large streaming frames (sensor dumps often 512 bytes). Allow, but don't spam logs.
    if (is_type_pair(type, 0x060B, 0x0B06) ||
        is_type_pair(type, 0x090F, 0x0F09))
        return len <= 512;
    // Fallback conservative bound
    return len < 256;
}

// Task prototype for mmwave UART reader
static void mmwave_task(void* arg);

extern "C" void app_main(void) {
    ESP_LOGI(TAG, "[BOOT] app_main start");
    BaseType_t ok = xTaskCreate(mmwave_task, "mmwave_task", 4096, NULL, tskIDLE_PRIORITY + 1, NULL);
    ESP_LOGI(TAG, "[BOOT] xTaskCreate(mmwave_task) -> %ld", (long)ok);
    if (ok != pdPASS) {
        ESP_LOGE(TAG, "Failed to start mmwave_task");
    }

    // Continuous heartbeat so we know firmware is alive
    uint32_t hb = 0;
    for (;;) {
        if (kPrintHeartbeat) {
            printf("[HB] alive %lu\n", (unsigned long)hb);
        }
        hb++;
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

// mmWave UART parser task: auto-scan, parse TinyFrame, extract breath/heart rates
static void mmwave_task(void* arg) {
    ESP_LOGI(TAG, "[MMW] auto-scan + parser start");

    // 1) Scan UART mappings
    int winner = -1;
    for (int i = 0; i < kNumCandidates; ++i) {
        ESP_LOGI(TAG, "TRY %s @ %d baud", kCandidates[i].name, UART_BAUD);
        if (uart_sensor_init(kCandidates[i].port, kCandidates[i].tx, kCandidates[i].rx) != ESP_OK) continue;
        TickType_t t0 = xTaskGetTickCount();
        uint8_t probe[64];
        while ((xTaskGetTickCount() - t0) < pdMS_TO_TICKS(1500)) {
            int r = uart_read_bytes(g_uart, probe, sizeof(probe), pdMS_TO_TICKS(50));
            if (r > 0) { winner = i; break; }
            vTaskDelay(pdMS_TO_TICKS(10));
        }
        if (winner >= 0) break;
    }
    if (winner < 0) {
        ESP_LOGE(TAG, "No UART mapping produced data.");
        while (true) vTaskDelay(pdMS_TO_TICKS(1000));
    }
    ESP_LOGI(TAG, "LOCKED: %s", kCandidates[winner].name);

    // 2) Streaming parser: look for SOF=0x01, then header, payload, checksums
    std::vector<uint8_t> buf; buf.reserve(2048);
    uint8_t rx[256];

    for (;;) {
        int r = uart_read_bytes(g_uart, rx, sizeof(rx), pdMS_TO_TICKS(100));
        if (r > 0) {
            buf.insert(buf.end(), rx, rx + r);

            // consume frames
            for (;;) {
                // resync on SOF
                size_t pos = 0;
                while (pos < buf.size() && buf[pos] != SOF_BYTE) pos++;
                if (pos > 0) buf.erase(buf.begin(), buf.begin() + (ptrdiff_t)pos);
                if (buf.size() < SIZE_FRAME_HEADER) break; // need more

                // Header: 1(SOF) + 2(ID) + 2(LEN) + 2(TYPE) + 1(HCK)
                const uint8_t* p = buf.data();
                uint8_t sof = p[0];
                if (sof != SOF_BYTE) { buf.erase(buf.begin()); continue; }

                // Read fields in both endiannesses; we will choose the more plausible combo.
                uint16_t id_le   = (uint16_t)p[1] | ((uint16_t)p[2] << 8);
                uint16_t len_le  = (uint16_t)p[3] | ((uint16_t)p[4] << 8);
                uint16_t typ_le  = (uint16_t)p[5] | ((uint16_t)p[6] << 8);

                uint16_t id_be   = (uint16_t)p[2] | ((uint16_t)p[1] << 8);
                uint16_t len_be  = (uint16_t)p[4] | ((uint16_t)p[3] << 8);
                uint16_t typ_be  = (uint16_t)p[6] | ((uint16_t)p[5] << 8);

                uint8_t  hck     = p[7];

                auto type_plausible_le = [](uint16_t t){
                    switch (t) {
                        case 0x060B: case 0x160A: case 0x090F: case 0x170A:
                        case 0x130A: case 0x140A: case 0x040A: case 0x0001:
                            return true;
                        default: return false;
                    }
                };
                auto type_plausible_be = [](uint16_t t){
                    switch (t) {
                        case 0x0B06: case 0x0A16: case 0x0F09: case 0x0A17:
                        case 0x0A13: case 0x0A14: case 0x0A04: case 0x0100:
                            return true;
                        default: return false;
                    }
                };

                // Choose candidate based on plausibility: small-ish length and known type.
                const size_t MAX_REASONABLE_LEN = 512; // we have seen ~12, 24, etc.; avoid absurd 3k+ lengths
                bool le_ok = (len_le > 0 && len_le <= MAX_REASONABLE_LEN && type_plausible_le(typ_le));
                bool be_ok = (len_be > 0 && len_be <= MAX_REASONABLE_LEN && type_plausible_be(typ_be));

                uint16_t id   = id_le;
                uint16_t dlen = len_le;
                uint16_t type = typ_le;

                if (!le_ok && be_ok) { id = id_be; dlen = len_be; type = typ_be; }
                else if (!le_ok && !be_ok) {
                    // Neither looks right; discard one byte and try again to avoid latching onto ASCII 0x01 inside payload
                    buf.erase(buf.begin());
                    continue;
                }

                // Advisory header checksums; don't reject purely on this.
                uint8_t sum_no_sof   = checksum_sum8(p + 1, SIZE_ID + SIZE_LEN + SIZE_TYPE);
                uint8_t sum_with_sof = checksum_sum8(p,     SIZE_SOF + SIZE_ID + SIZE_LEN + SIZE_TYPE);
                uint8_t neg_no_sof   = (uint8_t)(0u - sum_no_sof);
                uint8_t neg_with_sof = (uint8_t)(0u - sum_with_sof);
                uint8_t crc_no_sof   = crc8_dallas(p + 1, SIZE_ID + SIZE_LEN + SIZE_TYPE);
                uint8_t crc_with_sof = crc8_dallas(p,     SIZE_SOF + SIZE_ID + SIZE_LEN + SIZE_TYPE);

                bool h_ok =
                    (hck == sum_no_sof) || (hck == sum_with_sof) ||
                    (((uint8_t)(sum_no_sof   + hck)) == 0) ||
                    (((uint8_t)(sum_with_sof + hck)) == 0) ||
                    (hck == crc_no_sof) || (hck == crc_with_sof);

                size_t need = SIZE_FRAME_HEADER + (size_t)dlen + SIZE_DATA_CKSUM;
                if (buf.size() < need) break; // wait for full frame

                const uint8_t* data = p + SIZE_FRAME_HEADER;
                uint8_t dck   = *(data + dlen);
                uint8_t d_sum = checksum_sum8(data, dlen);
                uint8_t d_neg = (uint8_t)(0u - d_sum);
                uint8_t d_crc = crc8_dallas(data, dlen);

                bool d_ok = (dck == d_sum) || (((uint8_t)(d_sum + dck)) == 0) || (dck == d_crc);

                if (!h_ok) {
                    if (kLogChecksumWarnings) {
                        ESP_LOGW(TAG,
                                 "BAD HCK(advisory): got %02X; sum[%02X/%02X], neg[%02X/%02X], crc[%02X/%02X] (ID=%04X TYPE=%04X LEN=%u)",
                                 hck, sum_no_sof, sum_with_sof, neg_no_sof, neg_with_sof, crc_no_sof, crc_with_sof,
                                 id, type, (unsigned)dlen);
                    }
                }
                if (!d_ok) {
                    if (kLogChecksumWarnings) {
                        ESP_LOGW(TAG, "BAD DCK(advisory): got %02X; sum=%02X neg=%02X crc=%02X (ID=%04X TYPE=%04X LEN=%u)",
                                 dck, d_sum, d_neg, d_crc, id, type, (unsigned)dlen);
                    }
                }

                // Log and try to parse metrics regardless; this helps when vendor checksum differs
                if (kLogFrameSummary && typical_len_ok(type, dlen) && (h_ok || d_ok)) {
                    ESP_LOGI(TAG, "FRAME id=%04X type=%04X len=%u hck=%s dck=%s", id, type, (unsigned)dlen,
                             h_ok ? "OK" : "BAD", d_ok ? "OK" : "BAD");
                }
                parse_metrics_from_payload(data, dlen);

                // drop this candidate frame from buffer (even if checksums disagreed) to make forward progress
                buf.erase(buf.begin(), buf.begin() + (ptrdiff_t)need);
            }
        }
        {
            static TickType_t last_emit = 0;
            TickType_t now = xTaskGetTickCount();
            if ((g_breath_updated || g_heart_updated) && (now - last_emit) >= pdMS_TO_TICKS(kRateEmitPeriodMs)) {
                // Prefer BR averaged (if available), HR raw (last value)
                float hr = g_last_heart; // HR: raw (no averaging)
                float br = (g_breath_avg >= 0.0f) ? g_breath_avg : g_last_breath; // BR: averaged when available
                if (br >= 0.0f && hr >= 0.0f) {
                    printf("BR=%.0f HR=%.0f\n", (double)br, (double)hr);
                } else if (br >= 0.0f) {
                    printf("BR=%.0f\n", (double)br);
                } else if (hr >= 0.0f) {
                    printf("HR=%.0f\n", (double)hr);
                }
                g_breath_updated = false;
                g_heart_updated  = false;
                last_emit = now;
            }
        }
        vTaskDelay(pdMS_TO_TICKS(5));
    }
}