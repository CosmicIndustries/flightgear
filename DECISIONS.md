# Decisions

## 2026-12-24: the user's IP stays out of this public fork
The user's rule: "dont make any ip public". Two aircraft folders the user treats as their own inventions were deleted from `mga/` on `next`, matching fgfs-mga. History was not rewritten, so existing commit hashes and rollback points stay valid; removal does not undo the earlier public dates.

## 2026-12-13: bring the MGA workspace into the simulator source tree
PR #2 imported it as a history-preserving subtree, then PR #3 pinned `CosmicIndustries/fgfs-mga` as a submodule at a fixed commit so the simulator build and the training workspace move together **(inferred: the submodule is the current link; check `mga/` before relying on the subtree)**.

## 2026-12-13: FSDP v1 as the world-state replication format
PR #1 set a fixed 32-byte `FGSD` envelope, big-endian fields and a 1,200-byte inner-packet ceiling, with reproducible conformance fixtures.

## 2026-12-13: high-altitude terrain driven by AGL altitude
PR #4 activates the extended paging above 1,000 m AGL and blends to full range by 10,000 m, using the mean Earth radius for the geometric horizon.

## Fork policy
Changes stay in this fork; nothing is proposed upstream without a separate decision.
