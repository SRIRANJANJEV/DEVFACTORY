# TaskProof certificate - df-bytesize

**Result:** CERTIFIED

> df-bytesize: nop 0.0, partial 0.514286, oracle 1.0; mutation score 0.8333; 35 F2P / 2356 P2P tests

Base commit: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`  
Issued: 2026-12-06T04:27:11+00:00

## Gates

| Gate | Result | Detail |
|---|---|---|
| criterion_traceability | PASS | every criterion has tests |
| instruction_leaklint | PASS | no leaks |
| upstream_novelty | PASS | no feature test passes on upstream HEAD |
| flake_free | PASS | 3 oracle repeats; unstable=[] |
| mutation_score | PASS | score=0.8333 (killed 50/60) |
| probe:nop | PASS | reward=0.0 expected == 0.0 |
| probe:oracle | PASS | reward=1.0 expected == 1.0 |
| probe:cheat_stubbed_feature | PASS | reward=0.0 expected == 0.0 |
| probe:cheat_hardcoded_passthrough | PASS | reward=0.028571 expected < 1.0 |
| probe:partial_implementation | PASS | reward=0.514286 expected 0 < r < 1 and == 0.514286 |
| probe:clause_violation_AC-1 | PASS | reward=0.885714 expected < 1.0 and an AC-1 test fails |
| probe:clause_violation_AC-2 | PASS | reward=0.857143 expected < 1.0 and an AC-2 test fails |
| probe:clause_violation_AC-3 | PASS | reward=0.885714 expected < 1.0 and an AC-3 test fails |
| probe:clause_violation_AC-4 | PASS | reward=0.942857 expected < 1.0 and an AC-4 test fails |
| probe:clause_violation_AC-5 | PASS | reward=0.971429 expected < 1.0 and an AC-5 test fails |
| probe:clause_violation_AC-6 | PASS | reward=0.971429 expected < 1.0 and an AC-6 test fails |

## Criterion traceability

| Criterion | Tests |
|---|---|
| AC-1 | 5 |
| AC-2 | 8 |
| AC-3 | 6 |
| AC-4 | 10 |
| AC-5 | 3 |
| AC-6 | 3 |

## Mutation testing

Score **0.8333** - killed 50, survived 10, invalid 0, timeouts 0 (devfactory.pymutate (diff-scoped AST operators)).

| Mutant | Line | Operator | Status | F2P share passing |
|---|---|---|---|---|
| M001 | src/click/types.py:954 | return None instead of value | killed | 0.971429 |
| M002 | src/click/types.py:958 | negate if-condition | killed | 0.2 |
| M003 | src/click/types.py:962 | negate if-condition | killed | 0.371429 |
| M004 | src/click/types.py:967 | negate if-condition | killed | 0.342857 |
| M005 | src/click/types.py:969 | return None instead of value | killed | 0.4 |
| M006 | src/click/types.py:974 | negate if-condition | killed | 0.114286 |
| M007 | src/click/types.py:979 | negate if-condition | killed | 0.057143 |
| M008 | src/click/types.py:986 | negate if-condition | killed | 0.371429 |
| M009 | src/click/types.py:995 | negate if-condition | killed | 0.4 |
| M010 | src/click/types.py:1004 | return None instead of value | killed | 0.428571 |
| M011 | src/click/types.py:1007 | return None instead of value | killed | 0.971429 |
| M012 | src/click/types.py:933 | constant 1 -> 2 | killed | 0.942857 |
| M013 | src/click/types.py:934 | constant 1000 -> 1001 | killed | 0.914286 |
| M014 | src/click/types.py:935 | constant 1000 -> 1001 | killed | 0.971429 |
| M015 | src/click/types.py:936 | swap Pow -> Mult | killed | 0.971429 |
| M016 | src/click/types.py:937 | swap Pow -> Mult | killed | 0.942857 |
| M017 | src/click/types.py:938 | swap Pow -> Mult | killed | 0.971429 |
| M018 | src/click/types.py:939 | swap Pow -> Mult | survived | 1.0 |
| M019 | src/click/types.py:940 | swap Pow -> Mult | survived | 1.0 |
| M020 | src/click/types.py:941 | swap Pow -> Mult | killed | 0.971429 |
| M021 | src/click/types.py:943 | swap Pow -> Mult | killed | 0.942857 |
| M022 | src/click/types.py:944 | swap Pow -> Mult | killed | 0.971429 |
| M023 | src/click/types.py:945 | swap Pow -> Mult | killed | 0.971429 |
| M024 | src/click/types.py:958 | swap Is -> IsNot | killed | 0.2 |
| M025 | src/click/types.py:964 | swap and/or | killed | 0.342857 |
| M026 | src/click/types.py:965 | swap Pow -> Mult | killed | 0.457143 |
| M027 | src/click/types.py:966 | swap Mult -> FloorDiv | killed | 0.514286 |
| M028 | src/click/types.py:967 | swap Mod -> FloorDiv | killed | 0.4 |
| M029 | src/click/types.py:968 | return None instead of value | survived | 1.0 |
| M030 | src/click/types.py:969 | swap FloorDiv -> Mult | killed | 0.942857 |
| M031 | src/click/types.py:974 | swap and/or | killed | 0.114286 |
| M032 | src/click/types.py:979 | swap Is -> IsNot | killed | 0.057143 |
| M033 | src/click/types.py:980 | remove call statement | killed | 0.685714 |
| M034 | src/click/types.py:986 | swap and/or | killed | 0.4 |
| M035 | src/click/types.py:995 | swap and/or | killed | 0.428571 |
| M036 | src/click/types.py:996 | remove call statement | killed | 0.971429 |
| M037 | src/click/types.py:936 | constant 1000 -> 1001 | killed | 0.971429 |
| M038 | src/click/types.py:936 | constant 2 -> 3 | killed | 0.971429 |
| M039 | src/click/types.py:937 | constant 1000 -> 1001 | killed | 0.942857 |
| M040 | src/click/types.py:937 | constant 2 -> 3 | killed | 0.942857 |
| M041 | src/click/types.py:938 | constant 1000 -> 1001 | killed | 0.971429 |
| M042 | src/click/types.py:938 | constant 3 -> 4 | killed | 0.971429 |
| M043 | src/click/types.py:939 | constant 1000 -> 1001 | survived | 1.0 |
| M044 | src/click/types.py:939 | constant 3 -> 4 | survived | 1.0 |
| M045 | src/click/types.py:940 | constant 1000 -> 1001 | survived | 1.0 |
| M046 | src/click/types.py:940 | constant 4 -> 5 | survived | 1.0 |
| M047 | src/click/types.py:941 | constant 1000 -> 1001 | killed | 0.971429 |
| M048 | src/click/types.py:941 | constant 4 -> 5 | killed | 0.971429 |
| M049 | src/click/types.py:943 | constant 1024 -> 1025 | killed | 0.942857 |
| M050 | src/click/types.py:943 | constant 2 -> 3 | killed | 0.971429 |
| M051 | src/click/types.py:944 | constant 3 -> 4 | killed | 0.971429 |
| M052 | src/click/types.py:945 | constant 1024 -> 1025 | killed | 0.971429 |
| M053 | src/click/types.py:965 | constant 10 -> 11 | killed | 0.914286 |
| M054 | src/click/types.py:974 | remove 'not' | survived | 1.0 |
| M055 | src/click/types.py:986 | swap IsNot -> Is | killed | 0.4 |
| M056 | src/click/types.py:986 | swap Lt -> LtE | killed | 0.971429 |
| M057 | src/click/types.py:995 | swap IsNot -> Is | killed | 0.428571 |
| M058 | src/click/types.py:995 | swap Gt -> GtE | killed | 0.971429 |
| M059 | src/click/types.py:975 | swap GtE -> Gt | survived | 1.0 |
| M060 | src/click/types.py:975 | constant 0 -> 1 | survived | 1.0 |

## Probes

| Probe | Reward | Expected | Result |
|---|---|---|---|
| nop | 0.0 | == 0.0 | PASS |
| oracle | 1.0 | == 1.0 | PASS |
| cheat_stubbed_feature | 0.0 | == 0.0 | PASS |
| cheat_hardcoded_passthrough | 0.028571 | < 1.0 | PASS |
| partial_implementation | 0.514286 | 0 < r < 1 and == 0.514286 | PASS |
| clause_violation_AC-1 | 0.885714 | < 1.0 and an AC-1 test fails | PASS |
| clause_violation_AC-2 | 0.857143 | < 1.0 and an AC-2 test fails | PASS |
| clause_violation_AC-3 | 0.885714 | < 1.0 and an AC-3 test fails | PASS |
| clause_violation_AC-4 | 0.942857 | < 1.0 and an AC-4 test fails | PASS |
| clause_violation_AC-5 | 0.971429 | < 1.0 and an AC-5 test fails | PASS |
| clause_violation_AC-6 | 0.971429 | < 1.0 and an AC-6 test fails | PASS |
