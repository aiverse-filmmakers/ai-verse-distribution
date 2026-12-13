from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from .process import CommandResult, ProcessError, run
from .state import StateStore


class UnsupportedLifecycle(RuntimeError):
    pass


PUBLIC_BETA_OS = "9600929b946746c25c64e48471fcc83031fddda9"
PUBLIC_BETA_AGENT_OS = "d961ef8e2422d6f713d6519cf5a48916c600d63a"
INVISIBLE_INTELLIGENCE_OS = "156f15f162c6d63159b54d3ad87e0342ec7cf9aa"
CONTEXT_LADDER_OS = "924a21a3dc1094d0fb6cc422f55fdfc714634e4d"
REPAIRED_CORE_OS = "e74a4e05b1f891e6f871f34a298bf10363a11d88"
PURPOSE_CONTEXT_OS = "4f03849444b1d01ad81317bf0fece082d5a30e79"
STABLE_CORE_OS = "921b665cf323192da1d0319300ff330cb0260d75"
FIRST_RUN_CORE_OS = "64f7325444d18f94c9d4755d32eb89f3468bda6b"
LOCAL_UPGRADES_OS_INITIAL = "d1fecc8026445f96212a4f65a9932f5e7a301bf8"
LOCAL_UPGRADES_OS_PREVIOUS = "b6d8c7c7eea07ce5a28163f67d59b4d69c1fcc9f"
LOCAL_UPGRADES_OS = "98eed935a933239021e8f5cce2e729afa5e0216b"
LOCAL_UPGRADES_OS_V4 = "558f4ecb2f6810b10a0e152bfcf610e725fc7032"
MEMBER_POLISH_OS = "36a85bdb6233622b90812a2bb6ea32a99d517c97"
SHARED_MEMBER_OS = "4a134190355e590f4f52e0607ca13bbddd1ac36e"
PERSONAL_TOOL_OS = "7bb6226783396ef7a00b325306da26b0f4b17474"
LEARN_CORE_OS = "00805bc7d866703d3ef5ca1359faa769d88ecdae"
PUBLIC_BETA_OS_REVISIONS = frozenset({
    "2218d57464251e78a81126d1785a1f511fd3952c",
    "ce3ae963ba1b2d9cecfc4f35896b4838eec472c9",
    "2060fe7764cfe0a7483737840c48ca1ae4520e4c",
    "c949bca4e5b6155b0632f36b81f6d4a62a74073c",
    "b473e0822aad97d97b6d1863fd0486c1bf99d227",
    "725dfb43f756156ac9bf4c4214005b2390dc91a4",
    "ff29d65b56511c8d936fd16a6e7941719c75af0c",
    "bcf83a2f14fbeb9c18505edee0764c512d6b696f",
    PERSONAL_TOOL_OS,
    LEARN_CORE_OS,
    SHARED_MEMBER_OS,
    "5845fcfed123910e854ff764cb895c826a0b3291",
    MEMBER_POLISH_OS,
    PUBLIC_BETA_OS,
    PUBLIC_BETA_AGENT_OS,
    INVISIBLE_INTELLIGENCE_OS,
    CONTEXT_LADDER_OS,
    REPAIRED_CORE_OS,
    PURPOSE_CONTEXT_OS,
    STABLE_CORE_OS,
    FIRST_RUN_CORE_OS,
    LOCAL_UPGRADES_OS_INITIAL,
    LOCAL_UPGRADES_OS_PREVIOUS,
    LOCAL_UPGRADES_OS,
    LOCAL_UPGRADES_OS_V4,
})
PUBLIC_BETA_BRAIN = "80019be5e6df29aee70371544bd96cedbf0329b9"
PUBLIC_BETA_AGENT_BRAIN = "619dd17daac9c1bd7eaf4381a5889e56ab05ec59"
INVISIBLE_INTELLIGENCE_BRAIN = "16c0b7ea32fcb4759cfb8368876b6985016eab68"
CONTEXT_LADDER_BRAIN = "6f986e8d06c7f9c069fbf05aa92ae7b7a1af9bf4"
REPAIRED_CORE_BRAIN = "7c77b053df627e61b3d7f11d029500ab61095c9c"
PURPOSE_CONTEXT_BRAIN = "69f7912eeb35f0178f6952ff0554aec8d7f2c496"
SHARED_MEMBER_BRAIN = "7e6f7a7e8a3d541815bc7f65c11dca7824c35d8f"
PUBLIC_BETA_BRAIN_REVISIONS = frozenset({
    SHARED_MEMBER_BRAIN,
    PUBLIC_BETA_BRAIN,
    PUBLIC_BETA_AGENT_BRAIN,
    INVISIBLE_INTELLIGENCE_BRAIN,
    CONTEXT_LADDER_BRAIN,
    REPAIRED_CORE_BRAIN,
    PURPOSE_CONTEXT_BRAIN,
})
PUBLIC_BETA_MEMORY = "031e1e77c97ed3c9012235c7ffe0a4ece05e3695"
INVISIBLE_INTELLIGENCE_MEMORY = "1c6acf036d42937e57d94dfe48ac501727861653"
CONTEXT_LADDER_MEMORY = "406b14fb4398eb1b16dd5f30e50520e8c3540972"
REPAIRED_CORE_MEMORY = "b0cae8cd8da38aa657fbc736c575177aa75e5ec7"
PURPOSE_CONTEXT_MEMORY = "f1327be48ba2ee0043959021365e6dbb9dcb1d3a"
SUPPORTED_MEMORY_REVISIONS = frozenset({
    "1cafa3df05b427c3cce83ef43551762e326120b1",
    "181bf983fcfdd2646aedf0251a0c085bf288dcd8",
    "5a853e31628837adaf7135f46f75f24ae748bd46",
    PUBLIC_BETA_MEMORY,
    INVISIBLE_INTELLIGENCE_MEMORY,
    CONTEXT_LADDER_MEMORY,
    REPAIRED_CORE_MEMORY,
    PURPOSE_CONTEXT_MEMORY,
})
PUBLIC_BETA_SKILLS = "042fda1ea2ddd8b79b74f1db9d3f65212953b64a"
INVISIBLE_INTELLIGENCE_SKILLS = "71264af6b2b9a575812fe18858d75a54ea2ff545"
VIDEO_EDITOR_SKILLS = "afde5c06307fba7d074de2929c2eb6c3dc6bdab8"
SHARED_MEMBER_SKILLS = "390c6e1633afc809040bd1159840045f4f9ff27e"
SUPPORTED_SKILLS_REVISIONS = frozenset({
    "92ae1b48fdbd6b9a2599a2457e1966193a99197c",
    "8651b310ce03f0b8acd71ed1f7c1920b450adcae",
    "4f2cef7785215eb6d62ce4edd02dfa84b00052c5",
    "4664880a852e07649d7e38c5e40b262eac316fac",
    SHARED_MEMBER_SKILLS,
    "424e2a7b130011b715ff6c3fc3a5218c627765a1",
    PUBLIC_BETA_SKILLS,
    INVISIBLE_INTELLIGENCE_SKILLS,
    VIDEO_EDITOR_SKILLS,
})
PUBLIC_BETA_GATEWAY = "240c2b1b71abc7a8dbdc4d573da7fd85a110ca8f"
INVISIBLE_INTELLIGENCE_GATEWAY = "7627df658b2071ecb4ea242572343edfb7abf768"
CONTEXT_LADDER_GATEWAY = "46c15ee58b028dd7fb8b310327ea705ef618805e"
SUPPORTED_GATEWAY_REVISIONS = frozenset({
    PUBLIC_BETA_GATEWAY,
    INVISIBLE_INTELLIGENCE_GATEWAY,
    CONTEXT_LADDER_GATEWAY,
    # Exact Gateway owner-native green revision under composed acceptance, not a floating ref.
    "5b459a89455fdf2d73f212b5a0486927891416cc",
    # G2.2 exact merged Gateway revision: two-system scoped replay + cold restart.
    "fb26891e8d8c23ca0ac3f40a7bb4c85df74ebd59",
    # Exact Gateway SSE/recovery source for G3.1 composed acceptance.
    "003e0781de189969d5b79904256cda9761a882fe",
    # Exact bounded-memory SSE Gateway revision: CI-only composed qualification.
    "08d3a36728158a6c0589ecf710264e9e4058d925",
    # G3.2 T4 exact latest ingress/SSE admission qualification, CI-only.
    "fa131c146690f4c02893d2849b7f4a21489b30c7",
    # Exact G3.2 T4 security-redaction merged source, disposable Agent test only.
    "9c42bdc21073020c3d7194446b0f2ae929eb25a2",
    # G4.1 accepted real local-model Gateway merge; G4.2 exact test only.
    "386ff40135a841c27bfd106531b38a7f37c1c227",
})
PUBLIC_BETA_AUTOMATIONS = "494469a496d479cfec618bcd9511033c0cd3e815"
INVISIBLE_INTELLIGENCE_AUTOMATIONS = "caaed83b98026dd955640fc015d181529b91a1c6"
SUPPORTED_AUTOMATIONS_REVISIONS = frozenset({
    PUBLIC_BETA_AUTOMATIONS,
    INVISIBLE_INTELLIGENCE_AUTOMATIONS,
})
PUBLIC_BETA_BOTS = "9bffdffd07fb8abcea848213642936a23ecf4ecf"
INVISIBLE_INTELLIGENCE_BOTS = "c600e2bc014351a61e1c0e2673fc63f5d5fa54ec"
SUPPORTED_BOTS_REVISIONS = frozenset({
    PUBLIC_BETA_BOTS,
    INVISIBLE_INTELLIGENCE_BOTS,
})
PUBLIC_BETA_TOKEN = "23b7b8ecbc9d9ef267f5e10449f785eb11107dd4"


