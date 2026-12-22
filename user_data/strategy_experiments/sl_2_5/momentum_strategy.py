from pandas import DataFrame
import talib.abstract as ta
from freqtrade.strategy import IStrategy
from freqtrade.vendor.qtpylib import indicators as qtpylib


class MomentumStrategy(IStrategy):
    INTERFACE_VERSION = 3

    timeframe = "15m"
    can_short = False
    process_only_new_candles = True
    startup_candle_count = 50

    # Target profit levels, depending on time in the trade.
    minimal_roi = {
        "0": 0.06,
        "60": 0.04,
        "180": 0.02,
        "360": 0.01
    }

    # Maximum planned loss per trade: 5%.
    stoploss = -0.025
    use_exit_signal = False

    def populate_indicators(
        self, dataframe: DataFrame, metadata: dict
    ) -> DataFrame:

        dataframe["ema_fast"] = ta.EMA(dataframe, timeperiod=20)
        dataframe["ema_slow"] = ta.EMA(dataframe, timeperiod=50)
        dataframe["rsi"] = ta.RSI(dataframe, timeperiod=14)
        dataframe["volume_mean"] = dataframe["volume"].rolling(20).mean()

        return dataframe

    def populate_entry_trend(
        self, dataframe: DataFrame, metadata: dict
    ) -> DataFrame:

        condition = (
            qtpylib.crossed_above(
                dataframe["ema_fast"], dataframe["ema_slow"]
            )
            & (dataframe["close"] > dataframe["ema_fast"])
            & (dataframe["rsi"] > 50)
            & (dataframe["rsi"] < 70)
            & (dataframe["volume"] > dataframe["volume_mean"])
            & (dataframe["volume"] > 0)
        )

        dataframe.loc[condition, "enter_long"] = 1
        dataframe.loc[condition, "enter_tag"] = "ema_cross_rsi_momentum"

        return dataframe

    def populate_exit_trend(
        self, dataframe: DataFrame, metadata: dict
    ) -> DataFrame:

        dataframe.loc[
            (
                qtpylib.crossed_below(
                    dataframe["ema_fast"], dataframe["ema_slow"]
                )
            )
            & (dataframe["volume"] > 0),
            "exit_long"
        ] = 1

        return dataframe
