"""Test execution helpers for code-analysis tasks."""

from pathlib import Path
from typing import Any

from experiments.protocol.errors import (
    InfrastructureError,
    ToolError,
    portable_detail,
    tool_error_string,
    without_local_paths,
)
from experiments.protocol.sandbox import run_pytest_in_sandbox
from experiments.protocol.paths import (
    _task_tmp_dir,
    _repo_root,
    _resolve_test_file,
)
from experiments.protocol.state import _log_event, agent_state


# Keep absolute commands in event logs only; agents receive the scrubbed transcript.
_LOG_ONLY_FIELDS = ("command",)


def _symbolic_sandbox_command(command: tuple[str, ...]) -> str:
    """Retain auditable flags without persisting host paths or random names."""

    scrubbed: list[str] = ["docker"]
    replace_next_name = False
    for argument in command[1:]:
        if replace_next_name:
            scrubbed.append("<ephemeral-container>")
            replace_next_name = False
            continue
        if argument == "--name":
            scrubbed.append(argument)
            replace_next_name = True
            continue
        if argument.startswith("type=bind,"):
            if "target=/work/target.py" in argument:
                scrubbed.append(
                    "type=bind,source=<task-target>,target=/work/target.py,readonly"
                )
            elif "target=/work/test_agent.py" in argument:
                scrubbed.append(
                    "type=bind,source=<agent-test>,target=/work/test_agent.py,readonly"
                )
            else:
                scrubbed.append("type=bind,source=<redacted>,target=<redacted>,readonly")
            continue
        scrubbed.append(argument)
    return " ".join(scrubbed)


def _agent_visible_result(
    result: dict[str, Any], slot: dict[str, Any], repo_root: Any
) -> dict[str, Any]:
    """Prepare agent-visible test output, removing command metadata and local paths.

    Replace task-directory paths before generic paths to hide internal task IDs.
    """
    visible = {
        key: value for key, value in result.items() if key not in _LOG_ONLY_FIELDS
    }
    output = str(visible.get("toolchain_output", ""))
    if output:
        root = Path(str(repo_root)).resolve() if repo_root else None
        tmp_dir = str(slot.get("task_tmp_dir", "") or "")
        if tmp_dir:
            absolute = Path(tmp_dir).resolve()
            output = portable_detail(output, absolute)
            if root is not None and absolute.is_relative_to(root):
                output = portable_detail(output, absolute.relative_to(root))
        output = portable_detail(output, repo_root)
        output = without_local_paths(output)
        visible["toolchain_output"] = output
    return visible


def _run_python_tests(
    state: dict[str, Any], slot: dict[str, Any], path: Path
) -> dict[str, Any]:
    _repo_root(state)
    _task_tmp_dir(slot)
    completed = run_pytest_in_sandbox(
        target_path=Path(slot["target_code_path"]).resolve(),
        test_path=path,
    )
    return {
        "success": True,
        "command": _symbolic_sandbox_command(completed.command),
        "toolchain_output": completed.stdout,
    }


def _reject_vacuous_test(slot: dict[str, Any], path: Path) -> None:
    """Reject a test file that does not reference the target function."""
    function_name = str(slot.get("function_name", ""))
    if not function_name:
        return
    source = path.read_text(encoding="utf-8", errors="replace")
    if function_name not in source:
        raise ToolError(
            "TestRunError",
            f"test file {path.name} never references {function_name}, "
            "so it cannot exercise the target code",
        )


def _log_run_tests_event(
    state: dict[str, Any],
    slot: dict[str, Any],
    actor: str,
    tool_name: str,
    result: dict[str, Any],
) -> None:
    """Record a test invocation with a host-path-free command for analysis."""
    _log_event(
        state,
        {
            "actor": actor,
            "tool": tool_name,
            "success": result["success"],
            "command": result.get("command"),
            **({"error": result["error"]} if not result["success"] else {}),
        },
    )


def _run_tests(
    state: dict[str, Any], actor: str, test_file: str, tool_name: str = "run_tests"
) -> dict[str, Any]:
    slot = agent_state(state, actor)
    try:
        path = _resolve_test_file(slot, test_file)
        if not path.exists():
            raise ToolError("TestRunError", f"test file does not exist: {path.name}")
        _reject_vacuous_test(slot, path)
        result = _run_python_tests(state, slot, path)
    except InfrastructureError:
        raise
    except Exception as exc:
        result = {
            "success": False,
            "error": tool_error_string(
                exc,
                fallback_kind="TestRunError",
                repo_root=state.get("repo_root", ""),
            ),
        }
    # Log the full result before removing command metadata from agent-visible output.
    _log_run_tests_event(state, slot, actor, tool_name, result)
    return _agent_visible_result(result, slot, state.get("repo_root", ""))
