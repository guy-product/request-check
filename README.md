# request-check

request-check is now part of [pm-code-answers](https://github.com/guy-product/pm-code-answers#check-a-list-of-customer-requests). This repo is archived.

Customers ask for things your product may already do. request-check looks for each top request in the product's code and tells you which to build, which to finish, and which customers just can't find.

| List | What the code says | What to do |
|---|---|---|
| Build it | No | Weigh it for the roadmap |
| Half there | Part of it, or only on a paid plan or behind a setting that is off | Finish it, or explain the plan |
| Already there | Yes | Help customers find it |
| Not sure | No answer held up | Ask an engineer. It is never counted as a no |

Within each list, requests keep your order. Each one shows the main finding with a code link, plus the accounts and a customer quote when you gave them. The rest is folded.

## See it

Three made-up requests, checked against [Unleash](https://github.com/Unleash/unleash), an open-source feature flag product:

```text
Build it        Text message alerts        nothing sends an SMS; Slack, Teams and webhooks do exist
Half there      Approval before a change   Change requests do this, on the Enterprise plan only
Already there   Dark mode                  each user can pick Dark, Light or System
```

## Try it

You need Python 3.10 or later, git, Claude Code and [pm-code-answers](https://github.com/guy-product/pm-code-answers) in the folder next to this one, or anywhere else with `--pm-code-answers`. On Windows, use `py -3` in place of `python3`.

```bash
git clone https://github.com/Unleash/unleash ../unleash
python3 request_check.py plan examples/requests.json
python3 request_check.py run requests.plan.json --repo ../unleash
```

1. `plan` writes one question per request to `requests.plan.json`. Edit any that miss the point before you run them.
2. `run` answers each question from the code and writes `requests.report.md`. After a stop or an edit, a second run asks only what is new.

For your own product, point `--repo` at its git folder. `--top` sets how many requests to take (20 by default), `--commit` picks a branch, tag or commit, and `--jobs` sets how many questions run at once (3 by default).

## Your requests

- To use a [pm-voice](https://github.com/guy-product/pm-voice) workspace, give its folder in place of the file: `plan customer-voice`. It reads the ranked themes that hold a request or a blocker, in pm-voice's order.
- To use a file, write a JSON list like [`examples/requests.json`](examples/requests.json). A `theme` is required, with a `summary` or a quote. The report also shows `accounts` and each quote's `source`.

## What to trust

- pm-code-answers finds the code links, and drops any line whose quote isn't in the code it cites.
- Claude compares the whole request with what the code showed and picks the list, so a yes to a narrow question can still land in Half there.
- The "Still missing" and "Watch out" lines come from that comparison and are not checked in the code.
- A feature can be in the code and still be off for a customer, because the tool reads code, not your live setup.
- Your requests and quotes go to Claude. The plan, results and report stay in the folder you run it from. pm-code-answers keeps its answers and a copy of the product's code in `~/.pm-code-answers`, or where `PM_CODE_ANSWERS_HOME` points.

## How well it sorts

The test used 42 real feature requests from public GitHub issues. Claude set the right answers from the code before each run, and no person checked them. On Unleash, two separate Claude labelers agreed on 19 of 20.

| Product | Requests | Sorted right |
|---|---|---|
| Unleash | 20 | 19, and 18 on a repeat |
| Healthchecks | 10 | 7, then 8 after a fix made because of this result |
| Uptime Kuma, never used for tuning | 12 | 10 |

- No request the product already meets landed in Build it, and none it lacks landed in Already there. Most misses were half-met requests that landed in one of those two lists, so read the finding before you decide.
- Across the four runs, all 458 code quotes were at the lines they cite.
- The Unleash and first Healthchecks scores are from before that fix, which added the whole-request comparison.

## Tests

```bash
python3 -m unittest discover -s tests
```

The tests make no Claude calls.

The license is MIT, see [LICENSE](LICENSE).
