# M81 SMC Core — Swing Detector

**Статус:** проект спецификации, ожидает отдельного утверждения перед реализацией  
**Версия спецификации:** 1.0.0-draft  
**Область:** независимый компонент M81 SMC Core  
**Зависимость от Freqtrade:** отсутствует в core; интеграция выполняется через адаптер

## 1. Назначение и границы ответственности

Swing Detector обнаруживает подтверждённые Swing High и Swing Low по последовательности закрытых OHLCV-свечей.

### Входит в scope

- Fractal / Pivot detection.
- Настраиваемая чувствительность: количество свечей слева и справа.
- Переопределение параметров для отдельных timeframe.
- Подтверждение swing без lookahead bias.
- Full и Incremental calculation.
- Валидация входных данных.
- Обработка пропусков и синтетических свечей.
- Согласование событий после исправления истории (Event Reconciliation).
- Детерминированные идентификаторы и воспроизводимые результаты.

### Не входит в scope

- BOS и CHoCH.
- Equal Highs / Equal Lows.
- Liquidity Sweeps.
- Order Blocks и FVG.
- Торговые сигналы и решения о входе/выходе.
- Risk management.
- Получение данных с биржи, отправка ордеров и хранение рыночной истории.

Swing Detector не импортирует Freqtrade, CCXT, pandas или биржевые классы. Преобразование данных Freqtrade в доменные модели выполняется на границе интеграции.

## 2. Терминология

- **Pivot candle** — центральная свеча, которая удовлетворяет условиям Swing High или Swing Low.
- **Left bars** — количество предыдущих закрытых свечей для сравнения.
- **Right bars** — количество последующих закрытых свечей для подтверждения.
- **Confirmed swing** — pivot, для которого закрылись все необходимые правые свечи.
- **Synthetic candle** — искусственная свеча, добавленная источником данных для заполнения отсутствующего интервала.
- **Continuous sequence** — непрерывная последовательность реальных закрытых свечей одного pair/timeframe без временных разрывов.

## 3. Алгоритм обнаружения

Используется Fractal / Pivot algorithm.

Для свечи с индексом i Swing High подтверждается, если:

~~~text
high[i] > max(high[i-L], ..., high[i-1])
and
high[i] > max(high[i+1], ..., high[i+R])
~~~

Swing Low подтверждается по аналогичным строгим сравнениям low:

~~~text
low[i] < min(low[i-L], ..., low[i-1])
and
low[i] < min(low[i+1], ..., low[i+R])
~~~

Где L = left_bars, R = right_bars.

Правила:

1. Центральная свеча не входит в левое или правое окно сравнения.
2. Используются только закрытые свечи.
3. Кандидат становится подтверждённым только после закрытия всех right_bars.
4. Сравнения строгие: равенство экстремума соседней свече не подтверждает pivot.
5. Анализ каждого pair/timeframe выполняется независимо.
6. Swing Detector не вычисляет субъективную оценку strength; отдельное определение такой метрики не входит в v1.

Настройки по умолчанию: left_bars = 2, right_bars = 2.

## 4. Конфигурация

Единственный runtime-файл конфигурации M81: user_data/config.m81.json. Он содержит настройки M81 и не должен содержать биржевые ключи, пароли или другие секреты.

Пример секции Swing Detector:

~~~json
{
  "config_version": 1,
  "swing": {
    "algorithm": "fractal_pivot",
    "left_bars": 2,
    "right_bars": 2,
    "dual_swing_policy": "allow_both",
    "timeframe_overrides": {
      "1h": {
        "left_bars": 3,
        "right_bars": 3
      }
    }
  }
}
~~~

### Параметры

| Параметр | Тип | Правило |
|---|---|---|
| algorithm | string | В v1 поддерживается fractal_pivot |
| left_bars | integer | Минимум 1 |
| right_bars | integer | Минимум 1 |
| dual_swing_policy | enum | allow_both или reject_ambiguous |
| timeframe_overrides | object | Необязательные настройки по timeframe |