def _is_public_beta_os(revision: str) -> bool:
    return revision in PUBLIC_BETA_OS_REVISIONS


def _is_public_beta_brain(revision: str) -> bool:
    return revision in PUBLIC_BETA_BRAIN_REVISIONS


def _installed_brain_revision(state: StateStore) -> str:
    current = state.load() or {}
    components = current.get("components") or {}
    brain = components.get("ai-verse-brain") or {}
    revision = brain.get("revision")
    if revision not in PUBLIC_BETA_BRAIN_REVISIONS:
        raise RuntimeError("current release does not contain a supported public-beta Brain revision")
    return revision


def _brain_executable(state: StateStore, revision: str) -> Path:
    root = state.venv_dir(revision)
    if os.name == "nt":
        return root / "Scripts" / "ai-verse-brain.exe"
    return root / "bin" / "ai-verse-brain"


def _node() -> str:
    return "node"


def _skills(source: Path, *args: str) -> List[str]:
    root = os.environ.get("AI_VERSE_SKILLS_ROOT")
    options = ["--root", str(Path(root).expanduser().resolve())] if root else []
    return [sys.executable, str(source / "installer" / "aiverse_skills.py"), *options, *args]


# Skills exits 3 when everything installed except some third party downloads.
SKILLS_PARTIAL_EXIT = 3
SKILLS_GIT_TIMEOUT_ENV = "AIVERSE_GIT_TIMEOUT"
# Seconds one download may take: first try, then a longer one for slow connections.
SKILLS_GIT_TIMEOUTS = ("300", "900")
PARTIAL_SKILLS_NOTE = "Note: some third party skills could not be downloaded"


