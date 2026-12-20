# REFLECTION.md

## Where I started
This was my first project built with Claude Code. Before this, I had only used Claude through the website: I asked a question, got a piece of code, pasted it into my editor and worked out on my own why it didn't run. In Claude Code the agent reads the project files, runs the tests and commands and edits the code itself, while I approve the plan and review the changes. At first this felt unfamiliar: I had to learn the modes (plan mode, manual approval of edits, auto mode), the permission prompts for commands, and how to export sessions as logs. Alongside the work I also used the regular Claude chat on the website for advice: how to set up Claude Code on Windows, which option to pick when the agent asked a question, how to read the eval results.

## How I worked
The work followed PLAN.md, which I wrote before any code: first 10 sessions, then 5 more (user accounts, extra pages, contract version comparison, settings, switching to Claude). One session was one task: a plan at the start, a commit at the end after I reviewed the diff. For complex sessions I used opusplan (Opus plans, Sonnet writes the code), and Sonnet for routine ones, which saved a noticeable part of my subscription limit. I put the rules for the agent in CLAUDE.md: keys only from environment variables, only redacted text is sent to the LLM, tests only on FakeLLM, the gold data is not to be touched. The agent was not allowed to read `.env`.

## What I delegated and what I did myself
I gave the agent almost all of the code: text extraction, redaction, analysis, the grounding check, the RAG chat, the API, the frontend, the evaluation and authentication. I did the following myself:
- made the architecture decisions: lazy indexing for the chat, not storing comparison results on the server, putting authentication behind a flag so nothing broke between sessions;
- checked the gold labels against the actual contract text. This matters: if the agent writes both the reference answers and the system that is graded against them, the metric means nothing;
- manually checked the LLM judge's scores (agreement on Gemini: 91%, 20 of 22);
- chose the models based on limits and stability, and kept an eye on costs.

## Where the agent got things wrong and how I noticed
All automated tests were green, and the real bugs only showed up when I checked by hand against the real model:
- **`.env` was not loaded.** The code read environment variables but never loaded the file. I noticed when the CLI with Gemini reported that the key was missing.
- **504 errors were not retried.** The agent's retry code covered 429, 500 and 503, but not 504. I noticed when a request to the real Gemini failed with 504 DEADLINE_EXCEEDED, and asked the agent to check the retries. My first guess was that the timeout had been set to 120 milliseconds instead of 120 seconds, because google-genai takes milliseconds. The code turned out to be right (`120_000`), so we only gave the constant a clearer name and added 504 to the retry list. We never found out what caused the 504 itself.
- **The chat answered with the wrong clause.** A question about the rent price returned the clause about termination. The cause: the server was running on FakeLLM with random embeddings, and the index built by the stub stayed in the database.
- **The embeddings hypothesis.** I suspected embeddings were recomputed for every question; the agent checked the code and the hypothesis turned out to be wrong. That is also a result, and I recorded it in DECISIONS.md.
- **One risk category per clause.** The eval reported "errors" where a clause actually fell under two categories at once. I went through the disputed clauses against the contract text and fixed the schema and the labels. Comparing with the baseline showed that roughly half of the precision gain came from the corrected labels and the rest from the change to the model prompt.

Main lesson: tests on a stub check the logic, but not the integration with the real API. A manual check on the real model is needed after every session that adds an external call.

## Models and limits
I started with the free Gemini 3.8 Flash, but it only allowed 20 requests per day, while a full eval needs about 230. I switched to Gemini 3.5 Flash Lite (500 requests per day). Then the chat started getting frequent 503 "model overloaded" errors, and answers took around 30 seconds. At that point I moved generation to the paid Claude Haiku 5.5 and kept embeddings on Gemini. Claude is stable and finds every gold risk, but flags more extra ones, and its risk scores are higher. The README says this openly: the prompts were tuned on Gemini's mistakes on the same dataset.

## What I would do differently
- Check the free-tier limits right away, instead of discovering them during a full eval run.
- Test every session against the real model, not only the stub.
- Keep a held-out set of contracts that is not used for tuning the prompts, so quality on new data is measured honestly.
- Move the project out of OneDrive earlier: syncing and the Cyrillic path caused problems for the tools.
- Be more careful with keys: a key ended up in a screenshot, and that taught me keys must never be shown, even in a study chat.

## What I think of the tools
Claude Code sped the work up a lot: in a short time I ended up with a product that has a backend, a frontend, tests and a quality evaluation, which would have taken me much longer on my own. The most useful part was plan mode: the agent shows its plan first, and it is easy to spot what is missing before any code is written. I also liked that the agent asks clarifying questions with options and checks the documentation instead of guessing. The downsides: the subscription limits run out quickly if you don't manage the context, and the agent confidently writes code with bugs that the tests don't catch. The agent is good at writing code, but the decisions and the checking stay with me: I am responsible for every line in the repository.
