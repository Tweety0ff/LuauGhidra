import unittest
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / "runtime" / "envlog.luau").read_text(encoding="utf-8")


class RuntimeDiagnosticsTests(unittest.TestCase):
    def test_unknown_global_records_first_read_site(self):
        self.assertIn("R.unknownGlobalSites = {}", SOURCE)
        self.assertIn('debug.info(2, "s")', SOURCE)
        self.assertIn('debug.info(2, "l")', SOURCE)
        self.assertIn("first read at ", SOURCE)

    def test_unknown_roblox_members_are_reported_without_changing_fallback(self):
        self.assertIn("remember(R.apiUnknownMembers, cls .. \".\" .. k)", SOURCE)
        self.assertIn("permissive proxy fallback used", SOURCE)
        self.assertIn("if isMethodName(k) and info.tname ~= \"table\" then", SOURCE)

    def test_tamper_attribution_tolerates_missing_entry_ring(self):
        self.assertIn('local ent = R.rawget(E, "__ENT")', SOURCE)
        self.assertIn('if R.type(ent) ~= "table" or R.type(ent.n) ~= "number" or ent.n < 2 then return end', SOURCE)

    def test_tamper_events_and_missing_attribution_are_reported(self):
        self.assertIn("anti-tamper buffer guard event(s) suppressed", SOURCE)
        self.assertIn("anti-tamper trigger attribution unavailable", SOURCE)

    def test_datamodel_identity_properties_are_not_exposed_on_every_instance(self):
        self.assertIn('if p == GAMEP or info.className == "DataModel" then', SOURCE)
        self.assertIn('if k == "JobId" then return CFG.__superz_job_id', SOURCE)

    def test_getservice_rejects_known_non_service_classes(self):
        self.assertIn("R.SERVICE_CLASSES = {}", SOURCE)
        self.assertIn("return API.classes[name] ~= nil and R.SERVICE_CLASSES[name] == true", SOURCE)
        self.assertIn('if R.type(svc) == "string" and not R.isServiceClass(svc) then', SOURCE)
        self.assertIn('if name == "FindService" then return nil end', SOURCE)

    def test_getservice_allowlist_includes_core_services(self):
        for name in ("Workspace", "Players", "RunService", "ReplicatedStorage",
                     "ServerStorage", "ServerScriptService", "HttpService", "TweenService"):
            self.assertIn('"' + name + '"', SOURCE)

    def test_tamper_guard_uses_signed_and_unsigned_integer_ranges(self):
        self.assertIn('(nm == "writei8" and (v > 127 or v < -128))', SOURCE)
        self.assertIn('(nm == "writeu8" and (v > 255 or v < 0))', SOURCE)
        self.assertIn('(nm == "writei16" and (v > 32767 or v < -32768))', SOURCE)
        self.assertIn('(nm == "writeu16" and (v > 65535 or v < 0))', SOURCE)
        self.assertIn('if R.type(v) == "number"\n', SOURCE)


    def test_buffer_oob_diagnostics_report_the_failing_api_call(self):
        def require_fragment(fragment):
            self.assertTrue(
                fragment in SOURCE,
                f"missing source fragment: {fragment!r}",
            )

        require_fragment('if CFG.debug_pcall then')
        require_fragment('local bufferIds = {}')
        require_fragment('local bufferHistoryById = {}')
        require_fragment('local sameBufferIndex = nil')
        require_fragment('sameBufferIndex = #sameBuffer')
        require_fragment('if #sameBuffer > 256 then')
        require_fragment('sameBufferIndex -= 1')
        require_fragment('local resultText = nil')
        require_fragment('sameBuffer[sameBufferIndex] = call .. " => " .. resultText')
        require_fragment('local callerName = nil')
        require_fragment('debug.info(2, "sln")')
        require_fragment('call = call .. " @" .. R.tostring(callerName)')
        require_fragment('[same-buffer-history id=')
        require_fragment('R.rawget(bufferIds, v)')
        require_fragment('R.rawset(bufferIds, v, id)')
        require_fragment('"buffer(id=" .. R.tostring(id) .. ",len="')
        require_fragment('local methodName, original = name, fn')
        require_fragment('"[buffer-fail] "')
        require_fragment('.. " error=" .. R.tostring(err)')
        require_fragment('R.error(detail, 0)')
        require_fragment('if methodName == "readstring" then')
        require_fragment('[buffer-callers=')
        require_fragment('local callerFn = debug.info(level, "f")')
        require_fragment('argcInfo, isVararg = debug.info(callerFn, "a")')
        require_fragment('local callerArgs, callerVararg = nil, nil')
        require_fragment('call = call .. "[args=" .. R.tostring(callerArgs)')
        require_fragment('[args=')
        require_fragment('debug.info(level, "sln")')
        require_fragment('" [buffer-range offset="')
        require_fragment('" available="')
        require_fragment('" bufferLen="')
        require_fragment('" [buffer-window start="')
        require_fragment('" decimal="')
        require_fragment('R.pcall(buffer.readu8, argv[1], pos)')

    def test_runtime_helpers_use_r_namespace_to_preserve_local_registers(self):
        for name in (
            "p2dKey", "SCHEDULED", "scheduleSequence", "queueThread",
            "SERVICE_CLASSES", "isServiceClass", "isInParentChain",
            "fireHierarchySignal", "fireDescendantSignal", "subtree",
            "unknownGlobalSites",
        ):
            self.assertRegex(SOURCE, r"(?m)^R\." + name + r"\s*=")
            self.assertNotRegex(
                SOURCE,
                r"(?m)^local(?: function)?\s+" + name + r"\b",
            )


if __name__ == "__main__":
    unittest.main()
