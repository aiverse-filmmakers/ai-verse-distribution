"""Compose project preparation with existing Core owner lifecycles."""
from __future__ import annotations

import hashlib
import ast
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

from .adapters import PARTIAL_SKILLS_NOTE
from .lifecycle_payload import (
    LifecycleVerb,
    build_project_file_evidence,
    build_structured_payload_evidence,
    require_payload_mutation,
)
from .process import run
from .project_bootstrap import _write_json, claim, prepare_tools
from .project_layout import ProjectLayout
from .release_catalog import Catalog, DistributionError
from .update_safety import MutationOperation, MutationRoute, OwnershipClass


def _append_git_config(environment, entries) -> None:
    count_text = environment.get("GIT_CONFIG_COUNT", "0")
    if not count_text.isdigit() or int(count_text) > 100:
        raise DistributionError("Cannot extend an invalid or oversized Git process configuration")
    count = int(count_text)
    for key, value in entries:
        environment[f"GIT_CONFIG_KEY_{count}"] = key
        environment[f"GIT_CONFIG_VALUE_{count}"] = value
        count += 1
    environment["GIT_CONFIG_COUNT"] = str(count)


def configure_lfs(environment) -> None:
    _append_git_config(
        environment,
        (("filter.lfs.process", "git-lfs filter-process"), ("filter.lfs.required", "true")),
    )


def configure_project_git(environment, *, require_lfs: bool = False) -> None:
    """Apply private child-process Git settings without mutating user/global config."""
    if os.name == "nt":
        # Git for Windows can still enforce the legacy MAX_PATH boundary unless
        # long-path handling is enabled. Scope this only to bootstrap children.
        _append_git_config(environment, (("core.longpaths", "true"),))
    if require_lfs:
        configure_lfs(environment)


def select_member_release(catalog: Catalog, release_set: str | None = None):
    release = catalog.resolve("core", release_set)
    gate = release.raw.get("evidence", {}).get("member_bootstrap", {})
    if gate.get("status") != "accepted" or gate.get("audit_repairs_included") is not True:
        raise DistributionError(
            f"{release.id} has no accepted member-bootstrap gate covering the audit repairs. "
            "Core installation is not started; qualify and admit a repaired Core release first."
        )
    return release