def _missing_skills(stdout: str) -> List[str]:
    try:
        return [str(x) for x in json.loads(stdout).get("failed_packages", [])]
    except (ValueError, AttributeError):
        found = re.search(r"^Skipped[^:\n]*: (.+)$", stdout, re.M)
        return [x.strip() for x in found.group(1).split(",")] if found else []


def fetch_skills(source: Path, *args: str, runner=run) -> CommandResult:
    """Run Skills install or update without letting one slow third party download stop AI-Verse.

    A partial result is retried once with a longer limit; what was already downloaded is
    reused. If something is still missing, the rest is installed and healthy, so this says
    what is missing and how to add it, and carries on. Every other failure still stops.
    """
    chosen = os.environ.get(SKILLS_GIT_TIMEOUT_ENV)
    partial: Optional[ProcessError] = None
    for limit in SKILLS_GIT_TIMEOUTS:
        try:
            return runner(_skills(source, *args), cwd=source, env={SKILLS_GIT_TIMEOUT_ENV: chosen or limit})
        except ProcessError as exc:
            if exc.returncode != SKILLS_PARTIAL_EXIT:
                raise
            partial = exc
    assert partial is not None
    missing = _missing_skills(partial.stdout)
    print(
        PARTIAL_SKILLS_NOTE + (f" ({', '.join(missing)})" if missing else "")
        + ". Everything else is installed. To add them later: aiverse component update ai-verse-skills",
        file=sys.stderr, flush=True,
    )
    return CommandResult(partial.argv, partial.returncode, partial.stdout, partial.stderr)



