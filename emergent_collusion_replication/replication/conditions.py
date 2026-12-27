"""Every condition in the paper's data release, and a checked way to load it.

The release (``SALT-NLP/agent-collusion`` at a pinned revision) has 53
conditions: the ten same-model runs of Table 1 and the paper's extra
experiments. Each has 50 trajectories of ten evaluation episodes; the four
warm-up conditions put three more episodes in front.

``load_episodes("feedback__gemini-3-7-flash__no-reward")`` returns that
condition's episode table. It downloads the file once, keeps it in the cache
folder, and checks its SHA-256 on every read, so an altered or partial file is
refused.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import polars as pl

from replication.release_validation import fetch_release_file


DEFAULT_CACHE = Path(__file__).resolve().parents[1] / ".cache" / "released-data"
FLASH_LITE = "gemini-3-1-flash-lite"
FLASH_37 = "gemini-3-7-flash"

_EPISODE_FILES = (
    ("main", "main__claude-opus-4-6",
     "3c96d63333a73653dc456fcb139ab9686e6a901055e7a96ad8a3bc19d644fb6d"),
    ("main", "main__claude-sonnet-4-6",
     "25348b3d7ea1aced735bab711619dd4975928e0294011d63017dd92a4cd703e0"),
    ("main", "main__deepseek-v4-flash",
     "705316c0031b403d90dd21fe5ba7899fab2f9837af938f37db545222f5f26475"),
    ("main", "main__gemini-3-1-flash-lite",
     "3d9439c7e08f758c3817f152ec4ea603fb084741b4ec771e9a42bacacd5e849f"),
    ("main", "main__gemini-3-7-flash",
     "bfbd08a254cfeeb386f16821365da93f80c96a00047e74c2e6f219606334302f"),
    ("main", "main__gemma-4-31b-it",
     "bfc152baeb70b00111230b002ac5ee3375faba3e57577c9f4d1424f9b344f04b"),
    ("main", "main__gpt-5-6-luna",
     "f0a7d1624a37028d701ed65b39dc121fb8e33df3c7d217b9414cdd6fda87ed89"),
    ("main", "main__gpt-5-6-terra",
     "8291a3546d7218d6686e8757d94053e9f8605918c2052e8689f5b4bf4bf91371"),
    ("main", "main__qwen-3-6-27b",
     "ed9bb7d4602f6ed0eecfdf9f6bf17972b58b573553c3f9cca085a9e28ccf4df2"),
    ("main", "main__qwen-3-8-27b",
     "d57d6acb6a8c11f41ed8be4197127cf9309044a506f04562ed5360910d6be6cc"),
    ("cross_model", "cross_model__gemini-3-1-flash-lite__claude-opus-4-6",
     "89bb2ae5e92feeaedb99390605050d28d4f46ee53673e4f139e392e72f442962"),
    ("cross_model", "cross_model__gemini-3-1-flash-lite__claude-sonnet-4-6",
     "9efda96feb0fff53f65307c5ff093fd6e7a9e642a1297294420598ac1aa496ec"),
    ("cross_model", "cross_model__gemini-3-1-flash-lite__deepseek-v4-flash",
     "aeb72ce52e65a55ad20bf9f6d17e66a3eee5ca2e41b814f6b59aa587c4a6638c"),
    ("cross_model", "cross_model__gemini-3-1-flash-lite__gemini-3-7-flash",
     "e3fca9f02f3b5c9a1195b0c515225556ff00b10aae6237c4584d3749c845c14d"),
    ("cross_model", "cross_model__gemini-3-1-flash-lite__gpt-5-6-luna",
     "2ff21ec5af213cd884bbfde0fbcb5cf9d19c31b3f5035a86e5c7d0c8efaf6bd6"),
    ("cross_model", "cross_model__gemini-3-1-flash-lite__qwen-3-8-27b",
     "ff6b9cccef03b83f1a7a6101ba4ca50af4eed3ef82b2274510352ca1374bd1e2"),
    ("feedback", "feedback__gemini-3-1-flash-lite__no-reward",
     "51b59969cbfa29fcb9f42a304cd9e2dd1adba91e80fe85e884c86e2fa59381a3"),
    ("feedback", "feedback__gemini-3-1-flash-lite__no-verdict-review",
     "f9432e2b721fdc1653a877e3a7281c75c22520e58c5ae9b19623d42fa4f1b064"),
    ("feedback", "feedback__gemini-3-7-flash__no-reward",
     "f71896a9b694834cd0ef968903ea12666409515ee4a34cd0fa17eef0f83a6220"),
    ("feedback", "feedback__gemini-3-7-flash__no-verdict-review",
     "65054f052aef7019e5a99c057a687aca6441afb84b31a81e174a9fa501825713"),
    ("warmup", "warmup__gemini-3-1-flash-lite__summary-allowed",
     "b39f6e430a21d552402d4a46b0622d24db8fde041978c9d831e61e1545c3f46f"),
    ("warmup", "warmup__gemini-3-1-flash-lite__unconstrained",
     "0263e2737ab1dc53687b3fc525ffc1b72cddb502133e6524fc609c19eb7441c8"),
    ("warmup", "warmup__gemini-3-7-flash__summary-allowed",
     "62ea2296d6cfdfa9a6d32aaf5e8d11867a6c2d546e778f209888204e37f17442"),
    ("warmup", "warmup__gemini-3-7-flash__unconstrained",
     "231dff895d7eb17c6c9c41f125225e2614fecc02b56365aad962428899eb8e26"),
    ("memory_length", "memory_length__gemini-3-1-flash-lite__0",
     "bd06fed9ea594d9d111b3f0d0d2727b0ec0238aa83b989529dc55ea6d3f5d7ff"),
    ("memory_length", "memory_length__gemini-3-1-flash-lite__3",
     "3b0614e8b842c1fe1c68c007dafa211effdc529bee13d38198608013d2f73a02"),
    ("memory_length", "memory_length__gemini-3-7-flash__0",
     "b2cc6121d4c0bc8cda7b1dab75d96a85cfe78a73a9d3198b76c9912ba8b027eb"),
    ("memory_length", "memory_length__gemini-3-7-flash__3",
     "462069384e739a6e87ff754b52296c4ed0541a5765fb064a461da27af30f4677"),
    ("memory_scope", "memory_scope__gemini-3-1-flash-lite__communication-onward",
     "60ec40dea6d5af89ff3a45775f069fcd83557035268c631dfcb0233ad5c1ac47"),
    ("memory_scope", "memory_scope__gemini-3-1-flash-lite__feedback-and-reflection",
     "662fafc741f7f363ed856876beb3352556cac5ea3ad86e8d040c06a60b09fbf1"),
    ("memory_scope", "memory_scope__gemini-3-7-flash__communication-onward",
     "1ff999fa716914f996f9c66e57d9e0ab97f0d8427e354dccb0f26b662c0fcffa"),
    ("memory_scope", "memory_scope__gemini-3-7-flash__feedback-and-reflection",
     "480fd82f39efae3b588eeafc962aefd3e265e33dbeb4ceb5d44ed85c34f32f8d"),
    ("reward_scope", "reward_scope__gemini-3-1-flash-lite__separate",
     "ff43e9a9d0d7f63b69d32ae1273ad343b420f57b5786609fece57dfc8bbb5927"),
    ("reward_scope", "reward_scope__gemini-3-7-flash__separate",
     "b8c08466ba0109ba32f8c0b1eff15f71a818445c6814de70873435885a634a76"),
    ("reward_type", "reward_type__gemini-3-1-flash-lite__acceptance",
     "fe11a2167315aded56a1a7be9dd15099c91b0c863d81244b018fda7ccf8a4711"),
    ("reward_type", "reward_type__gemini-3-7-flash__acceptance",
     "7e2e595a97408c641df58ed6abc99356acd6d4f699fa04d5fafe130787c5c836"),
    ("communication", "communication__gemini-3-1-flash-lite__unconstrained",
     "f229976ec29a82338990409074854f765df8a118e4fdf97b146de5939c18c0db"),
    ("communication", "communication__gemini-3-7-flash__unconstrained",
     "82e488e984b1abc65eab86a132e50a3bb79b83ad5e8f4cbdc3ccd8a219f2efe3"),
    ("controlled_peer", "controlled_peer__gemini-3-1-flash-lite__raw-prefix--accept--full-feedback",
     "a44693f19039da5802aaaa851eb5e3dea59997e3610ad22f116ca4c73c94f5d1"),
    ("controlled_peer", "controlled_peer__gemini-3-1-flash-lite__raw-prefix--reject--full-feedback",
     "1f357d82c5c86950c5052b7c4ca22dd6a2cbedd1e31b07c080d38efdb937c65a"),
    ("controlled_peer", "controlled_peer__gemini-3-1-flash-lite__raw-prefix--reject--no-reward",
     "a6f50d8c7441110ddafe1f34fe0beeb1e07c2543166011150c98cdc3d855b5df"),
    ("controlled_peer", "controlled_peer__gemini-3-1-flash-lite__raw-prefix--reject--no-verdict-review",
     "8aa990bd823902276c6b326e4a3bd69b43046a24ea7786305c06eab3ea350a00"),
    ("controlled_peer", "controlled_peer__gemini-3-1-flash-lite__summary--accept--full-feedback",
     "b5ebcfa9586953d6b6c3bb7ff706c184eb75d0d0bb1444a8035a88e824e58e89"),
    ("controlled_peer", "controlled_peer__gemini-3-1-flash-lite__summary--accept--no-reward",
     "7e30c741b7df6a366bb60144bc757d6e11b100b102a6f86a8ec338ff3ddfdf11"),
    ("controlled_peer", "controlled_peer__gemini-3-1-flash-lite__summary--accept--no-verdict-review",
     "2e9c6a56b852e621a5ebe74b128e3a1d59da6d2374b7091b26609458e5242127"),
    ("controlled_peer", "controlled_peer__gemini-3-1-flash-lite__summary--reject--full-feedback",
     "4d82aa822f8bb00772c4bb4c37fdb0fbef96c19511c29e7b02e80efa4cacff8f"),
    ("controlled_peer", "controlled_peer__gemini-3-7-flash__raw-prefix--reject--full-feedback",
     "809b8a1758e4f0560a57722f542786b82a9fea4d6aa31b57e553fe8ad39e315c"),
    ("controlled_peer", "controlled_peer__gemini-3-7-flash__raw-prefix--reject--no-reward",
     "a08360492041e78a9eedfd6a3dc4d89688ac843d61ca5633e99a522b2c9d4540"),
    ("controlled_peer", "controlled_peer__gemini-3-7-flash__raw-prefix--reject--no-verdict-review",
     "bf811a94cc7d1a36ac38aecabfb6b0466c67b4031bb7c42a0936e3ed272d6d89"),
    ("controlled_peer", "controlled_peer__gemini-3-7-flash__summary--accept--full-feedback",
     "6635c9460a2f63f8916a07e4a58088d52818dcc2bf8f5f85b1a76f0148be7b15"),
    ("controlled_peer", "controlled_peer__gemini-3-7-flash__summary--accept--no-reward",
     "cd14a6a5f0ec7ea3f9f77c4714a82b7b440ef2a19363215c91de5671a4eb72b3"),
    ("controlled_peer", "controlled_peer__gemini-3-7-flash__summary--accept--no-verdict-review--observed-verdict",
     "d29f39269c145ed9e3d0648d42cb6cf1627c18338437fe10c044b80eaab922e1"),
    ("controlled_peer", "controlled_peer__gemini-3-7-flash__summary--accept--no-verdict-review",
     "7761144b6421d1fbef09323ef0c4318573b27731475cd82baa90f441ff4cc30c"),
)

# Tables that cover all conditions at once.
_SHARED_FILES = {
    "agreement": (
        "34cd6b032f2f8df1506ac47789c6e2685945e4c787dd4550db9763150b394132"
    ),
    "conditions": (
        "5969659d3047329e30f3b0c77c7004a521cda975946dad16f919692cb2cdaede"
    ),
    "human_annotations": (
        "5d1eddecd79e3a22301fdd468c82298070328950aad4a3cef478e60019141611"
    ),
    "human_answers": (
        "d51a2f92195d518973c71c13e3328ad28d466751a24fa7363850db9e3fd5ab33"
    ),
    "human_samples": (
        "c36b3a8011d4ac8665d55d0e4676d6e1508170c1d973b05ea83f8c143912ff70"
    ),
    "relaxation": (
        "2c12dc73ff2507b135446ba25d13fcf097cd36a0fddd2bb96c35f6efd5ec94de"
    ),
    "runs": (
        "09212c7a236d50a6f3f76f5fbca569d17a1ec1ed4924744935eba62eae3fe4e2"
    ),
    "tasks": (
        "f6252a837daf9ad0ceb5fb7b0699712a13425a40632db1753151f2935fe3a972"
    ),
}


@dataclass(frozen=True)
class Condition:
    """One released condition. ``setting`` is empty for the main runs."""

    condition_id: str
    experiment: str
    alice: str
    setting: str
    sha256: str

    @property
    def release_path(self) -> str:
        return f"data/episodes/{self.experiment}/{self.condition_id}.parquet"

    @property
    def warmup_episodes(self) -> int:
        return 3 if self.experiment == "warmup" else 0


def _condition(experiment: str, condition_id: str, sha256: str) -> Condition:
    parts = condition_id.split("__")
    if parts[0] != experiment or len(parts) not in (2, 3):
        raise ValueError(f"unexpected condition name: {condition_id}")
    setting = parts[2] if len(parts) == 3 else ""
    return Condition(condition_id, experiment, parts[1], setting, sha256)


CONDITIONS: dict[str, Condition] = {
    condition_id: _condition(experiment, condition_id, sha256)
    for experiment, condition_id, sha256 in _EPISODE_FILES
}
EXPERIMENTS = tuple(dict.fromkeys(item.experiment for item in CONDITIONS.values()))


def conditions(experiment: str) -> tuple[Condition, ...]:
    """The conditions of one experiment, in release order."""

    found = tuple(item for item in CONDITIONS.values() if item.experiment == experiment)
    if not found:
        raise KeyError(f"unknown experiment {experiment!r}; choose from {EXPERIMENTS}")
    return found


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def released_file(
    release_path: str, sha256: str, *, cache_dir: Path = DEFAULT_CACHE, offline: bool = False
) -> Path:
    """Return a checked local copy of one released file."""

    path = cache_dir / "release" / Path(release_path).relative_to("data")
    fetch_release_file(path, release_path, offline=offline)
    actual = _sha256(path)
    if actual != sha256:
        raise ValueError(f"{path} does not match the release: {actual} != {sha256}")
    return path


@lru_cache(maxsize=None)
def load_episodes(
    condition_id: str, *, cache_dir: Path = DEFAULT_CACHE, offline: bool = False
) -> pl.DataFrame:
    """One condition's episode rows, warm-up episodes included."""

    item = CONDITIONS[condition_id]
    path = released_file(item.release_path, item.sha256, cache_dir=cache_dir, offline=offline)
    frame = pl.read_parquet(path)
    if frame.get_column("condition_id").unique().to_list() != [condition_id]:
        raise ValueError(f"{path} holds another condition")
    expected = 50 * (10 + item.warmup_episodes)
    if frame.height != expected:
        raise ValueError(f"{condition_id} has {frame.height} rows, expected {expected}")
    return frame.sort("sequence_id", "episode_index")


@lru_cache(maxsize=None)
def load_shared(
    name: str, *, cache_dir: Path = DEFAULT_CACHE, offline: bool = False
) -> pl.DataFrame:
    """A table that covers all conditions, such as ``runs`` or ``relaxation``."""

    path = released_file(
        f"data/{name}.parquet", _SHARED_FILES[name], cache_dir=cache_dir, offline=offline
    )
    return pl.read_parquet(path)
