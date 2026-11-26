"""Generic planning scaffold; not distilled from unavailable Opus trajectories.

No task IDs, evaluator access, saved solutions, retrieval or paid model calls.
The initial experiment changes planning only; routing remains Holo Probe.
"""

LOCAL_PLAN_GUIDE = """Build your own short plan from the task and visible starting state.
In your first response, include at most four short milestones in assistant text alongside
one ordinary action. Each milestone needs an observable completion condition. Keep that
plan in the conversation; revise it when the screen contradicts an assumption.

Before editing: identify the target object, current state, requested changes, and required
output location. Inspect missing prerequisites rather than inventing them. Preserve properties
that the task does not ask to change. Compare actual before/after values, not just labels like
'correct'. A conflicting value or visible result stays unresolved even if an action succeeded.

During execution: distinguish attempted actions from observed effects. For the current
milestone, report the actual visible evidence through progress. Use NOT_MET for a visible
contradiction. If the relevant setting is hidden, inspect it using an ordinary action;
use UNCERTAIN until it can be observed. Keep checkpoint names stable across that inspection.

Before completion: save to the requested location and inspect the result or reopen the relevant
setting when needed. Check each requested property, not merely that a file or object exists.
Never treat successful dispatch, your own prior claim, or absence of an error as proof.
If inspection establishes the task is impossible, explain the observable blocker honestly.
"""
