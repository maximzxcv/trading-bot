from datetime import datetime, time, timezone
from pandas import DataFrame
import talib.abstract as ta
import logging
from freqtrade.strategy import IStrategy
from freqtrade.vendor.qtpylib import indicators as qtpylib
from user_data.risk.risk_manager import RiskManager
from user_data.risk.equity_provider import EquityProvider

logger = logging.getLogger(__name__)

# Freqtrade adapter and trading logic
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
        if runmode in ("backtest", "hyperopt"):
            self.risk_manager = None
            self.equity_provider = None
            self.daily_loss_limit_reached = False
            self.risk_status = "NORMAL"
            logger.info(
                "Custom daily risk manager disabled in %s mode.",
                runmode,
            )
            return

        state_file = (
            f"user_data/risk/{runmode}_daily_state.json"
        )

        self.risk_manager = RiskManager(
            state_file=state_file
        )

        self.daily_loss_limit_reached = False
        self.risk_status = "NORMAL"
        self.equity_provider = EquityProvider(
            wallets=self.wallets,
            data_provider=self.dp,
            timeframe=self.timeframe,
        )

    
    def bot_loop_start(self, current_time: datetime, **kwargs) -> None:
        previous_status = self.risk_status
        
        if self.risk_manager is None:
            return

        try:
            current_equity = self.equity_provider.get_current_equity(
                stake_currency=self.config["stake_currency"],
                current_time=current_time,
            )

            self.daily_loss_limit_reached = (
                self.risk_manager.check_daily_limit(
                    current_equity=current_equity,
                    current_time=current_time,
                )
            )

            self.risk_status = (
                "BLOCKED"
                if self.daily_loss_limit_reached
                else "NORMAL"
            )

            if self.risk_status != previous_status:
                logger.info(
                    "Risk status changed: %s -> %s",
                    previous_status,
                    self.risk_status,
                )

        except Exception:
            self.daily_loss_limit_reached = True
            self.risk_status = "ERROR"

            if previous_status != "ERROR":
                logger.exception(
                    "Risk status changed: %s -> ERROR. "
                    "New entries are blocked.",
                    previous_status,
                )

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
