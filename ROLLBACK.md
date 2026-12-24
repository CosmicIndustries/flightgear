# Rollback

| Point | Commit |
|---|---|
| `next` before the two private aircraft folders were deleted from `mga/` (2026-12-24) | `a3b4f8f` |
| `next` before 2026-12-16 | `da5a490` |
| Before PR #5 | `36045c8` |
| Before any fork work | `807e406` (upstream) |

## Undo one merged PR
The PRs were squash-merged, so each is one commit:
```
git revert <commit>   # #1 ec7ebf7, #2 0329938, #3 50e7fac, #4 e0a92d3, #5 da5a490
```

## Return the fork to upstream
```
git switch -c pre-fork 807e406
```
Resetting `next` itself and force-pushing rewrites history and needs an explicit OK.
