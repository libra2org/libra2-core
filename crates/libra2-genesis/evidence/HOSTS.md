# Offline qualification packs

Verify each archive against the originating manifest over a separate trusted channel. Unpack on an authorized, isolated machine with Python and PyNaCl. Run `python3 -B conformance.py` and record the result alongside the policy source digest. The manifest assigns validator indices [0,1], [2,3], [4,5], [6]. Bundles contain public test code only. Enrollment is disabled.

The local partition exercise groups the first five validators against two, then four against three. Physical placement, separate operators, hardware identity and measured runtime each need separate evidence. Before any cross-host qualification, require independent operators and failure domains, fresh per-device credentials, authenticated private transport, a pinned common bootstrap, non-rollback vote state and independent journal appraisal. Keep the issuer separate from evidence authorities. No such trust roots are distributed here.