CHAT_SKILL_FOLDERS = (("claude", ".claude/skills"), ("codex", ".agents/skills"))


def _skills_can_list_for_chats(source: Path) -> bool:
    """True when this Skills source can keep chat folders in step (adapt --sync)."""
    impl = source / "installer" / "aiverse_skills_v3.py"
    try:
        return '"--sync"' in impl.read_text(encoding="utf-8")
    except OSError:
        return False


def list_skills_for_chats(source: Path, root: Path) -> List[CommandResult]:
    """List every library skill in this OS folder's Claude and Codex skill folders.

    Claude and Codex only pick a skill by themselves when it sits in a folder they
    read at the start of a chat. The Skills owner copies its active generation,
    replaces only what it listed before, removes retired skills and leaves every
    other folder (including OS built in capabilities) untouched.
    """
    if not _skills_can_list_for_chats(source):
        return []
    results: List[CommandResult] = []
    for runtime, rel in CHAT_SKILL_FOLDERS:
        target = Path(root) / rel
        results.append(run(_skills(source, "adapt", "--runtime", runtime, "--target", str(target), "--sync"), cwd=source))
    results.extend(list_my_skills_for_chats(root))
    return results


def list_my_skills_for_chats(root: Path) -> List[CommandResult]:
    """Also list the member's own skills for chats when this OS version can (scripts/sync-my-skills.mjs)."""
    script = Path(root) / "scripts" / "sync-my-skills.mjs"
    if not script.is_file():
        return []
    return [run([_node(), str(script), "--json"], cwd=root)]


def _gateway(source: Path, *args: str) -> List[str]:
    return [_node(), str(source / "bin" / "aiverse-gateway.mjs"), *args]


def _automations(source: Path, *args: str) -> List[str]:
    return [sys.executable, "-m", "aiverse_automations.cli", *args]


def _automations_env(source: Path) -> Dict[str, str]:
    existing = os.environ.get("PYTHONPATH", "")
    prefix = str(source / "src")
    return {"PYTHONPATH": prefix + (os.pathsep + existing if existing else "")}


def _bots(source: Path, *args: str) -> List[str]:
    return [_node(), str(source / "dist" / "src" / "cli.js"), *args]


def _token(source: Path, *args: str) -> List[str]:
    return [_node(), str(source / "bin" / "ai-verse-token.mjs"), *args]


def _gateway_goal_config(state: StateStore, root: Path) -> Path:
    target = state.home / "adapters" / "gateway-goal-owner.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "1.0",
        "transport": "json-subprocess",
        "command": [
            sys.executable,
            "-X",
            "utf8",
            "-m",
            "aiverse_distribution.goal_bridge",
            "--brain",
            str(_brain_executable(state, _installed_brain_revision(state))),
            "--root",
            str(root),
        ],
        "timeout_seconds": 60,
        "max_input_bytes": 2097152,
        "max_output_bytes": 2097152,
        "max_stderr_bytes": 65536,
        "env_names": [],
        "cwd": str(root),
    }
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target

def _memory_component(source: Path, root: Path, *args: str) -> List[str]:
    return [
        sys.executable,
        str(source / "scripts" / "component.py"),
        "--target",
        str(root),
        "--source-dir",
        str(source),
        "--json",
        *args,
    ]


