# M81 — Freqtrade DataProvider Integration Layer

**Статус:** утверждённый дизайн v1; реализация разрешена  
**Версия:** 1.0.0  
**Целевая версия API:** Freqtrade 2026.11

## 1. Назначение

DataProvider Integration Layer — тонкий интеграционный слой. Он получает OHLCV через публичный Freqtrade DataProvider, определяет режим запуска, передаёт DataFrame в Freqtrade Candle Adapter и возвращает CandleSeries с диагностикой вызывающему компоненту M81.

~~~text
Freqtrade Strategy / Callback
        |
        | pair, timeframe, evaluation_time
        v
FreqtradeDataProviderGateway
        |
        | DataProvider.get_pair_dataframe(...)
        v
Freqtrade DataProvider
        |
        | pandas DataFrame
        v
Freqtrade Candle Adapter
        |
        | CandleSeries + diagnostics
        v
M81 Core / SMC component
~~~

Gateway не анализирует рынок и не принимает торговых решений.

## 2. Цели и границы v1

Входит в v1:
- Использовать публичный DataProvider.get_pair_dataframe().
- Читать режим из DataProvider.runmode.
- Поддерживать live, dry_run, backtest и hyperopt.
- Требовать явное evaluation_time для каждого point-in-time запроса.
- Передавать правильный CandleDataMode в Candle Adapter.
- Явно задавать pair, timeframe и candle_type.
- Возвращать CandleSeries и диагностику без потери контекста.
- Не создавать дополнительное хранилище, сетевой клиент или кэш.
- Сохранять независимость M81 Core от Freqtrade.

Не входит:
- Изменение DataProvider или прямой доступ к CCXT/Exchange.
- Запуск Swing Detector или другого SMC-алгоритма внутри Gateway.
- Управление incremental SwingDetectorState и историей Swing Events.
- Автоматическая регистрация informative pairs или слияние MTF DataFrame.
- Создание entry/exit сигналов, управление ордерами, позициями и Risk Engine.

Gateway только получает и преобразует данные. Вызывающий M81-компонент отвечает за запуск Core и использование результата.

## 3. Размещение и зависимости

Предлагаемая структура:

~~~text
m81/
└── integrations/
    └── freqtrade/
        ├── __init__.py
        ├── candle_adapter.py
        ├── data_provider_gateway.py
        ├── diagnostics.py
        └── exceptions.py
~~~

Новый production-файл v1 — data_provider_gateway.py. Дополнительные исключения можно разместить в существующем exceptions.py.

Правила:
- Gateway находится в интеграционном слое и может знать API Freqtrade.
- Gateway использует существующий Freqtrade Candle Adapter.
- Candle Adapter не обращается к DataProvider.
- M81 domain и M81 SMC Core не импортируют Freqtrade.
- Gateway не вызывает приватные методы DataProvider.
- Для unit-тестов используется fake DataProvider с минимальным публичным контрактом.

## 4. Подтверждённый API Freqtrade 2026.11

DataProvider предоставляет:
- runmode — режим выполнения;
- get_pair_dataframe(pair, timeframe, candle_type="") — OHLCV DataFrame пары и timeframe.

get_pair_dataframe выбирает live/cached или historical источник в зависимости от runmode. В Live / Dry-run используется live OHLCV, в Backtesting / Hyperopt — исторические данные. Во время backtesting DataProvider может ограничивать историю текущим временем симуляции, чтобы callbacks не видели будущие свечи.

Согласно docstring get_pair_dataframe, доступны только комбинации pair/timeframe, присутствующие в pairlist или объявленные как informative pairs.

Gateway использует только этот публичный метод. Запрещено обращаться к dp.ohlcv(), dp.historic_ohlcv(), приватным cache-методам или самостоятельно читать файлы истории.

## 5. Публичный контракт

Предлагаемое имя: FreqtradeDataProviderGateway.

~~~python
result = gateway.load_candles(
    pair="BTC/GBP",
    timeframe="1h",
    evaluation_time=current_time,
    candle_type="spot",
)

series = result.series
diagnostics = result.diagnostics
~~~

~~~python
class FreqtradeDataProviderGateway:
    def __init__(self, data_provider, candle_adapter=None):
        ...

    def load_candles(
        self,
        *,
        pair: str,
        timeframe: str,
        evaluation_time: datetime,
        candle_type: str = "spot",
    ) -> CandleAdapterResult:
        ...
~~~

data_provider и candle_adapter передаются через dependency injection. Если адаптер не передан, Gateway может создать FreqtradeCandleAdapter по умолчанию.

Gateway не получает время самостоятельно. evaluation_time передаётся callback-ом или внешним вызывающим слоем. Один вызов относится к одной паре, одному timeframe и одному candle_type. Для MTF выполняются отдельные запросы.

