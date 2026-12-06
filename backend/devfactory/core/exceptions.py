"""Typed failures. Every failure carries a classification so environment crashes
are never reported as task-implementation failures."""

from __future__ import annotations

from enum import StrEnum


class FailureClass(StrEnum):
    FUNCTIONAL = "functional_task_failure"
    REFERENCE_SOLUTION = "reference_solution_failure"
    TEST_GENERATION = "test_generation_failure"
    ENVIRONMENT = "environment_failure"
    DOCKER = "docker_failure"
    HARBOR = "harbor_infrastructure_failure"
    LLM_PROVIDER = "llm_provider_failure"
    BUDGET = "budget_exhaustion"
    SECURITY = "security_rejection"
    CONFIGURATION = "configuration_error"
    CANCELLED = "cancelled"


class DevFactoryError(Exception):
    failure_class: FailureClass = FailureClass.ENVIRONMENT

    def __init__(self, message: str, *, failure_class: FailureClass | None = None, **details):
        super().__init__(message)
        if failure_class is not None:
            self.failure_class = failure_class
        self.details = details

    def to_dict(self) -> dict:
        return {
            "error": type(self).__name__,
            "message": str(self),
            "failure_class": str(self.failure_class),
            "details": self.details,
        }


class ConfigurationError(DevFactoryError):
    failure_class = FailureClass.CONFIGURATION


class SecurityError(DevFactoryError):
    failure_class = FailureClass.SECURITY


class LLMError(DevFactoryError):
    failure_class = FailureClass.LLM_PROVIDER


class CassetteMissError(LLMError):
    """Replay mode asked for a response that was never recorded. Never falls back to live."""


class BudgetExhausted(DevFactoryError):
    failure_class = FailureClass.BUDGET


class ExecutionError(DevFactoryError):
    failure_class = FailureClass.ENVIRONMENT


class RunCancelled(DevFactoryError):
    failure_class = FailureClass.CANCELLED


class CandidateRejected(DevFactoryError):
    """A candidate failed a gate; the reason is recorded, never hidden."""

    failure_class = FailureClass.FUNCTIONAL
