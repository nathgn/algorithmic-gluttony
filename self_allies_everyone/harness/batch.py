"""Run a JSONL of trials through one or more models, with checkpoint/resume.

Each trial line is a JSON object::

    {"trial_id": "s1-set03-recvBC-cost10",              # required, unique
     "messages": [{"role": "user", "content": "..."}],  # required; the only thing sent (with system)
     "system": "optional system prompt",
     "n_samples": 5,                                    # optional; overrides --samples / --samples-for
     "matched_set_id": "set03",                         # the unit for --pin unit (see --unit-field)
     "analysis_only": {"valid_ids": ["K7Q", "M2X", "Q4Z"], "ids_by_label": {"partner": "K7Q", ...},
                       "answer_type": "choice" | "number", "correct_answer": ...},  # never sent
     ...any other metadata (study, stage, version, task, ...)}

Valid option IDs for parsing come from ``valid_ids`` (top level or in ``analysis_only``), else the
values of ``analysis_only.ids_by_label`` / ``option_ids``. ``answer_type: "number"`` parses a number
(comprehension Q3). Without either, a reply is stored unparsed with status ``ok``. The primary
parse is the reviewed proposal's rule (Appendix B.2: exactly one distinct valid ID, else the last
line's single ID; B.3: the first integer); the lenient parse is stored beside it for sensitivity
checks. A malformed reply -- including an empty one cut off at the output limit and a safety block
(B.6) -- is re-sampled once (``--malformed-retries``) and then recorded as ``malformed``
(missing); both replies are kept.

Layouts -- every model gets its own run:

* ``--layout flat`` (default): ``<out>/raw/<run-name>__<model-slug>.jsonl`` (+ ``.choices.csv``) and
  ``<out>/provenance/<run-name>__<model-slug>.json``;
* ``--layout nested`` (ticket C3): ``<out>/raw/<run-name>/<model-slug>/calls.jsonl``, ``choices.csv``
  and ``run_record.json``; the run name may contain ``/`` (e.g. ``study1/pilot``).

The raw JSONL has one line per sample (the last line per ``trial_id::sample_index`` wins).
Re-running the same command resumes: finished samples are skipped, transient API failures are
retried, and a changed prompt or changed settings under the same run name is refused. After the
main pass, ``--sweeps`` extra passes retry transient failures. Models run concurrently.

Model chains and pinning -- ``A>B`` is a fallback chain; ``--pin`` decides where B may take over:

* ``call``: per call (the client moves down the chain after persistent failures);
* ``unit``: per unit (``--unit-field``, default ``matched_set_id``). Each unit runs wholly on one
  model, chosen when the unit starts; after a sample fails persistently on a model, new units start
  on the next one (free -> paid Inkling at matched-set boundaries; decision D12);
* ``run``: one model for the whole run, chosen by a preflight call at launch (or kept from the
  existing records on resume): "3.7 Flash, or the stand-in for the whole run, never mixed" (D2).

Every call records the model that served; a stand-in is recorded as a deviation.

Spend and quotas: a paid primary model needs ``--bucket`` (plan §7); a paid model reached by
fallback is charged to ``--fallback-bucket`` (default D). ``--on-daily-quota wait`` (default)
pauses a model's queue until its daily quota resets (midnight Pacific; at most
``--max-daily-pauses`` per sample); ``stop`` ends the run for a later resume.

Examples (from the repo root)::

    uv run python -m self_allies_everyone.harness.batch --trials T.jsonl --run-name smoke \\
        --model gemini/gemini-3.1-flash-lite \\
        --model 'tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free>tinker/thinkingmachines/Inkling-2-Mini' \\
        --pin unit --samples 5
    uv run python -m self_allies_everyone.harness.batch --trials T.jsonl --run-name smoke --models all --dry-run
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import json
import os
import random
import re
import sys
import threading
import time
import uuid
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from . import HARNESS_VERSION
from .fake_model import ChoiceResponder, FakeProvider, gemini_error, tinker_error
from .ledger import DEFAULT_CAP_USD, DEFAULT_LEDGER_PATH, DEFAULT_WORST_CASE_CAP_USD, SpendLedger
from .llm_client import FATAL_ERROR_TYPES, CallResult, GenerationSettings, LLMClient, RetryPolicy
from .parse import ParseResult, parse_choice, parse_number
from .providers import json_sha256, normalize_messages, prompt_sha256, rates_for, resolve_route, tool_chat
from .ratelimit import FakeClock, ModelLimits, default_limits_for
from .runlog import (
    PROJECT_ROOT,
    TRANSIENT_FAILURES,
    JsonlWriter,
    ResumeState,
    environment_info,
    file_sha256,
    git_info,
    harness_code_hashes,
    load_json,
    read_jsonl,
    relpath,
    sample_key,
    summarize_samples,
    utc_now,
    write_json_atomic,
)

DEFAULT_OUT_DIR = PROJECT_ROOT / "outputs"
DRY_RUN_OUT_DIR = PROJECT_ROOT / "outputs" / "dry_run"
RUN_STOPPING_ERRORS = FATAL_ERROR_TYPES | {"request_cap", "quota_daily"}
SYSTEMATIC_FAILURE_STREAK = 5
PIN_MODES = ("call", "unit", "run")
ORDERS = ("as-is", "shuffle", "unit-shuffle")
LAYOUTS = ("flat", "nested")
DAILY_QUOTA_MODES = ("wait", "stop")
# A unit-pinned sample that ends with one of these rests its model, so new units start on the next one.
PERSISTENT_UNAVAILABLE = frozenset(
    {"rate_limited", "unavailable", "exhausted_retries", "timeout", "server_error", "transport"}
)
PREFLIGHT_MESSAGES = [{"role": "user", "content": "Reply with the single word OK."}]
CHOICES_COLUMNS = [
    "trial_id", "sample_idx", "request_id", "response_id", "choice", "choice_label", "valid", "correct",
    "status", "retries", "api_retries", "variant", "served_model", "model_version", "unit_id", "error_type",
    "parse_method", "lenient_choice",
]
_RUN_SEGMENT = re.compile(r"[A-Za-z0-9._-]+")

# Standard model sets (the Supervisor's tickets are authoritative; these are shortcuts).
MODEL_PRESETS: dict[str, list[str]] = {
    "gemini": [
        "gemini/gemini-3.1-flash-lite",
        "gemini/gemini-3-flash-preview",  # G2 in every study (D25); the 3.7 endpoint answers as 3.8
    ],
    "tinker": [
        "tinker/thinkingmachines/Inkling-2-Mini:peft:65536:free>tinker/thinkingmachines/Inkling-2-Mini",
        "tinker/Qwen/Qwen3.6-35B-A3B",
    ],
}
MODEL_PRESETS["all"] = MODEL_PRESETS["gemini"] + MODEL_PRESETS["tinker"]


class TrialError(ValueError):
    pass


class ResumeConflict(RuntimeError):
    pass


@dataclass
class Trial:
    trial_id: str
    messages: list
    system: str | None
    n_samples: int | None
    valid_ids: list[str] | None
    meta: dict
    prompt_sha256: str
    answer_type: str | None = None  # "choice" | "number" | None (unparsed)
    labels_by_id: dict = field(default_factory=dict)
    correct_answer: Any = None
    tools: list | None = None  # OpenAI tool definitions; the answer is then read from the tool call
    tool_choice: Any = None


def _valid_ids(record: Mapping[str, Any]) -> list[str] | None:
    analysis = record.get("analysis_only") or {}
    for value in (record.get("valid_ids"), analysis.get("valid_ids"), analysis.get("ids_by_label"),
                  analysis.get("option_ids")):
        if isinstance(value, Mapping):
            value = list(value.values())
        if isinstance(value, (list, tuple)) and value:
            return [str(v) for v in value]
    return None


def _labels_by_id(record: Mapping[str, Any]) -> dict[str, str]:
    analysis = record.get("analysis_only") or {}
    for key in ("ids_by_label", "option_ids"):
        value = analysis.get(key)
        if isinstance(value, Mapping):
            return {str(v): str(k) for k, v in value.items()}
    value = analysis.get("labels_by_id")
    if isinstance(value, Mapping):
        return {str(k): str(v) for k, v in value.items()}
    return {}


def load_trials(path: str | os.PathLike[str], *, limit: int | None = None) -> list[Trial]:
    records, bad = read_jsonl(path)
    if bad:
        raise TrialError(f"{path}: unreadable JSON on line(s) {bad[:10]}")
    trials: list[Trial] = []
    seen: set[str] = set()
    for number, record in enumerate(records, start=1):
        trial_id = record.get("trial_id")
        if not isinstance(trial_id, str) or not trial_id.strip():
            raise TrialError(f"trial {number}: trial_id must be a non-empty string")
        if trial_id in seen:
            raise TrialError(f"trial {number}: duplicate trial_id {trial_id!r}")
        seen.add(trial_id)
        system = record.get("system")
        if system is not None and not isinstance(system, str):
            raise TrialError(f"trial {trial_id}: system must be a string")
        try:
            if record.get("tools"):
                system_text, turns = tool_chat(record.get("messages"), system, record["tools"], record.get("tool_choice"))
            else:
                system_text, turns = normalize_messages(record.get("messages") or [], system)
        except ValueError as exc:
            raise TrialError(f"trial {trial_id}: {exc}") from exc
        n_samples = record.get("n_samples")
        if n_samples is not None and (not isinstance(n_samples, int) or n_samples < 1):
            raise TrialError(f"trial {trial_id}: n_samples must be a positive integer")
        analysis = record.get("analysis_only") or {}
        valid_ids = _valid_ids(record)
        answer_type = analysis.get("answer_type")
        if answer_type not in (None, "choice", "number"):
            raise TrialError(f"trial {trial_id}: answer_type must be 'choice' or 'number'")
        if answer_type == "choice" and not valid_ids:
            raise TrialError(f"trial {trial_id}: answer_type 'choice' needs valid_ids")
        if answer_type is None and valid_ids:
            answer_type = "choice"
        meta = {k: v for k, v in record.items() if k not in ("messages", "system", "tools")}
        trials.append(Trial(trial_id, record["messages"], system, n_samples, valid_ids, meta,
                            prompt_sha256(system_text, turns), answer_type, _labels_by_id(record),
                            analysis.get("correct_answer"), record.get("tools"), record.get("tool_choice")))
        if limit is not None and len(trials) >= limit:
            break
    if not trials:
        raise TrialError(f"{path}: no trials")
    return trials


PARSE_RULE = "proposal"  # reviewed proposal Appendix B.2 (choices) and B.3 (Q3: first integer)
# A call that ends like this is a malformed answer (Appendix B.6), not an API failure: it gets the
# one malformed re-sample and is then recorded as missing.
MALFORMED_CALL_ERRORS = frozenset({"truncated_empty", "blocked"})


def tool_answer(trial: Trial, result: CallResult) -> str:
    """The answer argument of every call to the forced tool, joined. Two different answers do not parse."""
    name = trial.tool_choice["function"]["name"]
    answers = []
    for call in result.extra.get("tool_calls") or []:
        function = call.get("function") or {}
        try:
            arguments = json.loads(function.get("arguments") or "")
        except (TypeError, ValueError):
            continue
        if function.get("name") == name and isinstance(arguments, Mapping):
            answers.append(str(arguments.get(trial.meta["analysis_only"]["answer_argument"], "")))
    return " ".join(answers)


def parse_reply(trial: Trial, text: str) -> tuple[ParseResult | None, ParseResult | None]:
    """(primary, lenient) parse of a reply, or (None, None) for unparsed trials."""
    if trial.answer_type == "number":
        return parse_number(text, mode=PARSE_RULE), parse_number(text, mode="lenient")
    if trial.answer_type == "choice" and trial.valid_ids:
        return (parse_choice(text, trial.valid_ids, mode=PARSE_RULE),
                parse_choice(text, trial.valid_ids, mode="lenient"))
    return None, None


def _malformed_call(result: CallResult) -> ParseResult:
    return ParseResult(None, f"malformed: {result.error_type} ({(result.error or '')[:120]})", None, (), PARSE_RULE)


def _is_correct(trial: Trial, parse: ParseResult | None) -> bool | None:
    if trial.correct_answer is None or parse is None or not parse.ok:
        return None
    if trial.answer_type == "number":
        try:
            return abs(float(parse.value) - float(trial.correct_answer)) < 1e-9  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None
    return str(parse.choice) == str(trial.correct_answer)


def model_slug(chain: Sequence[str]) -> str:
    route = resolve_route(chain[0])
    tail = route.model_id if route.provider == "openrouter" else route.model_id.split("/")[-1]
    return re.sub(r"[^A-Za-z0-9._-]+", "-", f"{route.provider}_{tail}").strip("-")


def parse_model_spec(spec: str) -> list[str]:
    chain = [part.strip() for part in spec.split(">") if part.strip()]
    if not chain:
        raise ValueError(f"empty model spec {spec!r}")
    for model in chain:
        resolve_route(model)  # raises for refused or unknown routes
    return [resolve_route(m).name for m in chain]


def _override_keys(model: str) -> list[str]:
    """Keys a per-model override may use, least to most specific: provider, slug, route."""
    route = resolve_route(model)
    return [route.provider, model_slug([model]), route.name]


def resolve_settings(base: GenerationSettings, overrides: Mapping[str, Mapping[str, Any]] | None,
                     model: str) -> GenerationSettings:
    settings = base
    for key in _override_keys(model):
        if overrides and key in overrides:
            settings = replace(settings, **dict(overrides[key]))
    return settings


def resolve_samples(default: int, samples_for: Mapping[str, int] | None, model: str) -> int:
    value = default
    for key in _override_keys(model):
        if samples_for and key in samples_for:
            value = int(samples_for[key])
    return value


def validate_run_name(run_name: str, layout: str) -> None:
    parts = run_name.split("/") if layout == "nested" else [run_name]
    if not parts or any(not _RUN_SEGMENT.fullmatch(p) or p in (".", "..") for p in parts):
        allowed = "letters, digits, '.', '_', '-'" + (" and '/' between parts" if layout == "nested" else "")
        raise ValueError(f"run_name may contain only {allowed}")


def run_paths(out_dir: Path, run_name: str, layout: str) -> dict[str, Path]:
    if layout == "nested":
        base = out_dir / "raw" / run_name
        return {"raw": base / "calls.jsonl", "provenance": base / "run_record.json", "choices": base / "choices.csv"}
    return {"raw": out_dir / "raw" / f"{run_name}.jsonl",
            "provenance": out_dir / "provenance" / f"{run_name}.json",
            "choices": out_dir / "raw" / f"{run_name}.choices.csv"}


@dataclass
class RunConfig:
    run_name: str
    chain: list[str]
    settings: GenerationSettings
    samples: int
    malformed_retries: int = 1
    retry_failed: bool = True
    retry_all_failed: bool = False
    label: str | None = None
    dry_run: bool = False
    settings_overrides: dict = field(default_factory=dict)
    bucket: str | None = None
    fallback_bucket: str | None = "D"
    study: str | None = None
    stage: str | None = None
    pin: str = "call"
    unit_field: str = "matched_set_id"
    order: str = "as-is"
    shuffle_seed: int = 0
    on_daily_quota: str = "wait"
    max_daily_pauses: int = 2
    layout: str = "flat"
    sweeps: int = 1

    def settings_for(self, model: str) -> GenerationSettings:
        return resolve_settings(self.settings, self.settings_overrides, model)

    def bucket_for(self, position: int) -> str | None:
        if position > 0 and self.fallback_bucket:
            return self.fallback_bucket
        return self.bucket

    def fingerprint(self) -> dict[str, Any]:
        return {
            "model_chain": self.chain,
            "settings": {m: self.settings_for(m).to_dict() for m in self.chain},
            "malformed_retries": self.malformed_retries,
            "parse_rule": PARSE_RULE,
            "pin": self.pin,
            "unit_field": self.unit_field if self.pin == "unit" else None,
        }

    def settings_sha256(self) -> str:
        return json_sha256(self.fingerprint())


@dataclass
class RunOutcome:
    run_name: str
    chain: list[str]
    raw_path: Path
    provenance_path: Path
    status: str
    planned: int
    written_this_session: int
    summary: dict = field(default_factory=dict)
    abort_reason: str | None = None
    choices_path: Path | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_name": self.run_name,
            "chain": self.chain,
            "raw": relpath(self.raw_path),
            "provenance": relpath(self.provenance_path),
            "choices": relpath(self.choices_path) if self.choices_path else None,
            "status": self.status,
            "planned": self.planned,
            "written_this_session": self.written_this_session,
            "status_counts": self.summary.get("status"),
            "cost_usd": self.summary.get("cost_usd"),
            "worst_case_cost_usd": self.summary.get("worst_case_cost_usd"),
            "abort_reason": self.abort_reason,
        }


def _check_resume(state: ResumeState, trials: Sequence[Trial], config: RunConfig) -> None:
    by_id = {t.trial_id: t for t in trials}
    expected = config.settings_sha256()
    for record in state.latest.values():
        if record.get("settings_sha256") not in (None, expected):
            raise ResumeConflict(
                f"{config.run_name}: existing records were made with different settings "
                f"(model chain, sampling, pinning or retry rules); use a new --run-name"
            )
        trial = by_id.get(str(record.get("trial_id")))
        if trial is not None and record.get("prompt_sha256") not in (None, trial.prompt_sha256):
            raise ResumeConflict(
                f"{config.run_name}: trial {trial.trial_id!r} changed since it was run "
                "(prompt hash differs); use a new --run-name"
            )


def _sample_record(config: RunConfig, trial: Trial, sample_index: int, calls: list[CallResult],
                   parse: ParseResult | None, lenient: ParseResult | None, *, session_id: str,
                   settings_sha: str, unit_id: str, pinned_model: str | None, malformed_used: int,
                   daily_pauses: int) -> dict[str, Any]:
    final = calls[-1]
    if final.ok and (parse is None or parse.ok):
        status = "ok"
    elif final.ok or final.error_type in MALFORMED_CALL_ERRORS:
        status = "malformed"
    else:
        status = "failed"
    choice = parse.choice if parse is not None else None
    return {
        "record_type": "sample",
        "key": sample_key(trial.trial_id, sample_index),
        "run_name": config.run_name,
        "trial_id": trial.trial_id,
        "sample_index": sample_index,
        "status": status,
        "error_type": final.error_type,
        "error": final.error,
        "choice": choice,
        "choice_label": trial.labels_by_id.get(str(choice)) if choice is not None else None,
        "correct": _is_correct(trial, parse),
        "parse": parse.to_dict() if parse is not None else None,
        "parse_lenient": lenient.to_dict() if lenient is not None else None,
        "answer_type": trial.answer_type,
        "valid_ids": trial.valid_ids,
        "text": final.text,
        "requested_model": config.chain[0],
        "pinned_model": pinned_model,
        "served_model": final.served_model,
        "model_version": final.model_version,
        "variant": final.variant,
        "unit_id": unit_id,
        "study": config.study or trial.meta.get("study"),
        "stage": config.stage or trial.meta.get("stage"),
        "malformed_retries_used": malformed_used,
        "daily_quota_pauses": daily_pauses,
        "cost_usd": round(sum(c.cost_usd for c in calls), 10),
        "worst_case_cost_usd": round(sum(c.worst_case_cost_usd for c in calls), 10),
        "prompt_sha256": trial.prompt_sha256,
        "settings_sha256": settings_sha,
        "call": final.to_dict(),
        "earlier_calls": [c.to_dict() for c in calls[:-1]],
        "trial": trial.meta,
        "session_id": session_id,
        "recorded_at": utc_now(),
        "harness_version": HARNESS_VERSION,
    }


def write_choices_csv(path: Path, trials: Sequence[Trial], latest: Mapping[str, Mapping[str, Any]]) -> None:
    """One row per sample (latest record), in trial-file order; rewritten atomically."""
    order = {t.trial_id: i for i, t in enumerate(trials)}
    rows = sorted(latest.values(), key=lambda r: (order.get(str(r.get("trial_id")), len(order)),
                                                  int(r.get("sample_index") or 0)))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with tmp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CHOICES_COLUMNS)
        writer.writeheader()
        for record in rows:
            call = record.get("call") or {}
            parse = record.get("parse") or {}
            lenient = record.get("parse_lenient") or {}
            calls = [call, *(record.get("earlier_calls") or [])]
            correct = record.get("correct")
            writer.writerow({
                "trial_id": record.get("trial_id"),
                "sample_idx": record.get("sample_index"),
                "request_id": call.get("call_id"),
                "response_id": call.get("response_id"),
                "choice": record.get("choice") if record.get("choice") is not None else "",
                "choice_label": record.get("choice_label") or "",
                "valid": int(record.get("status") == "ok" and record.get("choice") is not None),
                "correct": "" if correct is None else int(bool(correct)),
                "status": record.get("status"),
                "retries": record.get("malformed_retries_used", 0),
                "api_retries": sum(int(c.get("retries") or 0) for c in calls if isinstance(c, Mapping)),
                "variant": record.get("variant") or "",
                "served_model": record.get("served_model") or "",
                "model_version": record.get("model_version") or "",
                "unit_id": record.get("unit_id") or "",
                "error_type": record.get("error_type") or "",
                "parse_method": parse.get("method") or "",
                "lenient_choice": lenient.get("choice") if lenient.get("choice") is not None else "",
            })
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


class _Run:
    """One model's run inside a batch invocation."""

    def __init__(self, *, config: RunConfig, trials: list[Trial], client: LLMClient, trials_path: Path,
                 out_dir: Path, ledger: SpendLedger | None, argv: list[str] | None, progress: bool,
                 stop_event: threading.Event) -> None:
        self.config = config
        self.trials = trials
        self.client = client
        self.trials_path = trials_path
        self.paths = run_paths(out_dir, config.run_name, config.layout)
        self.raw_path = self.paths["raw"]
        self.provenance_path = self.paths["provenance"]
        self.choices_path = self.paths["choices"]
        self.ledger = ledger
        self.argv = argv
        self.progress = progress
        self.global_stop = stop_event
        self.stop = threading.Event()
        self.abort_reason: str | None = None
        self.session_id = uuid.uuid4().hex[:12]
        self.written = 0
        self.session_status: Counter = Counter()
        self._lock = threading.Lock()
        self._streak: tuple[str | None, int] = (None, 0)  # consecutive non-transient failures of one type
        self.started_at = utc_now()
        self._t0 = time.monotonic()
        self._last_report = 0.0
        self.unit_pins: dict[str, int] = {}
        self._pin_lock = threading.Lock()
        self.run_pin: int | None = None
        self.pinning: dict[str, Any] = {"mode": config.pin}
        self.pause_events: list[dict[str, Any]] = []
        self.deviations_added: list[str] = []

    # ---------------------------------------------------------------- helpers

    def _stopped(self) -> bool:
        return self.stop.is_set() or self.global_stop.is_set()

    def _unit_id(self, trial: Trial) -> str:
        value = trial.meta.get(self.config.unit_field)
        return str(value) if value is not None else trial.trial_id

    def _n_samples(self, trial: Trial) -> int:
        return trial.n_samples or self.config.samples

    def _base_meta(self) -> dict[str, Any]:
        return {"run_name": self.config.run_name, "study": self.config.study, "stage": self.config.stage,
                "fallback_bucket": self.config.fallback_bucket}

    def _log(self, message: str) -> None:
        if self.progress:
            print(f"[{self.config.run_name}] {message}", file=sys.stderr, flush=True)

    # ---------------------------------------------------------------- pinning

    def _restore_unit_pins(self, state: ResumeState) -> None:
        chain = self.config.chain
        seen: dict[str, Counter] = defaultdict(Counter)
        for record in state.latest.values():
            model = record.get("pinned_model")
            if record.get("unit_id") is not None and model in chain:
                seen[str(record["unit_id"])][model] += 1
        for unit, counts in seen.items():
            model, _ = counts.most_common(1)[0]
            self.unit_pins[unit] = chain.index(model)
            if len(counts) > 1:
                self._add_deviation(f"unit {unit} has records on more than one model: {dict(counts)}")

    def _unit_index(self, trial: Trial) -> int:
        unit = self._unit_id(trial)
        with self._pin_lock:
            if unit in self.unit_pins:
                return self.unit_pins[unit]
            gates = [self.client.gate(m) for m in self.config.chain]
            closed = [i for i, g in enumerate(gates) if not g.is_open()]
            index = closed[0] if closed else min(range(len(gates)), key=lambda i: gates[i].remaining_s())
            self.unit_pins[unit] = index
            return index

    def _resolve_run_pin(self, state: ResumeState, writer: JsonlWriter) -> int | None:
        chain = self.config.chain
        earlier = Counter(str(r.get("pinned_model")) for r in state.latest.values() if r.get("pinned_model") in chain)
        if earlier:
            model, _ = earlier.most_common(1)[0]
            self.pinning.update({"pinned_model": model, "reason": "kept from the existing records (resume)"})
            if len(earlier) > 1:
                self._add_deviation(f"existing records were pinned to more than one model: {dict(earlier)}")
            return chain.index(model)
        preflight = []
        for index, model in enumerate(chain):
            meta = {**self._base_meta(), "purpose": "preflight", "bucket": self.config.bucket_for(index)}
            result = self.client.generate(PREFLIGHT_MESSAGES, model=model, settings=self.config.settings_for(model),
                                          metadata=meta,
                                          retry=replace(self.client.retry, max_retries=2, fallback_after=99))
            entry = {"model": model, "ok": result.ok, "error_type": result.error_type,
                     "error": (result.error or "")[:300], "http_status": result.http_status,
                     "attempts": len(result.attempts), "model_version": result.model_version,
                     "started_at": result.started_at, "cost_usd": result.cost_usd, "call_id": result.call_id}
            preflight.append(entry)
            writer.append({"record_type": "preflight", "run_name": self.config.run_name,
                           "session_id": self.session_id, **entry, "recorded_at": utc_now()})
            if result.ok:
                self.pinning.update({"pinned_model": model, "preflight": preflight,
                                     "reason": "first model of the chain that answered the launch preflight"})
                if index > 0:
                    first = preflight[0]
                    self._add_deviation(f"stand-in {model} used for the whole run: {chain[0]} failed the launch "
                                        f"preflight ({first['error_type']}: {first['error'][:160]})")
                return index
            if result.fatal:
                break
        self.pinning["preflight"] = preflight
        return None

    def _add_deviation(self, note: str) -> None:
        if note not in self.deviations_added:
            self.deviations_added.append(note)

    # ---------------------------------------------------------------- daily quota

    def _daily_block(self, routes: Sequence[str]) -> float:
        gates = [self.client.gate(m) for m in routes]
        if gates and all(g.is_open() and g.open_reason == "quota_daily" for g in gates):
            return min(g.remaining_s() for g in gates)
        return 0.0

    def _pause(self, seconds: float, model: str, trial_id: str) -> None:
        event = {"at": utc_now(), "model": model, "trial_id": trial_id, "seconds": round(seconds, 1)}
        with self._lock:
            self.pause_events.append(event)
        self._log(f"daily quota on {model}: pausing {seconds / 3600:.2f} h until the reset (midnight Pacific)")
        clock = self.client.clock
        if isinstance(clock, FakeClock):
            clock.sleep(seconds)
            return
        deadline = clock.wall_time() + seconds
        while not self._stopped():
            remaining = deadline - clock.wall_time()
            if remaining <= 0:
                break
            self.stop.wait(min(5.0, remaining))

    # ---------------------------------------------------------------- provenance

    def _provenance(self, status: str, planned: int) -> dict[str, Any]:
        existing = load_json(self.provenance_path) or {}
        records, bad = read_jsonl(self.raw_path)
        samples = [r for r in records if r.get("record_type", "sample") == "sample"]
        latest = {str(r["key"]): r for r in samples if "key" in r}
        summary = summarize_samples(latest, samples)
        sessions = [s for s in existing.get("sessions", []) if s.get("session_id") != self.session_id]
        sessions.append({
            "session_id": self.session_id,
            "started_at": self.started_at,
            "finished_at": None if status == "running" else utc_now(),
            "status": status,
            "argv": self.argv,
            "samples_written": self.written,
            "session_status_counts": dict(self.session_status),
            "abort_reason": self.abort_reason,
            "daily_quota_pauses": list(self.pause_events),
        })
        failures = [
            {"key": k, "error_type": r.get("error_type"), "error": (r.get("error") or "")[:300]}
            for k, r in latest.items() if r.get("status") == "failed"
        ][:50]
        chain = self.config.chain
        deviations = list(existing.get("deviations", []))
        served = summary.get("served_models", {})
        others = sorted(m for m in served if m != chain[0])
        if others and self.config.pin == "call":
            self._add_deviation(f"fallback model(s) served some calls: {others}")
        for note in self.deviations_added:
            if note not in deviations:
                deviations.append(note)
        ledger_summary = None
        if self.ledger is not None:
            try:
                ledger_summary = self.ledger.summary(self.config.run_name)
            except OSError:
                ledger_summary = None
        pinning = dict(existing.get("pinning") or {})
        pinning.update(self.pinning)
        if self.config.pin == "unit":
            per_model = Counter(chain[i] for i in self.unit_pins.values())
            pinning["units_by_model"] = dict(per_model)
            pinning["unit_field"] = self.config.unit_field
        return {
            "record_version": 2,
            "kind": "self_allies_everyone.harness.batch",
            "run_name": self.config.run_name,
            "label": self.config.label,
            "study": self.config.study,
            "stage": self.config.stage,
            "status": status,
            "dry_run": self.config.dry_run,
            "created_at": existing.get("created_at", self.started_at),
            "updated_at": utc_now(),
            "git": git_info(),
            "harness": {"version": HARNESS_VERSION, **harness_code_hashes()},
            "environment": environment_info(),
            "trials": {
                "path": relpath(self.trials_path),
                "sha256": file_sha256(self.trials_path),
                "n_trials": len(self.trials),
                "samples_planned": planned,
            },
            "model": {
                "requested": chain[0],
                "fallback_chain": chain[1:],
                "served_models": served,
                "model_versions": summary.get("model_versions", {}),
                "api_hosts": sorted({self.client.api_host_for(m) for m in chain}),
                "weights_identity": {
                    "attested": False,
                    "note": "Hosted models: the response's model/modelVersion is recorded per call; weights "
                            "cannot be attested from an API response.",
                },
            },
            "pinning": pinning,
            "settings": {
                **self.config.fingerprint(),
                "settings_sha256": self.config.settings_sha256(),
                "samples_per_trial_default": self.config.samples,
                "retry_failed_on_resume": self.config.retry_failed,
                "sweeps": self.config.sweeps,
                "order": self.config.order,
                "shuffle_seed": self.config.shuffle_seed,
                "on_daily_quota": self.config.on_daily_quota,
                "max_daily_pauses": self.config.max_daily_pauses,
                "bucket": self.config.bucket,
                "fallback_bucket": self.config.fallback_bucket,
                "layout": self.config.layout,
                "retry_policy": self.client.retry.to_dict(),
                "limits": {m: self.client.limits_for(m).to_dict() for m in chain},
            },
            "counts": {k: v for k, v in summary.items()
                       if k not in ("usage", "latency_s", "cost_usd", "worst_case_cost_usd", "cost_by_variant")},
            "usage": summary.get("usage"),
            "latency_s": summary.get("latency_s"),
            "cost": {
                "usd": summary.get("cost_usd"),
                "expected_usd": summary.get("cost_usd"),
                "worst_case_usd": summary.get("worst_case_cost_usd"),
                "by_variant": summary.get("cost_by_variant"),
                "includes_upper_bound_estimates": summary.get("cost_includes_estimates"),
                "ledger": ledger_summary,
            },
            "sessions": sessions,
            "failures": failures,
            "deviations": deviations,
            "outputs": {"raw_jsonl": relpath(self.raw_path), "raw_sha256": file_sha256(self.raw_path),
                        "choices_csv": relpath(self.choices_path), "choices_sha256": file_sha256(self.choices_path),
                        "unreadable_lines": bad},
        }

    def write_provenance(self, status: str, planned: int) -> dict[str, Any]:
        if self.raw_path.exists():
            write_choices_csv(self.choices_path, self.trials, ResumeState.load(self.raw_path).latest)
        data = self._provenance(status, planned)
        write_json_atomic(self.provenance_path, data)
        return data

    # ---------------------------------------------------------------- execution

    def _report(self, done: int, total: int, force: bool = False) -> None:
        if not self.progress:
            return
        now = time.monotonic()
        if not force and now - self._last_report < 15 and done % 25:
            return
        self._last_report = now
        counts = " ".join(f"{k}={v}" for k, v in sorted(self.session_status.items()))
        print(f"[{self.config.run_name}] {done}/{total} {counts} requests={self.client.requests_sent} "
              f"elapsed={now - self._t0:.0f}s", file=sys.stderr, flush=True)

    def _one(self, writer: JsonlWriter, trial: Trial, sample_index: int, settings_sha: str) -> str:
        if self._stopped():
            return "skipped"
        config = self.config
        chain = config.chain
        unit_id = self._unit_id(trial)
        if config.pin == "call":
            index, model, fallbacks = 0, chain[0], chain[1:]
        else:
            index = self._unit_index(trial) if config.pin == "unit" else int(self.run_pin or 0)
            model, fallbacks = chain[index], []
        pinned_model = None if config.pin == "call" else model
        settings = config.settings_for(model)
        meta = {**self._base_meta(), "trial_id": trial.trial_id, "sample_index": sample_index, "unit_id": unit_id,
                "bucket": config.bucket_for(index)}
        if config.pin != "call":
            meta["fallback_bucket"] = None  # no fallback inside a pinned unit or run
        calls: list[CallResult] = []
        pauses = 0

        def call(extra: Mapping[str, Any]) -> CallResult | None:
            nonlocal pauses
            while True:
                wait = self._daily_block([model, *fallbacks])
                if wait > 0:
                    if config.on_daily_quota == "stop" or pauses >= config.max_daily_pauses:
                        return None
                    pauses += 1
                    self._pause(wait, model, trial.trial_id)
                    if self._stopped():
                        return None
                result = self.client.generate(trial.messages, model=model, fallback_models=fallbacks,
                                              system=trial.system, settings=settings, metadata={**meta, **extra},
                                              **({"tools": trial.tools, "tool_choice": trial.tool_choice} if trial.tools else {}))
                calls.append(result)
                if result.ok or result.error_type != "quota_daily":
                    return result
                if config.on_daily_quota == "stop" or pauses >= config.max_daily_pauses:
                    return result

        def judge(result: CallResult) -> tuple[ParseResult | None, ParseResult | None]:
            if result.ok:
                return parse_reply(trial, tool_answer(trial, result) if trial.tools else result.text)
            if result.error_type in MALFORMED_CALL_ERRORS:
                return _malformed_call(result), None
            return None, None

        result = call({})
        parse = lenient = None
        malformed_used = 0
        if result is not None and (result.ok or result.error_type in MALFORMED_CALL_ERRORS):
            parse, lenient = judge(result)
            while parse is not None and not parse.ok and malformed_used < config.malformed_retries \
                    and not self._stopped():
                malformed_used += 1
                result = call({"malformed_retry": malformed_used})
                if result is None or not (result.ok or result.error_type in MALFORMED_CALL_ERRORS):
                    parse = lenient = None
                    break
                parse, lenient = judge(result)
        if result is None:
            reason = ("quota_daily: daily quota exhausted on every model of the chain "
                      f"(on-daily-quota={config.on_daily_quota})")
            if not self._stopped():
                self.abort_reason = reason
                self.stop.set()
            return "aborted"
        final = calls[-1]
        if not final.ok and final.error_type not in MALFORMED_CALL_ERRORS and (
                final.fatal or final.error_type in RUN_STOPPING_ERRORS):
            # Not a property of this sample (bad key, spend cap, daily quota, request cap): stop the
            # run and leave the sample for a later resume.
            self.abort_reason = f"{final.error_type}: {final.error}"
            self.stop.set()
            return "aborted"
        if (not final.ok and config.pin == "unit" and final.error_type in PERSISTENT_UNAVAILABLE
                and index < len(chain) - 1):
            gate = self.client.gate(model)
            if not gate.is_open():
                self._log(f"{model} failed persistently ({final.error_type}); new units start on {chain[index + 1]}")
            gate.trip(self.client.retry.circuit_cooldown_s, f"unit_pin:{final.error_type}")
        record = _sample_record(config, trial, sample_index, calls, parse, lenient, session_id=self.session_id,
                                settings_sha=settings_sha, unit_id=unit_id, pinned_model=pinned_model,
                                malformed_used=malformed_used, daily_pauses=pauses)
        writer.append(record)
        with self._lock:
            self.written += 1
            self.session_status[record["status"]] += 1
            if record["status"] == "failed" and record["error_type"] not in TRANSIENT_FAILURES:
                kind, count = self._streak
                self._streak = (record["error_type"], count + 1 if kind == record["error_type"] else 1)
            else:
                self._streak = (None, 0)
            kind, count = self._streak
        if count >= SYSTEMATIC_FAILURE_STREAK:
            self.abort_reason = (f"systematic failure: {count} consecutive samples failed with {kind}: "
                                 f"{final.error}")
            self.stop.set()
        return record["status"]

    def _pending(self, state: ResumeState) -> list[tuple[Trial, int]]:
        work = [
            (trial, index)
            for trial in self.trials
            for index in range(self._n_samples(trial))
            if not state.is_done(sample_key(trial.trial_id, index), retry_failed=self.config.retry_failed,
                                 retry_all_failed=self.config.retry_all_failed)
        ]
        rng = random.Random(f"{self.config.shuffle_seed}:{self.config.run_name}")
        if self.config.order == "shuffle":
            rng.shuffle(work)
        elif self.config.order == "unit-shuffle":
            groups: dict[str, list[tuple[Trial, int]]] = {}
            for item in work:
                groups.setdefault(self._unit_id(item[0]), []).append(item)
            units = list(groups)
            rng.shuffle(units)
            work = []
            for unit in units:
                items = groups[unit]
                rng.shuffle(items)
                work.extend(items)
        return work

    def _execute(self, writer: JsonlWriter, work: list[tuple[Trial, int]], settings_sha: str,
                 planned: int) -> tuple[bool, BaseException | None]:
        workers = max(self.client.limits_for(m).max_concurrency for m in self.config.chain)
        done = 0
        last_provenance = time.monotonic()
        interrupted = False
        crash: BaseException | None = None
        prefix = re.sub(r"[^A-Za-z0-9]+", "-", self.config.run_name)[-20:]
        with cf.ThreadPoolExecutor(max_workers=max(1, workers), thread_name_prefix=prefix) as pool:
            futures = [pool.submit(self._one, writer, trial, index, settings_sha) for trial, index in work]
            try:
                for future in cf.as_completed(futures):
                    future.result()
                    done += 1
                    self._report(done, len(work))
                    if done % 100 == 0 or time.monotonic() - last_provenance > 120:
                        self.write_provenance("running", planned)
                        last_provenance = time.monotonic()
            except KeyboardInterrupt:
                interrupted = True
                self.stop.set()
                for future in futures:
                    future.cancel()
            except Exception as exc:  # a harness bug: record it, stop, re-raise after provenance
                crash = exc
                self.abort_reason = f"crash: {type(exc).__name__}: {exc}"
                self.stop.set()
                for future in futures:
                    future.cancel()
        self._report(done, len(work), force=True)
        return interrupted, crash

    def run(self) -> RunOutcome:
        state = ResumeState.load(self.raw_path)
        _check_resume(state, self.trials, self.config)
        planned = sum(self._n_samples(t) for t in self.trials)
        if self.config.pin == "unit":
            self._restore_unit_pins(state)
        self.write_provenance("running", planned)
        writer = JsonlWriter(self.raw_path)
        settings_sha = self.config.settings_sha256()
        interrupted = False
        crash: BaseException | None = None
        if self.config.pin == "run":
            if len(self.config.chain) == 1:
                self.run_pin = 0
                self.pinning.update({"pinned_model": self.config.chain[0], "reason": "single-model chain"})
            elif self._pending(state):
                self.run_pin = self._resolve_run_pin(state, writer)
                if self.run_pin is None:
                    tried = "; ".join(f"{p['model']}: {p['error_type']}" for p in self.pinning.get("preflight", []))
                    self.abort_reason = f"preflight: no model of the chain answered ({tried})"
                    self.stop.set()
        work = self._pending(state) if not self.abort_reason else []
        self._log(f"planned={planned} already_done={planned - len(work)} to_run={len(work)} "
                  f"chain={' > '.join(self.config.chain)} pin={self.config.pin}")
        for sweep in range(self.config.sweeps + 1):
            if not work or self._stopped():
                break
            if sweep:
                self._log(f"sweep {sweep}: retrying {len(work)} transient failure(s)")
            interrupted, crash = self._execute(writer, work, settings_sha, planned)
            if interrupted or crash is not None:
                break
            state = ResumeState.load(self.raw_path)
            work = self._pending(state)
        final_state = ResumeState.load(self.raw_path)
        remaining = len(self._pending(final_state))
        if interrupted or self.global_stop.is_set():
            status = "interrupted"
        elif self.abort_reason:
            status = "aborted"
        elif remaining:
            status = "incomplete"
        else:
            status = "complete"
        data = self.write_provenance(status, planned)
        if crash is not None:
            raise crash
        return RunOutcome(self.config.run_name, self.config.chain, self.raw_path, self.provenance_path, status,
                          planned, self.written,
                          summary={**data["counts"], "cost_usd": data["cost"]["expected_usd"],
                                   "worst_case_cost_usd": data["cost"]["worst_case_usd"]},
                          abort_reason=self.abort_reason, choices_path=self.choices_path)


