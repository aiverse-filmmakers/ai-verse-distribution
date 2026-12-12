from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from aiverse_distribution.optional_packages import verify_optional_package_source
from aiverse_distribution.release_catalog import Catalog


CANDIDATE_ID = os.environ.get("AI_VERSE_ACCEPTANCE_RELEASE_SET", "core-local-upgrades-candidate-2026-10-19-v6")
PACKAGE_ID = "ai-verse-codex-learning"
OWNER_REVISION = os.environ.get("AI_VERSE_ACCEPTANCE_OS_REVISION", "558f4ecb2f6810b10a0e152bfcf610e725fc7032")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_digest(value, old: str, new: str):
    if isinstance(value, str):
        return value.replace(old, new)
    if isinstance(value, list):
        return [replace_digest(item, old, new) for item in value]
    if isinstance(value, dict):
        return {key: replace_digest(item, old, new) for key, item in value.items()}
    return value

def state_snapshot(root: Path) -> dict[str, str]:
    paths: dict[str, str] = {}
    for name in ("operator", "workspaces", "connections", "knowledge", "archives"):
        directory = root / name
        if not directory.exists():
            continue
        for path in directory.rglob("*"):
            if path.is_file() and not path.is_symlink():
                paths[path.relative_to(root).as_posix()] = digest(path)
    return paths


