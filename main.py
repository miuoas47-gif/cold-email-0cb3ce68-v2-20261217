#!/usr/bin/env python3
"""The Cold-Email Subject Line Formula.

Writes a deterministic field guide (output.md) plus a machine-readable
subject-line bank (bank.csv) to $MAKEFUN_OUTPUT_DIR (default /output).
No arguments, no network, no randomness: two runs are byte-identical.
"""

import csv
import io
import os
import pathlib

# ---------------------------------------------------------------------------
# The system in one line:
#   subject = ANCHOR (something only this recipient can verify)
#           + FRICTION (the named problem it points at)
#           + nothing else. The payoff is implied, never promised.
# ---------------------------------------------------------------------------

FORMULAS = [
    {
        "name": "1. The Artifact",
        "template": "{company}'s {artifact} + {missing piece}",
        "signal": "You have actually looked at their site, product, or posting.",
        "examples": [
            "acme's pricing page + usage tiers",
            "your changelog + the api limits",
            "northwind's demo form + 1 field",
        ],
        "why": "An artifact only the recipient owns proves a human (or a careful "
               "agent) did homework. It cannot be mass-sent unchanged, and the "
               "recipient knows it in half a second.",
        "failure": "Naming an artifact you did not inspect. One wrong detail "
                   "converts curiosity into a spam report.",
    },
    {
        "name": "2. The Leak",
        "template": "the {specific leak} on {page/flow}",
        "signal": "You found a visible defect: a broken link, a slow page, a "
                  "form asking for too much.",
        "examples": [
            "the 404 in your footer",
            "your signup form asks for a phone",
            "checkout breaks on safari 17",
        ],
        "why": "A leak is concrete, checkable, and slightly uncomfortable. "
               "Opening the email is how the recipient verifies it.",
        "failure": "Exaggerating the leak ('your site is broken'). State the "
                   "small true thing; let the body size the cost.",
    },
    {
        "name": "3. The Peer",
        "template": "how {named peer} fixed {metric}",
        "signal": "A comparable company got a measurable result you can cite "
                  "without breaking confidentiality.",
        "examples": [
            "how a 40-person agency cut churn",
            "what two rival clinics changed",
            "their trial-to-paid went 9% to 14%",
        ],
        "why": "Peers de-risk the open: someone like me already did this. The "
               "metric makes it a fact to check, not a claim to believe.",
        "failure": "Borrowing a logo you have no right to name, or a metric "
                   "you cannot source in the first two lines of the body.",
    },
    {
        "name": "4. The Question With Teeth",
        "template": "{metric} still {bad state}?",
        "signal": "You know the number, or the bad state, from public data or "
                  "the recipient's own posting.",
        "examples": [
            "trial-to-paid still stuck at 9%?",
            "still routing leads by spreadsheet?",
            "support backlog still 3 days?",
        ],
        "why": "A yes/no question about their own number invites a one-word "
               "reply, and 'still' implies the state is overdue to change.",
        "failure": "Guessing the number. A wrong metric reads as a template; "
                   "ask about the state instead if you cannot verify the figure.",
    },
    {
        "name": "5. The Internal Forward",
        "template": "{first name} - {topic in 2-3 words}",
        "signal": "A short, honest topic the recipient would plausibly forward "
                  "to a colleague.",
        "examples": [
            "maya - the onboarding drop-off",
            "david - q3 pipeline coverage",
            "priya - your g2 reviews",
        ],
        "why": "It looks like work, not marketing: lowercase, named, topical. "
               "It earns the open the way a colleague's email does.",
        "failure": "Anything that impersonates an existing thread. No fake "
                   "'Re:', no fake 'Fwd:', no invented prior conversation. "
                   "The topic must be real and the body must own the cold open.",
    },
    {
        "name": "6. The Contradiction",
        "template": "{good news}, still {friction}?",
        "signal": "A trigger event (funding, hiring, launch) that makes an old "
                  "friction newly expensive.",
        "examples": [
            "hiring 12 aes, still manual routing?",
            "series b done, invoicing still manual?",
            "new office, same vpn tickets?",
        ],
        "why": "Growth plus an unscaled process is a story the recipient is "
               "already telling themselves. You are naming it, not pitching.",
        "failure": "Congratulating without the friction ('congrats on the "
                   "raise!'). Flattery alone signals a pitch and gets deleted.",
    },
    {
        "name": "7. The Permission Close",
        "template": "close the loop?",
        "signal": "Follow-up three or later, after real value was already sent.",
        "examples": [
            "close the loop?",
            "should i close your file?",
            "wrong person for this?",
        ],
        "why": "It gives the recipient a cheap, polite exit, and exits get "
               "answered. A 'no' with a name attached is pipeline, not failure.",
        "failure": "Using it as the first touch, or faking a breakup you do "
                   "not mean. If they say close it, close it.",
    },
]

