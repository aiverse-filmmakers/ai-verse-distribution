from __future__ import annotations

import contextlib
import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from aiverse_distribution import adapters, project_install
from aiverse_distribution.orchestrator import Orchestrator
from aiverse_distribution.process import CommandResult, ProcessError

PARTIAL = "Skipped, never installed before (2): hyperframes, media-use\nEverything else is installed."


class Runner:
    def __init__(self, *codes, stdout=PARTIAL):
        self.codes, self.stdout, self.limits = list(codes), stdout, []

    def __call__(self, argv, *, cwd=None, env=None):
        self.limits.append(env["AIVERSE_GIT_TIMEOUT"])
        code = self.codes.pop(0)
        if code:
            raise ProcessError(argv, code, self.stdout, "")
        return CommandResult(list(argv), 0, "{}", "")


class SkillsPartialDownloadTests(unittest.TestCase):
    def fetch(self, runner, *args, env=None):
        err = io.StringIO()
        with patch.dict(os.environ, env or {}), contextlib.redirect_stderr(err):
            if env is None:
                os.environ.pop("AIVERSE_GIT_TIMEOUT", None)
            result = adapters.fetch_skills(Path("source"), *args, runner=runner)
        return result, err.getvalue()

    def test_good_download_runs_once_and_says_nothing(self):
        runner = Runner(0)
        result, said = self.fetch(runner, "install")
        self.assertEqual((result.returncode, said, runner.limits), (0, "", ["300"]))

    def test_a_stall_is_retried_with_more_time(self):
        runner = Runner(3, 0)
        result, said = self.fetch(runner, "install")
        self.assertEqual((result.returncode, said, runner.limits), (0, "", ["300", "900"]))

    def test_still_missing_names_the_skills_and_carries_on(self):
        for args, stdout in ((("install",), PARTIAL), (("update", "--json"), '{"failed_packages": ["hyperframes", "media-use"]}')):
            result, said = self.fetch(Runner(3, 3, stdout=stdout), *args)
            self.assertEqual(result.returncode, 3)
            self.assertIn("(hyperframes, media-use)", said)
            self.assertIn("aiverse component update ai-verse-skills", said)
            self.assertEqual(said.count("\n"), 1)

    def test_every_other_failure_still_stops(self):
        for code in (1, 2, 4):
            runner = Runner(code)
            with self.assertRaises(ProcessError):
                self.fetch(runner, "install")
            self.assertEqual(len(runner.limits), 1)

    def test_a_chosen_limit_is_respected(self):
        runner = Runner(3, 0)
        self.fetch(runner, "install", env={"AIVERSE_GIT_TIMEOUT": "50"})
        self.assertEqual(runner.limits, ["50", "50"])

    def test_first_install_and_update_use_it(self):
        with patch("aiverse_distribution.orchestrator.run", Runner(3, 0)) as runner:
            Orchestrator.__new__(Orchestrator)._prepare_skills(Path("source"))
        self.assertEqual(runner.codes, [])
        with patch("aiverse_distribution.adapters.run", Runner(3, 0)) as runner, patch(
            "aiverse_distribution.adapters.list_skills_for_chats"
        ) as listed:
            adapters.owner_update("ai-verse-skills", root=Path("os"), source=Path("source"), revision="x", state=None)
        self.assertEqual(runner.codes, [])
        listed.assert_called_once()

    def test_project_install_passes_the_note_on(self):
        note = adapters.PARTIAL_SKILLS_NOTE + " (hyperframes)."
        done = CommandResult([], 0, "{}", "other noise\n" + note + "\n")
        err = io.StringIO()
        with patch.object(project_install, "run", return_value=done), contextlib.redirect_stderr(err):
            project_install._child_json(Path("python"), ["install"], {})
        self.assertEqual(err.getvalue(), note + "\n")


if __name__ == "__main__":
    unittest.main()
