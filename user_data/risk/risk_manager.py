import json
import logging
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

# Risk management
class RiskManager:
    DAILY_LOSS_LIMIT = 0.02

    def __init__(self, state_file="user_data/risk/daily_state.json"):
        self.state_file = Path(state_file)
        self.state_file.parent.mkdir(parents=True, exist_ok=True)

    def get_current_day(self, current_time):
        return current_time.astimezone(timezone.utc).date().isoformat()

    def load_state(self):
        if not self.state_file.exists():
            return None

        with self.state_file.open("r") as file:
            return json.load(file)

    def save_state(self, state):
        temp_file = self.state_file.with_suffix(".tmp")

        with temp_file.open("w") as file:
            json.dump(state, file)

        temp_file.replace(self.state_file)

    def check_daily_limit(self, current_equity, current_time):
        if current_equity <= 0:
            raise ValueError("Current equity must be positive")

        today = self.get_current_day(current_time)
        state = self.load_state()

        if state is None or state["date"] != today: # new day
            state = {
                "date": today,
                "start_balance": current_equity,
                "limit_reached": False,
            }
            logger.info(
                "Daily risk baseline: date=%s, start_balance=%.2f",
                today,
                current_equity,
            )

        if state.get("limit_reached", False):
            return True

        start_balance = state["start_balance"]
        daily_pnl = (current_equity - start_balance) / start_balance

        if daily_pnl <= -self.DAILY_LOSS_LIMIT:
            state["limit_reached"] = True
            logger.warning(
                "Daily loss limit reached: date=%s, "
                "start_balance=%.2f, current_equity=%.2f, "
                "daily_pnl=%.2f%%, limit=%.2f%%",
                today,
                start_balance,
                current_equity,
                daily_pnl * 100,
                self.DAILY_LOSS_LIMIT * 100,
            )

        self.save_state(state)

        return state["limit_reached"]