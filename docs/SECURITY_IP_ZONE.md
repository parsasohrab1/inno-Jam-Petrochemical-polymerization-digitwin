# Protected IP zone — `backend/app/proprietary/`

This document explains how the trade-secret grade-transition optimizer
(**invention disclosure JAM-DT-001**) is compartmentalized inside an otherwise
open codebase, and how authorized personnel work with it.

## Design goals

| Goal | How it is met |
|------|---------------|
| The algorithm's source is **not readable** by every repo collaborator | Only AES-256-GCM ciphertext (`_vault/*.py.enc`) is committed; plaintext (`_src/`) is git-ignored and never pushed. |
| Access is **need-to-know**, controlled by a key held out-of-band | Decryption requires the passphrase in `DT_IPVAULT_KEY`, distributed only to inventors / R&D leads / IP counsel via the corporate secret manager. |
| The rest of the platform **still builds, runs and is developed** without the key | The loader degrades gracefully: `proprietary.AVAILABLE is False`, the `/api/v1/transition/*` routes return HTTP 403, everything else is unaffected. |
| Nothing is **secretly hidden** from auditors | The loader, the CLI, the ciphertext blobs, the manifest and this document are all in version control. It is compartmentalization, not concealment. Git history and the build are fully inspectable. |
| Tamper-evidence | GCM is authenticated encryption — a modified blob or wrong key fails with `InvalidTag` rather than producing garbage. |

## What is committed vs. ignored

```
backend/app/proprietary/
├── __init__.py              # loader (committed, plaintext)
├── _vault/                  # COMMITTED
│   ├── manifest.json
│   └── transition_optimizer.py.enc
└── _src/                    # GIT-IGNORED — authoring plaintext, never pushed
    └── transition_optimizer.py
```

`.gitignore` contains `backend/app/proprietary/_src/` and an explicit
`!backend/app/proprietary/_vault/` allow rule.

## Crypto envelope

`backend/app/security/ipvault.py`:

* KDF: **scrypt** (N=2¹⁵, r=8, p=1), 16-byte random salt per file.
* Cipher: **AES-256-GCM**, 12-byte random nonce, filename bound in as AAD.
* Blob layout: `magic ‖ aad_len ‖ aad ‖ salt ‖ nonce ‖ ciphertext+tag`.

## Operator / developer workflow

All commands run from `backend/` with the venv active.

```bash
# check whether the protected capability is loaded
python -m tools.ipvault status

# AUTHORISED DEV: pull plaintext to edit
export DT_IPVAULT_KEY='<passphrase from secret manager>'
python -m tools.ipvault unseal        # _vault -> _src

# ... edit backend/app/proprietary/_src/transition_optimizer.py ...

python -m tools.ipvault seal          # _src -> _vault (+ manifest)
python -m tools.ipvault verify        # decrypt + compile check
git add backend/app/proprietary/_vault
git commit -m "JAM-DT-001: update sealed transition optimizer"
```

To **run** the platform with the capability enabled, just export the key before
starting the backend:

```bash
export DT_IPVAULT_KEY='<passphrase>'
uvicorn app.main:app
```

In Docker / Kubernetes, inject `DT_IPVAULT_KEY` as a secret (never bake it into
an image or a compose file that is committed).

## Key management rules

1. The passphrase lives in the corporate secret manager (e.g. HashiCorp Vault /
   Azure Key Vault), path `kv/jam-dt/ipvault-key`.
2. Grant is per-person and logged. Revoke on role change.
3. **Rotation**: `unseal` with the old key, `seal` with the new key, commit the
   new blobs, update the secret manager, notify holders. Rotating does not
   require code changes.
4. If the key is believed compromised: rotate immediately, and treat the
   affected commits' blobs as exposed (the plaintext of prior blob versions can
   be recovered from git history with the old key).
5. Losing the key with no copy in the secret manager means the sealed source can
   only be recovered from an authorized holder's local `_src/`. Keep at least two
   custodians.

## Audit

Every setpoint write, optimization apply and transition dispatch is recorded in
the `audit_log` table (`actor`, `action`, `detail`, timestamp). Loading the
protected module is reported by `GET /api/v1/transition/status` and
`GET /api/v1/stats`.