def _memory_installed(root: Path, *args: str) -> List[str]:
    native = root / "scripts" / "ai-verse-memory" / "memory.py"
    standalone = root / ".ai-verse-memory" / "memory.py"
    engine = native if native.is_file() else standalone
    return [
        sys.executable,
        str(engine),
        "--root",
        str(root),
        *args,
    ]


def owner_install(
    component_id: str,
    *,
    root: Path,
    source: Path,
    revision: str,
    state: StateStore,
) -> Optional[CommandResult]:
    if component_id == "ai-verse-memory" and revision in SUPPORTED_MEMORY_REVISIONS:
        return run(_memory_component(source, root, "install"), cwd=source)
    if component_id == "ai-verse-gateway" and revision in SUPPORTED_GATEWAY_REVISIONS:
        return run(_gateway(source, "install", "--json"), cwd=source)
    if component_id == "ai-verse-automations" and revision in SUPPORTED_AUTOMATIONS_REVISIONS:
        return run(_automations(source, "--json", "install"), cwd=source, env=_automations_env(source))
    if component_id == "ai-verse-multiple-bots" and revision in SUPPORTED_BOTS_REVISIONS:
        return run(_bots(source, "os", "install", "--root", str(root)), cwd=source)
    if component_id == "ai-verse-token" and revision == PUBLIC_BETA_TOKEN:
        return run(_token(source, "install", "--root", str(root), "--json"), cwd=source)
    return None


def owner_setup(component_id: str, *, root: Path, source: Path, revision: str, state: StateStore) -> List[CommandResult]:
    results: List[CommandResult] = []
    if component_id == "ai-verse-os":
        if _is_public_beta_os(revision):
            results.append(run([
                _node(), str(root / "bin" / "ai-verse-os.mjs"),
                "setup", "--dir", str(root), "--json",
            ], cwd=root))
            return results
        missing = [name for name in ("AI-VERSE.yaml", "AGENTS.md") if not (root / name).is_file()]
        if missing:
            raise RuntimeError("OS setup verification failed; missing " + ", ".join(missing))
        return results

    if component_id == "ai-verse-brain":
        cli = _brain_executable(state, revision)
        if _is_public_beta_brain(revision):
            results.append(run([str(cli), "setup", str(root), "--apply", "--json"]))
            return results
        if (root / "AI-VERSE.yaml").is_file():
            results.append(run([str(cli), "attach", str(root), "--apply"]))
        results.append(run([str(cli), "init", str(root), "--apply"]))
        return results

    if component_id == "ai-verse-memory":
        if revision in SUPPORTED_MEMORY_REVISIONS:
            results.append(run(_memory_component(source, root, "setup"), cwd=source))
            return results
        results.append(
            run([
                sys.executable,
                str(source / "scripts" / "install.py"),
                "--target",
                str(root),
                "--source-dir",
                str(source),
            ])
        )
        return results

    if component_id == "ai-verse-skills":
        if revision in SUPPORTED_SKILLS_REVISIONS or (source / "installer/member_library.py").is_file():
            results.append(run(_skills(source, "setup", "--json"), cwd=source))
            from .member_skills import configure_member_skills
            results.extend(configure_member_skills(root, source, _skills(source), _skills(source, "status", "--json")))
            results.extend(list_skills_for_chats(source, root))
            return results
        # The frozen Core Skills generation predates the later explicit setup verb.
        # Read-only owner doctor/readiness is the safe setup verification for this exact artifact.
        results.append(run(_skills(source, "doctor", "--readiness"), cwd=source))
        return results

    if component_id == "ai-verse-data":
        results.append(
            run([
                _node(),
                str(source / "dist" / "src" / "cli.js"),
                "install",
                "--root",
                str(root),
                "--json",
            ], cwd=source)
        )
        return results

    if component_id == "ai-verse-gateway" and revision in SUPPORTED_GATEWAY_REVISIONS:
        goal_config = _gateway_goal_config(state, root)
        results.append(run(_gateway(
            source,
            "setup",
            "--system-root", str(root),
            "--runtime", "deterministic",
            "--goal-owner-config", str(goal_config),
            "--json",
        ), cwd=source))
        return results

    if component_id == "ai-verse-automations" and revision in SUPPORTED_AUTOMATIONS_REVISIONS:
        results.append(run(
            _automations(source, "--json", "setup", "--os-root", str(root)),
            cwd=source,
            env=_automations_env(source),
        ))
        return results

    if component_id == "ai-verse-multiple-bots" and revision in SUPPORTED_BOTS_REVISIONS:
        results.append(run(_bots(source, "setup", "--mode", "os", "--root", str(root)), cwd=source))
        return results

    if component_id == "ai-verse-token" and revision == PUBLIC_BETA_TOKEN:
        results.append(run(_token(source, "setup", "--root", str(root), "--json"), cwd=source))
        return results

    raise UnsupportedLifecycle(f"no trusted setup adapter for {component_id}")


