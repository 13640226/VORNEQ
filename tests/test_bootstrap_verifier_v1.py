import hashlib, importlib.util, pathlib, unittest
MODULE=pathlib.Path(__file__).parents[1]/"scripts"/"bootstrap_verifier_v1.py"
SPEC=importlib.util.spec_from_file_location("bootstrap_verifier_v1",MODULE)
MOD=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(MOD)
class BootstrapVerifierV1Tests(unittest.TestCase):
    def test_git_blob_sha(self):
        data=b"hello\n"; self.assertEqual(MOD.git_blob_sha(data),hashlib.sha1(b"blob 6\0hello\n").hexdigest())
    def test_python_parse_only(self):
        r=MOD.analyze("candidate.py",b"import os\nprint('not run')\n")
        self.assertEqual(r[0]["status"],"PASS"); self.assertIn("no import/exec",r[0]["detail"])
    def test_python_syntax_error(self):
        self.assertEqual(MOD.analyze("candidate.py",b"def broken(:\n pass\n")[0]["status"],"FAIL")
    def test_binary_indeterminate(self):
        self.assertEqual(MOD.analyze("candidate.bin",b"\xff\x00")[0]["status"],"INDETERMINATE")
    def test_lfs_not_followed(self):
        r=MOD.analyze("candidate.bin",b"version https://git-lfs.github.com/spec/v1\n")
        self.assertEqual(r[0]["status"],"INDETERMINATE")
    def test_repo_validation(self):
        for value in ("../VORNEQ","owner/../VORNEQ","owner//VORNEQ","owner/VORNEQ/extra"):
            with self.subTest(value=value), self.assertRaises(ValueError): MOD.safe_repo(value)
    def test_regular_blob_modes_accepted(self):
        for mode in ("100644","100755"):
            with self.subTest(mode=mode):
                self.assertTrue(MOD.is_regular_blob_entry({"type":"blob","mode":mode}))
    def test_non_regular_and_unknown_modes_rejected(self):
        for entry in (
            {"type":"blob","mode":"120000"},
            {"type":"commit","mode":"160000"},
            {"type":"tree","mode":"040000"},
            {"type":"blob","mode":"100664"},
            {"type":"blob"},
            None,
        ):
            with self.subTest(entry=entry):
                self.assertFalse(MOD.is_regular_blob_entry(entry))
if __name__=="__main__": unittest.main()
