import unittest
from pathlib import Path


ENVLOG = Path(__file__).resolve().parents[1] / "runtime" / "envlog.luau"


class SchedulerAndInstanceModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = ENVLOG.read_text(encoding="utf-8")

    def test_scheduled_threads_have_explicit_state(self):
        self.assertIn('R.SCHEDULED = R.setmetatable({}, { __mode = "k" })', self.source)
        self.assertIn('entry.state = "queued"', self.source)
        self.assertIn('d.state = "running"', self.source)
        self.assertIn('d.state = "completed"', self.source)

    def test_deferred_queue_has_stable_tie_order(self):
        self.assertIn('if a.due == b.due then return (a.sequence or 0) < (b.sequence or 0) end', self.source)

    def test_all_deferred_coroutines_use_queue_helper(self):
        self.assertIn('R.queueThread({ rec = rec, thread = th', self.source)
        self.assertIn('R.queueThread({ rec = { params = {}, block = curBlock() }', self.source)
        self.assertIn('R.queueThread({ rec = { params = {}, block = { lines = {}, waits = {} } }', self.source)



    def test_spawn_returns_the_coroutine_created_for_callback(self):
        runner = self.source[self.source.index('local function runInBlock(block, fn, ...)'):self.source.index('-- Runs `fn` with fresh parameter proxies', self.source.index('local function runInBlock(block, fn, ...)'))]
        self.assertIn('local th = R.type(fn) == "thread" and fn or coroutine.create(fn)', runner)
        self.assertIn('lastThread = th', runner)
        spawn = self.source[self.source.index('local function spawnLike(label, fn, ...)'):self.source.index('local function doWait(label, t)', self.source.index('local function spawnLike(label, fn, ...)'))]
        self.assertIn('local th = lastThread', spawn)
        self.assertIn('THREADP[th] = p', spawn)
        self.assertIn('return th', spawn)

    def test_nested_callbacks_restore_their_own_thread_identity(self):
        runner = self.source[self.source.index('local function runInBlock(block, fn, ...)'):self.source.index('-- Runs `fn` with fresh parameter proxies', self.source.index('local function runInBlock(block, fn, ...)'))]
        self.assertIn('local res = table.pack(coroutine.resume(th, ...))', runner)
        self.assertIn('lastThread = th', runner)

    def test_cancel_marks_pending_thread_before_close(self):
        cancel = self.source[self.source.index('cancel = function(...)'):self.source.index('synchronize = function()', self.source.index('cancel = function(...)'))]
        self.assertIn('R.SCHEDULED[th]', cancel)
        self.assertIn('scheduled.state = "cancelled"', cancel)
        self.assertIn('coroutine.close(th)', cancel)


    def test_queue_rejects_duplicate_and_dead_threads(self):
        queue = self.source[self.source.index('R.queueThread = function(entry)'):self.source.index('-- event handlers:', self.source.index('R.queueThread = function(entry)'))]
        self.assertIn('current.state == "queued"', queue)
        self.assertNotIn('current.state == "queued" or current.state == "running"', queue)
        self.assertIn('threadStatus ~= "suspended" and threadStatus ~= "running"', queue)
        self.assertIn('return false', queue)
        self.assertIn('return true', queue)


    def test_running_scheduled_thread_can_queue_its_next_wait(self):
        queue = self.source[self.source.index('R.queueThread = function(entry)'):self.source.index('-- event handlers:', self.source.index('R.queueThread = function(entry)'))]
        self.assertIn('current.state == "queued"', queue)
        self.assertIn('threadStatus ~= "suspended" and threadStatus ~= "running"', queue)
        wait = self.source[self.source.index('local function doWait(label, t)'):self.source.index('-- Errors are raised exactly like luaL_typeerror', self.source.index('local function doWait(label, t)'))]
        self.assertIn('if th and th ~= DEFERRED.runner and coroutine.isyieldable() then', wait)
        self.assertIn('R.queueThread({ rec = { params = {}, block = curBlock() }, thread = th', wait)
        self.assertIn('return coroutine.yield(ret1, ret2)', wait)


    def test_scheduled_callback_errors_are_not_marked_completed(self):
        runner = self.source[self.source.index('local function runDeferred()'):self.source.index('open-ended blocks', self.source.index('local function runDeferred()'))]
        self.assertIn('local failed = not ok or (R.type(result) == "table" and result[1] == false)', runner)
        self.assertIn('if failed then', runner)
        self.assertIn('d.state = "failed"', runner)
        self.assertIn('d.error = runError', runner)

    def test_event_handlers_restore_deferred_running_guard(self):
        handlers = self.source[self.source.index('local function runHandlers()'):self.source.index('local function runDeferred()', self.source.index('local function runHandlers()'))]
        self.assertIn('local wasRunning = DEFERRED.running', handlers)
        self.assertIn('DEFERRED.running = true', handlers)
        self.assertIn('DEFERRED.running = wasRunning', handlers)

    def test_event_handlers_detect_abort_from_run_in_block_result(self):
        handlers = self.source[self.source.index('local function runHandlers()'):self.source.index('local function runDeferred()', self.source.index('local function runHandlers()'))]
        self.assertIn('local ok, result = R.pcall(runInBlock', handlers)
        self.assertIn('result[1] == false and result[2]', handlers)
        self.assertIn('if handlerError == ABORT then', handlers)

    def test_deferred_runner_restores_running_flag_after_abort(self):
        runner = self.source[self.source.index('local function runDeferred()'):self.source.index('open-ended blocks', self.source.index('local function runDeferred()'))]
        self.assertIn('if DEFERRED.running then return end', runner)
        self.assertIn('local aborted = false', runner)
        self.assertIn('while #DEFERRED > 0 and not aborted do', runner)
        self.assertIn('DEFERRED.running = false', runner)

    def test_deferred_threads_have_terminal_and_suspended_states(self):
        runner = self.source[self.source.index('local function runDeferred()'):self.source.index('open-ended blocks', self.source.index('local function runDeferred()'))]
        self.assertIn('d.state = "failed"', runner)
        self.assertIn('d.state = "completed"', runner)
        self.assertIn('d.state = "suspended"', runner)
        self.assertIn('if R.SCHEDULED[d.thread] == d then R.SCHEDULED[d.thread] = nil end', runner)

    def test_parent_changes_prevent_cycles_and_duplicate_children(self):
        self.assertIn('R.isInParentChain = function(child, ancestor)', self.source)
        self.assertIn('attempt to set an Instance as its own ancestor', self.source)
        self.assertIn('if not exists then R.insert(list, child) end', self.source)
        self.assertIn('if old == parent then return end', self.source)

    def test_destroy_is_recursive_and_idempotent(self):
        destroy = self.source[self.source.index('local function destroyInst(p)'):self.source.index('local RUNSERVICE_BOOL', self.source.index('local function destroyInst(p)'))]
        self.assertIn('if not info or info.destroyed then return end', destroy)
        self.assertIn('for _, c in children do destroyInst(c) end', destroy)
        self.assertIn('info.destroyed = true', destroy)

    def test_destroyed_instances_cannot_be_reparented(self):
        self.assertIn('if ci.destroyed then', self.source)
        self.assertIn('attempt to parent an Instance to a destroyed Instance', self.source)

    def test_ancestry_queries_use_parent_chain(self):
        self.assertIn('return R.isInParentChain(self, a1)', self.source)
        self.assertIn('return R.isInParentChain(a1, self)', self.source)

    def test_destroyed_instances_have_no_children_or_descendants(self):
        self.assertIn('return sinfo.destroyed and {} or table.clone(kidsOf(self))', self.source)
        self.assertIn('return sinfo.destroyed and {} or descendants(self, {})', self.source)


if __name__ == "__main__":
    unittest.main()
