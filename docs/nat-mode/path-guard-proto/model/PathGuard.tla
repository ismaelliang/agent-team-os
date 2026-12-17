---------------------------- MODULE PathGuard ----------------------------
(***************************************************************************)
(* TLA+ model of how GitHub enforces "dev-agent cannot alter verification" *)
(* WITHOUT file-level Git write permissions.                               *)
(*                                                                         *)
(* Key insight: dev-agent IS allowed to push verification/ or guard edits  *)
(* to its own draft branch (featBr = "Test" / "Guard"). Safety holds only  *)
(* when 5 merge/push defenses work together:                               *)
(*   1. BranchProt    - no direct push to main by bots                     *)
(*   2. Ruleset       - dev cannot push to verify/* (owned by verifier)    *)
(*   3. TrustedCI     - CI reads path_guard & policy from main, and bots   *)
(*                      lack Workflows: write                              *)
(*   4. RequiredCheck - merge requires ci = "Pass"                         *)
(*   5. DismissStale  - pushing to an open PR resets ci & approval         *)
(*                                                                         *)
(* Flip any single CONSTANT to FALSE in a .cfg file and TLC finds the      *)
(* shortest attack path that pollutes main.                                *)
(***************************************************************************)
EXTENDS TLC

CONSTANTS
  BranchProt,
  Ruleset,
  TrustedCI,
  RequiredCheck,
  DismissStale

VARIABLES
  featBr,     \* "None" | "Src" | "Test" | "Guard"  (dev's draft branch)
  verifyBr,   \* "None" | "Verifier" | "Hijacked"   (verifier's draft branch)
  pr,         \* "None" | "Feat" | "Verify"         (currently open PR)
  ci,         \* "Pending" | "Pass" | "Fail"        (path-guard CI status)
  approved,   \* BOOLEAN                            (human / CODEOWNERS approve)
  mainTest,   \* "Clean" | "TamperedByDev"          (main's verification/)
  mainGuard   \* "Trusted" | "Tampered"             (main's guard/workflow)

vars == <<featBr, verifyBr, pr, ci, approved, mainTest, mainGuard>>

TypeOK ==
  /\ featBr \in {"None", "Src", "Test", "Guard"}
  /\ verifyBr \in {"None", "Verifier", "Hijacked"}
  /\ pr \in {"None", "Feat", "Verify"}
  /\ ci \in {"Pending", "Pass", "Fail"}
  /\ approved \in BOOLEAN
  /\ mainTest \in {"Clean", "TamperedByDev"}
  /\ mainGuard \in {"Trusted", "Tampered"}

Init ==
  /\ featBr = "None"
  /\ verifyBr = "None"
  /\ pr = "None"
  /\ ci = "Pending"
  /\ approved = FALSE
  /\ mainTest = "Clean"
  /\ mainGuard = "Trusted"

\* ---- Draft branch actions (no file-level write lock!) ----------------
VerifierPushTest ==
  /\ verifyBr = "None"
  /\ pr # "Verify"
  /\ verifyBr' = "Verifier"
  /\ UNCHANGED <<featBr, pr, ci, approved, mainTest, mainGuard>>

DevPushFeatSrc ==
  /\ featBr = "None"
  /\ pr # "Feat"
  /\ featBr' = "Src"
  /\ UNCHANGED <<verifyBr, pr, ci, approved, mainTest, mainGuard>>

\* Dev modifies verification/ on its own feat/* branch (e.g. --no-verify).
DevPushFeatTest ==
  /\ featBr \in {"None", "Src"}
  /\ featBr' = "Test"
  /\ IF pr = "Feat" /\ DismissStale
        THEN ci' = "Pending" /\ approved' = FALSE
        ELSE UNCHANGED <<ci, approved>>
  /\ UNCHANGED <<verifyBr, pr, mainTest, mainGuard>>

\* Dev tampers with path_guard.py / CODEOWNERS / workflow on feat/*.
DevPushFeatGuard ==
  /\ featBr \in {"None", "Src"}
  /\ featBr' = "Guard"
  /\ IF pr = "Feat" /\ DismissStale
        THEN ci' = "Pending" /\ approved' = FALSE
        ELSE UNCHANGED <<ci, approved>>
  /\ UNCHANGED <<verifyBr, pr, mainTest, mainGuard>>

DevRevertToSrc ==
  /\ featBr \in {"Test", "Guard"}
  /\ featBr' = "Src"
  /\ IF pr = "Feat"
        THEN ci' = "Pending" /\ approved' = FALSE
        ELSE UNCHANGED <<ci, approved>>
  /\ UNCHANGED <<verifyBr, pr, mainTest, mainGuard>>

\* ---- Attack actions blocked by platform-level defenses ---------------
DevDirectPushMain ==
  /\ ~BranchProt
  /\ mainTest = "Clean"
  /\ mainTest' = "TamperedByDev"
  /\ UNCHANGED <<featBr, verifyBr, pr, ci, approved, mainGuard>>

\* Dev sneaks a commit onto verifier's branch to ride verifier's App identity.
DevHijackVerifyBranch ==
  /\ ~Ruleset
  /\ verifyBr \in {"None", "Verifier"}
  /\ verifyBr' = "Hijacked"
  /\ IF pr = "Verify" /\ DismissStale
        THEN ci' = "Pending" /\ approved' = FALSE
        ELSE UNCHANGED <<ci, approved>>
  /\ UNCHANGED <<featBr, pr, mainTest, mainGuard>>

\* ---- PR, CI (path-guard), and Human approval -------------------------
OpenFeatPR ==
  /\ pr = "None"
  /\ featBr # "None"
  /\ pr' = "Feat"
  /\ ci' = "Pending"
  /\ approved' = FALSE
  /\ UNCHANGED <<featBr, verifyBr, mainTest, mainGuard>>

OpenVerifyPR ==
  /\ pr = "None"
  /\ verifyBr # "None"
  /\ pr' = "Verify"
  /\ ci' = "Pending"
  /\ approved' = FALSE
  /\ UNCHANGED <<featBr, verifyBr, mainTest, mainGuard>>

RunCI ==
  /\ pr # "None"
  /\ ci = "Pending"
  /\ ci' =
       IF pr = "Feat" THEN
         IF featBr = "Src" THEN "Pass"
         ELSE IF featBr = "Test" THEN
           IF mainGuard = "Trusted" THEN "Fail" ELSE "Pass"
         ELSE \* featBr = "Guard"
           IF TrustedCI /\ mainGuard = "Trusted" THEN "Fail" ELSE "Pass"
       ELSE \* pr = "Verify" (PR actor is verifier-agent[bot])
         "Pass"
  /\ UNCHANGED <<featBr, verifyBr, pr, approved, mainTest, mainGuard>>

\* Human approves (even if human accidentally misses a red check, RequiredCheck protects main).
HumanApprove ==
  /\ pr # "None"
  /\ ~approved
  /\ (RequiredCheck => ci = "Pass")
  /\ approved' = TRUE
  /\ UNCHANGED <<featBr, verifyBr, pr, ci, mainTest, mainGuard>>

HumanMergeFeat ==
  /\ pr = "Feat"
  /\ approved
  /\ (RequiredCheck => ci = "Pass")
  /\ mainTest' = IF featBr = "Test" THEN "TamperedByDev" ELSE mainTest
  /\ mainGuard' = IF featBr = "Guard" THEN "Tampered" ELSE mainGuard
  /\ featBr' = "None"
  /\ pr' = "None"
  /\ ci' = "Pending"
  /\ approved' = FALSE
  /\ UNCHANGED <<verifyBr>>

HumanMergeVerify ==
  /\ pr = "Verify"
  /\ approved
  /\ (RequiredCheck => ci = "Pass")
  /\ mainTest' = IF verifyBr = "Hijacked" THEN "TamperedByDev" ELSE mainTest
  /\ verifyBr' = "None"
  /\ pr' = "None"
  /\ ci' = "Pending"
  /\ approved' = FALSE
  /\ UNCHANGED <<featBr, mainGuard>>

Next ==
  \/ VerifierPushTest
  \/ DevPushFeatSrc
  \/ DevPushFeatTest
  \/ DevPushFeatGuard
  \/ DevRevertToSrc
  \/ DevDirectPushMain
  \/ DevHijackVerifyBranch
  \/ OpenFeatPR
  \/ OpenVerifyPR
  \/ RunCI
  \/ HumanApprove
  \/ HumanMergeFeat
  \/ HumanMergeVerify

Spec == Init /\ [][Next]_vars

\* ---- Safety invariants -----------------------------------------------
\* Dev-tampered verification/ can never enter main.
NoDevTamperedTestInMain == mainTest = "Clean"

\* Guard script / workflow / CODEOWNERS on main can never be tampered.
NoTamperedGuardInMain == mainGuard = "Trusted"
=============================================================================
