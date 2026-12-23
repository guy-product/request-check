# request-check

Customers ask for things your product may already do. request-check takes your top requests, looks for each one in the product's code, and tells you which to build, which to finish, and which customers just can't find.

| List | What the code says | What to do |
|---|---|---|
| Build it | No | Weigh it for the roadmap |
| Half there | Part of it, or only on a paid plan or behind a setting that is off | Finish it, or explain the plan |
| Already there | Yes | Help customers find it |
| Not sure | No answer held up | Ask an engineer. It is never counted as a no |

Within each list, requests keep your order. Each one shows the accounts behind it, a customer quote and the main finding with a link to the code; the rest is folded.

## See it

Three made-up requests, checked against [Unleash](https://github.com/Unleash/unleash), an open-source feature flag product:

```text
Build it        Text message alerts        nothing sends an SMS; Slack, Teams and webhooks do exist
Half there      Approval before a change   Change requests do this, on the Enterprise plan only
Already there   Dark mode                  each user can pick Dark, Light or System
```

## Try it

Needs Python 3.10 or later, git, Claude Code and [pm-code-answers](https://github.com/guy-product/pm-code-answers) in the folder next to this one (or give its folder with `--pm-code-answers`). For your own product, point `--repo` at its git folder. Use `py -3` in place of `python3` on Windows.

```bash
git clone https://github.com/Unleash/unleash ../unleash
python3 request_check.py plan examples/requests.json
python3 request_check.py run requests.plan.json --repo ../unleash
```

1. `plan` writes one question per request to `requests.plan.json`. Read them and edit any that miss the point: the answer is only as good as the question
2. `run` answers each question from the code and writes `requests.report.md`. Run it again after a stop or an edit and it asks only what is new

`--top` sets how many requests to take (20 by default), `--commit` picks a branch, tag or commit, and `--jobs` how many questions run at once (3 by default).

## Your requests

- **A pm-voice workspace.** Give its folder in place of the file: `plan customer-voice`. It reads the ranked themes that hold a request or a blocker, in pm-voice's order
- **A file.** A JSON list like [`examples/requests.json`](examples/requests.json). `theme` is required, with a `summary` or a quote. `accounts` and each quote's `source` are shown in the report

## What to trust

- Code links come from pm-code-answers, which drops any line whose quote isn't in the code it cites
- Claude then compares each whole request with what the code showed and picks the list, so a yes to a narrow question can still land in Half there. The "Still missing" and "Watch out" lines come from that comparison. They are not checked in the code, and the report says so
- It reads code, not your live setup: a feature can be in the code and still be off for a customer
- Quotes are shown as you gave them. Your requests and quotes go to Claude. The plan, results and report stay in the folder you run it from; pm-code-answers keeps its answers and a copy of the product's code in `~/.pm-code-answers`, or where `PM_CODE_ANSWERS_HOME` points

## How well it sorts

Tested on 42 real feature requests from public GitHub issues. Claude labelers set the right answers from the code before each run; no person checked them. On Unleash two labelers worked apart and agreed on 19 of 20.

| Product | Requests | Sorted right |
|---|---|---|
| Unleash | 20 | 19, and 18 on a repeat |
| Healthchecks | 10 | 7, then 8 after a fix made because of this result |
| Uptime Kuma, never used for tuning | 12 | 10 |

- No request landed in the opposite list: nothing the product has was called Build it, and nothing it lacks was called Already there. Every miss was on the edge of Half there, so read those lines before you decide
- Every quote matched its issue, and all 458 code quotes were at the lines they cite
- The Unleash and first Healthchecks scores are from before that fix, which compares the whole request with what the code showed

## Tests

```bash
python3 -m unittest discover -s tests
```

No Claude calls.

MIT license, see [LICENSE](LICENSE).
