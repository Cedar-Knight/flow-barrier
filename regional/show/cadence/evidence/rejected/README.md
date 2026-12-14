# Excluded installation test | 2.1.0

The extracted local build passed the administrative smoke test. The independent traffic verifier then rejected it. This run was outside the twelve matched cases. Its numbers are excluded from the comparison.

In the [transfer log](changes.csv) the first loan opened at 1,807 and returned at 5,083. The [4,992 observation](votes.csv) still favoured the current allocation of three inbound lanes while that return was in progress. At 5,084 the actuator acted on the old value without a new observation. A second loan and return followed. The last opening at 6,175 was after the last vehicle left. The old verifier first rejected the session end time. The [recorded commands](decisions.csv) also fail the requirement for an unblocked new vote at each closure.

The prototype ZIP was moved out of the deliverables. Its SHA-256 was `c8ec0397f37459948aa6c61d9a9b3f8d99668b780e92afc20116eeb503b6e026`. The local build stamp identifies the DLL. These untouched files are a regression case for the fresh-command check.
