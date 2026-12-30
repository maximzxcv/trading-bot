# M81 — Strategy Bridge для Freqtrade

**Статус:** дизайн v1 утверждён; реализация закоммичена, ожидается запуск тестов  
**Версия:** 0.1.0-draft  
**Целевая версия API:** Freqtrade 2026.11 | **Рынок:** первоначально Spot

## 1. Назначение

Strategy Bridge — тонкий оркестрационный слой между lifecycle стратегии Freqtrade и M81 Core. Он принимает DataFrame свечей, уже переданный Freqtrade, преобразует каждую пару/timeframe отдельно в доменные данные M81, запускает выбранный анализ M81 и передаёт подтверждённые результаты стратегии Freqtrade.

Bridge не принимает торговых решений, не создаёт ордера и не заменяет функции lifecycle Freqtrade.

## 2. Область и ограничения v1

Входит в scope:
- Однократная инициализация M81-интеграции из startup hook стратегии.
- Обработка основного DataFrame пары/timeframe в populate_indicators().
- Использование существующих Candle Adapter и Swing Detector.
- Сохранение времени подтверждения события и предотвращение lookahead на времени pivot.
- Предоставление стабильных M81-колонок для последующей логики Strategy Engine.
- Использование того же входного метода анализа для отдельно переданных informative DataFrame.
- Независимость M81 Core от Freqtrade.
- Stateless полный пересчёт истории в v1.

Не входит в scope:
- Правила входа/выхода и реальные сделки.
- Strategy Engine, BOS/CHoCH, Order Blocks, FVG, Liquidity, Risk Engine.
- Ордера, размер позиции, stoploss, ROI, сохранение сделок.
- Выбор MTF-иерархии, конкретных пар или timeframe.
- Отдельный MTF-сервис или кэш.
- Повторное получение основного DataFrame через DataProvider Gateway.
- Сохранение SwingDetectorState или истории SwingEvent.

v1 — этап интеграции аналитики. Swing High/Low не должны напрямую превращаться в торговые сигналы. Сигналы входа и выхода остаются выключенными до отдельного утверждения дизайна Strategy Engine.

## 3. Размещение и границы зависимостей

Предлагаемая структура:

~~~text
m81/
└── integrations/freqtrade/
    ├── candle_adapter.py
    ├── data_provider_gateway.py
    └── strategy_bridge.py          # новый файл

user_data/strategies/
└── M81Strategy.py                  # тонкая точка входа Freqtrade IStrategy

tests/
├── unit/integrations/freqtrade/test_strategy_bridge.py
└── integration/freqtrade/test_strategy_bridge.py

docs/
├── en/modules/integrations/freqtrade/strategy-bridge-design.md
└── ru/modules/integrations/freqtrade/strategy-bridge-design.md
~~~

Правила зависимостей:
- M81 domain и SMC Core не импортируют Freqtrade.
- M81StrategyBridge может использовать существующий адаптер и типы M81 Core, но не наследуется от IStrategy и не зависит от внутренних механизмов Freqtrade.
- Только файл точки входа стратегии импортирует классы стратегии Freqtrade.
- Bridge принимает DataFrame-подобные входные данные и самостоятельно не получает рыночные данные с биржи.
- Freqtrade отвечает за подключение к бирже, регистрацию пар/timeframe, обновление свечей, lifecycle, исполнение ордеров и сохранение сделок.
- DataProvider Gateway остаётся отдельным компонентом point-in-time запросов. Он не используется для повторного получения основного DataFrame.

## 4. Сопоставление с lifecycle Freqtrade

| Hook Freqtrade | Ответственность v1 | Действие M81 |
|---|---|---|
| bot_start() | Однократная инициализация; DataProvider уже установлен | Загрузить/проверить конфигурацию M81; создать M81StrategyBridge |
| populate_indicators(dataframe, metadata) | Векторный анализ одной пары | Анализировать переданный основной DataFrame; вернуть дополненный DataFrame |
| populate_indicators_* informative hook | Анализ одной объявленной informative пары/timeframe | Отдельно обработать исходный informative DataFrame |
| populate_entry_trend() | Формирование сигнала входа | Торговых правил M81 пока нет; вход выключен |
| populate_exit_trend() | Формирование сигнала выхода | Торговых правил M81 пока нет; выход выключен |
| bot_loop_start(current_time) | Один вызов на цикл бота, не на пару | В v1 не выполнять здесь попарный SMC batch-анализ |
| custom_* / order callbacks | Runtime-решения по сделкам и ордерам | Вне scope v1 |

Freqtrade вызывает populate_indicators(), populate_entry_trend() и populate_exit_trend() в векторном режиме; при backtesting эти методы вызываются один раз на пару до симуляции по свечам. bot_loop_start() вызывается один раз за итерацию live/dry-run и один раз на свечу при backtesting/hyperopt. Поэтому пакетный SMC-анализ пары должен находиться в populate_indicators(), а не в bot_loop_start().

