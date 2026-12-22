"""Deterministic hierarchical PRNG stream manager for Veyra Forge."""

from __future__ import annotations

import copy
import hashlib
import random
import sys
from dataclasses import dataclass
from typing import Any, Optional, Sequence, TypeVar

from veyra_forge.core.interfaces import SCHEMA_VERSION, ConfigurationError

T = TypeVar("T")

RNG_ALGORITHM = "MT19937"
RNG_ALGORITHM_VERSION = f"python-{sys.version_info.major}.{sys.version_info.minor}"


def derive_stream_seed(master_seed: int, stream_key: str) -> int:
    """Derive a deterministic 64-bit integer seed independent of stream creation order."""
    digest = hashlib.sha256(f"{master_seed}:{stream_key}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big", signed=False)


@dataclass(frozen=True)
class RNGMetadata:
    algorithm: str
    algorithm_version: str
    master_seed: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "algorithm": self.algorithm,
            "algorithm_version": self.algorithm_version,
            "master_seed": self.master_seed,
        }


class DeterministicRNGStream:
    """Isolated per-component deterministic PRNG stream backed by random.Random."""

    def __init__(self, stream_key: str, seed: int) -> None:
        self.stream_key = stream_key
        self.seed = int(seed)
        self._rng = random.Random(self.seed)

    def random(self) -> float:
        return self._rng.random()

    def uniform(self, a: float, b: float) -> float:
        return self._rng.uniform(a, b)

    def gauss(self, mu: float = 0.0, sigma: float = 1.0) -> float:
        return self._rng.gauss(mu, sigma)

    def randint(self, a: int, b: int) -> int:
        return self._rng.randint(a, b)

    def choice(self, seq: Sequence[T]) -> T:
        return self._rng.choice(seq)

    def serialize_state(self) -> dict[str, Any]:
        version, internal_state, gauss_next = self._rng.getstate()
        return {
            "stream_key": self.stream_key,
            "seed": self.seed,
            "version": version,
            "internal_state": list(internal_state),
            "gauss_next": gauss_next,
        }

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.seed = int(state_dict["seed"])
        version = int(state_dict["version"])
        internal_state = tuple(int(x) for x in state_dict["internal_state"])
        gauss_next = state_dict.get("gauss_next")
        self._rng.setstate((version, internal_state, gauss_next))

    def clone_state(self) -> tuple[Any, ...]:
        return copy.deepcopy(self._rng.getstate())

    def load_cloned_state(self, raw_state: tuple[Any, ...]) -> None:
        self._rng.setstate(copy.deepcopy(raw_state))


class RNGManager:
    """Manages master seed and isolated deterministic PRNG streams for the Simulation Thread."""

    def __init__(
        self,
        master_seed: int = 42,
        algorithm: str = RNG_ALGORITHM,
    ) -> None:
        if algorithm != RNG_ALGORITHM:
            raise ConfigurationError(
                f"Unsupported RNG algorithm '{algorithm}'; expected '{RNG_ALGORITHM}'",
                component_id="rng_manager",
            )
        self._master_seed = int(master_seed)
        self._algorithm = algorithm
        self._algorithm_version = RNG_ALGORITHM_VERSION
        self._streams: dict[str, DeterministicRNGStream] = {}

    @property
    def master_seed(self) -> int:
        return self._master_seed

    @property
    def metadata(self) -> RNGMetadata:
        return RNGMetadata(
            algorithm=self._algorithm,
            algorithm_version=self._algorithm_version,
            master_seed=self._master_seed,
        )

    def get_stream(self, stream_key: str) -> DeterministicRNGStream:
        stream = self._streams.get(stream_key)
        if stream is None:
            seed = derive_stream_seed(self._master_seed, stream_key)
            stream = DeterministicRNGStream(stream_key=stream_key, seed=seed)
            self._streams[stream_key] = stream
        return stream

    def fork_fault_stream(self, fault_id: str, domain: str) -> DeterministicRNGStream:
        stream_key = f"faults.{domain}.{fault_id}"
        return self.get_stream(stream_key)

    def capture_rollback_checkpoint(self) -> dict[str, tuple[Any, ...]]:
        """Fast in-memory snapshot for single-tick rollback."""
        return {k: s.clone_state() for k, s in self._streams.items()}

    def restore_rollback_checkpoint(self, checkpoint: dict[str, tuple[Any, ...]]) -> None:
        """Restore stream states from an in-memory rollback checkpoint."""
        for key in list(self._streams.keys()):
            if key not in checkpoint:
                del self._streams[key]
        for key, raw_state in checkpoint.items():
            stream = self.get_stream(key)
            stream.load_cloned_state(raw_state)

    def snapshot_all_states(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "metadata": self.metadata.to_dict(),
            "streams": {
                key: self._streams[key].serialize_state()
                for key in sorted(self._streams.keys())
            },
        }

    def serialize_state(self) -> dict[str, Any]:
        return self.snapshot_all_states()

    def restore_all_states(self, state_dict: dict[str, Any]) -> list[str]:
        """Restore RNG states; returns list of non-fatal compatibility warnings."""
        warnings: list[str] = []
        meta = state_dict.get("metadata", {})
        saved_algo = meta.get("algorithm", RNG_ALGORITHM)
        saved_ver = meta.get("algorithm_version", RNG_ALGORITHM_VERSION)
        if saved_algo != self._algorithm:
            warnings.append(
                f"RNG algorithm mismatch: archive={saved_algo}, runtime={self._algorithm}"
            )
        if saved_ver != self._algorithm_version:
            warnings.append(
                f"RNG algorithm version mismatch: archive={saved_ver}, runtime={self._algorithm_version}"
            )
        self._master_seed = int(meta.get("master_seed", self._master_seed))
        self._streams.clear()
        for key, stream_data in state_dict.get("streams", {}).items():
            seed = int(stream_data.get("seed", derive_stream_seed(self._master_seed, key)))
            stream = DeterministicRNGStream(stream_key=key, seed=seed)
            stream.restore_state(stream_data)
            self._streams[key] = stream
        return warnings

    def restore_state(self, state_dict: dict[str, Any]) -> None:
        self.restore_all_states(state_dict)

    def get_summary(self) -> dict[str, Any]:
        return {
            "master_seed": self._master_seed,
            "algorithm": self._algorithm,
            "algorithm_version": self._algorithm_version,
            "active_stream_count": len(self._streams),
            "stream_keys": sorted(self._streams.keys()),
        }
