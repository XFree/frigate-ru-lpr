# Frigate RU LPR (HACS Integration)

Интеграция Home Assistant для NVR-моста распознавания российских автомобильных номеров (Frigate NVR + YOLOv8 + Runoi CRNN OCR + MQTT).

## Возможности (`v1.1.0`)

- **Кастомная карточка `custom:frigate-ru-lpr-feed` (встроена в плагин):** мгновенная пагинация по WebSocket API, поиск номера (латиница/кириллица), фильтры («С номером», «Свои», «≥50 км/ч»), встроенный просмотр MP4-клипа в модальном окне, увеличение кропа и кнопка `+` для добавления номера в справочник в 1 клик.
- **WebSocket API HA:** `frigate_ru_lpr/events`, `frigate_ru_lpr/known_plates/list`, `frigate_ru_lpr/known_plates/upsert`.
- **Config Flow + Options Flow:** настройка URL NVR-моста (`http://192.168.31.140:9310`), ID камеры (`camera_street_pole`), префикса MQTT-топиков (`ru_anpr`) и скрипта голосовой озвучки (`script.anpr_announce_cabinet`) прямо из UI Home Assistant (без блоков в `configuration.yaml`).
- **Сущности:**
  - `binary_sensor.frigate_ru_lpr_bridge` — статус доступности MQTT-моста (`<prefix>/bridge/status`);
  - `sensor.frigate_ru_lpr_health` — здоровье HTTP API `/v1/health` (бэкенд, режим входа);
  - `sensor.frigate_ru_lpr_recent_list` — последние распознавания (`/v1/recent`);
  - `sensor.frigate_ru_lpr_known_plates` — справочник известных автомобилей (`/v1/known_plates`);
  - `sensor.frigate_ru_lpr_plate` — последний распознанный номер с атрибутами (`confidence`, `ocr_confidence`, `votes`, `valid_ru`, `recognized`, `label`, `alias`, `name`, `known_id`, `plates`);
  - `image.frigate_ru_lpr_plate_crop` — JPEG-кроп последнего номера по MQTT.
- **Шина событий HA:** при каждом новом проезде (исключая MQTT retain при перезапуске HA) публикуется событие **`frigate_ru_lpr_plate_detected`** — можно озвучивать даже повторный проезд одного и того же автомобиля подряд и фильтровать по `votes >= 2` / `confidence`.
- **HTTP-прокси без дублирования портов:**
  - `/api/frigate_ru_lpr/crop/{camera}/{event_id}/{filename}` — превью кадра и кропы номеров (`snapshot.jpg`, `plate_0.jpg`, ...);
  - `/api/frigate_ru_lpr/recording/{camera}/{frame_time}/snapshot.jpg` — main-stream кадр из Frigate Recording API.
- **Сервисы:** `frigate_ru_lpr.announce`, `frigate_ru_lpr.refresh`, `frigate_ru_lpr.list_known_plates`, `frigate_ru_lpr.upsert_known_plate`, `frigate_ru_lpr.delete_known_plate`.

## Архитектура

```text
Frigate NVR (detect + record)
   └─ MQTT frigate/events (type=end) ──▶ NVR LPR Docker (:9310)
                                           ├─ Runoi YOLO + CRNN OCR + track vote
                                           ├─ MQTT <prefix>/<camera>/state & plate_image
                                           └─ HTTP :9310 (/v1/health, /v1/recent, /v1/crop, /v1/known_plates)
                                                  ▲
Home Assistant (custom_components/frigate_ru_lpr) ┘
   ├─ MQTT subscribe + Bus event frigate_ru_lpr_plate_detected
   ├─ DataUpdateCoordinator (45s)
   └─ HTTP proxy (/api/frigate_ru_lpr/crop/..., /api/frigate_ru_lpr/recording/...)
```

## Установка через HACS

1. В Home Assistant: **HACS → Пользовательские репозитории** → добавьте `https://github.com/XFree/frigate-ru-lpr` (категория **Интеграция**).
2. Найдите **Frigate RU LPR** и нажмите **Скачать** → перезапустите Home Assistant.
3. **Настройки → Устройства и службы → Добавить интеграцию → Frigate RU LPR** → укажите базовый URL NVR-моста (например, `http://192.168.31.140:9310`), камеру и MQTT-префикс (`ru_anpr`).