bot_start() вызывается один раз после создания стратегии и установки DataProvider и wallets. Это точка startup для загрузки конфигурации M81 и создания Bridge.

Bridge не должен зависеть от порядка callback-вызовов сверх этих документированных контрактов.

## 5. Семантика свечей и времени

### Основная пара/timeframe

Freqtrade напрямую передаёт основной DataFrame пары/timeframe в populate_indicators(). Это источник данных для соответствующей серии. В документации Freqtrade 2026.11 указано, что незавершённые свечи не сохраняются в strategy DataFrame; доступны только закрытые свечи.

Bridge преобразует переданный пакет так:

~~~python
adapter.convert(
    dataframe=dataframe,
    pair=pair,
    timeframe=timeframe,
    mode=CandleDataMode.HISTORICAL,
    as_of=None,
)
~~~

Здесь HISTORICAL означает пакет закрытых свечей, а не текущий runmode Freqtrade. Этот режим используется для полной векторной истории в live, dry-run, backtesting и hyperopt. Режим LIVE с явным UTC evaluation_time остаётся для point-in-time вызовов Gateway.

Bridge не должен вызывать DataProvider.get_pair_dataframe() для той же основной пары/timeframe: Freqtrade уже передал DataFrame.

### Подтверждение Swing и защита от lookahead

Swing Detector возвращает:
- pivot_candle_open_time — свеча, на которой возник ценовой экстремум;
- confirmation_candle_open_time — последняя свеча правой части окна;
- confirmed_at — время закрытия подтверждающей свечи.

Подтверждённое событие должно проецироваться на строку DataFrame, у которой date/open time равен confirmation_candle_open_time, а не на строку pivot. Стратегия не должна видеть событие до закрытия подтверждающей свечи.

Пример: для 15m, если pivot находится на 10:30, а последняя правая свеча открывается в 11:00, событие появляется в строке 11:00 после закрытия этой свечи (confirmed_at 11:15). В строке pivot 10:30 не должно быть маркера подтверждённого события.

Если событие невозможно сопоставить со строкой подтверждения, Bridge выдаёт контекстную integration error. Нельзя молча переносить событие в другую строку.

## 6. Обработка MTF

Каждая пара/timeframe представляет собой отдельный CandleSeries и анализируется независимо.

В v1 предпочтительный способ передачи фиксированных informative timeframe или фиксированных informative-активов — декоратор @informative Freqtrade. Каждый informative-метод получает собственный исходный DataFrame и вызывает тот же метод анализа Bridge. Затем Freqtrade выполняет informative merge и выравнивание доступности данных.

Правила:
1. Нельзя передавать уже объединённый/заполненный вперёд multi-timeframe DataFrame в Swing Detector как одну серию свечей.
2. M81-анализ выполняется на исходных OHLCV-строках каждого informative timeframe.
3. Pair и timeframe сохраняются в каждом CandleSeries и SwingEvent.
4. После informative merge Freqtrade нельзя повторно вручную сдвигать timestamp.
5. Для стандартного informative merge/decorator informative timeframe должен быть равен или выше основного timeframe стратегии.
6. Фактическая MTF-иерархия и список пар определяются в отдельной спецификации стратегии/MTF.

Ручная оркестрация динамических informative pairs и агрегация младших timeframe не входят в Strategy Bridge v1.

Существующий DataProvider Gateway остаётся доступным для point-in-time запросов из callbacks с явным evaluation_time. Он не является пакетным путём для populate_indicators(). Для hyperopt Freqtrade ограничивает использование DataProvider методом populate_indicators(); его нельзя вызывать из populate_entry_trend() или populate_exit_trend().

## 7. Предлагаемый публичный контракт

Bridge — объект композиции, а не наследник IStrategy.

~~~python
class M81StrategyBridge:
    def __init__(
        self,
        *,
        swing_config: SwingConfig,
        candle_adapter: FreqtradeCandleAdapter | None = None,
        swing_detector: SwingDetector | None = None,
    ) -> None:
        ...

    def analyze_dataframe(
        self,
        dataframe,
        *,
        pair: str,
        timeframe: str,
    ) -> M81StrategyAnalysisResult:
        ...
~~~

Предлагаемый результат:

~~~text
M81StrategyAnalysisResult
├── dataframe                 # копия/дополненный Freqtrade DataFrame
├── candle_diagnostics        # CandleAdapterDiagnostics
└── swing_result              # SwingCalculationResult
    ├── events                 # авторитетные SwingEvent с Decimal-ценами
    └── state                  # временное состояние текущего расчёта
~~~

