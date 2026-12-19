---
name: verify
description: "Before saying something is done, fixed or working, run the check and show the result; if it can't be checked, say so. Use when: you're about to finish a task, say a bug is fixed or that something passes, say something is already done, already exists or is already in production, say a bug doesn't reproduce or that a text is a verbatim copy of a source, or before a commit or PR."
---

# Verify before done

> **CONCEPT:** no "done" without a check run in that same message and its output read; what can't be checked is said out loud. It stops the agent from claiming a success it never saw.

> **TEMPLATE · FILL-IN** each section. Full example: [examples/skills/verify](../../../examples/skills/verify/SKILL.md). Once filled in, delete this block.

## Before claiming anything
<!-- FILL-IN: the steps. E.g.: pick the check that proves it, run it now, read the whole output, say it with the evidence. -->

## How much evidence, by zone

The zone changes how much you check, not the rule: no "done" without a check run now.

| Zone | Evidence |
|---|---|
| Almost nothing | A look and the sensor |
| Annoying | A real check of what was asked |
| Expensive | The plan's EVIDENCE, run and shown |
| Irreversible | The same, and what has no way back is run by the user |

## What proves each thing

| Claim | Evidence | Doesn't count |
|---|---|---|
| Fits the stack and compiles | `py -3 <HARNESS>\personal\scripts\check.py` (no files: what changed in git): 0 errors | "I did it carefully" |
| <!-- FILL-IN: e.g. Tests pass --> | <!-- the test command, 0 failures --> | <!-- "they should pass" --> |
| Bug fixed | a test that failed before the fix and passes now (if the project has tests); if not, the original steps | "I changed the code" |
| Something is "already there", even in production | `git branch -a --contains <sha>`: say which branch | the commit on your branch |
| It doesn't reproduce | the ticket's steps with its user or role, its screen and its data, and what you see; if you can't log in with that profile, say so | trying another profile and ruling it out |
| There was a plan with its list of checks | go through all of it, the original symptom first; the ones you can't, under "Not checked" | checking what's visible |
| The user ran the check | it doesn't count as yours: ask them for the request and the response, or repeat it yourself | "since it stopped giving 403, it's validated" |
| You say you didn't do something (didn't send, didn't save, didn't touch) | reread your calls and their output (and Network if it was in the browser) | "without clicking Send" after a `submit()` |
| A new guard (a block, a permission, a validation) | try it also with the case that must keep passing, with real data | checks with fake objects (in a real session it blocked every row it had to let through) |

## Testing locally
<!-- FILL-IN: no credentials (if a test needs a password, ask the user to step in). Local URL and who starts the server, where the database connection is read from, useful data. -->

## In the browser
<!-- FILL-IN (if the agent uses one). E.g.: list the open tabs first and work in the one already open, the one in front of the user; the tab is the user's; the user's screen too (no desktop screenshots, no listing or switching their windows unless asked); intercept requests in another tab; after 3 failed attempts, stop. -->

## If it can't be checked
<!-- FILL-IN: how to say it. E.g. "Checked: … / Not checked: …, because …". -->

## Red flags
<!-- FILL-IN: 2-3. E.g.: "should work"; "Done!" before running anything; trusting a subagent without the diff. -->
