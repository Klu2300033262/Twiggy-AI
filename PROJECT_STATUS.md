# Project Status

## Stages 1–11C — Complete

- Baseline tagged at `v0.10.0-evaluated` (`03ace3a` — 40/40 official intents passed).
- [x] **Stage 11A**: Voice hooks (`useSpeechRecognition.ts`, `useTextToSpeech.ts`), `en-IN`/`hi-IN` language selector, Hindi/Hinglish consent safety, `Asia/Kolkata` meal context.
- [x] **Stage 11B–11C (Complete Group Ordering)**:
  - Normalized tables (`group_orders`, `group_members`, `group_invites`, `group_cart_items`) via Alembic migration `519c7adfe2da_stage11b_group_ordering.py`.
  - Complete REST & SSE API (`backend/app/routers/groups.py`): create, list, detail, regenerate invite (SHA-256 hashed), join, add/update/delete own item, leave group, host-only preview, host-only place (single-use hashed confirmation + high-value two-step challenge `> INR 2,000`, personal cart untouched), host-only cancel, and authenticated SSE stream (`GET /api/groups/{group_id}/stream`).
  - Frontend routes `/groups`, `/groups/:groupId`, `/group/join/:inviteToken` (`GroupsPage.tsx`) + **Group orders** sidebar link.
  - Full deterministic pytest suite: **40 passed, 1 warning in 41.27s**.
  - Group payments are not implemented (contribution subtotals are informational only).
