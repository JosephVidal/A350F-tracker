from dataclasses import dataclass
from enum import Enum
from datetime import datetime

from a350f_tracker.models import AircraftObservation
from a350f_tracker.detector.rules import (
    CONFIRMATION_COUNT,
    MAX_OBSERVATION_AGE,
    MAX_OBSERVATION_GAP,
)


class FlightState(str, Enum):
    GROUND = "ground"
    TAXIING = "taxiing"
    AIRBORNE = "airborne"
    UNKNOWN = "unknown"


class FlightEvent(str, Enum):
    TAKEOFF_CONFIRMED = "takeoff_confirmed"
    LANDING_CONFIRMED = "landing_confirmed"
    TAXIING_STARTED = "taxiing_started"


@dataclass(frozen=True)
class StateTransition:
    event: FlightEvent
    previous_state: FlightState
    current_state: FlightState
    observation: AircraftObservation


class FlightStateMachine:
    def __init__(
        self,
        initial_state: FlightState = FlightState.UNKNOWN,
        confirmation_count: int = CONFIRMATION_COUNT,
        last_observation: datetime | None = None,
    ):
        if confirmation_count < 1:
            raise ValueError("confirmation_count must be at least 1")

        self.state = initial_state
        self.confirmation_count = confirmation_count
        self._candidate_state = None
        self._candidate_count = 0
        self._last_observation = last_observation

    
def update(
    self,
    observation: AircraftObservation,
) -> StateTransition | None:
    if not self._is_valid(observation):
        return None

    if self._last_observation is not None:
        gap = (
            observation.observed_at - self._last_observation
        ).total_seconds()

        # Ignore duplicate or out-of-order observations.
        if gap <= 0:
            return None

        # A long gap invalidates the current confirmation sequence.
        if gap > MAX_OBSERVATION_GAP:
            self._reset_candidate()

        self._last_observation = observation.observed_at

        observed_state = self._get_observed_state(observation)

        if observed_state is None:
            self._reset_candidate()
            return None

        # First known observation establishes the initial state.
        if self.state == FlightState.UNKNOWN:
            self.state = observed_state
            return None

        # Observation agrees with current state.
        if observed_state == self.state:
            self._reset_candidate()
            return None

        # Start or continue a transition candidate.
        if observed_state != self._candidate_state:
            self._candidate_state = observed_state
            self._candidate_count = 1
        else:
            self._candidate_count += 1

        if self._candidate_count < self.confirmation_count:
            return None

        previous_state = self.state
        self.state = observed_state
        self._reset_candidate()

        # Determine the confirmed event.
        if (
            previous_state == FlightState.GROUND
            and self.state == FlightState.TAXIING
        ):
            event = FlightEvent.TAXIING_STARTED

        elif (
            previous_state in (FlightState.GROUND, FlightState.TAXIING)
            and self.state == FlightState.AIRBORNE
        ):
            event = FlightEvent.TAKEOFF_CONFIRMED

        elif (
            previous_state == FlightState.AIRBORNE
            and self.state == FlightState.GROUND
        ):
            event = FlightEvent.LANDING_CONFIRMED

        else:
            return None

    return StateTransition(
        event=event,
        previous_state=previous_state,
        current_state=self.state,
        observation=observation,
    )

    def _reset_candidate(self) -> None:
        self._candidate_state = None
        self._candidate_count = 0

    @staticmethod
    def _get_observed_state(
        observation: AircraftObservation,
    ) -> FlightState | None:
        if observation.on_ground is False:
            return FlightState.AIRBORNE

        if observation.on_ground is True:
            if (
                observation.ground_speed_kt is not None
                and observation.ground_speed_kt >= 3
            ):
                return FlightState.TAXIING

            return FlightState.GROUND

        return None

    @staticmethod
    def _is_valid(observation: AircraftObservation) -> bool:
        from datetime import datetime, timezone

        age = (
            datetime.now(timezone.utc) - observation.observed_at
        ).total_seconds()

        return 0 <= age <= MAX_OBSERVATION_AGE