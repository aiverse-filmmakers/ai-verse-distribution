from __future__ import annotations

import hashlib
import json
from datetime import datetime
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from aiverse_distribution.project_layout import ProjectLayout
from aiverse_distribution.project_install import configure_project_git
from aiverse_distribution.preservation import (
    require_member_state_preserved,
    snapshot_member_state,
)
from aiverse_distribution.release_catalog import Catalog

import profile_acceptance as profile


CURRENT_RELEASE = os.environ.get("AI_VERSE_ACCEPTANCE_PREVIOUS_RELEASE", "core-first-run-rc1-2026-10-12")
CANDIDATE_ID = os.environ.get("AI_VERSE_ACCEPTANCE_RELEASE_SET", "core-local-upgrades-candidate-2026-10-19-v6")
TEST_EVIDENCE_REF = "temporary-clean-machine-update-fixture"


def existing_personal_skill_path(project: Path, isolated_home: Path) -> Path:
    """Seed an existing method in the prior installation's actual bound library."""
    config = project / ".aiverse/capability-providers.json"
    if config.is_file():
        configuration = json.loads(config.read_text(encoding="utf-8"))
        return Path(configuration["local_skills_root"]) / "acceptance-legacy/SKILL.md"
    return isolated_home / ".aiverse/local-skills/acceptance-legacy/SKILL.md"


def _local_source_fixture(project: Path) -> dict:
    """Synthetic equivalent of the pioneering member's fourteen tracked edits."""
    target = json.loads(os.environ["AI_VERSE_ACCEPTANCE_EXPECTED_REFS"])["ai-verse-os"]
    profile.run_process(["git", "-C", str(project), "fetch", "origin", target])
    def released(name):
        return subprocess.check_output(["git", "-C", str(project), "show", f"{target}:{name}"])
    same = [
        "scripts/capability-resolver-core.mjs", "scripts/purpose-context-core.mjs",
        "scripts/purpose-context-profile.mjs", "scripts/purpose-context.mjs",
        "scripts/test-capability-resolver-core.mjs", "scripts/test-purpose-context-rich-domains.mjs",
        "scripts/test-purpose-context-semantic-acceptance.mjs", "skills/registry.yaml",
        "system/architecture/capability-resolution.md", "system/contracts/capability-provider-v1/README.md",
    ]
    for name in same:
        (project / name).write_bytes(released(name))
    (project / "AGENTS.md").write_bytes(released("AGENTS.md").replace(b"installed OS version", b"installed AI-Verse OS version"))
    ignore = project / ".gitignore"
    ignore.write_bytes(ignore.read_bytes() + b"\n.aiverse/brain-purpose.json\noperator/brain/\n")
    addition = b"\n## Local engineering references\n\n[Member document](member-reference.md)\n"
    knowledge = project / "knowledge/README.md"
    original = knowledge.read_bytes()
    knowledge.write_bytes(original + addition)
    (project / "knowledge/member-reference.md").write_text("member-owned reference\n")
    document = project / "system/architecture/purpose-context.md"
    document.write_bytes(released("system/architecture/purpose-context.md") + b"\nHistorical local development note; superseded by release.\n")
    for name in [
        ".agents/skills/version/SKILL.md", ".claude/skills/version/SKILL.md",
        "scripts/brain-purpose-reader.mjs", "scripts/data-purpose-reader.mjs", "scripts/os-version.mjs",
        "scripts/test-brain-purpose-reader.mjs", "scripts/test-os-version.mjs",
        "scripts/test-purpose-context-cli-data.mjs", "system/capabilities/version/SKILL.md",
    ]:
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(released(name))
    changed = profile.run_process(["git", "-C", str(project), "diff", "--name-only"]).stdout.splitlines()
    if len(changed) != 14:
        raise RuntimeError(f"source fixture must reproduce exactly fourteen tracked edits: {changed}")
    return {"original_index": original, "addition": addition}


