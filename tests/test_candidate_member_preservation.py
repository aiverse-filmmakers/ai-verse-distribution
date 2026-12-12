"""Release-fixture preservation admits only verified new owner routing metadata."""
import importlib.util
from pathlib import Path
import sys
import hashlib
import unittest

ACCEPTANCE = Path(__file__).parent / "acceptance"
sys.path.insert(0, str(ACCEPTANCE))
spec = importlib.util.spec_from_file_location("shared_candidate_preservation", ACCEPTANCE / "core_update_candidate_acceptance.py")
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class MemberPreservationAcceptanceTests(unittest.TestCase):
    def before(self):
        return {"local_skills": {".aiverse/generations/prior/SKILL.md": {"type":"file", "sha256":"original"}, ".aiverse/active.json": {"type":"file", "sha256":"pointer"}}}

    def check(self, before, after, admitted=()):
        fixture._require_skills_generation_preserved(before, after, prior_generation_id="prior", active_generation_id="prior", admitted_new_metadata=admitted)

    def test_unchanged_generation_is_preserved(self):
        self.check(self.before(), self.before())

    def test_unrecognized_new_file_is_refused(self):
        after=self.before();after["local_skills"]["unknown.json"]={"type":"file"}
        with self.assertRaises(RuntimeError): self.check(self.before(),after)

    def test_new_route_requires_explicit_owner_admission(self):
        after=self.before();after["local_skills"][".aiverse/learning/member-library.json"]={"type":"file"}
        with self.assertRaises(RuntimeError): self.check(self.before(),after)
        self.check(self.before(),after,(".aiverse/learning/member-library.json",))

    def test_admitted_new_route_never_allows_old_content_changes(self):
        after=self.before();after["local_skills"][".aiverse/generations/prior/SKILL.md"]["sha256"]="modified"
        after["local_skills"][".aiverse/learning/member-library.json"]={"type":"file"}
        with self.assertRaises(RuntimeError): self.check(self.before(),after,(".aiverse/learning/member-library.json",))

    def test_arbitrary_metadata_exception_is_refused(self):
        with self.assertRaises(RuntimeError): self.check(self.before(),self.before(),("unknown.json",))

class OwnerMetadataReconciliationTests(unittest.TestCase):
    def metadata(self):
        return {"integration.json":{"action":"enabled","schema_version":1,"updated_at":"2026-10-22T00:00:00Z"},
                "setup.json":{"verified_generation_id":"prior","authority_transfer":False,"authorization_granted":False,"permissions_granted":False,"learning_mode":"propose","setup_at":"2026-10-22T00:00:00Z"}}

    def test_timestamp_and_exact_generation_refresh_are_admitted(self):
        old=self.metadata();new=self.metadata();new["setup.json"]["verified_generation_id"]="active"
        new["setup.json"]["setup_at"]="2026-10-23T00:00:00Z"
        self.assertEqual(len(fixture._verified_skills_owner_metadata(old,new,"prior","active")),2)

    def test_learning_policy_change_is_refused(self):
        old=self.metadata();new=self.metadata();new["setup.json"]["learning_mode"]="auto"
        with self.assertRaises(RuntimeError):fixture._verified_skills_owner_metadata(old,new,"prior","prior")

    def test_enablement_change_is_refused(self):
        old=self.metadata();new=self.metadata();new["integration.json"]["action"]="disabled"
        with self.assertRaises(RuntimeError):fixture._verified_skills_owner_metadata(old,new,"prior","prior")

    def test_permission_expansion_is_refused(self):
        old=self.metadata();new=self.metadata();new["setup.json"]["permissions_granted"]=True
        with self.assertRaises(RuntimeError):fixture._verified_skills_owner_metadata(old,new,"prior","prior")