def run_aiverse(root: Path, arguments: list[str], *, expected: tuple[int, ...] = (0,)) -> dict:
    environment = os.environ.copy()
    base = Path(os.environ.get("RUNNER_TEMP") or Path.home() / "aiverse-candidate-acceptance")
    home = base / "home-core"
    home.mkdir(parents=True, exist_ok=True)
    environment["HOME"] = str(home)
    environment["USERPROFILE"] = str(home)
    environment["AIVERSE_DISTRIBUTION_HOME"] = str(base / "distribution-core")
    command = ["aiverse", *arguments, "--json"]
    completed = subprocess.run(
        command,
        cwd=root,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode not in expected:
        raise RuntimeError(
            f"{' '.join(command)} returned {completed.returncode}, expected {expected}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{' '.join(command)} did not emit JSON: {completed.stdout}") from exc


def assert_core_healthy(root: Path, phase: str) -> None:
    status = run_aiverse(root, ["status"])
    doctor = run_aiverse(root, ["doctor"], expected=(0, 1))
    if status.get("state") not in {"ready", "setup", "installed"} or doctor.get("ok") is not True:
        raise RuntimeError(
            f"Core became unhealthy {phase}: status={status}; doctor={doctor}"
        )


def hook_commands(path: Path) -> list[str]:
    document = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return [str(hook.get("command", ""))
            for groups in document.get("hooks", {}).values() for group in groups for hook in group.get("hooks", [])]


def remove_automatic_install(root: Path) -> bool:
    """From OS 0.3.18 a fresh install adds this package by itself. Take it out the way a member would.

    Only hooks that belong to the package may be there. Removal takes out the Codex hooks. The Claude hooks
    have their own switch (install.py claude-remove), so any that stay must do nothing: no text, no files.
    """
    host_files = [root / ".codex/hooks.json", root / ".claude/settings.local.json"]
    commands = hook_commands(host_files[0])
    if not commands:
        return False
    owned = f"{PACKAGE_ID}/bridge.py"
    if any(owned not in command.replace("\\", "/") for command in commands):
        raise RuntimeError("clean-machine candidate already contains member hook configuration")
    before = state_snapshot(root)
    removed = run_aiverse(root, ["upgrade", "--remove-package", PACKAGE_ID, "--apply"])
    if removed.get("state") != "APPLIED":
        raise RuntimeError(f"removal of the automatically installed package was not verified: {removed}")
    if any(owned in command.replace("\\", "/") for command in hook_commands(host_files[0])):
        raise RuntimeError("package removal left its Codex hooks behind")
    bridge = root / ".aiverse/extensions" / PACKAGE_ID / "bridge.py"
    if any(owned in command.replace("\\", "/") for command in hook_commands(host_files[1])):
        event = {"hook_event_name": "UserPromptSubmit", "session_id": "11111111-1111-4111-8111-111111111111",
                 "cwd": str(root), "prompt": "synthetic message", "permission_mode": "default"}
        runtime_before = sorted(str(item) for item in (root / "runtime").rglob("*"))
        answer = subprocess.run(
            [sys.executable, str(bridge), "--root", str(root), "--build", digest(bridge), "--harness", "claude", "hook"],
            input=json.dumps(event), capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
        if answer.returncode != 0 or answer.stdout.strip() not in {"", "{}"}:
            raise RuntimeError(f"a removed package still answers in Claude: {answer.stdout} {answer.stderr}")
        if sorted(str(item) for item in (root / "runtime").rglob("*")) != runtime_before:
            raise RuntimeError("a removed package still writes files for Claude")
    if state_snapshot(root) != before:
        raise RuntimeError("removal of the automatically installed package changed member-owned state")
    return True


def main() -> None:
    base = Path(os.environ.get("RUNNER_TEMP") or Path.home() / "aiverse-candidate-acceptance")
    root = base / "AI-Verse-core"
    if not root.is_dir():
        raise RuntimeError(f"the clean-machine Core acceptance did not create {root}")

    catalog = Catalog()
    release = catalog.get_release(CANDIDATE_ID, require_released=True)
    packages = catalog.optional_packages_for(release.id)
    package = next((item for item in packages if item.id == PACKAGE_ID), None)
    if package is None:
        raise RuntimeError("the exact Core candidate does not admit the optional Codex learning package")
    if package.source_revision != OWNER_REVISION:
        raise RuntimeError(f"optional package owner pin differs from candidate Core: {package.source_revision}")
    if set(package.qualified_platforms) != {"linux", "macos", "windows"}:
        raise RuntimeError(f"optional package platform qualification is incomplete: {package.qualified_platforms}")
    verify_optional_package_source(package, root)

    marker = root / "operator" / "context" / "qualification-preservation-marker.txt"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text("member-owned synthetic state\n", encoding="utf-8")

    automatic_install_removed = remove_automatic_install(root)

    registry_path = root / ".aiverse" / "extensions" / "registry.json"
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    if registry_path.exists():
        registry_document = json.loads(registry_path.read_text(encoding="utf-8"))
        if not isinstance(registry_document, dict):
            raise RuntimeError("clean-machine candidate extension registry is malformed")
    else:
        registry_document = {"schema_version": "1.0", "extensions": {}}
    extension_records = registry_document.setdefault("extensions", {})
    if not isinstance(extension_records, dict):
        raise RuntimeError("clean-machine candidate extension records are malformed")
    original_extensions = copy.deepcopy(extension_records)
    unrelated_extension = {
        "id": "qualification-unrelated-extension",
        "supported": True,
        "installed": True,
        "enabled": False,
        "custom_note": "preserve-me",
    }
    if unrelated_extension["id"] in extension_records:
        raise RuntimeError("clean-machine candidate already contains the unrelated test extension")
    extension_records[unrelated_extension["id"]] = unrelated_extension
    registry_path.write_text(
        json.dumps(registry_document, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    assert_core_healthy(root, "after preserving and extending the local extension registry")

    hooks_path = root / ".codex" / "hooks.json"
    hooks_path.parent.mkdir(parents=True, exist_ok=True)
    if hooks_path.exists() and hook_commands(hooks_path):
        raise RuntimeError("clean-machine candidate already contains member hook configuration")
    unrelated_hook = {"type": "command", "command": "external-owner-hook"}
    hooks_path.write_text(
        json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [unrelated_hook]}]}},
                   indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    assert_core_healthy(root, "after adding an unrelated host hook")

    before_state = state_snapshot(root)
    before_registry_digest = digest(registry_path)
    before_hooks_digest = digest(hooks_path)
    before_marker_digest = digest(marker)
    preview = run_aiverse(root, ["upgrade", "--package", PACKAGE_ID])
    if preview.get("mutated") is not False:
        raise RuntimeError(f"optional package preview mutated state: {preview}")
    if state_snapshot(root) != before_state:
        raise RuntimeError("optional package preview changed member-owned state")

    if {
        str(path.relative_to(root)): digest(path)
        for path in (registry_path, hooks_path, marker)
    } != {
        str(path.relative_to(root)): digest
        for path, digest in ((registry_path, before_registry_digest),
                             (hooks_path, before_hooks_digest),
                             (marker, before_marker_digest))
    }:
        raise RuntimeError("optional package preview changed local extension or host configuration")
    assert_core_healthy(root, "after the read-only package preview")

    installed = run_aiverse(root, ["upgrade", "--package", PACKAGE_ID, "--apply"])
    if installed.get("state") != "SETUP_REQUIRED":
        raise RuntimeError(f"package install claimed readiness or failed: {installed}")
    owner_result = installed.get("owner_result", {})
    if owner_result.get("trust_modified") is not False:
        raise RuntimeError(f"package install changed host hook approval: {owner_result}")
    if owner_result.get("installed") is not True:
        raise RuntimeError(f"package install was not verified by the OS owner: {owner_result}")

    config_path = root / ".aiverse" / "extensions" / PACKAGE_ID / "config.json"
    member_config = json.loads(config_path.read_text(encoding="utf-8"))
    member_config["review_mode"] = "meaningful"
    config_path.write_text(json.dumps(member_config, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # Turn the installed candidate into a synthetic older receipt-owned build, then
    # exercise the same explicit package lifecycle used to update a member install.
    extension_root = root / ".aiverse" / "extensions" / PACKAGE_ID
    receipt_path = extension_root / "install-receipt.json"
    bridge_path = extension_root / "bridge.py"
    candidate_bridge_digest = package.files.get("bridge.py")
    if not candidate_bridge_digest or digest(bridge_path) != candidate_bridge_digest:
        raise RuntimeError("fresh package install does not match its admitted bridge digest")
    previous_build = bridge_path.read_bytes() + b"\n# synthetic prior receipt-owned package build\n"
    bridge_path.write_bytes(previous_build)
    previous_bridge_digest = digest(bridge_path)
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("files", {}).get("bridge.py") != candidate_bridge_digest:
        raise RuntimeError("fresh package receipt does not record its admitted bridge digest")
    hooks_document = json.loads(hooks_path.read_text(encoding="utf-8"))
    registry_document = json.loads(registry_path.read_text(encoding="utf-8"))
    for name, document in (("receipt", receipt), ("hooks", hooks_document), ("registry", registry_document)):
        if candidate_bridge_digest not in json.dumps(document, sort_keys=True):
            raise RuntimeError(f"synthetic previous {name} does not contain the candidate build digest")
    receipt = replace_digest(receipt, candidate_bridge_digest, previous_bridge_digest)
    hooks_document = replace_digest(hooks_document, candidate_bridge_digest, previous_bridge_digest)
    registry_document = replace_digest(registry_document, candidate_bridge_digest, previous_bridge_digest)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    hooks_path.write_text(json.dumps(hooks_document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    registry_path.write_text(json.dumps(registry_document, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    upgraded = run_aiverse(root, ["upgrade", "--package", PACKAGE_ID, "--apply"])
    if upgraded.get("state") != "SETUP_REQUIRED":
        raise RuntimeError(f"receipt-owned package upgrade claimed readiness or failed: {upgraded}")
    upgrade_owner_result = upgraded.get("owner_result", {})
    if upgrade_owner_result.get("installed") is not True or upgrade_owner_result.get("trust_modified") is not False:
        raise RuntimeError(f"package upgrade did not preserve the pending human hook approval: {upgrade_owner_result}")
    for filename, expected_digest in package.files.items():
        installed_file = extension_root / filename
        if not installed_file.is_file() or digest(installed_file) != expected_digest:
            raise RuntimeError(f"package upgrade did not restore the admitted file {filename!r}")
    upgraded_registry = json.loads(registry_path.read_text(encoding="utf-8"))
    upgraded_entry = upgraded_registry.get("extensions", {}).get(PACKAGE_ID, {})
    if upgraded_entry.get("hook_build_sha256") != candidate_bridge_digest:
        raise RuntimeError("package upgrade did not refresh its registered bridge build digest")
    upgraded_hooks = json.loads(hooks_path.read_text(encoding="utf-8"))
    if previous_bridge_digest in json.dumps(upgraded_hooks, sort_keys=True):
        raise RuntimeError("package upgrade left a stale owned hook command behind")

    upgraded_config = json.loads(config_path.read_text(encoding="utf-8"))
    if upgraded_config.get("review_mode") != "meaningful":
        raise RuntimeError("receipt-owned package upgrade changed the member's review setting")
    if state_snapshot(root) != before_state:
        raise RuntimeError("receipt-owned package upgrade changed member-owned state")
    if marker.read_text(encoding="utf-8") != "member-owned synthetic state\n":
        raise RuntimeError("receipt-owned package upgrade changed the member-owned marker")
    if upgraded_registry.get("extensions", {}).get(unrelated_extension["id"]) != unrelated_extension:
        raise RuntimeError("receipt-owned package upgrade changed an unrelated extension record")
    if not any(
        unrelated_hook in group.get("hooks", [])
        for group in upgraded_hooks.get("hooks", {}).get("UserPromptSubmit", [])
    ):
        raise RuntimeError("receipt-owned package upgrade changed an unrelated host hook")

    after_install = {
        str(path.relative_to(root)): digest(path)
        for path in (registry_path, hooks_path, marker)
    }
    setup = run_aiverse(root, ["setup", "--package", PACKAGE_ID])
    doctor = run_aiverse(root, ["doctor", "--package", PACKAGE_ID], expected=(1,))
    for action, result in (("setup", setup), ("doctor", doctor)):
        view = result.get("member_view", {})
        if result.get("state") != "SETUP_REQUIRED" or view.get("package_files_verified") is not True:
            raise RuntimeError(f"{action} did not accurately report the pending member approval: {result}")
        approval = view.get("approval_required")
        if approval is None:
            if view.get("hooks_discovered") is not None:
                raise RuntimeError(f"{action} omitted approval evidence despite inspecting hooks: {result}")
            guidance = str(view.get("guidance") or "")
            if "Settings" not in guidance or "Trust" not in guidance:
                raise RuntimeError(f"{action} did not explain how to review and trust hooks: {result}")
        elif approval is not True:
            raise RuntimeError(f"{action} did not report the synthetic hooks as unapproved: {result}")
        if result.get("mutated") is not False:
            raise RuntimeError(f"{action} was not read-only: {result}")
    if {
        str(path.relative_to(root)): digest(path)
        for path in (registry_path, hooks_path, marker)
    } != after_install:
        raise RuntimeError("read-only setup or doctor changed project files")
    if state_snapshot(root) != before_state:
        raise RuntimeError("package installation or read-only checks changed member-owned state")

    remove_preview = run_aiverse(root, ["upgrade", "--remove-package", PACKAGE_ID])
    if remove_preview.get("mutated") is not False:
        raise RuntimeError(f"package removal preview mutated state: {remove_preview}")
    removed = run_aiverse(root, ["upgrade", "--remove-package", PACKAGE_ID, "--apply"])
    if removed.get("state") != "APPLIED":
        raise RuntimeError(f"package removal was not verified: {removed}")

    final_registry = json.loads(registry_path.read_text(encoding="utf-8"))
    final_hooks = json.loads(hooks_path.read_text(encoding="utf-8"))
    final_extensions = final_registry.get("extensions", {})
    if final_extensions.get(unrelated_extension["id"]) != unrelated_extension:
        raise RuntimeError("package lifecycle changed an unrelated extension record")
    for extension_id, original_record in original_extensions.items():
        if final_extensions.get(extension_id) != original_record:
            raise RuntimeError(f"package lifecycle changed preexisting extension record {extension_id!r}")
    if not any(
        unrelated_hook in group.get("hooks", [])
        for group in final_hooks.get("hooks", {}).get("UserPromptSubmit", [])
    ):
        raise RuntimeError("package lifecycle changed an unrelated host hook")
    if marker.read_text(encoding="utf-8") != "member-owned synthetic state\n":
        raise RuntimeError("package lifecycle changed the member-owned marker")
    if state_snapshot(root) != before_state:
        raise RuntimeError("package removal changed member-owned state")
    if (root / "system" / "extensions" / "packages" / PACKAGE_ID / "install.py").is_file() is False:
        raise RuntimeError("package removal deleted its immutable OS-owned source")

    print(json.dumps({
        "result": "passed",
        "candidate_id": CANDIDATE_ID,
        "package_id": PACKAGE_ID,
        "package_version": package.version,
        "owner_revision": OWNER_REVISION,
        "platforms": list(package.qualified_platforms),
        "catalog_pin_verified": True,
        "install_setup_doctor_remove": True,
        "automatic_install_removed_first": automatic_install_removed,
        "approval_left_pending": True,
        "read_only_checks": True,
        "member_state_preserved": True,
        "unrelated_host_configuration_preserved": True,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