## 6. Маппинг runmode

Gateway читает data_provider.runmode, а не config или глобальную переменную.

| Freqtrade runmode | CandleDataMode |
|---|---|
| live | LIVE |
| dry_run | LIVE |
| backtest | HISTORICAL |
| hyperopt | HISTORICAL |

Значение может быть enum RunMode или строкой; Gateway нормализует его к строковому значению.

util_exchange, util_no_exchange, plot, webserver, other и неизвестные значения не поддерживаются и вызывают UnsupportedRunModeError. Неизвестный режим нельзя молча считать историческим.

## 7. Временная семантика

evaluation_time обязателен для каждого вызова Gateway, независимо от режима.

- Тип: timezone-aware datetime.
- Временная зона: UTC.
- Gateway не вызывает системные часы.
- В Candle Adapter передаётся as_of=evaluation_time.

Gateway обслуживает point-in-time запрос для торгового решения, а не произвольную загрузку полного исторического набора. Candle Adapter оставляет только свечи, для которых close_time не позже evaluation_time.

Пример для 15m:

| Свеча | Open | Close | evaluation_time | Результат |
|---|---|---|---|---|
| A | 10:00 | 10:15 | 10:15 | включить |
| B | 10:15 | 10:30 | 10:15 | исключить |
| C | 10:30 | 10:45 | 10:15 | исключить |

В Backtesting DataProvider может уже ограничить историю временем симуляции. Фильтр Candle Adapter — дополнительная граница; он не должен расширять диапазон DataProvider.

Полный исторический расчёт в populate_indicators() — отдельный сценарий, не выполняемый point-in-time Gateway. Для него стратегия использует DataFrame, переданный Freqtrade непосредственно в callback, и вызывает Candle Adapter в режиме HISTORICAL без as_of, если это требуется алгоритму.

## 8. Использование в Freqtrade Strategy

### Основная пара/timeframe

В populate_indicators(dataframe, metadata) Freqtrade уже передаёт DataFrame основной пары и основного timeframe. Для анализа этого ряда DataFrame передаётся прямо в Candle Adapter. Повторный вызов dp.get_pair_dataframe() для той же пары/timeframe не нужен.

Gateway предназначен прежде всего для point-in-time запросов дополнительных пар/timeframe и callbacks.

### Informative pairs и MTF

Дополнительные комбинации pair/timeframe должны быть заранее объявлены Freqtrade через informative_pairs() либо поддерживаемый decorator @informative.

Gateway не регистрирует пары и не управляет подписками. Каждый MTF timeframe обрабатывается отдельным вызовом load_candles(); свечи разных timeframe нельзя объединять в один CandleSeries.

При использовании @informative Freqtrade сам получает и объединяет informative DataFrame. Gateway не дублирует merge. Ручной Gateway-запрос используется, когда стратегии нужна отдельная доменная CandleSeries в callback или собственном SMC-компоненте.

### Время callback

В callbacks, предоставляющих current_time, это значение передаётся как evaluation_time. bot_loop_start(current_time=...) также может использовать его для point-in-time запросов.

Стандартный контракт populate_indicators() не предоставляет current_time. Поэтому Gateway нельзя вызывать из populate_indicators() для LIVE-запросов, полагаясь на системные часы или скрытое состояние стратегии.

## 9. Candle type и Spot-only v1

M81 v1 работает в Spot. По умолчанию Gateway вызывает:

~~~python
data_provider.get_pair_dataframe(
    pair=pair,
    timeframe=timeframe,
    candle_type="spot",
)
~~~

Другие candle types — futures, funding_rate, mark, index, open interest и т. п. — не входят в v1. Неподдерживаемый candle_type отклоняется до вызова DataProvider. Нельзя случайно использовать funding/open-interest DataFrame как OHLCV.

## 10. Ошибки и отказоустойчивость

Предлагаемые ошибки:

| Ошибка | Условие |
|---|---|
| UnsupportedRunModeError | Runmode не поддерживается |
| InvalidEvaluationTimeError | evaluation_time отсутствует, naive или не UTC |
| DataProviderContractError | Нет ожидаемого публичного API |
| MarketDataUnavailableError | DataProvider вернул пустой DataFrame |
| UnsupportedCandleTypeError | Candle type не поддерживается v1 |

Ошибки Candle Adapter сохраняют исходный тип и контекст. Исключения DataProvider нельзя превращать в пустой результат. Gateway может добавить pair/timeframe контекст через исключение с сохранённой причиной.

Если данные недоступны или невалидны, Gateway не возвращает предыдущую серию и не подменяет результат stale-кэшем.

## 11. Кэширование, состояние и производительность

В v1 Gateway stateless:
- не хранит DataFrame или CandleSeries;
- не хранит SwingDetectorState или Swing Events;
- не создаёт дополнительный TTL/LRU cache.