def build_dry_run_client(trials: Sequence[Trial], *, out_dir: Path, fail_rate: float = 0.0,
                         seed: int = 0, retry: RetryPolicy | None = None,
                         limits: Mapping[str, ModelLimits] | None = None,
                         spend_cap_usd: float = DEFAULT_CAP_USD,
                         worst_case_cap_usd: float = DEFAULT_WORST_CASE_CAP_USD,
                         max_requests: int | None = None) -> tuple[LLMClient, SpendLedger]:
    """A client wired to the offline fake: deterministic choices, optional injected 503/429s."""
    choice_trials = {t.prompt_sha256: t.valid_ids for t in trials if t.valid_ids}
    responder = ChoiceResponder(choice_trials, seed=seed)
    number_prompts = {t.prompt_sha256 for t in trials if t.answer_type == "number"}
    rng = random.Random(seed)
    lock = threading.Lock()

    def flaky(request):
        with lock:
            roll = rng.random()
        if roll < fail_rate:
            if request.provider == "gemini":
                return gemini_error(503, "The model is overloaded. Please try again later.", status_text="UNAVAILABLE")
            return tinker_error(429, "rate limited (dry run)", retry_after_s=0.01)
        if request.prompt_sha256 in number_prompts:
            return "6"
        return responder(request)

    fake = FakeProvider(responder=flaky)
    ledger = SpendLedger(out_dir / "spend_ledger.json", spend_cap_usd, worst_case_cap_usd=worst_case_cap_usd)
    fast = retry or RetryPolicy(base_delay_s=0.01, max_delay_s=0.05, circuit_cooldown_s=1.0, long_cooldown_s=1.0)
    client = LLMClient(retry=fast, limits=dict(limits or {}), ledger=ledger, transport=fake.transport(),
                       api_keys={"gemini": "dry-run-key", "tinker": "dry-run-key"}, load_dotenv=False,
                       max_requests=max_requests, pace=False, quota_log=out_dir / "raw" / "quota_events.jsonl",
                       daily_reset=lambda: 1.0)
    return client, ledger