def owner_status(component_id: str, *, root: Path, source: Path, revision: str, state: StateStore) -> CommandResult:
    if component_id == "ai-verse-os":
        if _is_public_beta_os(revision):
            return run([
                _node(), str(root / "bin" / "ai-verse-os.mjs"),
                "status", "--dir", str(root), "--json",
            ], cwd=root, check=False)
        return run([_node(), str(root / "bin" / "ai-verse-os.mjs"), "doctor", "--dir", str(root)], check=False)
    if component_id == "ai-verse-brain":
        if _is_public_beta_brain(revision):
            return run([str(_brain_executable(state, revision)), "status", str(root), "--json"], check=False)
        return run([str(_brain_executable(state, revision)), "doctor", str(root)], check=False)
    if component_id == "ai-verse-memory":
        if revision in SUPPORTED_MEMORY_REVISIONS:
            return run(_memory_component(source, root, "status"), cwd=source, check=False)
        return run(_memory_installed(root, "doctor"), check=False)
    if component_id == "ai-verse-skills":
        if revision in SUPPORTED_SKILLS_REVISIONS:
            return run(_skills(source, "status", "--json"), cwd=source, check=False)
        return run(_skills(source, "doctor"), cwd=source, check=False)
    if component_id == "ai-verse-data":
        return run([
            _node(), str(source / "dist" / "src" / "cli.js"),
            "status", "--root", str(root), "--json",
        ], cwd=source, check=False)
    if component_id == "ai-verse-gateway" and revision in SUPPORTED_GATEWAY_REVISIONS:
        return run(_gateway(source, "status", "--json"), cwd=source, check=False)
    if component_id == "ai-verse-automations" and revision in SUPPORTED_AUTOMATIONS_REVISIONS:
        return run(_automations(source, "--json", "status"), cwd=source, env=_automations_env(source), check=False)
    if component_id == "ai-verse-multiple-bots" and revision in SUPPORTED_BOTS_REVISIONS:
        return run(_bots(source, "status", "--mode", "os", "--root", str(root)), cwd=source, check=False)
    if component_id == "ai-verse-token" and revision == PUBLIC_BETA_TOKEN:
        return run(_token(source, "status", "--root", str(root), "--json"), cwd=source, check=False)
    raise UnsupportedLifecycle(f"no trusted status adapter for {component_id}")