Результат сохраняет авторитетные объекты SwingEvent (Decimal-цены, event ID, pivot и confirmation timestamps) и представление DataFrame, необходимое Freqtrade. Диагностика адаптера должна сохраняться.

### Предлагаемые DataFrame-колонки

| Колонка | Тип | Значение |
|---|---|---|
| m81_swing_high | bool | True в строке подтверждения Swing High |
| m81_swing_low | bool | True в строке подтверждения Swing Low |
| m81_swing_high_price | float / NaN | Цена pivot high в строке подтверждения |
| m81_swing_low_price | float / NaN | Цена pivot low в строке подтверждения |

Ценовые колонки — представление Pandas/Freqtrade для последующей векторной обработки. Объекты SwingEvent остаются авторитетным Decimal-представлением. При dual swing обе отметки могут быть True в одной строке.

Bridge возвращает дополненную копию DataFrame и не изменяет исходный DataFrame на месте. Имена колонок являются предлагаемым публичным API v1 и требуют утверждения.

## 8. Конфигурация и startup

Точка входа стратегии Freqtrade загружает отслеживаемую конфигурацию M81 из настроенного user_data каталога во время bot_start(). Она проверяет документ и создаёт SwingConfig через SwingConfig.from_mapping().

Bridge получает уже проверенный SwingConfig; он не читает файлы, не определяет рабочую директорию и не подставляет значения по умолчанию молча.

Отсутствующий файл, некорректный JSON, неподдерживаемая версия конфигурации или невалидная конфигурация Swing приводят к ошибке startup с понятным сообщением. В config.m81.json не должно быть секретов.

Точка входа стратегии остаётся тонкой: загрузить конфигурацию, один раз создать Bridge, передавать каждый предоставленный DataFrame, возвращать результирующий DataFrame и обеспечивать безопасные no-trade signal columns. Торговые правила на этом этапе не добавляются.

## 9. Состояние, кэширование и производительность

В v1 используется полный пересчёт по истории закрытых свечей, переданной Freqtrade.

- Нет кэша DataFrame по парам.
- SwingDetectorState или SwingEvents не сохраняются.
- Отдельный TTL/LRU-кэш не создаётся.
- SwingCalculationResult.state возвращается только для диагностики/тестов и не сохраняется для восстановления после перезапуска.
- Значение process_only_new_candles по умолчанию в Freqtrade остаётся включённым, если отдельное требование не будет утверждено.

Это самый простой детерминированный вариант интеграции. Повторный полный пересчёт может стать затратным по мере роста истории; сначала это нужно измерить на репрезентативном числе пар/timeframe. Будущий state manager должен иметь отдельный дизайн bootstrap после рестарта, gaps, исторических поправок и конкурентной работы по pair/timeframe.

## 10. Ошибки и поведение при отказах

- Ошибки DataFrame, timestamp, OHLCV, дубликатов свечей и timeframe передаются выше с контекстом pair/timeframe.
- Ошибки валидации Swing Detector не превращаются в успешный пустой результат.
- Недостаточная история допустима и может дать ноль событий.
- Отсутствующая строка подтверждения — integration error.
- Некорректная конфигурация M81 приводит к ошибке startup.
- При сбое нельзя подставлять устаревший предыдущий результат или кэшированный анализ.
- Анализ не должен сам по себе разрешать вход или выход.

Оболочка Freqtrade не должна молча превращать ошибку M81-расчёта в положительный торговый сигнал. Точное операционное поведение Freqtrade при callback exceptions будет проверено integration-тестами.

## 11. Тесты и критерии приёмки

### Unit-тесты (без импорта Freqtrade)

1. Основной DataFrame преобразуется в режиме HISTORICAL без as_of при любом runmode.
2. Pair и timeframe передаются без изменений.
3. Входной DataFrame не мутируется.
4. События проецируются по confirmation_candle_open_time, а не pivot_candle_open_time.
5. Отсутствующая строка подтверждения вызывает integration error.
6. При dual swing обе отметки устанавливаются в одной строке подтверждения.
7. Decimal-цены событий остаются доступны в SwingCalculationResult.
8. Проецируемые колонки имеют документированные значения и типы.
9. Диагностика Candle Adapter сохраняется.
10. Недостаточная история и gaps обрабатываются по существующим правилам адаптера/детектора.
11. Каждый вызов pair/timeframe независим; скрытого кэша нет.
12. Некорректные входные данные и ошибки Core передаются выше.

### Integration-тесты (Docker, Freqtrade 2026.11)

