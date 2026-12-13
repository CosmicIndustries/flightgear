# FGFS-MGA branch inventory at import

Imported source repository: https://github.com/CosmicIndustries/fgfs-mga
Imported source branch: `main`
Imported source commit: `8ef49428ff2deb370c44473aa72757d6ff3e3196`

The complete `main` commit history is preserved as the second parent of
the FlightGear subtree-import commit. The original FGFS-MGA repository
remains unchanged and retains every branch listed below. These branch
references are intentionally not pushed as standalone FlightGear
branches: some contain repository-root GitHub Actions workflows and
would require a separate credential with workflow-write permission.
Their work is not silently merged into FlightGear's `next` branch.

## Branches already contained in main

The following branch tips were ancestors of the imported `main` at
comparison time (zero commits ahead of main):

- `ag-round4` — `5352b889846e167cbbb4372656b36e898aaae1da`
- `carrier-fix` — `fbdaeb1463d04401e13a9a82e3dd29eebff552db`
- `cockpits-p2` — `1c5d002f4e714e017c7a220d0bb27b75976d01e1`
- `cockpits-r5` — `45b14ac95f501245689e4d150f9b7a3e94b13c04`
- `design-pass1` — `46dda8d9b9f42da04c94a541d3782d32b57c339a`
- `f22-round` — `3d9846b89837fdbfcde9fdbadbd8e4ec49c993ce`
- `feat/optional-flightgear-tests` — `88675b1036d71a1b80c1ee9b927d5ae6fd826220`
- `fix/aeonwave-build-copy-preservation` — `5955684720ae94543dc8e6a21a3a30db9c16dbf8`
- `fix/ffb-boot-installer-rollback` — `1dc336c31dde7da7c9b537e87f42c4d47e1a3d2e`
- `fix/ffb-generated-dir-preservation` — `0b9ad46447045e1d2e6ee19102e47ec01b1077ec`
- `fix/ffb-stderr-diagnostics` — `db2a7de3fc43a01c6dc6566eae7ac61510a20986`
- `fix/installer-error-propagation` — `bfbc7fd2b71285abb11119ae7f32f354ec8cc9b0`
- `fix/launcher-test-coverage-ci` — `0f17e3de08622d8616e696c245d3282445237f84`
- `fix/prep-script-data-safety` — `7c0b0dd9051be73954e37d7767ba2fffe10df548`
- `fix/verify-fgdata-archive` — `2148daa9fcc55c85a34d0b6c2aed5e9e9687b79d`
- `safety/low-force-default` — `ef1c48decaaf43ac7f74ace18a673c792171933c`
- `supersonic` — `af4a66b402221aa06083899e30ae9f0cd43d7688`

## Divergent branches retained for separate review

These branch tips contain commits not present in imported `main`.
They must be audited and integrated selectively; they are not assumed
compatible with the current FlightGear source revision.

| Branch | Commit | Ahead / behind main | Files changed in comparison |
|---|---|---:|---:|
| `audit/fix-carrier-demo-ci` | `6aa664e7aff5f3c0fa6ac76207a8c24c50673eea` | 432 / 5 | 120 |
| `audit/nextgen-aero-regressions` | `921129ce2e13b92b687209d58f355737293a782f` | 32 / 13 | 11 |
| `audit/repo-wide-hardening` | `856a55c347357791079e4866d47d85e6e97eed69` | 197 / 6 | 76 |
| `fix/ffb-driver-reproducible-build` | `9f477d28ac4a33ae48405522b124c4f983bf6843` | 3 / 216 | 2 |
| `fix/fgdata-safe-extraction` | `89cd0f0b9f91427c9cc53707522d47aefc04ae3b` | 3 / 200 | 3 |
| `panel-studio-v0.5.5` | `2a832476d08bdfb2deed68f3f5bc96733844d9c9` | 2 / 129 | 39 |

The ahead/behind counts are GitHub's comparison against
`CosmicIndustries/fgfs-mga:main` at the recorded source snapshot.