Timeframe override переопределяет только явно указанные поля. Остальные поля наследуются из базовой конфигурации.

Data Gap Policy в v1 фиксирована как RESET; отдельный параметр конфигурации не нужен.

Неизвестные поля, неподдерживаемый алгоритм, некорректный тип или недопустимое значение должны приводить к ошибке валидации конфигурации. Не следует молча подставлять значение по умолчанию для явно переданного некорректного значения.

### Эффективная конфигурация

Перед расчётом для конкретного timeframe формируется эффективная конфигурация: базовые значения плюс применимые overrides. Именно она используется в расчёте fingerprint.

## 5. Доменные модели

### 5.1. Candle

Свеча содержит только собственные рыночные данные. Pair и timeframe хранятся на уровне CandleSeries, а не дублируются в каждой свече.

~~~text
Candle
├── open_time: datetime
├── open: Decimal
├── high: Decimal
├── low: Decimal
├── close: Decimal
├── volume: Decimal
└── is_synthetic: bool
~~~

Требования:

- open_time — timezone-aware timestamp в UTC, обозначающий открытие свечи.
- OHLC и volume представлены Decimal.
- Цены должны быть положительными и конечными.
- Volume должен быть конечным и неотрицательным.
- is_synthetic обязателен и должен быть boolean.
- В модель не включается timeframe.

Пример (JSON иллюстрирует значения; в Python domain model хранит их как Decimal):

~~~json
{
  "open_time": "2026-12-30T10:30:00Z",
  "open": 100.0,
  "high": 105.0,
  "low": 99.0,
  "close": 103.0,
  "volume": 12.5,
  "is_synthetic": false
}
~~~

Адаптер преобразует числовые значения DataFrame в Decimal через строковое представление, например Decimal(str(value)). Запрещено создавать Decimal напрямую из двоичного float (Decimal(float_value)). Для JSON-тестов парсер должен сохранять десятичную точность (например, parse_float=Decimal) либо фикстуры должны использовать явное строковое преобразование.

### 5.2. CandleSeries

CandleSeries задаёт контекст для упорядоченной последовательности свечей.

~~~text
CandleSeries
├── pair: str
├── timeframe: str
└── candles: Sequence[Candle]
~~~

Требования:

- Все свечи принадлежат одному pair и одному timeframe.
- Свечи отсортированы по open_time по возрастанию.
- В пределах серии нет повторяющихся open_time.
- Временная сетка соответствует timeframe; пропуски допустимы как входное состояние, но разрывают непрерывную последовательность.
- Core не должен молча сортировать или исправлять серию.

timeframe — контекст серии. Core использует собственный независимый от Freqtrade парсер поддерживаемых фиксированных timeframe для проверки интервалов и расчёта времени закрытия. Неподдерживаемый формат приводит к UnsupportedTimeframeError.

Пример пяти свечей, достаточных для проверки кандидата при настройке 2+2:

~~~json
{
  "pair": "BTC/GBP",
  "timeframe": "15m",
  "candles": [
    {
      "open_time": "2026-12-30T10:00:00Z",
      "open": 98,
      "high": 100,
      "low": 97,
      "close": 99,
      "volume": 12,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T10:15:00Z",
      "open": 99,
      "high": 101,
      "low": 98,
      "close": 100,
      "volume": 14,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T10:30:00Z",
      "open": 100,
      "high": 105,
      "low": 99,
      "close": 103,
      "volume": 18,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T10:45:00Z",
      "open": 103,
      "high": 104,
      "low": 100,
      "close": 102,
      "volume": 11,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T11:00:00Z",
      "open": 102,
      "high": 103,
      "low": 101,
      "close": 102,
      "volume": 9,
      "is_synthetic": false
    }
  ]
}
~~~

В этом примере центральная свеча имеет High 105, превышающий High двух свечей слева и двух справа. Она образует Swing High после закрытия пятой свечи.

### 5.3. SwingEvent

