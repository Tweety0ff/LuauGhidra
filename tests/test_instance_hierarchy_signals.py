import unittest
from pathlib import Path


ENVLOG = Path(__file__).resolve().parents[1] / "runtime" / "envlog.luau"


class InstanceHierarchySignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = ENVLOG.read_text(encoding="utf-8")

    def test_connections_keep_signal_identity_and_once_state(self):
        self.assertIn('signalKey = eventMeta and eventMeta.signalKey', self.source)
        self.assertIn('once = eventMeta and eventMeta.once or false', self.source)
        self.assertIn('rec.handler = h', self.source)
        self.assertIn('rec.handler.connection = conn', self.source)

    def test_parent_changes_dispatch_only_matching_signal(self):
        self.assertIn('local function fireHierarchySignal(instance, signalName, ...)', self.source)
        self.assertIn('if h.signalKey == signalKey and connected and not h.fired then', self.source)
        self.assertIn('fireHierarchySignal(old, "ChildRemoved", child)', self.source)
        self.assertIn('fireHierarchySignal(parent, "ChildAdded", child)', self.source)
        self.assertIn('fireHierarchySignal(node, "AncestryChanged", node, INFO[node].props.Parent)', self.source)

    def test_descendant_events_cover_moved_subtree(self):
        self.assertIn('local function subtree(root)', self.source)
        self.assertIn('for _, node in moved do fireDescendantSignal(old, "DescendantRemoving", node) end', self.source)
        self.assertIn('for _, node in moved do fireDescendantSignal(parent, "DescendantAdded", node) end', self.source)

    def test_once_disconnects_and_does_not_fire_twice(self):
        self.assertIn('if h.once then', self.source)
        self.assertIn('h.fired = true', self.source)
        self.assertIn('INFO[conn].props.Connected = false', self.source)
        self.assertIn('and not h.fired then', self.source)

    def test_hierarchy_signal_propagates_abort_from_run_in_block(self):
        signal = self.source[self.source.index('local function fireHierarchySignal(instance, signalName, ...)'):self.source.index('local function fireDescendantSignal', self.source.index('local function fireHierarchySignal(instance, signalName, ...)'))]
        self.assertIn('local ok, result = R.pcall(runInBlock', signal)
        self.assertIn('result[1] == false and result[2]', signal)
        self.assertIn('if handlerError == ABORT then R.error(ABORT, 0) end', signal)

    def test_hierarchy_handlers_are_not_replayed_at_final_flush(self):
        run_handlers = self.source[self.source.index('local function runHandlers()'):self.source.index('local function runDeferred()', self.source.index('local function runHandlers()'))]
        self.assertIn('h.signalName == "AncestryChanged"', run_handlers)
        self.assertIn('h.signalName == "DescendantRemoving"', run_handlers)
        self.assertIn('if not hierarchy then', run_handlers)


if __name__ == "__main__":
    unittest.main()
