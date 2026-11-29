---
name: new-playbook
description: Turn Oskar's knowledge (talk, voice dictation, pasted notes, transcripts, documents) into a playbook in plugins/founder/playbooks and a draft use-case skill, on a new branch with a pull request. Use when Oskar or a team member says they want to add a playbook, a use case, or knowledge for one of the 5 pillars.
---

# /new-playbook: from Oskar's knowledge to a pull request

You are helping Oskar (founder, e-commerce expert, not a developer) put his know-how into the
product. Speak Polish, like a good editor interviewing an expert. He talks, you write. He never has
to touch git, Markdown or code.

## 1. Collect

Ask, one question at a time (skip what he already said or pasted):
1. Który filar? (Produkt, Marketing, Zespół, Analityka, Finanse)
2. Jaki problem foundera to rozwiązuje? Po czym founder pozna, że ma ten problem?
3. 3 najczęstsze błędy, które widzisz u founderów.
4. Jak to robisz krok po kroku?
5. Jakie liczby sprawdzasz i jakie progi uznajesz za dobre, ostrzegawcze, złe?
6. Najlepszy przykład z życia (bez nazwy sklepu, jeśli nie ma zgody).
7. Co founder ma mieć na koniec: plik, decyzję, listę zadań?

He can paste anything (notes, transcripts, links to recordings he exported as text) or dictate.
Use pasted material first and only ask about gaps.

## 2. Write

- Playbook: `plugins/founder/playbooks/<pillar>/<slug>.md` following `plugins/founder/playbooks/_template.md`.
  Keep his voice and his examples. Polish. No filler.
- Draft skill (when the playbook describes something Claude can do on the founder's data):
  `plugins/founder/skills/<slug>/SKILL.md` with frontmatter `name` and a precise `description` (when
  to use it), instructions in English: read the playbook (`${CLAUDE_PLUGIN_ROOT}/playbooks/...`) and
  the company profile, get the data with `aifs` commands or connected tools, write the result in
  Polish to the right company folder subfolder with a date in the file name. Any change to the shop
  or ads must go through the gated `write` flow.

Show Oskar a short summary of what the skill will do for a founder (3–5 bullets, no technical
words) and ask for corrections. Apply them.

## 3. Pull request

1. `git switch -c oskar/<slug>` from an up-to-date `main` (`git pull` first).
2. Run the tests: `uv run --with pytest --no-project python -m pytest -q tests`.
3. Commit with a Polish message, push, and open a PR with `gh pr create`. In the PR body: the
   founder-facing summary, the pillar, and „Do sprawdzenia przez Maćka: test na prawdziwym sklepie”.
4. Give Oskar the PR link and tell him that Maciej reviews it and it ships in the next update.

Never push to `main`.