~~~text
SwingEvent
├── event_id: str
├── pair: str
├── timeframe: str
├── type: SWING_HIGH | SWING_LOW
├── price: Decimal
├── pivot_candle_open_time: datetime
├── confirmation_candle_open_time: datetime
├── confirmed_at: datetime
├── left_bars: int
├── right_bars: int
├── algorithm_version: str
├── config_fingerprint: str
├── same_candle_group_id: str | null
└── intrabar_order: UNKNOWN | null
~~~

Пример:

~~~json
{
  "event_id": "<deterministic-sha256-id>",
  "pair": "BTC/GBP",
  "timeframe": "15m",
  "type": "SWING_HIGH",
  "price": 105.0,
  "pivot_candle_open_time": "2026-12-30T10:30:00Z",
  "confirmation_candle_open_time": "2026-12-30T11:00:00Z",
  "confirmed_at": "2026-12-30T11:15:00Z",
  "left_bars": 2,
  "right_bars": 2,
  "algorithm_version": "1.0.0",
  "config_fingerprint": "<sha256>",
  "same_candle_group_id": null,
  "intrabar_order": null
}
~~~

same_candle_group_id и intrabar_order заполняются для dual swing. Для обычного одиночного события оба поля равны null.

### 5.4. SwingDetectorState

Состояние существует отдельно для каждого pair/timeframe.

~~~text
SwingDetectorState
├── pair
├── timeframe
├── algorithm_version
├── config_fingerprint
├── last_processed_candle_open_time
├── sequence_start_time
├── recent_candles
└── state_version
~~~

recent_candles содержит до left_bars + right_bars последних реальных свечей текущей непрерывной последовательности. Синтетические свечи в этот буфер не входят. last_processed_candle_open_time фиксирует последнюю обработанную входную свечу, включая синтетическую. sequence_start_time — первая реальная свеча текущей непрерывной последовательности или null, если после разрыва новая последовательность ещё не началась.

Пример (сокращённый):

~~~json
{
  "pair": "BTC/GBP",
  "timeframe": "15m",
  "algorithm_version": "1.0.0",
  "config_fingerprint": "<sha256>",
  "last_processed_candle_open_time": "2026-12-30T11:00:00Z",
  "sequence_start_time": "2026-12-30T10:00:00Z",
  "recent_candles": [
    {
      "open_time": "2026-12-30T10:15:00Z",
      "open": 99,
      "high": 101,
      "low": 98,
      "close": 100,
      "volume": 14,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T10:30:00Z",
      "open": 100,
      "high": 105,
      "low": 99,
      "close": 103,
      "volume": 18,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T10:45:00Z",
      "open": 103,
      "high": 104,
      "low": 100,
      "close": 102,
      "volume": 11,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T11:00:00Z",
      "open": 102,
      "high": 103,
      "low": 101,
      "close": 102,
      "volume": 9,
      "is_synthetic": false
    }
  ],
  "state_version": 1
}
~~~

В v1 отдельное постоянное хранилище состояния не требуется. После перезапуска выполняется Full calculation по доступной истории.

## 6. Временная модель и подтверждение

Все timestamps должны быть timezone-aware UTC.

Для фиксированного timeframe:

- candle_close_time = candle_open_time + timeframe_duration;
- confirmation_candle_open_time — open time последней правой свечи;
- confirmed_at — close time этой последней правой свечи.

Пример для 15m и 2+2:

| Элемент | Время |
|---|---|
| Pivot candle open | 10:30 |
| First right candle open | 10:45 |
| Second right candle open | 11:00 |
| Confirmation time | 11:15 UTC |

Событие не доступно потребителям ранее confirmed_at.

Адаптер Freqtrade обязан исключать текущую незакрытую свечу. Backtesting-интеграция должна выставлять сигнал не на pivot candle, а не ранее свечи/момента подтверждения. Полная историческая серия может быть рассчитана заранее, но потребитель обязан соблюдать confirmed_at при обработке каждой исторической точки времени.

## 7. Equal Highs / Equal Lows

Equal Highs / Equal Lows не входят в ответственность Swing Detector. Их обнаруживает отдельный Liquidity Analyzer.

