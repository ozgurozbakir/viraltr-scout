"""Independent, local football research. No collectors, downloads or publishing."""
from .model import GoalError, validate_goal, score, production_gate
from .store import GoalStore

__all__ = ["GoalError", "GoalStore", "validate_goal", "score", "production_gate"]
