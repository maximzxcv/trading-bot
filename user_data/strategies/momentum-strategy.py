from datetime import datetime, time, timezone
from freqtrade.persistence import Trade
from pandas import DataFrame
import talib.abstract as ta
import logging
from freqtrade.strategy import IStrategy
from freqtrade.vendor.qtpylib import indicators as qtpylib
from user_data.risk.risk_manager import RiskManager

logger = logging.getLogger(__name__)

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
    stoploss = -0.03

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
    
    @property
    def protections(self):
        return [
            {
                "method": "StoplossGuard",
                "lookback_period_candles": 96,
                "trade_limit": 3,
                "stop_duration_candles": 48,
                "only_per_pair": False
            }
        ]

    def bot_start(self, **kwargs) -> None:
        runmode = self.config["runmode"].value

        state_file = (
            f"user_data/risk/{runmode}_daily_state.json"
        )

        self.risk_manager = RiskManager(
            state_file=state_file
        )

        self.daily_loss_limit_reached = False
        
    def bot_loop_start(self, current_time: datetime, **kwargs) -> None:
        try:
            current_equity = self.get_current_equity(current_time)

            self.daily_loss_limit_reached = (
                self.risk_manager.check_daily_limit(
                    current_equity=current_equity,
                    current_time=current_time
                )
            )

        except Exception:
            logger.exception(
                "Daily risk check failed. "
                "Blocking new entries as a safety measure."
            )
            self.daily_loss_limit_reached = True

    def confirm_trade_entry(
        self,
        pair: str,
        order_type: str,
        amount: float,
        rate: float,
        time_in_force: str,
        current_time: datetime,
        entry_tag: str | None,
        side: str,
        **kwargs
     ) -> bool:
        if self.daily_loss_limit_reached:
            logger.warning(
                "Entry blocked by daily risk limit: "
                "pair=%s, side=%s, time=%s",
                pair,
                side,
                current_time,
            )
            return False

        return True
        #return not self.daily_loss_limit_reached
    
    def get_current_equity(self, current_time: datetime) -> float:
        stake_currency = self.config["stake_currency"]

        # Free funds in the stake currency
        equity = self.wallets.get_free(stake_currency)

        # Add the current liquidation value of open positions
        for trade in Trade.get_open_trades():
            dataframe, _ = self.dp.get_analyzed_dataframe(
                trade.pair,
                self.timeframe
            )

            if dataframe.empty:
                raise RuntimeError(
                    f"No market data available for {trade.pair}"
                )

            # Do not use candles from the future
            available_candles = dataframe[
                dataframe["date"] <= current_time
            ]

            if available_candles.empty:
                raise RuntimeError(
                    f"No candle available for {trade.pair} "
                    f"at {current_time}"
                )

            current_rate = float(
                available_candles.iloc[-1]["close"]
            )

            equity += trade.calc_close_trade_value(
                rate=current_rate
            )

        return equity