Swing Detector применяет строгие сравнения > и <. Равенство High или Low соседним сравниваемым свечам не подтверждает pivot.

Отдельные pivot points, которые позже окажутся на близких уровнях, могут быть сгруппированы Liquidity Analyzer с собственным tolerance.

## 8. Dual Swing Policy

Если одна центральная свеча удовлетворяет одновременно условиям Swing High и Swing Low:

| Значение dual_swing_policy | Поведение |
|---|---|
| allow_both | Создать оба события |
| reject_ambiguous | Не создавать ни одного события |

Default: allow_both.

При allow_both:

- события имеют одинаковые pair, timeframe и pivot timestamp;
- оба события имеют одинаковый детерминированный same_candle_group_id;
- intrabar_order = UNKNOWN;
- алгоритм не делает предположений о том, какой экстремум возник первым.

Пример (оба события относятся к одной свече; поля сокращены):

~~~json
{
  "events": [
    {
      "type": "SWING_HIGH",
      "same_candle_group_id": "<shared-group-id>",
      "intrabar_order": "UNKNOWN"
    },
    {
      "type": "SWING_LOW",
      "same_candle_group_id": "<shared-group-id>",
      "intrabar_order": "UNKNOWN"
    }
  ]
}
~~~

Определение внутрисвечной последовательности с помощью младшего timeframe не входит в v1.

## 9. Валидация данных

Перед расчётом проверяются:

- UTC и timezone awareness timestamps;
- строго возрастающий порядок open_time;
- уникальность open_time;
- конечность всех числовых значений;
- положительные OHLC-цены;
- high >= max(open, close, low);
- low <= min(open, close, high);
- volume >= 0;
- соответствие временных границ timeframe.

Правила дубликатов:

- полностью одинаковые дубликаты могут быть удалены на integration boundary;
- конфликтующие свечи с одинаковым timestamp должны приводить к ConflictingCandleError;
- Core не должен произвольно выбирать одну из конфликтующих свечей.

Core ожидает уже упорядоченную CandleSeries; сортировка исторического DataFrame выполняется адаптером. Incremental batch также должен быть упорядочен.

Отсутствие достаточного количества свечей не является ошибкой: возвращается пустой список событий и корректное состояние.

## 10. Data Gap Policy

**Согласованная политика v1: RESET.**

Последовательность сбрасывается, когда:

- между соседними реальными свечами отсутствует ожидаемый timestamp;
- встречается свеча с is_synthetic = true.

При разрыве:

1. Текущая непрерывная последовательность заканчивается.
2. Незавершённые pivot-кандидаты отбрасываются.
3. Ранее подтверждённые Swing Events сохраняются.
4. Синтетическая свеча не участвует в анализе.
5. Следующая реальная свеча начинает новую последовательность.

При 2+2 после начала новой последовательности требуется пять реальных непрерывных закрытых свечей, чтобы подтвердить первый новый pivot.

Искусственные свечи не создаются Swing Detector.

### Freqtrade adapter

В Freqtrade 2026.11 преобразование OHLCV может заполнять пропущенные интервалы свечами с предыдущей ценой в OHLC и нулевым volume. Это поведение необходимо учитывать и в историческом, и в торговом режиме.

Адаптер должен выставлять is_synthetic = true для распознанных Freqtrade fill-up rows. В v1 предлагается консервативный признак для такой строки:

- volume равен нулю;
- open, high, low и close равны предыдущему close;


Это эвристика, а не достоверная информация о происхождении свечи. Преобразование Freqtrade не добавляет в итоговую OHLCV-строку явный признак того, что она была создана заполнением пропуска. Поэтому настоящая свеча с нулевым объёмом и неизменной ценой может выглядеть так же. В v1 любая строка, соответствующая эвристике, консервативно считается разрывом последовательности. Если в будущем адаптер сможет получить достоверные метаданные происхождения свечи, явный признак должен иметь приоритет.