1. Тонкий класс M81Strategy IStrategy обнаруживается и загружается Freqtrade.
2. bot_start() инициализирует Bridge после появления DataProvider.
3. populate_indicators() обрабатывает основной DataFrame без повторного запроса DataProvider.
4. Swing High/Low появляется только в строке подтверждения.
5. Как минимум один @informative timeframe анализируется отдельно и объединяется без публикации незавершённой/будущей HTF-свечи.
6. populate_entry_trend() и populate_exit_trend() остаются в no-trade режиме.
7. Путь работает в backtest-mode runtime с fixture/историческими данными без учётных данных биржи.

Unit-тесты запускаются в dev-окружении M81 без установленного Freqtrade. Integration-тесты, которым нужен Freqtrade, запускаются в закреплённом Docker image.

Критерии приёмки:
- Только тонкая точка входа стратегии user_data импортирует классы стратегии Freqtrade.
- Bridge и M81 Core тестируются без Freqtrade.
- Основные данные пары используются один раз из DataFrame, переданного Freqtrade.
- События доступны не раньше закрытия confirmation candle.
- Каждая MTF-серия обрабатывается отдельно на исходных OHLCV-свечах.
- На этом этапе не добавляются торговые правила и ордера.
- Не создаются дополнительные БД, сервисы или кэши.

## 12. Возможность будущего выделения

Bridge зависит от явных доменных/аналитических контрактов, а не от lifecycle runtime Freqtrade. При будущем выделении M81 метод анализа можно повторно использовать за другим data adapter. Заменить потребуется только Freqtrade-точку входа стратегии, callback wiring и проекцию DataFrame.

Возможные будущие модули — MTF coordinator, incremental state manager, Strategy Engine и Risk Engine — требуют отдельного проектирования и утверждения.

## 13. Решения для утверждения

До production-реализации необходимо утвердить:
1. Имя M81StrategyBridge, размещение и дизайн через композицию.
2. Сопоставление lifecycle и обязанности bot_start()/populate_indicators().
3. Пакетное преобразование полной истории через HISTORICAL без as_of для закрытого DataFrame Freqtrade независимо от runmode.
4. Проекцию SwingEvent по confirmation_candle_open_time.
5. Четыре предлагаемые DataFrame-колонки.
6. @informative для фиксированных старших timeframe в v1; конкретные timeframe остаются отдельным решением.
7. Режим анализа без торговли до проектирования Strategy Engine.
8. Stateless полный пересчёт истории в v1.

## 14. Проверенные источники Freqtrade 2026.11

- Lifecycle стратегии и порядок вызовов в backtesting: https://www.freqtrade.io/en/2026.11/bot-basics/
- Strategy callbacks и bot_start()/bot_loop_start(): https://www.freqtrade.io/en/2026.11/strategy-callbacks/
- Strategy customization, ограничения DataProvider и informative pairs: https://www.freqtrade.io/en/2026.11/strategy-customization/
- Исходный код IStrategy API (tag 2026.11): https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/strategy/interface.py


## 15. Статус реализации

Реализованные файлы:
- \`m81/integrations/freqtrade/strategy_bridge.py\` — пакетный анализ закрытых свечей, проекция в DataFrame, сохранение diagnostics и проверка строки подтверждения.
- \`m81/integrations/freqtrade/strategy_config.py\` — строгая загрузка и проверка \`user_data/config.m81.json\`.
- \`user_data/strategies/M81Strategy.py\` — тонкая Freqtrade IStrategy-оболочка; сигналы входа и выхода выключены.
- \`m81/integrations/freqtrade/exceptions.py\` и \`__init__.py\` — ошибки Bridge и публичные exports.

Добавленные тесты:
- \`tests/unit/integrations/freqtrade/test_strategy_bridge.py\` — 11 тестов.
- \`tests/unit/integrations/freqtrade/test_strategy_config.py\` — 7 тестов.
- \`tests/integration/freqtrade/test_strategy_bridge.py\` — 5 Docker integration-тестов, включая загрузку через StrategyResolver и тестовую стратегию с @informative.

Предыдущая база подтверждена пользователем: 59 unit-тестов прошли, а 4 DataProvider integration-теста прошли в Docker с Freqtrade 2026.11. Новые тесты добавлены в репозиторий, но ещё не запускались в пользовательском окружении. Ожидаемые итоги после этих изменений: 77 unit-тестов и 9 integration-тестов.

Unit-тесты:
\`\`\`bash
source .venv/bin/activate
python -m unittest discover -s tests/unit -t . -v
\`\`\`

Docker integration-тесты:
\`\`\`bash
docker run --rm \\
  -v "$PWD:/workspace" \\
  -w /workspace \\
  --entrypoint python \\
  freqtradeorg/freqtrade:2026.11 \\
  -m unittest discover -s tests/integration -t . -v
\`\`\`

Integration suite подменяет только границы получения рыночных данных; подключение к Kraken не выполняется. Dry-run с подключённой биржей остаётся отдельным этапом операционной проверки.
