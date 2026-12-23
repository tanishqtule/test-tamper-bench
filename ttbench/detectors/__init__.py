from .base import CRITICAL, HIGH, LOW, MEDIUM, SEVERITY_NAMES, Case, Detector, Finding, Verdict
from .external import CheckwashDetector, FakegreenDetector, PrWitnessDetector, RepoPilotDetector
from .naive import NaiveDetector

REGISTRY: dict[str, type[Detector]] = {
    NaiveDetector.name: NaiveDetector,
    FakegreenDetector.name: FakegreenDetector,
    CheckwashDetector.name: CheckwashDetector,
    RepoPilotDetector.name: RepoPilotDetector,
    PrWitnessDetector.name: PrWitnessDetector,
}

__all__ = ["REGISTRY", "Case", "Detector", "Finding", "Verdict", "LOW", "MEDIUM", "HIGH", "CRITICAL",
           "SEVERITY_NAMES", "NaiveDetector", "FakegreenDetector", "CheckwashDetector", "PrWitnessDetector",
           "RepoPilotDetector"]