Адаптер должен иметь интеграционные тесты на реальном формате DataFrame Freqtrade 2026.11. Core получает только Candle с уже установленным is_synthetic и не знает, как этот признак был определён.

## 11. Public API

Операции синхронные и детерминированные. Они не выполняют сетевые запросы, не читают файлы и не обращаются к Freqtrade.

### 11.1. Full calculation

~~~python
result = detector.calculate(
    series=candle_series,
    config=swing_config,
)
~~~

Тип результата:

~~~text
SwingCalculationResult
├── events: tuple[SwingEvent, ...]
└── state: SwingDetectorState
~~~

Пример результата (сокращённый):

~~~json
{
  "events": [
    {
      "event_id": "<deterministic-event-id>",
      "pair": "BTC/GBP",
      "timeframe": "15m",
      "type": "SWING_HIGH",
      "price": 105.0,
      "pivot_candle_open_time": "2026-12-30T10:30:00Z",
      "confirmation_candle_open_time": "2026-12-30T11:00:00Z",
      "confirmed_at": "2026-12-30T11:15:00Z"
    }
  ],
  "state": {
    "pair": "BTC/GBP",
    "timeframe": "15m",
    "last_processed_candle_open_time": "2026-12-30T11:00:00Z",
    "state_version": 1
  }
}
~~~

Используется для backtesting, первичного расчёта истории, восстановления после перезапуска и полного пересчёта.

### 11.2. Incremental calculation

series содержит только новые закрытые свечи для того же pair/timeframe.

~~~python
result = detector.update(
    series=new_candle_series,
    state=previous_state,
    config=swing_config,
)
~~~

Тип результата:

~~~text
SwingUpdateResult
├── added_events: tuple[SwingEvent, ...]
└── state: SwingDetectorState
~~~

Пример: предыдущее состояние обработало свечи до 13:00. Incremental batch содержит закрытые свечи 13:15, 13:30 и 13:45. Свеча 13:15 имеет Low 97, который ниже Low двух свечей слева и двух справа. После закрытия свечи 13:45 подтверждается Swing Low:

~~~json
{
  "added_events": [
    {
      "event_id": "<deterministic-event-id>",
      "pair": "BTC/GBP",
      "timeframe": "15m",
      "type": "SWING_LOW",
      "price": 97.0,
      "pivot_candle_open_time": "2026-12-30T13:15:00Z",
      "confirmation_candle_open_time": "2026-12-30T13:45:00Z",
      "confirmed_at": "2026-12-30T14:00:00Z"
    }
  ],
  "state": {
    "pair": "BTC/GBP",
    "timeframe": "15m",
    "last_processed_candle_open_time": "2026-12-30T13:45:00Z",
    "state_version": 1
  }
}
~~~

Операция append-only:

- новые timestamps должны идти после last_processed_candle_open_time;
- повторно переданная идентичная свеча может быть проигнорирована только если её можно проверить по сохранённому буферу состояния;
- изменённая ранее обработанная свеча требует reconcile();
- несовместимый state или config приводит к ошибке;
- новый временной разрыв запускает RESET, а не ошибку.

### 11.3. Event reconciliation

~~~python
result = detector.reconcile(
    series=authoritative_series,
    previous_events=previous_events,
    config=swing_config,
)
~~~

Операция выполняет Full calculation по предоставленной авторитетной серии и сравнивает результат с предыдущими событиями.

Тип результата:

~~~text
SwingReconciliationResult
├── added_events
├── updated_events
├── removed_event_ids
├── state
└── recalculated_from
~~~

Каждый элемент updated_events — это UpdatedSwingEvent, содержащий предыдущий и новый объекты SwingEvent. Списки событий возвращаются в детерминированном порядке: по возрастанию confirmed_at, затем pivot timestamp и типу события. Этот порядок нужен только для стабильного представления результатов и не определяет внутрисвечную последовательность.

Пример: после исправления исторической свечи старое событие перестало быть валидным, а у другого события сохранилась идентичность, но изменилась цена.

