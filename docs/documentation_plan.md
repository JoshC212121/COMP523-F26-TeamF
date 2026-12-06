# D4 — Oak Report Documentation

This is the documentation deliverable. It says who the docs are for, which documents already exist in the repo, and which pieces are still open.

The short plan below is the reason each piece exists. The handbook index is [docs/README.md](README.md). The root [README](../README.md) stays the setup entry point.

## What exists now

| Audience | Document | What it covers |
| --- | --- | --- |
| End user | The app | Sign-in, appraise, collection, and error text in the screens. There is no separate user manual. |
| Client / maintainer | [README](../README.md) | How to install, configure `.env`, and find the rest of the docs. |
| Client / maintainer | [Getting started](getting-started.md) | Local run, including `./scripts/dev.sh`. |
| Client / maintainer | [Architecture](architecture.md), [backend](backend.md), [frontend](frontend.md), [database](database.md) | How the current code is split. |
| Client / maintainer | [Operations](operations.md), [CI/CD](cicd.md), [GCP deployment](gcp-deployment.md) | Environment, deploy, and Cloud Run / Firebase Hosting. |
| Client / maintainer | [Testing](testing.md) and [test plan](test-plan.md) | Commands to run, and the camera and non-admin checks. |
| Client / maintainer | [context](context/README.md) | Original goals, specs, and user stories. Treat these as background, not as a promise that every spec is built. |

## Still open

- A short first-launch tutorial inside the app. The screens are labeled, but a new collector is not walked through scan, appraise, and save.
- A live handoff demo with the client. That is a meeting, not a file in the repo.
- Tooltips on the less obvious controls, such as dragging a batch-scan box when the crop is wrong.

# Oak Report — Documentation Plan

Our users fall into two groups: **End Users** (Pokémon collectors using the app) and **Client / Administrator** (the team receiving the project at handoff and anyone deploying it later). Because Oak Report is a simple mobile-first web app — sign in, scan a card, see the appraisal, save it — we don't need long written manuals. The app itself should teach users how to use it, and the technical side can be covered by the repo plus a live walkthrough.

### End Users

- **Short in-app tutorial** on first launch showing the main flows (scan, appraise, save to collection).
- **Intuitive UI** with tooltips and clear labels so users rarely need to look anything up.
- **Clear error messages** for problems like denied camera access, unreadable cards, or network failure, so the user always knows what went wrong and what to do next.

*Why this is appropriate:* collectors are not going to read a manual before scanning their first card. A short tutorial gets them oriented, the UI carries them through day-to-day use, and helpful errors cover the moments when something breaks.

### Client / Administrator

- **Updated `README.md`** covering how to set up the project, configure the `.env` file, run it locally or with Docker, deploy to **Google Cloud Platform** with a Cloud Run backend and Firebase Hosting frontend, and use the **GitHub Actions CI/CD pipeline** that automatically builds and deploys the app on merge.
- **Supporting docs in `/docs/`** that give background and context for the project — the goals, specs, user stories, and design decisions behind how things are built — so future maintainers understand the *why*, not just the *how*.
- **Short demo** with the client at handoff, walking through the app and the setup steps live so they can ask questions in the moment.

*Why this is appropriate:* the client's technical team needs something they can refer back to (the README), but a live demo is faster and clearer than any document for explaining how the pieces fit together.