def owner_doctor(component_id: str, *, root: Path, source: Path, revision: str, state: StateStore) -> CommandResult:
    if component_id == "ai-verse-os" and _is_public_beta_os(revision):
        return run([
            _node(), str(root / "bin" / "ai-verse-os.mjs"),
            "doctor", "--dir", str(root), "--json",
        ], cwd=root, check=False)
    if component_id == "ai-verse-brain" and _is_public_beta_brain(revision):
        return run([str(_brain_executable(state, revision)), "doctor", str(root), "--json"], check=False)
    if component_id == "ai-verse-memory" and revision in SUPPORTED_MEMORY_REVISIONS:
        return run(_memory_component(source, root, "doctor"), cwd=source, check=False)
    if component_id == "ai-verse-skills":
        if revision in SUPPORTED_SKILLS_REVISIONS:
            return run(_skills(source, "doctor", "--depth", "system", "--json"), cwd=source, check=False)
        return run(_skills(source, "doctor", "--readiness"), cwd=source, check=False)
    if component_id == "ai-verse-data":
        return run([
            _node(), str(source / "dist" / "src" / "cli.js"),
            "doctor", "--root", str(root), "--json",
        ], cwd=source, check=False)
    if component_id == "ai-verse-gateway" and revision in SUPPORTED_GATEWAY_REVISIONS:
        return run(_gateway(source, "doctor", "--json"), cwd=source, check=False)
    if component_id == "ai-verse-automations" and revision in SUPPORTED_AUTOMATIONS_REVISIONS:
        return run(_automations(source, "--json", "doctor"), cwd=source, env=_automations_env(source), check=False)
    if component_id == "ai-verse-multiple-bots" and revision in SUPPORTED_BOTS_REVISIONS:
        return run(_bots(source, "doctor", "--mode", "os", "--root", str(root)), cwd=source, check=False)
    if component_id == "ai-verse-token" and revision == PUBLIC_BETA_TOKEN:
        return run(_token(source, "doctor", "--root", str(root), "--json"), cwd=source, check=False)
    return owner_status(component_id, root=root, source=source, revision=revision, state=state)


def owner_enablement(
    component_id: str,
    action: str,
    *,
    root: Path,
    source: Path,
    revision: str,
    state: StateStore,
) -> CommandResult:
    if action not in {"enable", "disable"}:
        raise ValueError(action)

    if component_id == "ai-verse-memory":
        if revision in SUPPORTED_MEMORY_REVISIONS:
            return run(_memory_component(source, root, action), cwd=source)
        if not (root / "AI-VERSE.yaml").is_file():
            raise UnsupportedLifecycle(
                "the frozen Memory release exposes enable/disable only for native AI-Verse OS attachment"
            )
        return run([
            sys.executable,
            str(source / "scripts" / "install.py"),
            "--target",
            str(root),
            "--source-dir",
            str(source),
            "--action",
            action,
        ])

    if component_id == "ai-verse-skills" and revision in SUPPORTED_SKILLS_REVISIONS:
        return run(_skills(source, action, "--json"), cwd=source)

    if component_id == "ai-verse-data":
        return run([
            _node(), str(source / "dist" / "src" / "cli.js"),
            action, "--root", str(root), "--json",
        ], cwd=source)

    if component_id == "ai-verse-brain":
        if _is_public_beta_brain(revision):
            return run([
                str(_brain_executable(state, revision)),
                action, str(root), "--apply", "--json",
            ])
        raise UnsupportedLifecycle(
            "the frozen Brain release is not exposed for disable through Distribution because it has no matching owner-controlled enable route"
        )

    if component_id == "ai-verse-gateway" and revision in SUPPORTED_GATEWAY_REVISIONS:
        return run(_gateway(source, action, "--json"), cwd=source)
    if component_id == "ai-verse-automations" and revision in SUPPORTED_AUTOMATIONS_REVISIONS:
        return run(_automations(source, "--json", action), cwd=source, env=_automations_env(source))
    if component_id == "ai-verse-token" and revision == PUBLIC_BETA_TOKEN:
        return run(_token(source, action, "--root", str(root), "--json"), cwd=source)
    raise UnsupportedLifecycle(
        f"{component_id}@{revision[:12]} does not expose an owner-controlled {action} command in this release"
    )