def _run_project(layout: ProjectLayout, *arguments: str, expect: int = 0) -> dict:
    python = layout.stack / "tools" / "distribution-venv" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    launcher = layout.stack / "run.py"
    completed = subprocess.run(
        [str(python), str(launcher), *arguments, "--json"],
        cwd=layout.project,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode != expect:
        raise RuntimeError(
            f"project-bound aiverse {' '.join(arguments)} returned {completed.returncode}, expected {expect}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    try:
        return json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"project-bound aiverse emitted invalid JSON: {completed.stdout}") from exc


def _run_project_process(layout: ProjectLayout, *arguments: str) -> subprocess.CompletedProcess[str]:
    python = layout.stack / "tools" / "distribution-venv" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    launcher = layout.stack / "run.py"
    completed = subprocess.run(
        [str(python), str(launcher), "--exec", *arguments],
        cwd=layout.project,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode:
        raise RuntimeError(
            f"project-bound process {' '.join(arguments)} returned {completed.returncode}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def source_promotion_present(catalog, target_release: str) -> bool:
    """Current and historical promotions both retain real transition authority."""
    return any(item.get("id") == target_release for item in catalog.core_promotions.get("release_sets", []))


def _install_test_transition(layout: ProjectLayout) -> None:
    venv_python = layout.stack / "tools" / "distribution-venv" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    probe = subprocess.run(
        [str(venv_python), "-c", "import aiverse_distribution, pathlib; print(pathlib.Path(aiverse_distribution.__file__).parent)"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if probe.returncode:
        raise RuntimeError(f"could not locate the project-bound Distribution package: {probe.stderr}")
    package = Path(probe.stdout.strip()).resolve()
    if layout.stack.resolve() not in package.parents:
        raise RuntimeError("test admission must remain inside the disposable tool stack; clear inherited PYTHONPATH")
    promotions_path = package / "catalog" / "core_promotions.json"
    if promotions_path.exists():
        promotions = json.loads(promotions_path.read_text(encoding="utf-8"))
        if any(item.get("id") == CANDIDATE_ID for item in promotions.get("release_sets", [])):
            raise RuntimeError("temporary test admission must not shadow a current or historical promoted release")
    transitions_path = package / "catalog" / "core_update_transitions.json"
    payload = json.loads(transitions_path.read_text(encoding="utf-8"))
    # Synthetic admission exists only inside the disposable tool stack. Use the
    # production schema so the ordinary strict updater is exercised unchanged.
    # TEST_EVIDENCE_REF remains explicitly temporary and is never release evidence.
    updates = {
        CURRENT_RELEASE: {
            "status": "accepted",
            "kind": "whole-product-update-preservation",
            "qualification_ref": TEST_EVIDENCE_REF,
            "from": CURRENT_RELEASE,
            "to": CANDIDATE_ID,
        },
        CANDIDATE_ID: {
            "status": "accepted",
            "kind": "self-transition-noop",
            "qualification_ref": TEST_EVIDENCE_REF,
            "from": CANDIDATE_ID,
            "to": CANDIDATE_ID,
        },
    }
    payload["releases"][CANDIDATE_ID] = {
        "profile": "core",
        "update_from": [CURRENT_RELEASE, CANDIDATE_ID],
        "rollback_to": [CANDIDATE_ID],
        "state_rule": "owner-preserved",
        "rollback_rule": "software-only-owner-state-preserved",
        "preservation_evidence": {
            "updates": updates,
            "rollbacks": {
                CANDIDATE_ID: {
                    "status": "accepted",
                    "kind": "self-transition-noop",
                    "qualification_ref": TEST_EVIDENCE_REF,
                    "from": CANDIDATE_ID,
                    "to": CANDIDATE_ID,
                }
            },
        },
    }
    transitions_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _admit_registry_serialization(before_document, after_document, before_snapshot, after_snapshot,
                                  *, admitted_extensions=None, admitted_versions=None):
    if (not isinstance(before_document, dict) or before_document.get("schema_version") != "1.0"
            or not isinstance(before_document.get("extensions"), dict)):
        raise RuntimeError("Core update changed extension registration values or member metadata")
    expected = json.loads(json.dumps(before_document))
    for package_id, registration in (admitted_extensions or {}).items():
        if package_id not in expected["extensions"]:
            raise RuntimeError("Core update unexpectedly installed an absent helper")
        expected["extensions"][package_id] = registration
    # A part that ships a new version states it here. Only the exact version named for this release is accepted.
    for component_id, version in (admitted_versions or {}).items():
        if component_id not in expected["extensions"]:
            raise RuntimeError("Core update unexpectedly registered an absent part")
        expected["extensions"][component_id]["version"] = version
    if expected != after_document:
        raise RuntimeError("Core update changed extension registration values or member metadata")
    result = dict(before_snapshot)
    result["files"] = dict(before_snapshot["files"])
    name = ".aiverse/extensions/registry.json"
    if name not in before_snapshot["files"] or name not in after_snapshot["files"]:
        raise RuntimeError("extension registry missing before or after update")
    result["files"][name] = after_snapshot["files"][name]
    return result


def _admit_shipped_file_updates(before, after, shipped_before, shipped_after):
    """Admit a changed file only when both versions are the exact bytes the two OS releases ship.

    shipped_before and shipped_after take a path and return that release's bytes, or None.
    A file that the member edited or added never matches, so it must still stay exact.
    """
    expected = dict(before)
    for name, record in after.items():
        prior = before.get(name)
        if prior == record or not prior or prior.get("type") != "file" or record.get("type") != "file":
            continue
        old, new = shipped_before(name), shipped_after(name)
        if (old is not None and new is not None and hashlib.sha256(old).hexdigest() == prior["sha256"]
                and hashlib.sha256(new).hexdigest() == record["sha256"]):
            expected[name] = record
    return expected


def _shipped_bytes(project, revision):
    def read(name):
        found = subprocess.run(["git", "-C", str(project), "cat-file", "--filters", f"{revision}:{name}"],
                               capture_output=True, check=False)
        return found.stdout if found.returncode == 0 else None
    return read


def _verified_helper_refresh(project, package, update, prior_registration, prior_settings):
    """Admit exact release-owned helper changes, never member settings or files."""
    refreshed = update.get("package_refresh", {})
    if refreshed.get("problems"):
        raise RuntimeError("normal update did not refresh the existing optional helper")
    helper = project / ".aiverse/extensions" / package.id
    receipt = json.loads((helper / "install-receipt.json").read_text(encoding="utf-8"))
    if receipt.get("files") != package.files:
        raise RuntimeError("updated helper receipt does not match the exact release")
    for name, expected in package.files.items():
        path = helper / name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise RuntimeError("updated helper files do not match the exact release")
    settings = json.loads((helper / "config.json").read_text(encoding="utf-8"))
    runtime_keys = {"runtime_path", "skills_root", "skills_entrypoint"}
    if ({k: v for k, v in prior_settings.items() if k not in runtime_keys}
            != {k: v for k, v in settings.items() if k not in runtime_keys}):
        raise RuntimeError("helper refresh changed member recording or learning preferences")
    configuration = json.loads((project / ".aiverse/capability-providers.json").read_text(encoding="utf-8"))
    if Path(settings["skills_entrypoint"]).resolve() != Path(configuration["skills_entrypoint"]).resolve():
        raise RuntimeError("existing optional package did not converge to the current installation Skills owner")
    hooks = json.loads((project / ".codex/hooks.json").read_text(encoding="utf-8"))
    handlers = [h for groups in hooks["hooks"].values() for group in groups for h in group["hooks"]
                if f"{package.id}/bridge.py" in h.get("command", "").replace("\\", "/")]
    if len(handlers) != 6 or any("--build " + package.files["bridge.py"] not in h["command"] for h in handlers):
        raise RuntimeError("Codex definitions do not reference the updated helper build")
    if package.id not in refreshed.get("refreshed", []):
        # A historical transition can retain the exact same package and runtime.
        # The checks above still require current files and bindings without repair.
        return prior_registration
    return {**prior_registration, "id": package.id, "supported": True, "installed": True,
            "enabled": prior_settings.get("enabled", True), "version": package.version,
            "source": "ai-verse-codex-learning-package", "engine": f".aiverse/extensions/{package.id}/bridge.py",
            "instructions": f".aiverse/extensions/{package.id}/INSTRUCTIONS.md", "adapters": [".codex/hooks.json"],
            "hook_build_sha256": package.files["bridge.py"],
            "compatibility": {"os_schema_major": 2, "codex_hooks": "command-v1"}}


def _verified_skills_owner_metadata(before, after, prior_generation, active_generation):
    """Admit timestamp refreshes, not changed policy or member content."""
    for name, timestamp in (("integration.json", "updated_at"), ("setup.json", "setup_at")):
        old, new = dict(before[name]), dict(after[name])
        old_time = datetime.fromisoformat(old.pop(timestamp).replace("Z", "+00:00"))
        new_time = datetime.fromisoformat(new.pop(timestamp).replace("Z", "+00:00"))
        if old_time.tzinfo is None or new_time.tzinfo is None or new_time < old_time:
            raise RuntimeError("Skills owner reconciliation timestamp is invalid")
        if name == "setup.json":
            if old.pop("verified_generation_id") != prior_generation or new.pop("verified_generation_id") != active_generation:
                raise RuntimeError("Skills setup does not verify the exact retained/active generations")
            if any(new.get(key) is not False for key in ("authority_transfer", "authorization_granted", "permissions_granted")):
                raise RuntimeError("Skills setup expanded authority")
        if old != new:
            raise RuntimeError("Skills reconciliation changed policy, enablement or provider configuration")
    return (".aiverse/integration.json", ".aiverse/setup.json")


def _require_skills_generation_preserved(
    before: dict,
    after: dict,
    *,
    prior_generation_id: str,
    active_generation_id: str,
    admitted_new_metadata: tuple[str, ...] = (),
    admitted_reconciled_metadata: tuple[str, ...] = (),
) -> None:
    """Allow Core to activate a new immutable generation without losing the old one."""
    before_skills = before.get("local_skills") or {}
    after_skills = dict(after.get("local_skills") or {})
    allowed = {".aiverse/learning", ".aiverse/learning/member-library.json"}
    if not set(admitted_new_metadata).issubset(allowed):
        raise RuntimeError("unrecognized owner metadata preservation exception")
    for name in admitted_new_metadata:
        if name not in before_skills:
            after_skills.pop(name, None)
    if not set(admitted_reconciled_metadata).issubset({".aiverse/integration.json", ".aiverse/setup.json"}):
        raise RuntimeError("unrecognized reconciled owner metadata exception")
    for name in admitted_reconciled_metadata:
        if name not in before_skills or name not in after_skills:
            raise RuntimeError("reconciled owner metadata was not present before and after")
        after_skills[name] = before_skills[name]
    active_pointer = ".aiverse/active.json"
    if not prior_generation_id or not active_generation_id:
        raise RuntimeError("Skills preservation check is missing a generation id")
    prior_prefix = f".aiverse/generations/{prior_generation_id}"
    new_prefix = f".aiverse/generations/{active_generation_id}"
    if not any(
        path.startswith(prior_prefix + "/") and value.get("type") == "file"
        for path, value in before_skills.items()
    ):
        raise RuntimeError("pre-update Skills generation has no captured content")
    if active_generation_id == prior_generation_id:
        if before_skills != after_skills:
            raise RuntimeError("personal reusable Skills changed without a new generation")
        return
    if after_skills.get(new_prefix, {}).get("type") != "directory":
        raise RuntimeError("new active Skills generation is missing from the installed root")
    if after_skills.get(active_pointer, {}).get("type") != "file":
        raise RuntimeError("Skills active-generation pointer is missing after update")
    for path, fingerprint in before_skills.items():
        if path != active_pointer and after_skills.get(path) != fingerprint:
            raise RuntimeError(f"pre-existing Skills content changed or disappeared: {path}")
    for path in after_skills:
        if path in before_skills or path == active_pointer:
            continue
        if path != new_prefix and not path.startswith(new_prefix + "/"):
            raise RuntimeError(f"unexpected new content in Skills root: {path}")


def main() -> int:
    fixture_root = os.environ.get("AI_VERSE_ACCEPTANCE_FIXTURE_ROOT")
    base = Path(fixture_root) if fixture_root else Path(os.environ.get("RUNNER_TEMP") or tempfile.gettempdir()) / "aiverse-core-update-candidate"
    base.mkdir(parents=True, exist_ok=True)
    isolated_home = base / "home"
    isolated_home.mkdir(parents=True, exist_ok=True)
    os.environ["HOME"] = str(isolated_home)
    os.environ["USERPROFILE"] = str(isolated_home)
    os.environ["AIVERSE_DISTRIBUTION_HOME"] = str(base / "distribution")
    # Reuse the member launcher’s process-scoped Git settings for setup work;
    # this keeps Windows long-path support private to the disposable test.
    configure_project_git(os.environ)
    project = base / "member"
    layout = ProjectLayout.resolve(project)

    distribution_source = Path(__file__).resolve().parents[2]
    install = profile.run_cli(
        "project-init",
        "--project",
        str(project),
        "--distribution-source",
        str(distribution_source),
        "--release-set",
        CURRENT_RELEASE,
    )
    if install.get("release_set_id") != CURRENT_RELEASE:
        raise RuntimeError(f"could not bootstrap exact current Core source: {install}")
    current = json.loads((layout.distribution_home / "locks" / "current.json").read_text(encoding="utf-8"))
    os.chdir(project)
    os.environ["AI_VERSE_SKILLS_ROOT"] = str(layout.stack / "skills")
    profile.write_acceptance_workspace(project)
    skills_source = Path(current["components"]["ai-verse-skills"]["source"])
    skills_installer = skills_source / "installer" / "aiverse_skills.py"
    skills_install = profile.run_process(
        [
            sys.executable,
            str(skills_installer),
            "--root",
            os.environ["AI_VERSE_SKILLS_ROOT"],
            "install",
            "--profile",
            "universal",
            "--json",
        ]
    )
    skills_state = json.loads(skills_install.stdout)
    if skills_state.get("state") not in {"installed", "setup-required", "ready"}:
        raise RuntimeError(f"could not initialize representative member Skills state: {skills_state}")
    skills_pin = profile.run_process(
        [
            sys.executable,
            str(skills_installer),
            "--root",
            os.environ["AI_VERSE_SKILLS_ROOT"],
            "pin",
            "--package",
            "weekly-review-planning",
            "--json",
        ]
    )
    skills_pin_payload = json.loads(skills_pin.stdout)
    if skills_pin_payload.get("package_id") != "weekly-review-planning":
        raise RuntimeError(f"Skills pin did not resolve the requested immutable package: {skills_pin_payload}")
    skills_generation = skills_pin_payload.get("generation_id")
    if not skills_generation:
        raise RuntimeError("Skills pin did not return an immutable generation id")
    _run_project(layout, "setup", "--workspace", "alpha")

    optional_on_update = os.environ.get("AI_VERSE_ACCEPTANCE_OPTIONAL_ON_UPDATE") == "1"
    if optional_on_update:
        _run_project(layout, "upgrade", "--package", "ai-verse-codex-learning", "--apply")
        helper_settings_before = json.loads(
            (project / ".aiverse/extensions/ai-verse-codex-learning/config.json").read_text(encoding="utf-8"))
        (project / ".aiverse/extensions/ai-verse-codex-learning/member-preservation-marker.txt").write_text(
            "member-owned optional package file\n", encoding="utf-8")

    brain_marker = "core-update-candidate-brain-preservation"
    brain_before = profile.brain_onboarding_payload(
        _run_project(layout, "onboard", "--practice", brain_marker)
    )
    created_refs = set(brain_before.get("created_refs", []))
    if not created_refs:
        raise RuntimeError(f"Brain did not create acceptance state before update: {brain_before}")
    profile.prove_memory(project)
    profile.prove_data(project)
    (project / "custom-notes.md").write_text("member-owned update preservation marker\n", encoding="utf-8")

    legacy_skill = None
    if os.environ.get("AI_VERSE_ACCEPTANCE_SHARED_SKILLS") == "1":
        registry_path = project / ".aiverse/extensions/registry.json"
        registered = json.loads(registry_path.read_text(encoding="utf-8"))
        registered["extensions"]["ai-verse-brain"]["member_custom_note"] = {"preserve":"yes"}
        registered["extensions"]["member-extension"] = {
            "id":"member-extension", "supported":True, "installed":True, "enabled":False,
            "custom":{"preserve":"yes"}}
        registry_path.write_text(json.dumps(registered, sort_keys=True), encoding="utf-8")
        legacy_skill = existing_personal_skill_path(project, isolated_home)
        legacy_skill.parent.mkdir(parents=True)
        legacy_skill.write_text("---\nname: acceptance-portable-method\ndescription: Existing member procedure retained through update\n---\nUse explicit inputs and verify the result.\n", encoding="utf-8")
        legacy_original = legacy_skill.read_bytes()

    source_fixture = _local_source_fixture(project) if os.environ.get("AI_VERSE_ACCEPTANCE_LOCAL_SOURCE") == "1" else None
    before_status = _run_project(layout, "status", expect=1 if source_fixture else 0)
    expected_states = {"unhealthy"} if source_fixture else {"ready", "setup-required"}
    if before_status.get("state") not in expected_states:
        raise RuntimeError(f"current Core has an unexpected state before update: {before_status}")
    before = snapshot_member_state(
        project,
        local_skills_root=layout.stack / "skills",
        distribution_history_root=layout.distribution_home / "history",
    )

    extension_registry_before = json.loads((project / ".aiverse/extensions/registry.json").read_text(encoding="utf-8"))
    skills_metadata_before = {name: json.loads((layout.stack / "skills/.aiverse" / name).read_text(encoding="utf-8"))
                              for name in ("integration.json", "setup.json")}

    # This evidence overlay exists only in this disposable member's private venv.
    # It exercises the real updater without creating a production promotion or receipt.
    promotion_present_on_source = source_promotion_present(Catalog(), CANDIDATE_ID)
    if not promotion_present_on_source:
        _install_test_transition(layout)
    source_options = ["--local-source", "official"] if source_fixture else []
    update = _run_project(layout, "update", "--to", CANDIDATE_ID, "--apply", *source_options)
    if update.get("to") != CANDIDATE_ID:
        raise RuntimeError(f"project updater did not apply the exact candidate: {update}")

    status = _run_project(layout, "status")
    if status.get("state") != "ready" or status.get("release_set_id") != CANDIDATE_ID:
        raise RuntimeError(f"updated member is not ready on the exact candidate: {status}")
    expected_refs = json.loads(os.environ["AI_VERSE_ACCEPTANCE_EXPECTED_REFS"])
    actual_refs = {
        component_id: record.get("revision")
        for component_id, record in status.get("components", {}).items()
    }
    if actual_refs != expected_refs:
        raise RuntimeError(f"updated component refs differ from candidate pins: {actual_refs}")
    doctor = _run_project(layout, "doctor")
    if doctor.get("kind") != "doctor-overview" or doctor.get("ok") is not True:
        raise RuntimeError(f"updated member doctor did not pass: {doctor}")

    # Project launchers use the public whole-installation entrypoint. Its
    # component evidence is nested under doctor; retain the exact pin and
    # per-component checks rather than accepting only the overview's boolean.
    component_doctor = doctor.get("doctor")
    if not isinstance(component_doctor, dict) or component_doctor.get("ok") is not True:
        raise RuntimeError(f"updated member component doctor did not pass: {doctor}")

    status_components = status.get("components")
    doctor_components = component_doctor.get("components")
    expected_component_ids = set(expected_refs)
    if not isinstance(status_components, dict) or set(status_components) != expected_component_ids:
        raise RuntimeError(f"updated component status set differs from candidate pins: {status_components}")
    if not isinstance(doctor_components, dict) or set(doctor_components) != expected_component_ids:
        raise RuntimeError(f"updated component doctor set differs from candidate pins: {doctor_components}")
    component_readiness = {}
    for component_id, expected_revision in expected_refs.items():
        status_record = status_components[component_id]
        doctor_record = doctor_components[component_id]
        if status_record.get("state") != "ready" or status_record.get("revision") != expected_revision:
            raise RuntimeError(
                f"{component_id} status is not ready at its exact candidate revision: {status_record}"
            )
        if doctor_record.get("ok") is not True or doctor_record.get("returncode") != 0:
            raise RuntimeError(f"{component_id} doctor did not pass: {doctor_record}")
        component_readiness[component_id] = {"status": "ready", "doctor": "ready"}

    version_result = _run_project_process(
        layout, "node", str(project / "scripts" / "os-version.mjs"), "--json"
    )
    version = json.loads(version_result.stdout)
    installed_version = version.get("installed") or {}
    latest_version = version.get("latest") or {}
    expected_latest_release = os.environ.get(
        "AI_VERSE_ACCEPTANCE_EXPECT_LATEST_CORE_RELEASE"
    ) or profile.published_core_promotions()["current_release"]
    if (
        installed_version.get("releaseSet") != CANDIDATE_ID
        or installed_version.get("revision") != expected_refs["ai-verse-os"]
    ):
        raise RuntimeError(f"version reporter did not identify the installed candidate: {version}")
    if latest_version.get("releaseSet") != expected_latest_release:
        raise RuntimeError(
            "version reporter did not identify the expected live Core default "
            f"{expected_latest_release}: {version}"
        )
    expected_label = os.environ.get("AI_VERSE_ACCEPTANCE_EXPECT_OS_VERSION")
    if expected_label and expected_latest_release == CANDIDATE_ID and (
        installed_version.get("version") != expected_label or latest_version.get("version") != expected_label
    ):
        raise RuntimeError(f"accepted friendly version label did not verify: {version}")
    if expected_latest_release == CANDIDATE_ID and version.get("update") != "up-to-date":
        raise RuntimeError(f"version reporter did not recognize the accepted installed release: {version}")
    if expected_latest_release == CURRENT_RELEASE and version.get("update") != "unconfirmed":
        raise RuntimeError(
            "the unmerged promotion must not be reported as the live accepted default: "
            f"{version}"
        )

    brain_after = profile.brain_onboarding_payload(
        _run_project(layout, "onboard", "--practice", brain_marker)
    )
    if not created_refs.issubset(set(brain_after.get("existing_refs", []))) or brain_after.get("created_refs"):
        raise RuntimeError(f"Brain owner state was not preserved across the update: {brain_after}")
    skills_status = profile.run_process(
        [
            sys.executable,
            str(Path(current["components"]["ai-verse-skills"]["source"]) / "installer" / "aiverse_skills.py"),
            "--root",
            os.environ["AI_VERSE_SKILLS_ROOT"],
            "status",
            "--json",
        ]
    )
    skills_status_payload = json.loads(skills_status.stdout)
    if skills_generation not in skills_status_payload.get("recoverable_generations", []) and skills_generation != skills_status_payload.get("generation_id"):
        raise RuntimeError("member Skills generation was not preserved across the update")
    active_skills_generation = str(skills_status_payload.get("generation_id") or "")

    after = snapshot_member_state(
        project,
        local_skills_root=layout.stack / "skills",
        distribution_history_root=layout.distribution_home / "history",
    )
    admitted_metadata = ()
    if legacy_skill is not None:
        if legacy_skill.read_bytes() != legacy_original:
            raise RuntimeError("populated update altered the pre-existing personal skill")
        configuration = json.loads((project / ".aiverse/capability-providers.json").read_text(encoding="utf-8"))
        if Path(configuration["local_skills_root"]).resolve() != legacy_skill.parents[1].resolve():
            raise RuntimeError("populated update relocated the prior canonical personal library")
        route = json.loads((layout.stack / "skills/.aiverse/learning/member-library.json").read_text(encoding="utf-8"))
        if route != {"contract":"aiverse-member-learning-route-v1", "library_root":configuration["local_skills_root"]}:
            raise RuntimeError("new Skills owner metadata does not bind the preserved personal library")
        admitted_metadata = (".aiverse/learning", ".aiverse/learning/member-library.json")
    skills_metadata_after = {name: json.loads((layout.stack / "skills/.aiverse" / name).read_text(encoding="utf-8"))
                             for name in ("integration.json", "setup.json")}
    reconciled_metadata = _verified_skills_owner_metadata(
        skills_metadata_before, skills_metadata_after, skills_generation, active_skills_generation)
    _require_skills_generation_preserved(
        before,
        after,
        prior_generation_id=skills_generation,
        active_generation_id=active_skills_generation,
        admitted_new_metadata=admitted_metadata,
        admitted_reconciled_metadata=reconciled_metadata,
    )
    # Skills owns immutable generations. Keep its verified historical generation
    # exact while allowing the new release generation and active pointer.
    other_state_before = dict(before)
    other_state_before["local_skills"] = after.get("local_skills")
    if source_fixture:
        # Verify the two exact admitted knowledge outputs before adjusting only
        # their expected fingerprints; every other member file stays exact.
        if (project / "knowledge/README.md").read_bytes() != source_fixture["original_index"]:
            raise RuntimeError("the canonical knowledge index was not restored exactly")
        local_index = project / "knowledge/local-customizations.md"
        expected_index = b"# Local knowledge additions\n\nPreserved from the project knowledge index during Core update.\n" + source_fixture["addition"]
        if local_index.read_bytes() != expected_index:
            raise RuntimeError("the local document route was not preserved exactly")
        expected_files = dict(before["files"])
        for name in ["knowledge/README.md", "knowledge/local-customizations.md"]:
            expected_files[name] = after["files"][name]
        other_state_before["files"] = expected_files
        for name in [".aiverse/brain-purpose.json", "operator/brain/probe.json", "knowledge/local-customizations.md"]:
            if not profile.run_process(["git", "-C", str(project), "check-ignore", name]).stdout.strip():
                raise RuntimeError(f"privacy exclusion stopped applying: {name}")
        if update.get("local_source", {}).get("state") != "completed":
            raise RuntimeError("source preparation did not complete through the canonical updater")
    extension_registry_after = json.loads((project / ".aiverse/extensions/registry.json").read_text(encoding="utf-8"))
    admitted_extensions = {}
    if optional_on_update:
        helper_package = next(p for p in Catalog().optional_packages_for(CANDIDATE_ID)
                              if p.id == "ai-verse-codex-learning")
        admitted_extensions[helper_package.id] = _verified_helper_refresh(
            project, helper_package, update, extension_registry_before["extensions"][helper_package.id],
            helper_settings_before)
    other_state_before = _admit_registry_serialization(
        extension_registry_before, extension_registry_after, other_state_before, after,
        admitted_extensions=admitted_extensions,
        admitted_versions=json.loads(os.environ.get("AI_VERSE_ACCEPTANCE_EXPECTED_REGISTRY_VERSIONS", "{}")))
    prior_os = next(item.revision for item in Catalog().get_release(CURRENT_RELEASE, require_released=True).components
                    if item.id == "ai-verse-os")
    other_state_before["files"] = _admit_shipped_file_updates(
        other_state_before["files"], after["files"],
        _shipped_bytes(project, prior_os), _shipped_bytes(project, expected_refs["ai-verse-os"]))
    # Name what differs, so a failed run on another computer can be understood from its log.
    expected_files, actual_files = other_state_before.get("files") or {}, after.get("files") or {}
    differing = sorted(name for name in set(expected_files) | set(actual_files)
                       if expected_files.get(name) != actual_files.get(name))
    if differing:
        print(json.dumps({"changed_member_files": differing[:40]}), file=sys.stderr)
    require_member_state_preserved(other_state_before, after)

    blocked = _run_project(layout, "rollback", "--to", CURRENT_RELEASE, "--apply", expect=2)
    rollback_message = str(blocked.get("message") or "")
    if (
        blocked.get("error") != "CORE_UPDATE_TRANSITION_UNSUPPORTED"
        or "is not admitted for rollback to" not in rollback_message
        or CANDIDATE_ID not in rollback_message
        or CURRENT_RELEASE not in rollback_message
    ):
        raise RuntimeError(f"unqualified reverse rollback did not fail closed for the expected reason: {blocked}")
    if _run_project(layout, "status").get("release_set_id") != CANDIDATE_ID:
        raise RuntimeError("blocked reverse rollback changed the installed release")

    if optional_on_update:
        helper = project / ".aiverse/extensions/ai-verse-codex-learning"
        if (helper / "member-preservation-marker.txt").read_text(encoding="utf-8") != "member-owned optional package file\n":
            raise RuntimeError("optional package upgrade altered an unknown member file")

    if os.environ.get("AI_VERSE_ACCEPTANCE_TOOL_PLACEMENT") == "1":
        from personal_tool_acceptance import verify_tool_placement
        print(json.dumps({"personal_tool_placement": verify_tool_placement(project)}))
    if os.environ.get("AI_VERSE_ACCEPTANCE_SHARED_SKILLS") == "1":
        from shared_skills_member_acceptance import verify_member_library
        print(json.dumps({"shared_member_skills": verify_member_library(project, fresh=False)}))
    if os.environ.get("AI_VERSE_ACCEPTANCE_CHAT_SKILLS") == "1":
        print(json.dumps({"chat_skills_after_update": profile.prove_chat_skills(project)}))

    print(json.dumps({
        "result": "passed",
        "from": CURRENT_RELEASE,
        "to": CANDIDATE_ID,
        "before_update_state": before_status.get("state"),
        "state_preserved": True,
        "local_source_adoption": bool(source_fixture),
        "brain_owner_state_preserved": True,
        "skills_generation_preserved": True,
        "doctor": doctor.get("ok"),
        "component_readiness": component_readiness,
        "version_reporter": "exact-installed-candidate",
        "used_real_promoted_transition": promotion_present_on_source,
        "unqualified_reverse_rollback": "blocked",
        "promotion_or_member_receipt_created": False,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