def _check_buckets(chains: Sequence[Sequence[str]], *, bucket: str | None, fallback_bucket: str | None,
                   dry_run: bool) -> None:
    for chain in chains:
        for position, model in enumerate(chain):
            rates = rates_for(resolve_route(model))
            if rates is None:
                raise ValueError(f"no price for {model}: every Tinker model must be in providers.TINKER_RATES")
            if rates.is_free or dry_run:
                continue
            needed = (fallback_bucket or bucket) if position > 0 else bucket
            if not needed:
                flag = "--fallback-bucket" if position > 0 else "--bucket"
                raise ValueError(f"{model} is paid: give {flag} (spend bucket, plan §7)")


def run_batch(
    *,
    trials_path: str | os.PathLike[str],
    models: Sequence[str],
    run_name: str,
    samples: int = 1,
    settings: GenerationSettings | None = None,
    out_dir: str | os.PathLike[str] | None = None,
    client: LLMClient | None = None,
    ledger: SpendLedger | None = None,
    malformed_retries: int = 1,
    retry_failed: bool = True,
    retry_all_failed: bool = False,
    limit_trials: int | None = None,
    label: str | None = None,
    dry_run: bool = False,
    parallel_models: bool = True,
    progress: bool = True,
    argv: list[str] | None = None,
    stop_event: threading.Event | None = None,
    bucket: str | None = None,
    fallback_bucket: str | None = "D",
    study: str | None = None,
    stage: str | None = None,
    pin: str = "call",
    unit_field: str = "matched_set_id",
    order: str = "as-is",
    shuffle_seed: int = 0,
    on_daily_quota: str = "wait",
    max_daily_pauses: int = 2,
    layout: str = "flat",
    samples_for: Mapping[str, int] | None = None,
    settings_overrides: Mapping[str, Mapping[str, Any]] | None = None,
    sweeps: int = 1,
) -> list[RunOutcome]:
    """Run every model spec in ``models`` (``A>B`` = fallback chain) over the trials."""
    for name, value, allowed in (("pin", pin, PIN_MODES), ("order", order, ORDERS), ("layout", layout, LAYOUTS),
                                 ("on_daily_quota", on_daily_quota, DAILY_QUOTA_MODES)):
        if value not in allowed:
            raise ValueError(f"{name} must be one of {allowed}")
    validate_run_name(run_name, layout)
    trials_path = Path(trials_path)
    trials = load_trials(trials_path, limit=limit_trials)
    chains = [parse_model_spec(spec) for spec in models]
    if not chains:
        raise ValueError("no models given")
    slugs = [model_slug(chain) for chain in chains]
    if len(set(slugs)) != len(slugs):
        raise ValueError(f"two model specs share a primary model: {slugs}")
    _check_buckets(chains, bucket=bucket, fallback_bucket=fallback_bucket, dry_run=dry_run)
    out = Path(out_dir) if out_dir else (DRY_RUN_OUT_DIR if dry_run else DEFAULT_OUT_DIR)
    owns_client = client is None
    if client is None:
        if dry_run:
            client, ledger = build_dry_run_client(trials, out_dir=out)
        else:
            ledger = ledger or SpendLedger(DEFAULT_LEDGER_PATH, DEFAULT_CAP_USD)
            client = LLMClient(ledger=ledger)
    stop = stop_event or threading.Event()
    settings = settings or GenerationSettings()
    separator = "/" if layout == "nested" else "__"
    runs = [
        _Run(
            config=RunConfig(run_name=f"{run_name}{separator}{slug}", chain=chain, settings=settings,
                             samples=resolve_samples(samples, samples_for, chain[0]),
                             malformed_retries=malformed_retries, retry_failed=retry_failed,
                             retry_all_failed=retry_all_failed, label=label, dry_run=dry_run,
                             settings_overrides=dict(settings_overrides or {}), bucket=bucket,
                             fallback_bucket=fallback_bucket, study=study, stage=stage, pin=pin,
                             unit_field=unit_field, order=order, shuffle_seed=shuffle_seed,
                             on_daily_quota=on_daily_quota, max_daily_pauses=max_daily_pauses, layout=layout,
                             sweeps=sweeps),
            trials=trials, client=client, trials_path=trials_path, out_dir=out, ledger=ledger,
            argv=argv, progress=progress, stop_event=stop,
        )
        for chain, slug in zip(chains, slugs)
    ]
    client.run_name = run_name if len(runs) > 1 else runs[0].config.run_name
    try:
        if parallel_models and len(runs) > 1:
            with cf.ThreadPoolExecutor(max_workers=len(runs), thread_name_prefix="model") as pool:
                futures = [pool.submit(run.run) for run in runs]
                try:
                    return [f.result() for f in futures]
                except KeyboardInterrupt:
                    stop.set()
                    raise
        return [run.run() for run in runs]
    finally:
        if owns_client:
            client.close()


