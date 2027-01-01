# MQTT and data format, version 2

## Topics

`stocksense/{company}/{site}/{node}/{type}`

| Type | Direction | QoS | Retained | Content |
|---|---|---|---|---|
| `telemetry` | node to cloud | 1 | no | Weight, quantity, climate and power, every 30 s (5 s to 1 h) |
| `events` | node to cloud | 1 | no | Movements and alarms, at once |
| `status` | node to cloud | 1 | yes | Online, or offline through the last will |
| `cmd` | cloud to node | 1 | no | Commands |
| `cmd/response` | node to cloud | 1 | no | Result of a command |

## Changes from version 1

- One message carries up to three bins in `bins`, because one node has three scales. Version 1 had room for one.
- `seq` and `schema` were added. `seq` never repeats, even after a restart, and is how duplicates are removed.
- `time_estimated` is true when the node restarted offline and has not yet reached a time server.
- The learning notes used another topic order (`.../bin/{bin}/...`). The order above is the only one in use.

## Telemetry

```json
{
  "schema": 2, "device_id": "SS-A0B1C2D3E4F5", "firmware_version": "1.0.0", "seq": 14205,
  "timestamp": "2026-10-26T14:30:00Z", "time_estimated": false,
  "bins": [
    { "channel": 1, "raw_adc_counts": 1759260, "net_weight_g": 1950.0, "quantity": 30, "stable": true, "fault": false, "overload": false }
  ],
  "environment": { "temperature_c": 28.40, "humidity_pct": 61.00 },
  "power": { "mains_connected": true, "battery_voltage_v": 4.10, "battery_percentage": 92 },
  "link": { "rssi_dbm": -58, "queued": 1 }
}
```

`quantity` is null until the bin has an item.

## Events

Same envelope, with `event_type`, `severity`, `channel` and `data` in place of `bins`:

```json
"event_type": "ANOMALY_UNAUTHENTICATED_REMOVAL", "severity": "HIGH", "channel": 1,
"data": { "weight_before_g": 1950.0, "weight_after_g": 650.0, "delta_weight_g": -1300.0, "quantity_delta": -20, "quantity_after": 10, "rfid_uid": null }
```

| Event | When |
|---|---|
| `STOCK_ADDED`, `STOCK_REMOVED` | The weight settled at a new level |
| `ANOMALY_UNAUTHENTICATED_REMOVAL` | Removal without a known card in the last 30 s |
| `ANOMALY_BULK_REMOVAL` | Removal at or above the limit set for the bin |
| `ANOMALY_OFF_HOURS_REMOVAL` | Removal outside opening hours, with a card |
| `STOCK_LOW`, `STOCK_OUT` | At or below the warning level, or nothing left |
| `OVER_TEMPERATURE`, `HIGH_HUMIDITY`, `ENV_NORMAL` | Limit crossed, and back to normal |
| `POWER_OUTAGE`, `POWER_RESTORED`, `LOW_BATTERY` | Input missing for 200 ms, back again, 15 % left |
| `SENSOR_FAULT`, `SENSOR_RECOVERED`, `OVERLOAD` | Converter silent or at its limit, working again, more than 105 % of capacity |
| `BADGE_SCAN`, `BOOT` | Any card read, node started |

## Commands

```json
{ "command_id": "cmd_8f3a...", "action": "CALIBRATE", "parameters": { "channel": 1, "known_reference_weight_g": 2000 } }
```

| Action | Parameters |
|---|---|
| `TARE_SCALE` | `channel` |
| `CALIBRATE` | `channel`, `known_reference_weight_g` |
| `SET_CONFIG` | `channels`, `badges`, limits, opening hours, report interval. Sent at every reconnect |
| `IDENTIFY`, `REBOOT` | none |
| `OTA_UPDATE` | `version`, `url`, `sha256`, `signature` |

The answer has the same `command_id`, a `status` of `ok` or `error`, and a `detail` text.
