# Project Status

## Stages 1–11B — Complete

- Baseline tagged at `v0.10.0-evaluated` (`03ace3a` — 40/40 official intents passed).
- [x] **Stage 11A**: Voice hooks (`useSpeechRecognition.ts`, `useTextToSpeech.ts`), `en-IN`/`hi-IN` language selector, Hindi/Hinglish consent safety, `Asia/Kolkata` meal context.
- [x] **Stage 11B (Group Ordering)**:
  - Normalized tables (`group_orders`, `group_members`, `group_invites`, `group_cart_items`) via Alembic migration `519c7adfe2da_stage11b_group_ordering.py`.
  - Authenticated API (`backend/app/routers/groups.py`): create, list, detail, SHA-256 hashed invite regeneration, join, participant-safe cart add/delete, host-only cancel.
  - Frontend routes `/groups`, `/groups/:groupId`, `/group/join/:inviteToken` (`GroupsPage.tsx`) + **Group orders** sidebar link.
  - `tests/test_stage11b.py` passing (`1 passed in 23.06s`).
