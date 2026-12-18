"""Small upstream primitives, adapted type annotations. MIT notices in licenses/{rd,vibe}.txt."""
from pathlib import Path
from typing import NamedTuple
import hashlib


class Experiment(NamedTuple):
    hypothesis: str
    generation: int
    rules: list


class Feedback(NamedTuple):
    decision: bool


# https://github.com/microsoft/RD-Agent/blob/484776c211e4fbbeef03e0ec00d6bbee7362a4f4/rdagent/core/proposal.py#L178-L185
class Trace:
    def __init__(self):
        self.hist = []

    def get_sota_hypothesis_and_experiment(self):
        """Access the last experiment result, sub-task, and the corresponding hypothesis."""
        for experiment, feedback in self.hist[::-1]:
            if feedback.decision:
                return experiment.hypothesis, experiment

        return None, None


# https://github.com/HKUDS/Vibe-Trading/blob/a939755d665f71d92f8704d6df24ae2399345e78/agent/src/research_lab/execution.py#L37-L43
def digest(path: Path) -> str:
    """Hash a file's exact bytes."""
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()