def _write_owned(layout: ProjectLayout, path: Path, text: str, receipt: dict, *, lifecycle=LifecycleVerb.INSTALL) -> None:
    """Publish only receipt-bound bootstrap bytes through the shared payload guard."""
    key = str(path)
    files = receipt.setdefault("owned_files", {})
    pending_files = receipt.setdefault("pending_files", {})
    pending_digest = pending_files.get(key)
    if path.is_symlink():
        raise DistributionError(f"Bootstrap file must not be a symlink: {path}")
    existed = path.exists()
    if existed:
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if files.get(key) != actual and pending_digest != actual:
            raise DistributionError(
                f"Preserving an existing or locally edited file: {path}"
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    operation = (
        MutationOperation.REPLACE if existed else MutationOperation.CREATE
    )
    if operation is MutationOperation.CREATE:
        pending_files[key] = digest
        _write_json(layout.receipt, receipt)
    evidence = build_project_file_evidence(
        layout,
        path,
        lifecycle=lifecycle,
        operation=operation,
        lifecycle_admitted=True,
        owner_authorized=True,
        planned_sha256=(
            digest if operation is MutationOperation.CREATE else None
        ),
        receipt=receipt,
    )
    require_payload_mutation(evidence)
    if operation is MutationOperation.REPLACE:
        pending_files[key] = digest
        _write_json(layout.receipt, receipt)

    pending = path.with_name(path.name + ".bootstrap-pending")
    if pending.is_symlink():
        raise DistributionError(
            f"Preserving an existing pending file: {pending}"
        )
    if pending.exists():
        if (
            pending_digest != digest
            or hashlib.sha256(pending.read_bytes()).hexdigest() != digest
        ):
            raise DistributionError(
                f"Preserving an existing pending file: {pending}"
            )
    else:
        with pending.open(
            "x", encoding="utf-8", newline="\n"
        ) as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
    os.replace(pending, path)
    files[key] = digest
    pending_files.pop(key)
    _write_json(layout.receipt, receipt)


def _register_bootstrap_extension(
    layout: ProjectLayout,
    registry_path: Path,
    instructions: Path,
    receipt: dict,
) -> dict:
    """Change only Distribution's exact slice in the shared extension registry."""
    if registry_path.is_symlink() or not registry_path.is_file():
        raise DistributionError(
            "Cannot register bootstrap instructions in an unavailable extension registry"
        )
    try:
        registry_path.resolve().relative_to(layout.project.resolve())
    except ValueError as exc:
        raise DistributionError(
            "Extension registry escaped the admitted project root"
        ) from exc
    try:
        registry = json.loads(
            registry_path.read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        raise DistributionError(
            "Cannot register bootstrap instructions in an invalid OS extension registry"
        ) from exc
    if (
        registry.get("schema_version") != "1.0"
        or not isinstance(registry.get("extensions"), dict)
    ):
        raise DistributionError(
            "Cannot register bootstrap instructions in an unknown OS extension registry"
        )

    key = "ai-verse-project-bootstrap"
    source = "ai-verse-distribution/project-bootstrap-v1"
    existing = registry["extensions"].get(key)
    if existing is not None and not isinstance(existing, dict):
        raise DistributionError(
            "Preserving an invalid existing bootstrap extension entry"
        )
    if existing and existing.get("source") != source:
        raise DistributionError(
            "Preserving an existing extension with the bootstrap identity"
        )

    instructions = instructions.expanduser().resolve()
    try:
        instructions.relative_to(layout.project.resolve())
    except ValueError as exc:
        raise DistributionError(
            "Bootstrap instructions escaped the admitted project root"
        ) from exc
    owned = receipt.get("owned_files", {})
    expected = (
        owned.get(str(instructions))
        if isinstance(owned, dict)
        else None
    )
    if (
        not isinstance(expected, str)
        or not instructions.is_file()
        or instructions.is_symlink()
        or hashlib.sha256(instructions.read_bytes()).hexdigest()
        != expected
    ):
        raise DistributionError(
            "Bootstrap registry entry requires the exact receipted instructions file"
        )

    proposed = json.loads(json.dumps(registry))
    proposed["extensions"][key] = {
        **(existing or {}),
        "id": key,
        "supported": True,
        "installed": True,
        "enabled": (existing or {}).get("enabled", True),
        "version": "1",
        "source": source,
        "instructions": instructions.relative_to(
            layout.project
        ).as_posix(),
        "adapters": [],
    }
    evidence = build_structured_payload_evidence(
        lifecycle=LifecycleVerb.INSTALL,
        document_id=str(registry_path.resolve()),
        owned_path=("extensions", key),
        before=registry,
        proposed=proposed,
        operation=(
            MutationOperation.REPLACE
            if existing is not None
            else MutationOperation.CREATE
        ),
        route=MutationRoute.DISTRIBUTION,
        ownership=(
            OwnershipClass.GENERATED_SYSTEM_OWNED_REPLACEABLE_WITH_RECEIPT
        ),
        containment_verified=True,
        lifecycle_admitted=True,
        provenance_verified=True,
        receipt_verified=True,
        owner_authorized=True,
    )
    require_payload_mutation(evidence)
    _write_json(registry_path, proposed)
    return proposed


def _prepare_managed_npm_shim(
    layout: ProjectLayout,
    managed_node: dict | None,
    receipt: dict,
    *,
    platform_name: str | None = None,
) -> Path | None:
    """Expose the verified private npm CLI without relying on host npm shims.

    Official Node archives provide npm through links in the runtime bin folder,
    but hosted macOS images may still resolve their preinstalled npm first. A
    bootstrap-owned POSIX shim invokes the exact verified node + npm-cli pair so
    Distribution preflight and every later npm command see the qualified toolchain.
    Windows already receives npm.cmd from the verified Node bundle and is left
    unchanged here. ``platform_name`` exists only so the POSIX renderer can be
    unit-tested on Windows without mutating Python's process-wide ``os.name``.
    """
    platform_name = os.name if platform_name is None else platform_name
    if not managed_node or platform_name == "nt":
        return None
    node = Path(str(managed_node.get("node", ""))).expanduser().resolve()
    npm_cli = Path(str(managed_node.get("npm_cli", ""))).expanduser().resolve()
    if not node.is_file() or not npm_cli.is_file():
        raise DistributionError("Verified private Node/npm toolchain is incomplete")
    shim = layout.stack / "tools" / "command-shims" / "npm"
    text = f"#!/bin/sh\nexec {shlex.quote(str(node))} {shlex.quote(str(npm_cli))} \"$@\"\n"
    _write_owned(layout, shim, text, receipt)
    shim.chmod(0o755)
    return shim.parent


def _child_json(python: Path, arguments: list[str], environment: dict) -> dict:
    result = run([str(python), "-I", "-B", "-m", "aiverse_distribution.entrypoint", *arguments, "--json"], env=environment)
    for line in result.stderr.splitlines():
        if line.startswith(PARTIAL_SKILLS_NOTE):
            print(line, file=sys.stderr, flush=True)
    try:
        return json.loads(result.stdout)
    except ValueError as exc:
        raise DistributionError("Owner lifecycle returned invalid structured output") from exc


def _render_project_launcher(project: Path, overrides: dict, prefix: str, *, require_lfs: bool) -> str:
    """Render the same lifecycle entrypoint used by the installed aiverse command."""
    return (
        "# Generated AI-Verse project launcher.\nimport os, subprocess, sys\n"
        "if not sys.flags.isolated:\n"
        "    if os.name == 'nt':\n        raise SystemExit(subprocess.call([sys.executable, '-I', __file__, *sys.argv[1:]]))\n"
        "    os.execv(sys.executable, [sys.executable, '-I', __file__, *sys.argv[1:]])\n"
        f"os.environ.update({overrides!r})\n"
        "# Owner subprocesses must resolve this project's private aiverse command.\n"
        f"os.environ['PATH'] = os.path.dirname(sys.executable) + os.pathsep + {prefix!r} + os.pathsep + os.environ.get('PATH', '')\n"
        "from aiverse_distribution.project_install import configure_project_git\n"
        f"configure_project_git(os.environ, require_lfs={require_lfs!r})\n"
        f"os.chdir({str(project)!r})\n"
        "if sys.argv[1:2] == ['--exec']:\n"
        "    if len(sys.argv) < 3: raise SystemExit('Specify a project command after --exec')\n"
        "    raise SystemExit(subprocess.call(sys.argv[2:]))\n"
        "from aiverse_distribution.entrypoint import main\nraise SystemExit(main(sys.argv[1:]))\n"
    )


def _render_project_instructions(python: Path, launcher: Path) -> str:
    update_argv = json.dumps([str(python), str(launcher), "update"], ensure_ascii=False)
    return (
        "# Project tool environment\n\n"
        "Use the OS runtime contract in AGENTS.md. Keep owner state and permissions authoritative.\n"
        "Distribution is installed in this project's private tool stack, outside the OS folder. "
        "A missing bare `aiverse` command in PATH does not mean the updater is unavailable.\n\n"
        f"Python executable: `{python}`\nLauncher: `{launcher}`\n\n"
        "When the member says **Update AI-Verse**, execute this argument vector:\n\n"
        f"```json\n{update_argv}\n```\n\n"
        "This is the canonical `aiverse update` through the recorded project environment. "
        "For a requested read-only preview, append `--plan`; do not apply an update when only a preview was requested.\n"
        "Before reporting that Distribution is missing, read the enabled `ai-verse-project-bootstrap` "
        "instructions and its matching project tool-stack receipt; verify the recorded Python and launcher exist. "
        "If they are missing or ownership cannot be verified, report the specific failure and preserve the installation.\n"
        "If the installed updater predates automatic release discovery, follow the current official "
        "Distribution INSTALL.md existing-install tooling refresh procedure. "
        "A cached-catalog no-op does not prove this installation is globally up to date.\n"
        "Pass `status`, `doctor`, or other authorized Distribution arguments to the same Python/launcher pair. "
        "Do not substitute the component-level `ai-verse-os update`.\n"
        "For OS/Memory/Data commands, pass `--exec` followed by the supported owner's argv. "
        "The launcher sets the project tool environment and working directory. "
        "Installing this helper grants no extra authority.\n"
    )


def refresh_project_launcher(layout: ProjectLayout) -> dict:
    """Refresh only an unchanged receipt-owned launcher after tooling upgrade.

    Read the old generated environment as literal data, never execute it to
    discover paths. Existing/local edits remain a supported refusal.
    """
    with claim(layout):
        receipt = json.loads(layout.receipt.read_text())
        if receipt.get("phase") != "installed":
            raise DistributionError("Project tooling refresh requires a completed installation")
        launcher = layout.stack / "run.py"
        if receipt.get("launcher") != str(launcher) or launcher.is_symlink() or not launcher.is_file():
            raise DistributionError("The project launcher is not at its recorded location")
        old = launcher.read_text()
        expected = receipt.get("owned_files", {}).get(str(launcher))
        if hashlib.sha256(old.encode()).hexdigest() != expected:
            raise DistributionError("Preserving a locally edited project launcher")
        if not old.startswith("# Generated AI-Verse project launcher.\n"):
            raise DistributionError("The recorded project launcher format is unsupported")
        tree = ast.parse(old)
        overrides, prefix, require_lfs = None, None, None
        for node in tree.body:
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                call = node.value
                if ast.unparse(call.func) == "os.environ.update" and len(call.args) == 1:
                    overrides = ast.literal_eval(call.args[0])
                if ast.unparse(call.func) == "configure_project_git":
                    require_lfs = next((ast.literal_eval(k.value) for k in call.keywords if k.arg == "require_lfs"), None)
            if isinstance(node, ast.Assign) and any(ast.unparse(t) == "os.environ['PATH']" for t in node.targets):
                literals = [n.value for n in ast.walk(node.value) if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value]
                prefix = max(literals, key=len) if literals else None
        if not isinstance(overrides, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in overrides.items()) or not isinstance(prefix, str) or not isinstance(require_lfs, bool):
            raise DistributionError("The project launcher environment could not be verified")
        from .project_routing import _recorded_path_inside_stack

        python = _recorded_path_inside_stack(
            layout, receipt.get("python"), "Python executable", allow_external_symlink_target=True,
        )
        text = _render_project_launcher(layout.project, overrides, prefix, require_lfs=require_lfs)
        instructions = layout.project / ".aiverse/extensions/project-bootstrap/INSTRUCTIONS.md"
        if instructions.is_symlink():
            raise DistributionError(f"Bootstrap file must not be a symlink: {instructions}")
        instruction_text = _render_project_instructions(python, launcher)
        instructions_changed = not instructions.is_file() or instructions.read_text() != instruction_text
        _write_owned(layout, launcher, text, receipt, lifecycle=LifecycleVerb.UPDATE)
        _write_owned(layout, instructions, instruction_text, receipt, lifecycle=LifecycleVerb.UPDATE)
        _register_bootstrap_extension(layout, layout.project / ".aiverse/extensions/registry.json", instructions, receipt)
        return {"kind": "project-tooling-refresh", "launcher": str(launcher), "changed": text != old or instructions_changed}


def install_project(layout: ProjectLayout, source: Path, *, release_set: str | None = None,
                    qualification: bool = False, catalog: Catalog | None = None,
                    install_system_git: bool = False) -> dict:
    """qualification is for isolated acceptance drivers, never a public CLI bypass."""
    layout.inspect()
    catalog = catalog or Catalog()
    release = catalog.resolve("core", release_set) if qualification else select_member_release(catalog, release_set)
    source = source.expanduser().resolve()
    if not (source / "pyproject.toml").is_file() or not (source / "src/aiverse_distribution/cli.py").is_file():
        raise DistributionError("Bootstrap needs a Distribution source checkout outside the OS project")
    if source == layout.project or layout.project in source.parents:
        raise DistributionError("Distribution source must not be placed inside the OS destination")
    node_min = tuple(map(int, str(catalog.compatibility_for(release.id).get("node_min", "22.0.0")).split(".")))
    tools = prepare_tools(layout, download_node=True, download_python=True, install_system_git=install_system_git, node_min=node_min,
                          require_lfs=release.raw.get("runtime_requirements", {}).get("git_lfs") is True)
    if tools["missing"]:
        raise DistributionError("Required tools are still unavailable: " + ", ".join(tools["missing"]))
    with claim(layout):
        receipt = json.loads(layout.receipt.read_text(encoding="utf-8"))
        previous_release = receipt.get("release_set_id")
        if previous_release and previous_release != release.id:
            raise DistributionError("Bootstrap is already bound to another release; use explicit lifecycle update")
        receipt.update({"phase": "preparing-distribution", "release_set_id": release.id})
        _write_json(layout.receipt, receipt)
        environment = dict(os.environ)
        # process.run merges inherited variables; an explicit empty value is
        # required to clear a source-checkout PYTHONPATH in owner subprocesses.
        environment["PYTHONPATH"] = ""
        environment.update({"AIVERSE_DISTRIBUTION_HOME": str(layout.distribution_home),
                            "AI_VERSE_SKILLS_ROOT": str(layout.stack / "skills"),
                            "PYTHONPYCACHEPREFIX": str(layout.stack / "cache/python"),
                            "PIP_CACHE_DIR": str(layout.stack / "cache/pip")})
        managed_node = tools.get("managed_node")
        node_path = Path(managed_node["node"] if managed_node else tools["node"]["path"])
        npm_shim_dir = _prepare_managed_npm_shim(layout, managed_node, receipt)
        prefix_parts = [str(node_path.parent), str(Path(tools["git"]["path"]).parent)]
        if npm_shim_dir is not None:
            prefix_parts.insert(0, str(npm_shim_dir))
            # PATH remains useful to owner subprocesses, but the Distribution
            # runtime also receives an exact command path so host npm cannot win
            # through platform-specific resolution behavior.
            environment["AIVERSE_DISTRIBUTION_NPM"] = str(npm_shim_dir / "npm")
        prefix = os.pathsep.join(prefix_parts)
        if tools.get("git-lfs"):
            prefix = str(Path(tools["git-lfs"]["path"]).parent) + os.pathsep + prefix
        # Long-path and LFS settings are process-scoped. They never modify the
        # member's global Git configuration and are inherited by owner children.
        configure_project_git(environment, require_lfs=bool(tools.get("git-lfs")))
        environment["PATH"] = prefix + os.pathsep + environment.get("PATH", "")
        if npm_shim_dir is not None:
            npm_probe = run([environment["AIVERSE_DISTRIBUTION_NPM"], "--version"], env=environment, check=False)
            if npm_probe.returncode != 0 or not npm_probe.stdout.strip().startswith("10."):
                raise DistributionError("Verified private npm command did not resolve to the required npm 10 toolchain")
        base_python = Path(tools["python"]["path"])
        venv = layout.stack / "tools/distribution-venv"
        python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if not python.exists():
            run([str(base_python), "-B", "-m", "venv", str(venv)], env=environment)
        run([str(python), "-B", "-m", "pip", "install", "--disable-pip-version-check", "--no-deps", str(source)], env=environment)
        receipt["phase"] = "installing-core"
        _write_json(layout.receipt, receipt)
        _child_json(python, ["install", "--profile", "core", "--release-set", release.id, "--root", str(layout.project)], environment)
        receipt["phase"] = "setting-up-core"
        _write_json(layout.receipt, receipt)
        _child_json(python, ["setup"], environment)
        launcher = layout.stack / "run.py"
        # The installed package lives in the private venv, so later operation
        # does not depend on retaining the bootstrap source checkout.
        override_keys = ["AIVERSE_DISTRIBUTION_HOME", "AI_VERSE_SKILLS_ROOT", "PYTHONPYCACHEPREFIX", "PIP_CACHE_DIR", "PYTHONPATH"]
        if "AIVERSE_DISTRIBUTION_NPM" in environment:
            override_keys.append("AIVERSE_DISTRIBUTION_NPM")
        overrides = {key: environment[key] for key in override_keys}
        launcher_text = _render_project_launcher(
            layout.project, overrides, prefix, require_lfs=bool(tools.get('git-lfs')),
        )
        _write_owned(layout, launcher, launcher_text, receipt)
        instructions = layout.project / ".aiverse/extensions/project-bootstrap/INSTRUCTIONS.md"
        instruction_text = _render_project_instructions(python, launcher)
        _write_owned(layout, instructions, instruction_text, receipt)
        registry_path = layout.project / ".aiverse/extensions/registry.json"
        _register_bootstrap_extension(layout, registry_path, instructions, receipt)
        receipt["phase"] = "checking-core"
        _write_json(layout.receipt, receipt)
        status = _child_json(python, ["status"], environment)
        doctor = _child_json(python, ["doctor"], environment)
        receipt.update({"phase": "qualification-installed" if qualification else "installed",
                        "python": str(python), "launcher": str(launcher), "checks": {"status": status, "doctor": doctor}})
        _write_json(layout.receipt, receipt)
        return {"state": receipt["phase"], "root": str(layout.project), "stack": str(layout.stack),
                "release_set_id": release.id, "launcher": str(launcher), "python": str(python),
                "message": "Core owner setup and health checks completed. Host invocation acceptance remains separate."}