class ShippedFileUpdateTests(unittest.TestCase):
    def test_only_exact_release_bytes_are_admitted(self):
        def record(data): return {"type": "file", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        old, new = {"guide.md": b"old"}.get, {"guide.md": b"new"}.get
        admit = fixture._admit_shipped_file_updates
        self.assertEqual(admit({"guide.md": record(b"old")}, {"guide.md": record(b"new")}, old, new),
                         {"guide.md": record(b"new")})
        for name, before, after in (("guide.md", b"member edit", b"new"), ("guide.md", b"old", b"other"),
                                    ("notes.md", b"old", b"new")):
            with self.subTest(name=name, before=before):
                self.assertEqual(admit({name: record(before)}, {name: record(after)}, old, new), {name: record(before)})
        self.assertEqual(admit({"guide.md": record(b"old")}, {}, old, new), {"guide.md": record(b"old")})

class ExtensionRegistrySerializationTests(unittest.TestCase):
    def value(self):
        return {"schema_version":"1.0","extensions":{"member":{"enabled":False,"custom":{"preserve":"yes"}}}}

    def test_same_values_allow_json_formatting_change_only(self):
        before={"files":{".aiverse/extensions/registry.json":{"sha256":"compact"},"member.txt":{"sha256":"exact"}}}
        after={"files":{".aiverse/extensions/registry.json":{"sha256":"pretty"},"member.txt":{"sha256":"exact"}}}
        admitted=fixture._admit_registry_serialization(self.value(),self.value(),before,after)
        self.assertEqual(admitted["files"]["member.txt"],before["files"]["member.txt"])
        self.assertEqual(before["files"][".aiverse/extensions/registry.json"]["sha256"],"compact")
        self.assertEqual(admitted["files"][".aiverse/extensions/registry.json"]["sha256"],"pretty")

    def test_dropped_custom_registration_field_is_refused(self):
        after=self.value();del after["extensions"]["member"]["custom"]
        with self.assertRaises(RuntimeError):fixture._admit_registry_serialization(self.value(),after,{}, {})

    def test_disabled_extension_cannot_be_enabled(self):
        after=self.value();after["extensions"]["member"]["enabled"]=True
        with self.assertRaises(RuntimeError):fixture._admit_registry_serialization(self.value(),after,{}, {})

    def test_verified_helper_refresh_admits_only_its_exact_registration(self):
        before = self.value()
        before["extensions"]["helper"] = {"enabled": True, "build": "old"}
        after = self.value()
        after["extensions"]["helper"] = {"enabled": True, "build": "admitted"}
        snapshot = {"files": {".aiverse/extensions/registry.json": {"sha256": "registry"}}}
        expected = {"helper": {"enabled": True, "build": "admitted"}}
        fixture._admit_registry_serialization(before, after, snapshot, snapshot,
                                              admitted_extensions=expected)
        after["extensions"]["member"]["enabled"] = True
        with self.assertRaises(RuntimeError):
            fixture._admit_registry_serialization(before, after, snapshot, snapshot,
                                                  admitted_extensions=expected)

    def test_only_the_exact_new_version_of_a_named_part_is_admitted(self):
        before = self.value()
        before["extensions"]["part"] = {"enabled": True, "version": "1", "note": "member"}
        snapshot = {"files": {".aiverse/extensions/registry.json": {"sha256": "registry"}}}
        after = self.value()
        after["extensions"]["part"] = {"enabled": True, "version": "2", "note": "member"}
        fixture._admit_registry_serialization(before, after, snapshot, snapshot, admitted_versions={"part": "2"})
        changed_note = self.value()
        changed_note["extensions"]["part"] = {"enabled": True, "version": "2"}
        for versions, document in (({}, after), ({"part": "3"}, after), ({"absent": "2"}, after),
                                   ({"part": "2"}, changed_note)):
            with self.subTest(versions=versions), self.assertRaises(RuntimeError):
                fixture._admit_registry_serialization(before, document, snapshot, snapshot,
                                                      admitted_versions=versions)

    def test_refresh_cannot_admit_an_absent_helper_or_another_build(self):
        before = self.value()
        snapshot = {"files": {".aiverse/extensions/registry.json": {"sha256": "registry"}}}
        with self.assertRaises(RuntimeError):
            fixture._admit_registry_serialization(before, before, snapshot, snapshot,
                                                  admitted_extensions={"absent": {"build": "admitted"}})
        before["extensions"]["helper"] = {"build": "old"}
        after = self.value()
        after["extensions"]["helper"] = {"build": "unexpected"}
        with self.assertRaises(RuntimeError):
            fixture._admit_registry_serialization(before, after, snapshot, snapshot,
                                                  admitted_extensions={"helper": {"build": "admitted"}})