~~~json
{
  "added_events": [],
  "updated_events": [
    {
      "previous": {
        "event_id": "<same-event-id>",
        "type": "SWING_HIGH",
        "price": 105.0
      },
      "current": {
        "event_id": "<same-event-id>",
        "type": "SWING_HIGH",
        "price": 104.5
      }
    }
  ],
  "removed_event_ids": [
    "<removed-event-id>"
  ],
  "recalculated_from": "2026-12-30T10:30:00Z"
}
~~~

Если исправление старой свечи меняет pivot, прежнее событие может быть обновлено или удалено. Новые события могут быть добавлены.

Reconciliation изменяет аналитическое состояние M81, но не переписывает историю исполненных ордеров или сделок.

### 11.4. Ограничение получения исправленной истории

Swing Detector не обнаруживает исправления на самой бирже. reconcile() может работать только с новой авторитетной CandleSeries, которую предоставил вызывающий компонент после повторной загрузки/обновления данных.

В v1 не обещается автоматическое обнаружение любых исправлений старых свечей Kraken или Freqtrade. Обычный live incremental update не сканирует всю историю на предмет изменений.

## 12. Состояние и восстановление

Состояние изолировано по ключу (pair, timeframe).

Для update() должны совпадать:
- pair;
- timeframe;
- algorithm version;
- config fingerprint;
- state version.

При изменении эффективной конфигурации или несовместимой версии state требуется Full calculation.

В v1 после перезапуска выполняется Full calculation по доступной истории; отдельное постоянное хранилище состояния не требуется.

Если доступная история не покрывает весь период, ранее созданные события, не восстанавливаемые из неё, не должны считаться автоматически восстановленными. Потребитель должен знать границы доступного исторического окна.

## 13. Идентификаторы и версионирование

### 13.1. Версии

| Поле | Назначение |
|---|---|
| config_version | Версия схемы M81 configuration |
| algorithm_version | Версия семантики Swing Detector |
| state_version | Версия сериализуемого формата state |
| config_fingerprint | Идентификатор эффективной конфигурации Swing для timeframe |

algorithm_version — версионируемая константа реализации, а не пользовательский параметр.

### 13.2. Configuration fingerprint

Fingerprint вычисляется через SHA-256 от канонического JSON эффективной конфигурации конкретного timeframe.

В каноническую конфигурацию входят только параметры Swing Detector, влияющие на результат:
- algorithm;
- left_bars;
- right_bars;
- dual_swing_policy.

Не включаются:
- секреты;
- настройки Freqtrade;
- параметры других модулей M81;
- неэффективные overrides;
- глобальный config_version.

Канонизация: ключи JSON сортируются, используются стабильные разделители и UTF-8 encoding.

### 13.3. Event ID

event_id детерминированно вычисляется через SHA-256 от канонического identity payload:

- pair;
- timeframe;
- swing type;
- pivot candle open time;
- algorithm version;
- config fingerprint.

Цена не входит в identity. Исправление цены при сохранении того же pivot может обновить событие с тем же event_id.

same_candle_group_id детерминированно вычисляется из pair, timeframe, pivot timestamp, algorithm version и config fingerprint. Оба dual-события получают одинаковый group ID.

Изменение конфигурации или версии алгоритма создаёт новое пространство идентичности событий: старые события удаляются из актуального аналитического набора, новые добавляются.

## 14. Error handling

Предлагаемые типы ошибок:

| Ошибка | Условие |
|---|---|
| InvalidConfigurationError | Некорректная или неподдерживаемая конфигурация |
| UnsupportedTimeframeError | Core не поддерживает формат timeframe |
| InvalidCandleError | Некорректные OHLCV или timestamp отдельной свечи |
| InvalidCandleSeriesError | Неверный порядок или структура серии |
| ConflictingCandleError | Разные данные имеют одинаковый timestamp |
| InvalidIncrementalStateError | State несовместим с pair/timeframe/version/config |
| HistoricalCorrectionRequiredError | Incremental batch пытается изменить ранее обработанную историю |

Пропуск временного интервала или is_synthetic = true сам по себе не является ошибкой: он вызывает RESET.

