
import math
from datetime import datetime

from freqtrade.persistence import Trade


class EquityProvider:
    def __init__(self, wallets, data_provider, timeframe: str):
        self.wallets = wallets
        self.data_provider = data_provider
        self.timeframe = timeframe

    def get_current_equity(
        self,
        stake_currency: str,
        current_time: datetime,
    ) -> float:
        equity = float(self.wallets.get_total(stake_currency))

        if not math.isfinite(equity) or equity < 0:
            raise ValueError(
                f"Invalid wallet equity: {equity}"
            )

        for trade in Trade.get_open_trades():
            dataframe, _ = self.data_provider.get_analyzed_dataframe(
                trade.pair,
                self.timeframe,
            )

            if dataframe.empty:
                raise RuntimeError(
                    f"No market data available for {trade.pair}"
                )

            required_columns = {"date", "close"}
            if not required_columns.issubset(dataframe.columns):
                raise RuntimeError(
                    f"Market data for {trade.pair} "
                    "is missing date or close columns"
                )

            available_candles = dataframe[
                dataframe["date"] <= current_time
            ]

            if available_candles.empty:
                raise RuntimeError(
                    f"No candle available for {trade.pair} "
                    f"at {current_time}"
                )

            latest_candle = available_candles.sort_values(
                "date"
            ).iloc[-1]

            current_rate = float(latest_candle["close"])

            if not math.isfinite(current_rate) or current_rate <= 0:
                raise ValueError(
                    f"Invalid market rate for {trade.pair}: "
                    f"{current_rate}"
                )

            position_value = float(
                trade.calc_close_trade_value(rate=current_rate)
            )

            if (
                not math.isfinite(position_value)
                or position_value < 0
            ):
                raise ValueError(
                    f"Invalid position value for {trade.pair}: "
                    f"{position_value}"
                )

            equity += position_value

        if not math.isfinite(equity) or equity <= 0:
            raise ValueError(
                f"Calculated equity must be positive and finite: "
                f"{equity}"
            )

        return equity
