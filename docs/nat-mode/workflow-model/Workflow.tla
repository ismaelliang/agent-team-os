---------------------------- MODULE Workflow ----------------------------
(***************************************************************************)
(* nat-mode human-agent workflow protocol (small prototype).               *)
(*                                                                         *)
(* Stages: Prototype -> Spec (human gate) -> Verification first (red) ->   *)
(*         Dev implementation -> Verification (green) -> PR (human gate)   *)
(*         -> Merged.                                                      *)
(*                                                                         *)
(* Actor prefixes name who owns each action: Human, Lead, Verifier, Dev.   *)
(***************************************************************************)
EXTENDS TLC

VARIABLES
  phase,        \* current workflow stage
  specApproved, \* human approved the spec
  verify,       \* verification asset state: Absent / Red / Green
  evidence,     \* evidence freshness: None / Stale / Fresh
  redObserved   \* red check was observed before dev started

vars == <<phase, specApproved, verify, evidence, redObserved>>

PhaseDomain ==
  {"Prototyping", "SpecDraft", "SpecReview", "VerifyFirst",
   "Implementing", "VerifyRun", "PRReview", "Merged", "Rejected"}

VerifyDomain == {"Absent", "Red", "Green"}
EvidenceDomain == {"None", "Stale", "Fresh"}

TypeOK ==
  /\ phase \in PhaseDomain
  /\ specApproved \in BOOLEAN
  /\ verify \in VerifyDomain
  /\ evidence \in EvidenceDomain
  /\ redObserved \in BOOLEAN

Init ==
  /\ phase = "Prototyping"
  /\ specApproved = FALSE
  /\ verify = "Absent"
  /\ evidence = "None"
  /\ redObserved = FALSE

\* ---- Prototype layer -------------------------------------------------
HumanAdoptDirection ==
  /\ phase = "Prototyping"
  /\ phase' = "SpecDraft"
  /\ UNCHANGED <<specApproved, verify, evidence, redObserved>>

HumanDropPrototype ==
  /\ phase = "Prototyping"
  /\ phase' = "Rejected"
  /\ UNCHANGED <<specApproved, verify, evidence, redObserved>>

\* ---- Spec layer (human gate) -----------------------------------------
LeadSubmitSpec ==
  /\ phase = "SpecDraft"
  /\ phase' = "SpecReview"
  /\ UNCHANGED <<specApproved, verify, evidence, redObserved>>

HumanRequestSpecChanges ==
  /\ phase = "SpecReview"
  /\ phase' = "SpecDraft"
  /\ UNCHANGED <<specApproved, verify, evidence, redObserved>>

HumanRejectSpec ==
  /\ phase = "SpecReview"
  /\ phase' = "Rejected"
  /\ UNCHANGED <<specApproved, verify, evidence, redObserved>>

HumanApproveSpec ==
  /\ phase = "SpecReview"
  /\ phase' = "VerifyFirst"
  /\ specApproved' = TRUE
  /\ UNCHANGED <<verify, evidence, redObserved>>

\* ---- Verification-first layer ----------------------------------------
VerifierWriteRedChecks ==
  /\ phase = "VerifyFirst"
  /\ phase' = "Implementing"
  /\ verify' = "Red"
  /\ redObserved' = TRUE
  /\ evidence' = "None"
  /\ UNCHANGED <<specApproved>>

DevSubmitForVerify ==
  /\ phase = "Implementing"
  /\ phase' = "VerifyRun"
  /\ evidence' = "Stale"  \* code changed, any earlier evidence is no longer fresh
  /\ UNCHANGED <<specApproved, verify, redObserved>>

VerifierPass ==
  /\ phase = "VerifyRun"
  /\ phase' = "PRReview"
  /\ verify' = "Green"
  /\ evidence' = "Fresh"
  /\ UNCHANGED <<specApproved, redObserved>>

VerifierFail ==
  /\ phase = "VerifyRun"
  /\ phase' = "Implementing"
  /\ verify' = "Red"
  /\ evidence' = "Stale"
  /\ UNCHANGED <<specApproved, redObserved>>

\* ---- PR review layer (human gate) ------------------------------------
DevPushToPR ==
  /\ phase = "PRReview"
  /\ phase' = "PRReview"
  /\ evidence' = "Stale"  \* dev pushes a new commit while PR is open
  /\ UNCHANGED <<specApproved, verify, redObserved>>

HumanRequestChanges ==
  /\ phase = "PRReview"
  /\ phase' = "Implementing"
  /\ evidence' = "Stale"
  /\ UNCHANGED <<specApproved, verify, redObserved>>

HumanMergePR ==
  /\ phase = "PRReview"
  /\ verify = "Green"
  /\ evidence = "Fresh"
  /\ phase' = "Merged"
  /\ UNCHANGED <<specApproved, verify, evidence, redObserved>>

\* ---- Terminal states (no-op so TLC does not report deadlock) ----------
Done ==
  /\ phase \in {"Merged", "Rejected"}
  /\ UNCHANGED vars

Next ==
  \/ HumanAdoptDirection
  \/ HumanDropPrototype
  \/ LeadSubmitSpec
  \/ HumanRequestSpecChanges
  \/ HumanRejectSpec
  \/ HumanApproveSpec
  \/ VerifierWriteRedChecks
  \/ DevSubmitForVerify
  \/ VerifierPass
  \/ VerifierFail
  \/ DevPushToPR
  \/ HumanRequestChanges
  \/ HumanMergePR
  \/ Done

Spec == Init /\ [][Next]_vars

\* ---- Rules that must hold in every reachable state -------------------
\* Implementation only after the human approved the spec.
SpecGate ==
  phase \in {"VerifyFirst", "Implementing", "VerifyRun", "PRReview", "Merged"}
  => specApproved

\* Dev never starts without verifier checks that were first seen red.
ChecksBeforeDev ==
  phase \in {"Implementing", "VerifyRun", "PRReview", "Merged"}
  => (verify # "Absent" /\ redObserved)

\* A merge needs green verification whose evidence still matches the code.
NoMergeWithoutFreshGreen ==
  phase = "Merged"
  => (verify = "Green" /\ evidence = "Fresh")

\* Prototype path can never jump straight to a merged artifact.
NoProtoDirectMerge ==
  phase = "Merged"
  => specApproved
=============================================================================