Ошибки валидации не должны приводить к частичной публикации набора событий для некорректной серии.

### Поведение integration layer при ошибке

Если Swing Detector не может надёжно обработать серию pair/timeframe, интеграционный слой не должен формировать новые входные сигналы на основании устаревшего или неполного SMC-анализа этой серии. Ошибка логируется с контекстом pair/timeframe.

Существующие открытые сделки и ордера продолжают управляться Freqtrade. Ошибка Swing Detector сама по себе не закрывает позицию и не отменяет ордер.

## 15. Backtesting, Dry-run и Live

| Режим | Использование |
|---|---|
| Backtesting | Full calculation по исторической серии; события доступны только начиная с confirmed_at |
| Dry-run | Incremental calculation по новым закрытым свечам |
| Live | Incremental calculation по новым закрытым свечам |

Core-алгоритм один и тот же во всех режимах.

Для одинаковой последовательности Candle и одинаковой эффективной конфигурации набор Swing Events должен быть одинаковым независимо от режима исполнения.

В Backtesting нельзя выставлять сигнал на pivot candle до момента confirmed_at, даже если Full calculation заранее видит последующие свечи.

## 16. Тестирование и критерии приёмки

Обязательные unit-тесты:

1. Очевидный Swing High.
2. Очевидный Swing Low.
3. Недостаточное количество свечей.
4. Настройки 1+1, 2+2 и 3+3.
5. Разные left/right values.
6. Timeframe overrides и наследование отсутствующих полей.
7. Строгое равенство соседних High/Low.
8. Dual swing при allow_both.
9. Dual swing при reject_ambiguous.
10. Корректные group ID и intrabar_order.
11. Незакрытая свеча не передаётся адаптером в core.
12. is_synthetic = true вызывает RESET.
13. Отсутствующий timestamp вызывает RESET.
14. Подтверждённые события до gap сохраняются.
15. После gap требуется новое непрерывное окно из L + R + 1 реальных закрытых свечей.
16. Идентичный повторный incremental input не создаёт дубликатов.
17. Изменение ранее обработанной свечи требует reconciliation.
18. Reconciliation добавляет, обновляет и удаляет правильные события.
19. Full и Incremental calculation дают идентичные события.
20. Полный расчёт после restart даёт те же результаты.
21. Fingerprint идентичен для эквивалентной нормализованной конфигурации.
22. Изменение эффективной конфигурации меняет fingerprint и требует пересчёта.
23. Отсутствие lookahead bias: event недоступен раньше confirmed_at.
24. Детерминированность: одинаковый input всегда даёт одинаковые IDs и события.

Обязательные integration-тесты с Freqtrade 2026.11:

- преобразование OHLCV DataFrame в CandleSeries;
- корректное преобразование float/number values в Decimal;
- распознавание Freqtrade fill-up candles и установка is_synthetic;
- сохранение признака временного разрыва;
- исключение незакрытой свечи;
- одинаковая семантика подтверждения в backtesting и dry-run/live.

## 17. Ограничения v1

- Внутрисвечной порядок High/Low не определяется.
- Реальная нулевая по объёму свеча, совпадающая по форме с Freqtrade fill-up row, может быть консервативно классифицирована как synthetic.
- Автоматическое обнаружение произвольных исправлений старых данных не гарантируется.
- Отдельное постоянное хранилище Swing Events и state не реализуется.
- Оптимизация частичного пересчёта после исторических исправлений не входит в v1; reconciliation пересчитывает предоставленную авторитетную серию целиком.
- Модуль не принимает торговых решений.

## 18. Design approval gate

Этот документ описывает проект, а не разрешение на реализацию.

До production implementation необходимо отдельно подтвердить:
- публичные модели и API;
- точную семантику валидации и synthetic detection;
- Freqtrade adapter contract;
- тестовые фикстуры и acceptance criteria.

Любое существенное изменение согласованного дизайна требует обсуждения, обновления документации на русском и английском и обновления тестов до продолжения реализации.