DataProvider уже управляет данными и кэшированием. Дополнительный кэш Gateway может скрыть обновления или нарушить временную границу backtesting.

Один вызов Gateway — один запрос DataProvider. Основной DataFrame не запрашивается повторно, если его уже передал Freqtrade. Не запрашиваются пары, не объявленные стратегией. Gateway не объединяет MTF данные и не выполняет сетевые запросы.

## 12. Unit и integration tests

### Unit-тесты с fake DataProvider

1. live и dry_run отображаются в LIVE.
2. backtest и hyperopt отображаются в HISTORICAL.
3. Неизвестный runmode вызывает ошибку.
4. get_pair_dataframe вызывается с точными pair/timeframe/candle_type.
5. Отсутствие публичного метода вызывает DataProviderContractError.
6. Пустой DataFrame вызывает MarketDataUnavailableError.
7. evaluation_time обязателен и проверяется на UTC.
8. as_of=evaluation_time передаётся в Candle Adapter.
9. Ошибки Candle Adapter распространяются без потери типа.
10. Ошибки DataProvider не превращаются в пустую серию.
11. Gateway не читает файлы, не делает лишних вызовов и не хранит скрытого состояния.

### Integration tests с Freqtrade 2026.11

- Подключение настоящего strategy.dp к Gateway.
- Получение зарегистрированной informative pair/timeframe через get_pair_dataframe().
- Проверка runmode в Dry-run/Live и Backtesting/Hyperopt.
- Проверка point-in-time cutoff в backtesting с evaluation_time.
- Проверка доступности только зарегистрированных pair/timeframe.
- Проверка реального Spot OHLCV DataFrame и Candle Adapter.
- Сквозной путь DataProvider → Gateway → Candle Adapter → CandleSeries → SwingDetector.

Unit-тесты с fake DataProvider не заменяют интеграционный запуск внутри Freqtrade.

В репозитории также добавлен smoke suite с настоящим классом Freqtrade DataProvider:
`tests/integration/freqtrade/test_data_provider_gateway.py`.

Запуск:

~~~bash
python -m unittest discover -s tests/integration -t . -v
~~~

Тесты используют настоящий DataProvider и его публичный get_pair_dataframe(), но подменяют только нижние методы получения OHLCV (ohlcv / historic_ohlcv). Они проверяют маршрутизацию runmode и интеграцию с Gateway без сетевых запросов, биржевых ключей и реального Exchange. Это не заменяет полноценный Dry-run на подключённой бирже.

## 13. Критерии приёмки

- Основные и дополнительные данные не смешиваются.
- Используется только публичный API DataProvider.
- Маппинг runmode точный, неизвестные режимы отклоняются.
- Каждый point-in-time запрос ограничен evaluation_time.
- Основной DataFrame не запрашивается повторно без необходимости.
- MTF комбинации объявлены Freqtrade.
- Ошибки и диагностика не теряются.
- Core остаётся независимым от Freqtrade.
- Тесты покрывают режимы, временные границы и отказные ситуации.

## 14. Ограничения и будущее развитие

V1: только Spot, только зарегистрированные Freqtrade пары/timeframe, только публичный get_pair_dataframe(), без собственного кэша/состояния, без регистрации informative pairs и без запуска SMC Core внутри Gateway.

Будущие отдельные задачи: MTF orchestrator, incremental state manager, мониторинг источника данных и futures candle types. Strategy Bridge отдельно спроектирован и реализован.

## 15. Статус согласования и реализации

Дизайн v1 утверждён пользователем. Контракт Gateway и ограничения v1 являются основанием для реализации.

Реализованный Gateway находится в `m81/integrations/freqtrade/data_provider_gateway.py`; unit-тесты находятся в `tests/unit/integrations/freqtrade/test_data_provider_gateway.py`.

Пользователь подтвердил прохождение общей серии из 59 M81 unit-тестов в WSL и 4 DataProvider integration smoke-тестов в Docker с Freqtrade 2026.11. Эти integration-тесты используют настоящий класс DataProvider и публичный API, подменяя только нижние функции получения OHLCV. Dry-run с подключённой биржей остаётся отдельным этапом операционной проверки.

Материальное изменение контракта требует обновления русской и английской документации и тестов.

## 16. Проверенные источники API

- DataProvider API, get_pair_dataframe(), runmode и историческое ограничение slice_date:
  https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/data/dataprovider.py
- Значения RunMode:
  https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/enums/runmode.py
- Strategy callbacks и informative_pairs():
  https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/strategy/interface.py
- Получение и объединение informative DataFrame:
  https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/strategy/informative_decorator.py
- Point-in-time ограничения DataProvider при backtesting:
  https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/optimize/backtesting.py