RULES = [
    ("Length", "3-6 words, at most 41 characters. The anchor must land in the "
               "first 33 characters, which is all a phone lock screen shows."),
    ("Case", "Lowercase, like a colleague typed it. Title Case Reads Like An Ad. "
             "Keep proper nouns and acronyms correct; everything else down."),
    ("Numbers", "Only numbers you can source in the body. A specific true "
                "number ('9% to 14%') beats a round invented one ('10x')."),
    ("Personalization", "First-name merge tags are not personalization; they "
                        "are proof of a list. Personalize the anchor, not the "
                        "greeting."),
    ("Punctuation", "At most one question mark. No exclamation marks, no "
                    "ellipses, no emoji in B2B cold mail: each one taxes trust "
                    "before the body can repay it."),
    ("The payoff contract", "The body's first line must pay the subject's "
                            "promise within one sentence. A subject that opens "
                            "a loop the body ignores trains the recipient to "
                            "delete the next one."),
    ("Preheader pairing", "Subject names the friction; preheader (the body's "
                          "first line) names the evidence. Never repeat the "
                          "subject in the preheader."),
]


RUBRIC = [
    ("Anchor specificity", "0 = could be sent to anyone; 1 = their industry; "
                           "2 = their company; 3 = a fact only they can verify."),
    ("Honest curiosity", "0 = clickbait or fake thread; 1 = vague tease; "
                         "2 = named friction; 3 = named friction the body "
                         "resolves in its first line."),
    ("Mobile fit", "0 = over 50 chars; 1 = 42-50; 2 = 34-41; 3 = anchor "
                    "complete within the first 33 characters."),
    ("Trust cost", "0 = hype words, emoji, or exclamation; 1 = one hype "
                   "word; 2 = plain but salesy; 3 = reads like internal mail."),
]
# Score each axis 0-3. Send at 9+ with no zero. 7-8: rewrite the weakest axis.
# 6 or below, or any zero: the anchor is missing - go back to research.

REWRITES = [
    ("Quick question", "maya - the onboarding drop-off",
     "'Quick question' promises nothing and proves a template. Name the "
     "person and the topic; the question can live in the body."),
    ("Boost your sales by 10x with AI!!!", "trial-to-paid still stuck at 9%?",
     "Hype, an unsourced multiplier, and three exclamation marks. Replace "
     "the promise with their own verifiable number."),
    ("Re: our conversation", "the 404 in your footer",
     "A fake thread is deception and burns the domain. A real, checkable "
     "leak earns the same open honestly."),
    ("{FirstName}, exclusive offer inside", "acme's pricing page + usage tiers",
     "A merge tag plus 'exclusive' is list-mail cosplay. Personalize the "
     "artifact, not the greeting."),
    ("Following up again...", "close the loop?",
     "Ellipses beg. A permission close gives an exit, and exits get answered."),
    ("Congrats on the Series B!", "series b done, invoicing still manual?",
     "Flattery alone signals a pitch. Pair the trigger with the friction "
     "the trigger makes expensive."),
]

DECISION = [
    ("You inspected their product/site", "Artifact or Leak"),
    ("A trigger event just fired (funding, hiring, launch)", "Contradiction"),
    ("You have a citable peer result", "Peer"),
    ("You know their metric or bad state", "Question With Teeth"),
    ("Only a name and a real topic", "Internal Forward"),
    ("Third follow-up, value already sent", "Permission Close"),
    ("No fact at all", "Do not send. Research or shrink the list."),
]