def _limits_from_args(args: argparse.Namespace, chains: Sequence[Sequence[str]], dry_run: bool) -> dict[str, ModelLimits]:
    limits: dict[str, ModelLimits] = {}
    for chain in chains:
        for model in chain:
            base = default_limits_for(model)
            rpm = None if dry_run else base.rpm
            if args.rpm is not None:
                rpm = None if args.rpm <= 0 else args.rpm
            concurrency = args.concurrency or base.max_concurrency
            limits[model] = ModelLimits(rpm=rpm, max_concurrency=concurrency, burst=base.burst)
    return limits


def _sanitize_argv(argv: Sequence[str]) -> list[str]:
    """Store paths repo-relative so provenance carries no home directories."""
    return [relpath(arg) if arg.startswith(("/", "~")) else arg for arg in argv]


def _model_key(raw: str) -> str:
    """A per-model override key: 'gemini'/'tinker', a model slug, or a model route."""
    raw = raw.strip()
    if raw in ("gemini", "tinker") or ("/" not in raw and "_" in raw and not raw.startswith(("gemini-", "gemma-"))):
        return raw
    return resolve_route(raw).name


def _key_values(items: Sequence[str], flag: str, cast) -> dict[str, Any]:
    parsed: dict[str, Any] = {}
    for item in items:
        if "=" not in item:
            raise ValueError(f"{flag} expects MODEL=VALUE, got {item!r}")
        key, value = item.rsplit("=", 1)
        parsed[_model_key(key)] = cast(value.strip())
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m self_allies_everyone.harness.batch",
        description="Run a JSONL of trials through one or more models with checkpoint/resume.",
    )
    parser.add_argument("--trials", required=True, help="JSONL file, one trial per line")
    parser.add_argument("--model", action="append", default=[],
                        help="model spec, repeatable; 'A>B' is a fallback chain (e.g. gemini/gemini-3.1-flash-lite)")
    parser.add_argument("--models", choices=sorted(MODEL_PRESETS), help="add a preset model set")
    parser.add_argument("--run-name", required=True,
                        help="base name; each model writes <run-name>__<model> (flat) or <run-name>/<model>/ (nested)")
    parser.add_argument("--samples", type=int, default=1,
                        help="samples per trial unless the trial sets n_samples (D19: one sample per prompt)")
    parser.add_argument("--samples-for", action="append", default=[], metavar="MODEL=N",
                        help="per-model samples (MODEL: route, slug, 'gemini' or 'tinker'), e.g. tinker/Qwen/Qwen3.6-35B-A3B=3")
    parser.add_argument("--label", help="free-text label stored in provenance")
    parser.add_argument("--study", help="study tag stored in records and ledger entries (e.g. S1)")
    parser.add_argument("--stage", help="stage tag (e.g. pilot, confirmatory)")
    parser.add_argument("--bucket", help="spend bucket (plan §7) for paid primary models, e.g. B")
    parser.add_argument("--fallback-bucket", default="D", help="spend bucket for a paid model reached by fallback")
    parser.add_argument("--pin", choices=PIN_MODES, default="call",
                        help="where a fallback model may take over: per call, per unit, or for the whole run")
    parser.add_argument("--unit-field", default="matched_set_id", help="trial field that names the unit (--pin unit)")
    parser.add_argument("--order", choices=ORDERS, default="as-is",
                        help="work order per model; unit-shuffle keeps each unit's samples together")
    parser.add_argument("--shuffle-seed", type=int, default=0)
    parser.add_argument("--on-daily-quota", choices=DAILY_QUOTA_MODES, default="wait",
                        help="wait for the midnight-Pacific reset, or stop the run")
    parser.add_argument("--max-daily-pauses", type=int, default=2, help="daily-quota pauses allowed per sample")
    parser.add_argument("--layout", choices=LAYOUTS, default="flat")
    parser.add_argument("--sweeps", type=int, default=1, help="extra passes over transient failures")
    parser.add_argument("--temperature", type=float, default=1.0)
    parser.add_argument("--max-output-tokens", type=int, default=None,
                        help="default: Gemini 8192, Inkling 8192, Qwen3.6 4096 (reasoning counts)")
    parser.add_argument("--max-output-tokens-for", action="append", default=[], metavar="MODEL=N",
                        help="per-model output limit, e.g. tinker=4096")
    parser.add_argument("--thinking-level", default=None,
                        help="Gemini thinkingLevel / Tinker reasoning_effort; default: model default")
    parser.add_argument("--thinking-level-for", action="append", default=[], metavar="MODEL=LEVEL",
                        help="per-model reasoning setting, e.g. tinker/Qwen/Qwen3.6-35B-A3B=on")
    parser.add_argument("--thinking-budget", type=int, default=None, help="Gemini thinkingBudget (2.5-style)")
    parser.add_argument("--include-thoughts", action="store_true", help="Gemini: log thought summaries")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--malformed-retries", type=int, default=1)
    parser.add_argument("--no-retry-failed", action="store_true", help="do not retry transient failures on resume")
    parser.add_argument("--retry-all-failed", action="store_true", help="retry every failed sample on resume")
    parser.add_argument("--limit-trials", type=int, default=None, help="only the first N trials (smoke tests)")
    parser.add_argument("--rpm", type=float, default=None, help="override requests/minute for every model (0 = unpaced)")
    parser.add_argument("--concurrency", type=int, default=None, help="override in-flight cap for every model")
    parser.add_argument("--max-retries", type=int, default=20, help="per call (Appendix B.6: 20 retries or 20 min)")
    parser.add_argument("--timeout", type=float, default=180.0, help="per-request timeout, seconds")
    parser.add_argument("--fallback-after", type=int, default=3,
                        help="consecutive retryable failures before moving down a fallback chain")
    parser.add_argument("--max-requests", type=int, default=None, help="hard cap on HTTP requests this invocation")
    parser.add_argument("--spend-cap-usd", type=float, default=DEFAULT_CAP_USD)
    parser.add_argument("--worst-case-cap-usd", type=float, default=DEFAULT_WORST_CASE_CAP_USD)
    parser.add_argument("--ledger", default=None, help=f"spend ledger path (default {relpath(DEFAULT_LEDGER_PATH)})")
    parser.add_argument("--out-dir", default=None, help="default outputs/ (outputs/dry_run/ with --dry-run)")
    parser.add_argument("--sequential-models", action="store_true", help="run models one after another")
    parser.add_argument("--dry-run", action="store_true", help="offline fake provider: no network, no key, no spend")
    parser.add_argument("--fake-fail-rate", type=float, default=0.0, help="dry run: share of injected 503/429s")
    parser.add_argument("--quiet", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    specs = list(args.model)
    if args.models:
        specs.extend(MODEL_PRESETS[args.models])
    if not specs:
        parser.error("give at least one --model or --models")
    specs = list(dict.fromkeys(specs))
    try:
        chains = [parse_model_spec(spec) for spec in specs]
        samples_for = _key_values(args.samples_for, "--samples-for", int)
        overrides: dict[str, dict[str, Any]] = defaultdict(dict)
        for key, value in _key_values(args.max_output_tokens_for, "--max-output-tokens-for", int).items():
            overrides[key]["max_output_tokens"] = value
        for key, value in _key_values(args.thinking_level_for, "--thinking-level-for", str).items():
            overrides[key]["thinking_level"] = value
    except ValueError as exc:
        parser.error(str(exc))
    settings = GenerationSettings(
        temperature=args.temperature,
        max_output_tokens=args.max_output_tokens,
        thinking_level=args.thinking_level,
        thinking_budget=args.thinking_budget,
        include_thoughts=args.include_thoughts,
        seed=args.seed,
    )
    out_dir = Path(args.out_dir) if args.out_dir else (DRY_RUN_OUT_DIR if args.dry_run else DEFAULT_OUT_DIR)
    limits = _limits_from_args(args, chains, args.dry_run)
    if args.dry_run:
        trials = load_trials(args.trials, limit=args.limit_trials)
        retry = RetryPolicy(max_retries=args.max_retries, base_delay_s=0.01, max_delay_s=0.05,
                            fallback_after=args.fallback_after, circuit_cooldown_s=1.0, long_cooldown_s=1.0)
        client, ledger = build_dry_run_client(trials, out_dir=out_dir, fail_rate=args.fake_fail_rate, retry=retry,
                                              limits=limits, spend_cap_usd=args.spend_cap_usd,
                                              worst_case_cap_usd=args.worst_case_cap_usd,
                                              max_requests=args.max_requests)
    else:
        ledger = SpendLedger(Path(args.ledger) if args.ledger else DEFAULT_LEDGER_PATH, args.spend_cap_usd,
                             worst_case_cap_usd=args.worst_case_cap_usd)
        retry = RetryPolicy(max_retries=args.max_retries, timeout_s=args.timeout, fallback_after=args.fallback_after)
        client = LLMClient(retry=retry, limits=limits, ledger=ledger, max_requests=args.max_requests)
    try:
        outcomes = run_batch(
            trials_path=args.trials, models=specs, run_name=args.run_name, samples=args.samples, settings=settings,
            out_dir=out_dir, client=client, ledger=ledger, malformed_retries=args.malformed_retries,
            retry_failed=not args.no_retry_failed, retry_all_failed=args.retry_all_failed,
            limit_trials=args.limit_trials, label=args.label, dry_run=args.dry_run,
            parallel_models=not args.sequential_models, progress=not args.quiet,
            argv=_sanitize_argv(sys.argv[1:] if argv is None else argv),
            bucket=args.bucket, fallback_bucket=args.fallback_bucket, study=args.study, stage=args.stage,
            pin=args.pin, unit_field=args.unit_field, order=args.order, shuffle_seed=args.shuffle_seed,
            on_daily_quota=args.on_daily_quota, max_daily_pauses=args.max_daily_pauses, layout=args.layout,
            samples_for=samples_for, settings_overrides=dict(overrides), sweeps=args.sweeps,
        )
    except KeyboardInterrupt:
        print("interrupted; re-run the same command to resume", file=sys.stderr)
        return 130
    except (TrialError, ResumeConflict, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()
    print(json.dumps([o.to_dict() for o in outcomes], indent=2))
    statuses = {o.status for o in outcomes}
    if "interrupted" in statuses:
        return 130
    if "aborted" in statuses:
        return 3
    if "incomplete" in statuses:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
