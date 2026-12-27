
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
        # Free and reserved balance in the stake currency.
        equity = float(self.wallets.get_total(stake_currency))

        # Add the current liquidation value of every open position.
        for trade in Trade.get_open_trades():
            dataframe, _ = self.data_provider.get_analyzed_dataframe(
                trade.pair,
                self.timeframe,
            )

            if dataframe.empty:
                raise RuntimeError(
                    f"No market data available for {trade.pair}"
                )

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

            position_value = trade.calc_close_trade_value(
                rate=current_rate
            )

            equity += float(position_value)

        return equity