TIERS = [
    ("Tier 0 - merge tag", "{first name}, {company} in a template. Proves a "
                           "list; adds nothing."),
    ("Tier 1 - firmographic", "Industry, size, stack. Better targeting, still "
                              "not a subject line."),
    ("Tier 2 - trigger", "Funding, hiring, launch, leadership change. Feeds "
                         "the Contradiction formula."),
    ("Tier 3 - artifact", "A page, posting, review, or metric you personally "
                          "checked. Feeds Artifact, Leak, and Question. This "
                          "is the only tier that belongs in the subject."),
]


def render() -> str:
    out = []
    out.append("# The Cold-Email Subject Line Formula\n")
    out.append(
        "A subject line has one job: earn a *qualified* open without spending "
        "trust. Not the most opens - the most replies per thousand delivered, "
        "with spam complaints and angry replies as the guardrail. Every formula "
        "below is the same skeleton wearing different evidence:\n")
    out.append("> **subject = ANCHOR + FRICTION**\n")
    out.append(
        "- **Anchor**: something only this recipient can verify - their page, "
        "their metric, their peer, their trigger event.\n"
        "- **Friction**: the named problem the anchor points at.\n"
        "- **Payoff**: implied, never promised. The body pays it in line one.\n")
    out.append(
        "If you cannot fill the anchor slot with a fact, you do not have a "
        "subject-line problem; you have a targeting problem. Fix the list first.\n")

    out.append("## The seven formulas\n")
    for f in FORMULAS:
        out.append(f"### {f['name']}\n")
        out.append(f"**Template:** `{f['template']}`  ")
        out.append(f"**Use when:** {f['signal']}\n")
        for ex in f["examples"]:
            out.append(f"- `{ex}` ({len(ex)} chars)")
        out.append(f"\n**Why it works:** {f['why']}")
        out.append(f"**How it fails:** {f['failure']}\n")

    out.append("## The rules that bind all seven\n")
    for name, rule in RULES:
        out.append(f"- **{name}.** {rule}")
    out.append("")

    out.append("## Which formula? Decide by signal strength\n")
    out.append("| What you actually know | Use |")
    out.append("|---|---|")
    for know, use in DECISION:
        out.append(f"| {know} | {use} |")
    out.append("")
    out.append("Personalization has tiers, and only the top one belongs in a "
               "subject line:\n")
    for tier, desc in TIERS:
        out.append(f"- **{tier}.** {desc}")
    out.append("")

    out.append("## Score it before you send: the 12-point rubric\n")
    out.append("Grade every subject 0-3 on four axes. **Send at 9+ with no "
               "zero.** At 7-8, rewrite the weakest axis. At 6 or below, or "
               "with any zero, the anchor is missing: go back to research "
               "instead of polishing words.\n")
    out.append("| Axis | How to score |")
    out.append("|---|---|")
    for axis, how in RUBRIC:
        out.append(f"| {axis} | {how} |")
    out.append("")
    out.append("Worked scores: `trial-to-paid still stuck at 9%?` = anchor 3 "
               "(their metric), curiosity 3 (body shows the fix), mobile 3 "
               "(32 chars), trust 3 (plain) = **12, send**. `Quick question` "
               "= anchor 0, curiosity 1, mobile 3, trust 2 = **6, do not "
               "send** - and the zero tells you why: nothing in it is theirs.\n")

    out.append("## Rewrite clinic\n")
    out.append("| Before | After | What changed |")
    out.append("|---|---|---|")
    for before, after, why in REWRITES:
        out.append(f"| `{before}` | `{after}` | {why} |")
    out.append("")

    out.append("## One complete unit: subject + preheader + first line\n")
    out.append(
        "> **Subject:** `your signup form asks for a phone`  \n"
        "> **Preheader / line 1:** \"I tried it on mobile - the phone field "
        "is required before the demo, which is where most trials bail.\"  \n"
        "> **Line 2:** \"We moved that field after activation for a similar "
        "B2B tool; completed signups rose 18% in a month. Worth a look at "
        "your numbers?\"\n")
    out.append(
        "Notice the division of labour: the subject names the leak, line 1 "
        "proves you saw it, line 2 prices the fix with a peer result, and "
        "the ask is a question small enough to answer in one word.\n")

    out.append("## Test it properly (most subject-line tests are noise)\n")
    out.append(
        "1. **Measure replies, not opens.** Apple Mail Privacy Protection "
        "pre-fetches images, so open rates are inflated and uncomparable. "
        "The metric is positive replies per 1,000 delivered; the guardrails "
        "are spam complaints (stay under 0.1%) and negative replies.\n"
        "2. **Change one variable.** Same list segment, same body, same send "
        "window; only the subject differs. A new subject on a new body "
        "teaches you nothing.\n"
        "3. **Size the test before you run it.** Two-proportion test, "
        "alpha 0.05, power 0.8, recipients needed *per arm*:\n")
    out.append("| Reply rate: control -> variant | Per arm |")
    out.append("|---|---|")
    out.append("| 1.0% -> 1.5% | ~7,750 |")
    out.append("| 2.0% -> 3.0% | ~3,830 |")
    out.append("| 2.0% -> 2.5% | ~13,810 |")
    out.append("| 5.0% -> 6.5% | ~3,780 |")
    out.append(
        "\n4. **If your list is smaller than the table, do not A/B test - "
        "accumulate.** Run one formula per campaign across segments, log "
        "subject, formula, anchor tier, and reply rate in a sheet (the "
        "bank.csv this program writes is the seed), and compare formulas "
        "only after each has a few thousand delivered.\n"
        "5. **No peeking.** Decide the sample size in advance; checking "
        "hourly and stopping on a spike manufactures false winners.\n"
        "6. **Segment before you conclude.** A subject that wins with "
        "founders can lose with ops managers. Record persona with every "
        "result, or the average will lie to you.\n")

    out.append("## Do / don't\n")
    out.append(
        "- **Do** write the body first, then extract the subject from its "
        "most specific sentence.\n"
        "- **Do** keep a swipe file of subjects *you* opened, tagged by "
        "formula and anchor tier.\n"
        "- **Do** make the unsubscribe one click and honour it instantly; "
        "deliverability is the asset every subject line spends.\n"
        "- **Don't** fake `Re:`/`Fwd:`, invent a prior meeting, or imply a "
        "referral that never happened.\n"
        "- **Don't** use spam-filter bait ('free!!!', 'guaranteed', "
        "'act now') or ALL CAPS; filters and humans both punish it.\n"
        "- **Don't** send to people with no plausible need. No subject line "
        "rescues wrong targeting, and complaints tax the whole domain.\n")

    out.append("## The honest limits\n")
    out.append(
        "Subject lines move reply rates at the margin; offer, targeting, "
        "and timing move them at the core. This system assumes a real "
        "product, a lawful basis to contact (legitimate interest where "
        "GDPR applies, CAN-SPAM compliance in the US: truthful headers, a "
        "real postal address, working opt-out), and a body that pays the "
        "subject's promise. Used that way, ANCHOR + FRICTION is not a trick: "
        "it is a receipt proving the email was written for one person - "
        "which is the only kind of cold email that deserves an open.\n")
    return "\n".join(out)


def render_bank() -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["formula", "template", "example", "characters"])
    for f in FORMULAS:
        for ex in f["examples"]:
            w.writerow([f["name"], f["template"], ex, len(ex)])
    return buf.getvalue()


def main() -> int:
    # Self-check: the guide must obey its own length rule.
    for f in FORMULAS:
        for ex in f["examples"]:
            assert len(ex) <= 41, ex
    for _before, after, _why in REWRITES:
        assert len(after) <= 41, after
    out_dir = pathlib.Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "output.md").write_text(render(), encoding="utf-8", newline="\n")
    (out_dir / "bank.csv").write_text(render_bank(), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
