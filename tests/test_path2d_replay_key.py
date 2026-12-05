import unittest
from pathlib import Path


ENVLOG = Path(__file__).resolve().parents[1] / "runtime" / "envlog.luau"


class Path2DReplayKeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = ENVLOG.read_text(encoding="utf-8")
        start = cls.source.index("R.p2dKey = function(name, args, self, sinfo)")
        end = cls.source.index("\nlocal function p2dEncode", start)
        cls.key_builder = cls.source[start:end]

    def test_unknown_frame_size_fails_closed(self):
        self.assertIn('return nil, "frame-size-unavailable"', self.key_builder)
        self.assertIn('return nil, "frame-size-unknown"', self.key_builder)

    def test_unknown_control_point_geometry_fails_closed(self):
        self.assertIn('return nil, "control-points-unknown"', self.key_builder)
        self.assertIn('return nil, "control-point-geometry-unknown"', self.key_builder)
        self.assertIn("local value = ctor.args[j]", self.key_builder)
        self.assertIn("addUDim2(value)", self.key_builder)

    def test_omitted_tangents_match_zero_defaults_in_curve_model(self):
        self.assertIn('if value == nil and j > 1 then', self.key_builder)
        self.assertIn('"udim2:0,0,0,0"', self.key_builder)
        self.assertIn('local left = c.args.n >= 2 and M.udim2(c.args[2]) or zero', self.source)
        self.assertIn('local right = c.args.n >= 3 and M.udim2(c.args[3]) or zero', self.source)

    def test_query_arguments_keep_their_values(self):
        self.assertIn('"arg:s:" .. #a .. ":" .. a', self.key_builder)
        self.assertIn('"arg:b:1"', self.key_builder)
        self.assertIn('"arg:b:0"', self.key_builder)
        self.assertIn('return nil, "query-argument-unknown"', self.key_builder)

    def test_replay_lookup_is_guarded_by_a_complete_key(self):
        self.assertIn(
            "local replayKey = R.p2dKey(name, args, self, sinfo)",
            self.source,
        )
        self.assertIn("local rec = replayKey and __P2D and __P2D[replayKey]", self.source)

    def test_capture_does_not_write_entries_without_a_complete_key(self):
        self.assertIn("if replayKey then", self.source)
        self.assertIn('R.insert(P2D_LOG, replayKey .. "\\t" .. R.concat(enc, "\\t"))', self.source)

    def test_unknown_geometry_is_reported_as_a_cache_miss(self):
        self.assertIn("if not rec then P2D_MISS = true end", self.source)


if __name__ == "__main__":
    unittest.main()