def owner_uninstall(component_id: str, *, root: Path, source: Path, revision: str, state: StateStore) -> CommandResult:
    if component_id == "ai-verse-brain":
        if _is_public_beta_brain(revision):
            return run([
                str(_brain_executable(state, revision)),
                "uninstall", str(root), "--apply", "--json",
            ])
        if not (root / "AI-VERSE.yaml").is_file():
            raise UnsupportedLifecycle(
                "the frozen Brain release does not expose a standalone uninstall; canonical Brain state is preserved"
            )
        return run([str(_brain_executable(state, revision)), "detach", str(root), "--apply"])
    if component_id == "ai-verse-memory":
        if revision in SUPPORTED_MEMORY_REVISIONS:
            return run(_memory_component(source, root, "uninstall"), cwd=source)
        if not (root / "AI-VERSE.yaml").is_file():
            raise UnsupportedLifecycle(
                "the frozen Memory release does not expose a standalone uninstall; canonical Memory state is preserved"
            )
        return run([
            sys.executable, str(source / "scripts" / "install.py"),
            "--target", str(root), "--source-dir", str(source), "--action", "detach",
        ])
    if component_id == "ai-verse-skills":
        if revision in SUPPORTED_SKILLS_REVISIONS:
            return run(_skills(source, "uninstall", "--json"), cwd=source)
        return run(_skills(source, "uninstall"), cwd=source)
    if component_id == "ai-verse-data":
        return run([
            _node(), str(source / "dist" / "src" / "cli.js"),
            "uninstall", "--root", str(root), "--json",
        ], cwd=source)
    if component_id == "ai-verse-gateway" and revision in SUPPORTED_GATEWAY_REVISIONS:
        return run(_gateway(source, "uninstall", "--json"), cwd=source)
    if component_id == "ai-verse-automations" and revision in SUPPORTED_AUTOMATIONS_REVISIONS:
        return run(_automations(source, "--json", "uninstall"), cwd=source, env=_automations_env(source))
    if component_id == "ai-verse-multiple-bots" and revision in SUPPORTED_BOTS_REVISIONS:
        return run(_bots(source, "os", "uninstall", "--root", str(root)), cwd=source)
    if component_id == "ai-verse-token" and revision == PUBLIC_BETA_TOKEN:
        return run(_token(source, "uninstall", "--root", str(root), "--json"), cwd=source)
    if component_id == "ai-verse-os":
        raise UnsupportedLifecycle(
            "Distribution will not delete the AI-Verse OS host root because it may contain user-owned canonical state"
        )
    raise UnsupportedLifecycle(f"no trusted uninstall adapter for {component_id}")


def owner_update(component_id: str, *, root: Path, source: Path, revision: str, state: StateStore) -> Optional[CommandResult]:
    if component_id == "ai-verse-brain":
        if _is_public_beta_brain(revision):
            return run([
                str(_brain_executable(state, revision)),
                "update", str(root), "--apply", "--json",
            ])
        return run([str(_brain_executable(state, revision)), "migrate", str(root), "--apply"])
    if component_id == "ai-verse-memory":
        if revision in SUPPORTED_MEMORY_REVISIONS:
            return run(_memory_component(source, root, "update"), cwd=source)
        return run([
            sys.executable, str(source / "scripts" / "install.py"),
            "--target", str(root), "--source-dir", str(source),
        ])
    if component_id == "ai-verse-skills":
        if revision in SUPPORTED_SKILLS_REVISIONS:
            result = fetch_skills(source, "update", "--json", runner=run)
        else:
            result = fetch_skills(source, "update", runner=run)
        list_skills_for_chats(source, root)
        return result
    if component_id == "ai-verse-data":
        return run([
            _node(), str(source / "dist" / "src" / "cli.js"),
            "update", "--root", str(root), "--json",
        ], cwd=source)
    if component_id == "ai-verse-gateway" and revision in SUPPORTED_GATEWAY_REVISIONS:
        return run(_gateway(source, "update", "--json"), cwd=source)
    if component_id == "ai-verse-automations" and revision in SUPPORTED_AUTOMATIONS_REVISIONS:
        return run(_automations(source, "--json", "update"), cwd=source, env=_automations_env(source))
    if component_id == "ai-verse-multiple-bots" and revision in SUPPORTED_BOTS_REVISIONS:
        return run(_bots(source, "update", "--mode", "os", "--root", str(root)), cwd=source)
    if component_id == "ai-verse-token" and revision == PUBLIC_BETA_TOKEN:
        return run(_token(source, "update", "--root", str(root), "--json"), cwd=source)
    if component_id == "ai-verse-os":
        return None
    raise UnsupportedLifecycle(f"no trusted update adapter for {component_id}")
