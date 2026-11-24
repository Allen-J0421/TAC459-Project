# SoccerNet MV-Foul (not committed — NDA)

Multi-view foul clips with expert labels (severity: No Offence / Offence + No Card /
Offence + Yellow Card / Offence + Red Card; action type: Standing Tackle, Tackle, Holding,
Pushing, Challenge, Dive, High Leg, Elbowing).

- Task page: https://www.soccer-net.org/tasks/multi-view-foul-recognition
- Repo / NDA form link: https://github.com/SoccerNet/sn-mvfoul

## Download (after you receive the password)

1. Sign the NDA form linked in the sn-mvfoul README; put the password in `.env` as `SOCCERNET_PASSWORD`
   (kept for reference; the current download route below doesn't use it).
2. MV-Foul now downloads from a **gated Hugging Face repo** (manual approval):
   request access at https://huggingface.co/datasets/SoccerNet/SN-MVFouls-2024 with the same name/email
   as your NDA, then log in on this machine: `backend/.venv/bin/hf auth login` (a read token is enough).
   (The old OwnCloud route, `source="EXRCSDrive"`, is being phased out and returned 401 with the NDA
   password on 2026-11-23.)
3. Download the **test** split (224p, ~0.27 GB) into `clips.nosync/` (the `.nosync` suffix keeps iCloud
   from syncing the videos, like `backend/.venv.nosync`):

```bash
cd workspace
uv pip install --python backend/.venv/bin/python SoccerNet   # once
backend/.venv/bin/python - <<'PY'
from SoccerNet.Downloader import SoccerNetDownloader as SNdl
SNdl(LocalDirectory="data/mvfoul/clips.nosync").downloadDataTask(task="mvfouls", split=["test"])
PY
```

4. Unzip `clips.nosync/mvfouls/test.zip` and inspect `annotations.json` before importing anything (see `TODO.md`).

**Current local copy (2026-11-23):** the **720p** test split was downloaded instead (`test_720p.zip`,
1.45 GB, sha256 `62aae41a…8f8611`, verified) and unzipped to `clips.nosync/test_720p/`:
`annotations.json` + `action_<N>/clip_<i>.mp4` for 301 actions (212 with 2 views, 74 with 3, 15 with 4).
`Clips[].Url` `Dataset/Test/action_N/clip_i` → `test_720p/action_N/clip_i.mp4`. Four extra unreferenced
files (`Testaux_clip_1.mp4`, `Validaux_clip_1.mp4`) can be ignored. Severity codes (unverified — check
the VARS repo's label mapping before importing): `1.0` no card,
`2.0` borderline no card/yellow, `3.0` yellow, `4.0` borderline yellow/red, `5.0` red, `""` with
`Offence: No offence`; `Offence: Between` marks borderline offence calls.

Each teammate who downloads the data must sign the NDA themselves; don't pass the password or clips on.

Everything in this folder except this README is git-ignored. Do not redistribute the clips.
Citation: Held et al., "VARS: Video Assistant Referee System for Automated Soccer Decision Making
from Multiple Views", CVPR 2023.
