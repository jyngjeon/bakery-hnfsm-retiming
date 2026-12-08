# 진행 현황 (2026-12-07 기준)

근거는 원본 노트북(`1단계.ipynb`, 리팩토링 후 삭제)의 저장된 출력, `docs/notes/`의 전처리 노트, 리팩토링 후 `experiments/`와 `tests/`로 다시 실행한 결과다.

> 현재 코드는 팀원이 `han/` 폴더로 전달한 자료다. 노트북은 팀원 개인 conda 환경에서 실행되었다.

## 1. 단계별 상태

최종 마감: **12/14**

| 단계 | 상태 | 내용 |
|---|---|---|
| 1. 데이터 정리, decoder, checker | **대부분 완료** | 전처리, HNFSM decoder, 독립 checker 동작. Table 1 예제는 테스트로 추가함. 미완: Gantt chart, makespan 하한 점검 |
| 2. 알고리즘 연결 | **완료 (2026-12-07)** | NSGA-II(2026-11-27, 9절), SPEA2·GDE3·OMOPSO·SMPSO(2026-12-07, 17절)를 Table 5 설정으로 연결 |
| 3. 재현 실험 A | **완료 (2026-12-07)** | 5종 R1/R2(9절, 17절), 5종 PF*로 지표 재계산, 통계 검정, PCA + GMM, 논문 대조(18절). B2 반영 BK50 재실행(20절). GMM 방식은 22절 확정 |
| 4. Retiming 구현·부분문제 검증 | **완료** | BK15·BK50 공통 모듈, 66개 회귀·신규 200개, 독립 전수탐색(13–15절). NSGA-II 통합 완료(16절) |
| 5. B0 vs P1, Ablation | **완료 (2026-12-06)** | 같은 평가 횟수·같은 실행시간, BK15 ablation(16절). 방향 A·B2 반영 재실행(20절): BK50 P1 우위 유의하지 않음(p = 0.375). HV 주 비교 두 개/인스턴스 Holm(22절 확정) |
| 6. 분석·보고서 | **진행 중 (2026-12-08)** | 최종 보고서는 슬라이드. 구성안·세부 분석 G1–G8·일정은 `docs/report-plan.md`. G1·G2 완료(19, 21절) |

2026-11-27 계획 변경: NSGA-II로 구현·검증 → Retiming → B0 vs P1을 먼저 마치고, 나머지 알고리즘 4종은 그 뒤에 덧붙인다(PROJECT.md 7절, TODO.md (C)).

## 2. 현재 있는 것

**전처리 (`src/bakery/preprocess.py`, `experiments/preprocess-data.py`)**
- 원본 Excel을 machines, employees, operations 표로 분리해 `data/processed/bk{15,50}-clean.{json,xlsx}`를 만든다.
- 인덱스:
  - 연속 인덱스 `k`, `l`
  - 그룹 `g`. batch 전개분은 뒤 번호로 붙인다.
  - 작업 순서 `s`
- 작업 정보:
  - `resource_type`(NONE / EMPLOYEE / MACHINE / OVEN)
  - `eligible_k`, `eligible_l`

**CP-SAT (`src/bakery/cpsat.py`, `experiments/stage1-cpsat-bk15.py`)**
- BK15 전체 모델을 OR-Tools CP-SAT로 makespan만 최소화했다. 결과는 **OPTIMAL, makespan 471**이고 checker PASS다.
- OIDT는 최적화 대상이 아니라 실행마다 달라진다(원본 노트북 281, 리팩토링 후 seed 0 실행 206, 재실행 357). workers 8의 병렬 탐색 때문에 seed를 고정해도 같은 해가 나오지 않는다. makespan 471은 매번 같다.

**HNFSM decoder (`src/bakery/decoder.py`)**
- 구성: `spv_to_group_order`, `load_hnfsm_instance`, `hnfsm_decode`
- 방식: bitmask 기반이다. 그룹 시작시각 `T_g`를 1분 단위로 훑어 first-fit(가장 낮은 인덱스) 자원 배정이 성공한 첫 시각에 그룹 전체를 배치한다. 모든 자원 조합의 earliest-feasible 시작을 보장하지는 않는다(19절).
- 실패 처리: 배치에 실패하면 `(1e9, 1e9)`를 반환한다.

**NSGA-II 데모 (`src/bakery/problem.py`, `experiments/stage1-nsga2-demo.py`)**
- 설정: BK15, population 20, SBX 0.9, 200회 평가. 리팩토링하면서 seed 2001을 고정했다(원본은 seed 없음).
- 결과 front: 원본 (475, 180), (478, 154) / seed 2001 (475, 300), (478, 242), (493, 212), (494, 167), (503, 142)

**독립 checker (`src/bakery/checker.py`)**
- 검사 항목: 완전성, M6–M12, M15–M19, 목적함수 재계산
- BK15·BK50 원래 순서, CP-SAT 해, NSGA-II 데모 해 모두 PASS다.

**회귀 테스트 (`tests/`, 9개 통과)**
- 전처리 결과가 `data/processed/` JSON과 같은지
- 원래 순서 BK15 (519, 273), BK50 (1202, 2409)와 random SPV(seed 42) 결과가 원본 노트북과 같은지
- 논문 Table 3 SPV 예제, Table 1 예제(makespan 244, oven idle 53)
- UNLIMITED 기계 용량 무제한 처리

## 3. 핵심 수치

OIDT는 구획별 합집합 정의 기준이다.

| 항목 | BK15 | BK50 |
|---|---|---|
| 정제 후 그룹 / 작업 | 16 / 164 | 62 / 679 |
| 원래 순서 (makespan, OIDT) | (519, 273) | (1277, 3646) (B2 이전 (1202, 2409)) |
| 원래 순서 OIDT, 논문 M2 그대로 계산 | 187 | 2607 (B2 이전 1362) |
| CP-SAT 최소 makespan | 471 (OPTIMAL) | 970 (FEASIBLE, 600초, bound 547) |
| NSGA-II 데모 front (seed 2001) | (475, 300) … (503, 142), 5개 | – |
| NSGA-II Table 5, seed 10개 합친 front (9절, BK50은 20절) | (471, 119), (474, 86), (491, 74) | (962, 1411) … (1043, 1155), 5개 |
| 5종 × seed 10개 PF* (R2, 18절, BK50은 20절) | (471, 100), (474, 86), (479, 73), (520, 56) | (962, 1411) … (1097, 1095), 8개 (NSGA-II 5, SPEA2 3) |
| random search 최소 makespan (검토 시 별도 재실행) | 474 (3000회) | 1057 (300회) |
| random 순서 중 infeasible 비율 | 3.4% (102/3000) | 0% (0/300) |
| decoder 1회 평가 시간 | 약 1.5 ms | 약 21 ms |
| 논문 PF* (Fig. 7, p.9) | E1≈(471, 93), E2≈(480, 72) | E2 OIDT 1243, E1→E2: makespan +61 / OIDT −1348, E1 ≈ (934, 2590) (Fig. 10a 판독, 본문 수치와 일치. 이전 판독 940–960) |

## 4. 데이터 처리 결정 (팀원 전처리)

**BK15**
- machine_id 결번(3, 5, 6)을 정리해 k=1..10으로 재부여했다.
- 오븐 4구획(Stone oven A1–A3, Baking chamber B)은 OVEN, Proving chamber는 UNLIMITED, 나머지 5대는 SINGLE로 분류했다.
- 표기 정리:
  - "Product 1"을 "Product 1A"로 통일
  - 공정명 대소문자 통일
  - "Mnaual"을 "Manual"로, "Cutting Machine"을 "Cutter"로 수정
  - 빈 자원 36건을 NONE으로 채움
- batch: Group 6(batches=2)의 2회차를 g=16으로 복제했다.

**BK50**
- 기계 표:
  - 기계 표의 Employee/Manual 더미 행(id 25)을 제거했다.
  - **machine_id 20(Oven 7)이 원본에 없어 오븐 구획이 9개다(논문은 10개).** k=1..23, 오븐은 k=14–22.
  - Retarder, Bun roller, Loaf divider, Loaf shaper는 어떤 작업에서도 쓰이지 않는다.
- **Group 31 분리**: p=2에 WT=15로 시작하는 5개 작업과 WT=30으로 시작하는 5개 작업이 함께 들어 있어, 뒤 묶음을 p=3 "Sourdough Bread-2"로 나눴다.
- **s≥2의 WT를 0으로 정규화**했다. 대상은 Group 5 p=2(34가 반복 기재)와 Group 22 p=1(206은 누적 PT와 같음)이다.
- 제품명 혼용 2건과 공정명 오타 약 10종을 통일했다(일부 변형, 예: "Kneading 1", "Transfer to freezer/freezing"은 남아 있음). 빈 자원 103건은 NONE으로 채웠다.
- **batch 전개**: batches=2인 그룹 12개와 batches=3인 그룹 5개에서 22개 그룹(g=41–62)이 추가되었다.
- **Group 18**: p=1 "Dough C"만 batches=1이다. 그룹 최댓값 기준으로 Dough C까지 함께 2회 전개했다.
- **Group 31 p=3 Boxing (TODO B2, 2026-12-07 결정·반영)**: 원본 자원 칸이 비어 NONE이었다. 1회차 Boxing이 Manual이므로 Manual(직원 1–10)로 보정했다(`preprocess.py` (4b)). 바뀐 행은 이 1행뿐이다. BK50 결과는 모두 재실행했다(20절).

## 5. 모델링 가정 (논문에 명시되지 않음)

2026-11-26 팀 결정으로 확정했다(TODO (A) A1–A6). 근거는 `docs/decisions-A.md`에 있다.

1. **OIDT는 구획별 점유구간 합집합 기준**으로 계산한다(제안서 5.3, A1).
   - 논문 M2를 그대로 쓰면 같은 그룹이 같이 굽는 작업의 PT가 두 번 차감되어, 최적화하면 OIDT가 음수까지 내려간다(BK15 −28).
   - 보고서에는 M2 그대로의 값을 병기한다.
2. **batch는 서로 독립된 그룹으로 전개**한다(A5).
   - 근거는 데이터셋 Description 시트의 "batches of same group do not depend on each other"이고, 논문에는 batch 언급이 없다.
   - 전개하지 않으면 BK50 makespan이 논문 E1과 규모부터 다르다(638 vs ≈ 940–960).
3. **자원 선택은 first-fit(가장 낮은 인덱스)** 이다(A3). 논문은 "based on availability"라고만 쓴다. 오븐 used_first·min_idle은 민감도 실험으로만 쓴다. B0·P1은 같은 규칙을 쓴다.
4. **같은 그룹 오븐 공동 사용은 겹침 형태에 제한이 없다**(A4). 동시 시작을 요구하지 않는다.
5. **`T_g`는 1분 단위로 탐색**하고 가장 이른 시각을 고른다.
6. **배치할 수 없는 순서는 `(1e9, 1e9)` penalty**를 준다(A2). 논문에는 언급이 없다. 알고리즘별 infeasible 발생률을 함께 보고한다.
7. **Group 18 Dough C를 2회 전개**하고(A5), **Group 31을 p=3으로 분리**했다.
8. **iteration은 세대 수**다(A6). population 50 × 300세대 = 15,000회 평가이고, 50·100·200·300세대 시점의 front를 저장한다.
9. **성능 비교 주 지표는 RHA**다(A6, 논문 Eq. 6). PF*는 같은 인스턴스에서 모든 알고리즘의 해를 합친 nondominated set이다. HV reference point는 [0, 1] 정규화 후 (1.1, 1.1)이다.
10. SBX와 polynomial mutation의 **distribution index는 20**(jMetalPy 기본값)이다. Table 5에 값이 없다.
11. **나머지 4종의 Table 5에 없는 설정**(2026-12-07, 17절). 모두 jMetalPy 1.9.0 구현이다.
    - GDE3 K = 0.5(jMetalPy 기본값).
    - OMOPSO perturbation 0.5(기본값), non-uniform mutation max_iterations = 300세대, epsilon 0.0075(jMetalPy 예제값). 목적값이 정수라 epsilon 0.0075 격자는 1보다 촘촘하므로 epsilon archive는 일반 nondominated set과 같다.
    - OMOPSO·SMPSO leaders archive는 CrowdingDistanceArchive(50), swarm 크기와 같게 두었다.
    - SMPSO는 jMetalPy 기본값(C1·C2 ~ U(1.5, 2.5), W = 0.1)을 Table 5 값(C1·C2 ~ U(1, 2.5), W = 0.2)으로 바꿨다. OMOPSO는 기본값이 Table 5와 같다.
    - 세대별 front는 각 알고리즘의 `result()`에서 뽑는다. NSGA-II·SPEA2·GDE3는 population, OMOPSO는 epsilon archive, SMPSO는 leaders archive다(PSO swarm은 쓰지 않는다).

## 6. 알려진 문제

- **[수정됨, 2026-11-24] UNLIMITED 기계 처리**
  - 원본 decoder는 UNLIMITED 기계(BK15 Proving chamber)를 쓰는 작업이 생기면 `KeyError`가 났고, CP-SAT은 UNLIMITED에도 NoOverlap을 걸었다.
  - 리팩토링하면서 decoder는 용량 검사 없이 첫 적격 기계를 배정하고, CP-SAT은 UNLIMITED에 제약을 걸지 않도록 고쳤다(`tests/test_decoder.py`). 현재 데이터에는 이런 작업이 없어 기존 결과는 그대로다.
- **[수정됨, 2026-12-07] BK50 Group 31의 2회차 Boxing**은 원본 자원 칸이 비어 있어 NONE이 되었다. 1회차 Boxing은 Manual이다. Manual 누락으로 보고 Manual로 보정했다(TODO B2, 4절).
- **[설정] NSGA-II 데모(`experiments/stage1-nsga2-demo.py`)** 는 Table 5 설정과 다르다(population 20, SBX 0.9). 원본 노트북은 seed가 없었고(`random_seed = 2001` 셀은 실행되지 않음), 리팩토링 후에는 seed 2001을 고정했다.
- **[문서] 원본 노트북 cell 14 markdown**은 "논문 BK15 PF* 최소 makespan 약 471분"을 논문 본문 수치처럼 썼다. 노트북은 삭제했으므로 보고서에 옮길 때 출처를 "팀 CP-SAT 결과, Fig. 7a 판독값과 일치"로 적는다.
- **[문서] 전처리 docx 3건**은 모두 2절부터 시작한다(1절 없음). 「결과판단」은 문서에 없는 "위 코드"를 언급한다.
- **[참고] decoder 내부 자원 선택**은 그룹 안 작업을 (p, s) 순서로 배정한다. 다른 배정이면 들어갈 수 있는 시각을 놓쳐 `T_g`가 늦어질 수 있다. 영향은 작다.
- **[참고] BK50 makespan 격차**: random search 최소 1057은 논문 E1(약 940–960)과 차이가 크다. 실제 최적화 후 다시 비교해야 한다.
  - 2026-11-27: NSGA-II Table 5(seed 10개) 최소 makespan은 960, seed 중앙값 986.5다. 논문 E1 ≈ 934(Fig. 10a 판독)보다 26분 길다. CP-SAT은 931(9절, 8절).

## 7. 코드 리팩토링 (2026-11-24)

- 원본 노트북 `1단계.ipynb`의 로직을 `src/bakery/`로 옮기고, 실행부는 `experiments/`로 나눴다. 노트북은 `notebooks/stage1-results.ipynb`(결과 보기 전용)로 대체하고 원본 노트북과 `checker.py`는 저장소에서 삭제했다(원본은 팀원 전달 폴더에 남아 있음).
- 셀 대응:

  | 원본 노트북 | 리팩토링 후 |
  |---|---|
  | cell 4, 6 (전처리) | `src/bakery/preprocess.py`, `experiments/preprocess-data.py` |
  | cell 8 (CP-SAT) | `src/bakery/cpsat.py`, `experiments/stage1-cpsat-bk15.py` |
  | cell 10 (BK50 프로토타입) | 삭제. 무결성 검사는 전처리 assert, 전처리 회귀 테스트(정제 JSON 일치), checker로 대체 |
  | cell 13 (decoder) | `src/bakery/decoder.py`, `experiments/stage1-baseline.py` |
  | cell 17 (local search 데모) | `experiments/stage1-local-search-demo.py` |
  | cell 20, 23 (jMetalPy) | `src/bakery/problem.py`, `experiments/stage1-nsga2-demo.py` (cell 20의 미완성 클래스는 삭제) |
  | cell 26, 28 (checker) | `src/bakery/checker.py` (메시지 영문화, 로직 동일) |

- 검증: 전처리 JSON이 원본과 바이트 단위로 같고, decoder 결과(BK15 519/273, BK50 1202/2409, random SPV 534/221, 1259/2866), local search 데모(528/155), CP-SAT makespan 471이 원본 노트북 출력과 같다.
- 동작 변경은 UNLIMITED 버그 수정과 NSGA-II 데모 seed 고정 두 가지다.
- 파일명 변경: `bk15_clean.*` → `bk15-clean.*`, 전처리 노트·제안서·Retiming 명세 파일명을 영문으로 바꿨다.
- 환경: `pyproject.toml` + `uv.lock`, 프로젝트 루트 `.venv` 하나로 통일했다(`requirements.txt` 삭제). 설치 버전: numpy 2.5.5, pandas 2.3.3, ortools 9.15, jmetalpy 1.9.0.

## 8. TODO (A) 결정 자료 실험 (2026-11-26)

- 목적: TODO (A) 항목별로 어느 선택이 논문 표현과 논문 PF*에 맞는지 확인했다. 결과와 판단은 `docs/decisions-A.md`에 있다. 결정은 아직 하지 않았다.
- 코드 추가. 기본값은 기존 동작과 같고, 회귀 테스트 14개가 통과한다(기존 9개 + 새 옵션 5개).
  - `decoder.hnfsm_decode(..., oven_rule, cobake, oidt)`
    - `oven_rule`: `first_fit` / `used_first` / `min_idle`
    - `cobake`: `any` / `same_start` / `same_start_end`
    - `oidt`: `union` / `m2`
    - `oidt_m2()`를 추가했다.
  - `cpsat.solve_min_makespan(..., cobake)`, 반환값에 `best_bound`와 `oidt_m2`를 추가했다.
  - `problem.BakerySchedulingProblem(path, **decode_kwargs)`
  - `bakery.variants`: batch 미전개와 BK50 Group 18 Dough C 1회 변형 인스턴스. `results/`에 쓰고 `data/processed/`는 건드리지 않는다.
- 실험: `experiments/a-decisions-cpsat.py`, `experiments/a-decisions-nsga2.py`(Table 5 설정, 15,000회 평가, BK15 seed 1–10, BK50 seed 1–3)
- 주요 수치:
  - M2를 최적화하면 BK15 OIDT가 음수(−28)가 된다.
  - BK50 base NSGA-II 최소 OIDT는 1243으로 논문 E2와 같다.
  - BK50 batch 미전개 시 makespan 638(NSGA-II), 569(CP-SAT)로 논문 E1 ≈ 940–960과 맞지 않는다.
  - BK50 CP-SAT(전개, 600초)는 makespan 931이다. 논문 E1보다 낮은 해가 있다.
  - NSGA-II(Table 5) 실행 중 infeasible 비율은 BK15 0.02%, BK50 0%다.
  - 1회 실행 시간(8 프로세스 병렬): BK15 약 50초, BK50 약 5–8분
- Table 5에는 SBX와 polynomial mutation의 distribution index가 없어 jMetalPy 기본값 20을 썼다.

## 9. Stage 2: NSGA-II Table 5 실행과 논문 대조 (2026-11-27)

- 스크립트 `experiments/stage2-nsga2.py`, 결과 `results/stage2-nsga2/`(`summary.json`, `fronts.csv`, `metrics.csv`, `trace.csv`), 보기 `notebooks/stage2-nsga2.ipynb`.
- 설정: Table 5(p.20) population 50, SBX rate 1, polynomial mutation 1/NG, binary tournament, distribution index 20. seed 1–10. 300세대 = 15,000회 평가. 50·100·200·300세대의 population nondominated front를 snapshot으로 저장했다.
  - **iteration 경계 정의(새 가정)**: 초기 population을 1세대로 센다. 따라서 g세대 = 50·g회 평가다(50세대 = 2,500회). `a-decisions-nsga2.py`의 15,000회 예산과 맞추기 위한 선택이고, 1세대 차이라 영향은 작다.
  - seed 1의 snapshot이 논문 방식(iteration별 1 run, R1)에 해당한다. 같은 seed로 50세대만 돌린 결과와 같다.
  - decoder 설정은 PROGRESS 5절 결정 그대로(OIDT 합집합, first-fit, 겹침 자유, batch 전개, 1e9 penalty).
- 새 코드
  - `src/bakery/metrics.py`: PDS(Eq. 2), MSF(Eq. 3), DPF(Eq. 4), HV(Eq. 5), RHA(Eq. 6). MSF는 논문에 인쇄된 식 그대로(분모가 후보 front 범위)다. Table 4의 1 초과 값(1.84 등)은 이 식이라야 나온다. 후보 front가 점 하나면 항을 0으로 둔다(논문 BK40 SPEA2의 0.00과 같은 처리).
  - `src/bakery/paper_ref.py`: 논문 기준값. Table 4와 본문 수치는 정확값이고 Fig. 7a, 10a, 11, 12 값은 300 dpi 그림 판독값이다.
  - `tests/test_metrics.py`: 지표 손계산 테스트 5개. 전체 19개 통과.
- 지표 기준: PF*는 NSGA-II front 전체(seed 10 × snapshot 4)의 nondominated 합집합이다(잠정). RHA와 DPF_norm은 그 front들의 min/max로 [0, 1] 정규화하고 RV = (1.1, 1.1)을 쓴다. DPF는 논문 Fig. 11 축이 분 단위이므로 원 단위 값(DPF_raw)으로 비교한다.
- 실행 점검: infeasible 비율 BK15 0.022%, BK50 0%. front에 오른 해는 모두 checker PASS다. 같은 seed로 두 번 실행해 지표가 같음을 확인했다.

**논문 대조**

| 항목 | BK15 논문 | BK15 재현 | BK50 논문 | BK50 재현 |
|---|---|---|---|---|
| PF* | (471, 93), (478, 84), (480, 72) | (471, 119), (474, 86), (491, 74) | (934, 2590) … (995, 1243), 7개 | (960, 1956) … (1022, 1208), 7개 |
| 최소 makespan | 471 | 471 (seed 7/10) | ≈ 934 | 960 (seed 중앙값 986.5) |
| 최소 OIDT | 72 | 74 (seed 중앙값 95) | 1243 | **1208** (seed 중앙값 1330) |
| E1→E2 | +9 / −21 | +20 / −45 | +61 / −1348 | +62 / −748 |
| 재현 점 중 논문 PF*에 지배되는 점 | – | 2/3 | – | 6/7 |
| RHA 50→300 (NSGA-II) | 67 → 97 | 중앙값 74 → 84, seed 1 59 → 69 | 66 → 97.5 | 중앙값 65 → 88, seed 1 71 → 89 |
| DPF 50→300 (분) | 44 → 11 | 중앙값 22 → 13 | 258 → 78 | 중앙값 283 → 91 |
| PDS 300 (Table 4) | 0.00 | 중앙값 0.33 | −0.09 | 중앙값 0.14 |
| 50 iteration 시간 | 13분 | 약 4초 | 342분 | 약 54초 |

- **맞는 점**: BK15 최소 makespan 471, iteration에 따라 RHA가 오르고 DPF가 내리는 경향, BK50 DPF의 규모(수백 분 → 수십 분), BK50 front 개수(7)와 OIDT 범위(≈1200–2000).
- **다른 점**: BK50 낮은 makespan 쪽(< 960)에 도달하지 못한다. 논문 PF*가 재현 PF*를 대부분 지배한다. E1 부근 OIDT가 논문보다 BK15 +26, BK50은 논문 E1 OIDT 2590보다 오히려 낮지만 makespan이 26분 길다.
- **해석 시 주의**:
  - 논문 PF*는 5종 × iteration 4종의 합집합이고, 재현 PF*는 NSGA-II만의 합집합이다. PDS, MSF, DPF, RHA의 절대값은 비교 대상이 아니다. 5종을 모두 돌린 뒤 다시 계산한다.
  - 논문은 run 하나라서 seed 간 편차가 크다. 논문 값 다수가 재현 seed 분포 안에 든다(BK50 RHA, BK15·BK50 DPF).
  - BK50 최소 OIDT 1208이 논문 E2 1243보다 낮다. 오븐 구획 수 차이(9 vs 10, 4절)와 OIDT 정의 차이가 원인일 수 있다(확인 필요).
  - 계산 시간은 하드웨어와 구현이 달라 비교하지 않는다. 논문의 decoder가 훨씬 느렸던 것으로 보인다.
- 논문 BK50 E1 판독을 940–960에서 **≈ 934**로 고친다. Fig. 10a의 PF* 첫 점이 (934, 2590)이고, 본문의 E1→E2 +61 / −1348과 E2 OIDT 1243이 함께 맞는다(934 + 61 = 995, 1243 + 1348 = 2591). CP-SAT 931(8절)과도 모순이 없다.

- **seed별 E1→E2 (2026-12-06 추가, 300세대 front)**: 논문은 run 하나의 값(BK15 +9 / −21, BK50 +61 / −1348)이다. 재현 seed 10개에서 "makespan을 조금 늘리면 OIDT를 크게 줄일 수 있다"는 경향은 BK50 10/10, BK15 9/10 seed에서 나타난다(BK15 seed 1은 front가 점 하나). 크기는 seed마다 다르다: BK15 중앙값 +13.5 / −35.5, BK50 중앙값 +116 / −850.5(범위 −225 ~ −1091). BK50은 논문보다 makespan을 더 늘려야 하고 OIDT 감소폭은 작다.

## 10. 팀 공유용 현황판 (2026-11-27)

- `status/index.html`: 진행 순서(단계별 진행 막대), 다음 할일, 팀 확인 필요 항목, NSGA-II 논문 대조, 전체 할일을 한 쪽에 모았다. 외부 자원 없이 브라우저로 바로 열린다.
- `status/build-status.py`가 생성한다. 할일 목록은 `docs/TODO.md` (B)(C)의 체크박스를, NSGA-II 수치는 `results/stage2-nsga2/summary.json`을 읽는다. "다음 할일"과 "팀 확인 필요"는 스크립트 안의 목록이라 TODO와 함께 고친다.

## 11. Stage 2 R0 · makespan 하한 · Random Search 대조 (2026-12-02)

- 코드·스크립트: `src/bakery/bounds.py`(해석적 makespan 하한), `tests/test_bounds.py`(전체 21개 테스트 통과), `experiments/stage2-r0-baseline.py`, 결과 `results/stage2-r0-baseline/`(`summary.json`, `random_fronts.csv`, `comparison_metrics.csv`).
- 설정: NSGA-II(`experiments/stage2-nsga2.py`)와 동일 예산(seed 1–10 × 15,000회 평가 = 인스턴스당 150,000회)과 동일 체크포인트(2,500·5,000·10,000·15,000회 = 50·100·200·300세대)로 `spv_to_group_order` random search를 실행해 원래 순서(`1..NG`), 해석적 하한, CP-SAT, NSGA-II와 비교했다. front에 오른 해는 모두 `verify_schedule` PASS다.

**makespan 하한과 기준선**

| 항목 | BK15 | BK50 |
|---|---|---|
| 해석적 하한 (`src/bakery/bounds.py`) | **415** (Oven B 1구획, head 58 + union 331 + tail 26) | **678** (교대시간 반영 작업자 용량: 총 1995분 작업) |
| CP-SAT best_bound / 최선값 | 471 / **471** (OPTIMAL) | 547 / **931** (FEASIBLE, 600초) |
| 논문 PF* E1 makespan | 471 | ≈ 934 |
| NSGA-II (300세대 pooled / seed 중앙값) | 471 / 471.0 | 960 / 986.5 |
| Random Search (15,000회 pooled / seed 중앙값) | 471 / 471.0 | 995 / 1047.0 |
| 원래 순서 (`1..NG`) | 519 (OIDT 273) | 1202 (OIDT 2409) |

- BK50에서는 교대시간을 반영한 작업자 누적 용량 하한(`678`)이 CP-SAT 600초 완화 하한(`547`)보다 131분 더 타이트하다.

**R0 (Random Search vs 원래 순서) 및 NSGA-II 대조 (동일 15,000회 예산, seed 1–10)**

- **BK15**:
  - Random infeasible 비율 `3.402%` (`5,103 / 150,000`). Feasible 해의 중앙값은 `(575, 350)`으로 단일 무작위 표본은 원래 순서 `(519, 273)`보다 대부분 나쁘지만(지배 비율 `5.37%`), 누적 pooled front `(471, 115), (482, 86)`은 원래 순서를 지배한다.
  - 공통 PF*·정규화 기준 300세대(15,000회) 비교에서 **NSGA-II가 RHA(`95.59` vs `92.55`, Wilcoxon `p = 0.0371`)와 DPF_raw(`13.56` vs `29.94`, `p = 0.00195`)에서 Random보다 유의하게 우수**하다. (단, 문제 규모가 작아 Random seed 2가 `(471, 115)`를 찾아 NSGA-II `(471, 119)`를 지배했고, `min_oidt` 74는 NSGA-II만 도달했다.)
- **BK50**:
  - Random infeasible 비율 `0.0%` (`0 / 150,000`). Feasible 해의 중앙값은 `(1278, 3313)`으로 단일 표본이 원래 순서 `(1202, 2409)`를 지배할 확률은 `0.62%`에 그치나, 누적 pooled front `(995, 2989) … (1174, 1525)`은 원래 순서를 지배한다.
  - 300세대(15,000회) 비교에서 **Random pooled front 11개 해 전부가 NSGA-II front에 지배(`11/11`)**되고, NSGA-II는 하나도 지배되지 않는다(`0/7`).
  - 모든 지표에서 **NSGA-II가 Random보다 유의하게 우수**하다(seed 1–10 Wilcoxon 양측 검정): RHA `90.44` vs `60.26` (`p = 0.00195`), DPF_raw `90.7` vs `362.7`분 (`p = 0.00195`), min_makespan `986.5` vs `1047.0` (`p = 0.00391`), min_oidt `1330.0` vs `1739.5` (`p = 0.00195`).

## 12. Gantt chart 대조 및 BK50 최소 OIDT 1208 원인 확인 (2026-12-02)

- 코드·스크립트: `src/bakery/gantt.py`, `tests/test_gantt.py`(전체 22개 테스트 통과), `experiments/stage2-gantt-audit.py`, 결과 `results/stage2-gantt-audit/`(`summary.json`, `schedules/*.csv`, `figures/*.png`, `bk50-9vs10-compartments.csv`), 보기 `notebooks/stage2-gantt.ipynb`.
- **Gantt oven idle 구간과 OIDT 대조**: Table 1 예제(`244, 53`), BK15 원래 순서(`519, 273`)·E1(`471, 119`)·E2(`491, 74`), BK50 원래 순서(`1202, 2409`)·seed 1 최소 OIDT(`1056, 1243`)·전체 최소 OIDT(`1022, 1208`) 모두 `verify_schedule` PASS이며, 각 오븐 구획의 idle gap 구간 길이 합이 `oidt_union`과 정확히 일치함을 확인했다.
  - 특히 BK15 E2 `(491, 74)`에서는 `Oven A1`의 co-baking 중복 시간 `86`분이 M2에서 이중 차감되어 `oidt_m2 = -12`가 되는 현상을 Gantt 상에서 직접 확인했다.
- **BK50 최소 OIDT 1208(< 논문 E2 1243) 원인 분석**:
  1. **OIDT 정의 (`union` vs `M2`)**: `1208`은 구획별 점유구간 합집합(`union`) 기준이다. 동일 스케줄에 논문 식 M2를 그대로 적용하면 `co-bake overlap = 1059`분이 이중 차감되어 **`oidt_m2 = 149`**로 한 자릿수 규모까지 떨어진다. 따라서 논문 E2 `1243`은 무제한 중첩 기준 M2가 아니라 합집합 기준과 같은 스케일이다.
  2. **오븐 구획 수 (9 vs 10, Oven 7 누락)**: `1208` 순서(`seed 8`)에 누락된 10번째 구획(`Oven 7`, `Oven B`)을 복원해 디코딩해도 결과는 `(1022, 1208)`로 동일하다(`Oven 6` 2건, `Oven 8` 3건으로 여유가 있어 5번째 구획으로 넘치지 않기 때문). 반면 `iter=300` front 73개 순서 중 22개(예: `seed 1`의 `(1056, 1243)`)에서는 10구획일 때 greedy `first_fit`이 5번째 구획(`Oven 7`)에 그룹을 먼저 배치해 오히려 긴 유휴구간이 생기며 `(1136, 2503)`으로 악화되었다.
  3. **seed 수 및 makespan 트레이드오프**: 논문 R1 프로토콜(1 run, `seed 1`)에서의 최소 OIDT는 **`1243`**(`(1056, 1243)`)으로 논문 E2와 같다. `1208`은 10개 seed 중 `seed 8` 한 곳에서만 나왔으며, `makespan = 1022`로 논문 E2(`995`)보다 27분 길어 더 높은 makespan을 감수하고 OIDT를 35분 줄인 트레이드오프 해다(10개 seed 최소 OIDT 중앙값 `1330.0`).

## 13. Retiming 독립 구현·검증 완료 (2026-11-28)

- `src/bakery/retiming.py`: BK15·BK50 공통 Group-Based Event-Point Retiming 최종 버전. 한 그룹 전체 이동, 고정 배정, Pareto 비악화, 결정적 동률 처리를 유지한다.
- 기존 코드의 BK15 하드코딩·UNLIMITED 처리·절대경로·비결정적 동률 문제를 보완했다. 기존 66개에서 순서 변경 허용 54개, 고정 48개 개선과 최적 목적값을 재현했다.
- 독립 전수탐색은 `src/bakery/retiming_audit.py`에 분리했다. 기존 66개 + 신규 BK15·BK50 각 100개 전체에서 17,712개 그룹·정책 부분문제와 18,606,440개 정수 시각을 검사했고 불일치 0건이었다.
- 신규 100개씩에서 각각 96개 OIDT 개선, 평균 감소량은 58.69분·61.06분이었다. BK15 생성 실패 2건은 성공 표본과 별도로 기록했다. Checker·불변조건·Pareto 비악화 위반은 0건이었다.
- 성능 최적화 전후 1,064개 정책·탐색 범위 조합의 목적값·선택 이동·시각·배정이 모두 일치했다. 기존 테스트를 유지하고 총 pytest 68개를 통과했다.
- 준비 객체 재사용 시 평균 Retiming 비용은 BK15 21.92→9.97ms, BK50 72.26→24.63ms로 감소했다. 이는 구현 비용 비교이며 HNFSM 단독 대비 후처리 비용과 NSGA-II 탐색 성능 향상을 구분한다.
- API는 `PreparedRetimingInstance(json_path)`, `prepared.instance`, `prepared.retime(schedule_df)`다. 입력 instance/JSON 불일치와 내용 변경을 검사한다. 저장·시각화 정렬은 `schedule_for_export()`에서 수행한다.
- 최종 결과: `results/stage4-retiming-validation-20261126T105021665036Z/`, `results/stage4-retiming-performance-20261127T153937355670Z/`. 기존 JSON·CSV와 당시 code/data/revision 기록은 재작성하지 않는다.
- 최적화 전 기준은 생산 패키지 밖의 `repro/retiming-baseline/`에, 외부 파일럿 원본·필수 파일 해시는 `repro/retiming-evidence.json`에 보존했다. 공유용 실행 경로와 scope 구분은 [retiming.md](retiming.md)를 따른다.
- 위 검증·성능 수치는 기존 로컬 기준 `4ac203ad…`에서 보존한 결과다. NSGA-II 통합·B0/P1 평가 예산/시간 비교·통계 검증·다른 알고리즘·최종 보고서는 완료로 처리하지 않는다. 최신 main 반영과 별도의 호환성 검증 범위는 아래에 기록한다.

## 14. 최신 main(`1ec9e45`) 병합 및 Retiming 호환성 확인 (2026-11-28)

- 확정 공유 대상 34개를 로컬 commit `3c9ac5a`로 보존했다. `origin/main`의 후속 commit 6개(최신 `1ec9e4524d0139881b398b5b6aee7a80802acba6`)를 `feature/retiming`에 반영했다. 로컬 main과 원격 브랜치는 변경하지 않았다.
- `.gitignore`, 이 문서, `TODO.md`의 충돌은 양쪽 내용을 합쳤다. README는 자동 병합되었고, 팀원의 NSGA-II R1/R2·지표·논문 대조, TODO (A) 확정 결정, 수행 순서, 현황판 기록을 유지했다.
- decoder에 민감도 옵션이 추가되었지만 기본값은 `oven_rule="first_fit", cobake="any", oidt="union"`으로 그대로다. instance 구조·상세 스케줄 열·기본 반환형은 유지되었다. problem의 `**decode_kwargs` 전달과 기본/명시적 기본값의 단일 평가를 확인했다. Retiming을 problem에 연결하지 않았다.
- 현재 팀 결정인 합집합 OIDT·자유로운 같은 그룹 co-baking·batch 전개·first-fit·infeasible penalty는 기존 Retiming 가정과 일치한다. Checker·전처리·정제 데이터·의존성 설정은 upstream에서 바뀌지 않았다. Retiming 소스·탐색 정책·검증 강도에 대한 호환성 수정은 필요하지 않았다.
- 병합 작업 트리에서 `uv run --locked pytest`: **78개 통과**(2.11초). 기존 Retiming 테스트의 기대값은 변경하지 않았다.
- BK15·BK50 원래 순서 스케줄 각 1개에 대해 경계/전체 그룹 × 자원 순서 변경 허용/고정의 4개 조합, 준비 객체와 기존 `retime_schedule` API, 입력 불변성·저장 정렬을 확인했다. 독립 Checker·불변조건·Pareto 비악화 위반은 모두 0건이었다.
- 기본 API 결과: BK15 `(519,273) → (519,272)`, `g=12`, `T_g: 0→1`; BK50 `(1202,2409) → (1202,2357)`, `g=1`, `T_g: 0→52`.
- 이 확인은 팀 기본 모델에 대한 호환성 검증이다. `oidt="m2"` 목적값의 Retiming이나 민감도 모델 전체에 대한 지원을 추가·검증하지 않았다. Retiming은 계속 합집합 OIDT를 계산하므로 후속 통합에서 목적함수 설정을 함께 확인한다.
- 이번에는 전체 전수탐색·성능 benchmark·기존 실험 전체 재실행·NSGA-II 통합을 수행하지 않았다. 이전 Retiming 검증 결과와 리뷰 ZIP은 보존했으며, stage-1/2 결과의 변경은 원격 팀원 commit을 가져온 것이다. 이번 검증 로그는 로컬 `scratch/retiming-main-compatibility/`에 따로 두었다.

## 15. feature/retiming main 병합 후 검증 (2026-12-06)

- `feature/retiming`(`0dad2e1`)을 main(`f822e29`)에 병합했다(`5f626e5`). 충돌은 이 문서 하나였고, main의 11·12절을 유지하고 Retiming 절을 13·14절로 바꿨다. main의 `f822e29`까지 decoder·checker는 바뀌지 않았다.
- `uv run --locked pytest`: **81개 통과**.
- `experiments/stage4-retiming-validation.py --scope current` 재실행: 신규 BK15·BK50 각 100개, 전수탐색 불일치 0건, 평균 OIDT 감소 58.69·61.06분으로 13절 수치와 같다. 출력은 보존 대상이 아니어서 저장소에 남기지 않았다.
- **NSGA-II front 해에 대한 별도 검증**(브랜치에 없던 입력): `results/stage2-nsga2/fronts.csv`의 BK15 136개·BK50 270개 순서를 decode한 뒤, 경계/전체 그룹 × 자원 순서 허용/고정 4개 조합으로 Retiming을 돌렸다.
  - 모든 결과에서 `verify_schedule` 위반 0건, 반환 스케줄에서 직접 다시 계산한 (makespan, OIDT)가 반환값과 같고, 원래 값보다 나빠지지 않았다.
  - 300세대 front(BK15 31개, BK50 73개)는 모든 그룹·모든 정수 시작시각을 직접 시험하는 전수탐색과 비교했다. 전체 그룹 최선 이동과 경계 그룹 최선 OIDT 모두 불일치 0건이다.
  - 개선 비율(자원 순서 허용): BK15 104/136, BK50 222/270. 평균 OIDT 감소는 BK15 **8.5분**, BK50 **21.1분**이다. random 순서(58.69·61.06분)보다 훨씬 작다. NSGA-II front는 이미 OIDT를 줄인 해라서 한 그룹 이동으로 줄일 여지가 작다. 자원 순서 고정이면 BK15 2.0분, BK50 2.1분이다.
  - 이 수치는 기존 front의 사후 보정이다. P1(평가 안에서 Retiming)의 front 개선이나 HV 향상을 뜻하지 않는다.

## 16. Stage 3: B0 vs P1, Ablation (2026-12-06)

- 보기: `notebooks/stage3-b0-p1.ipynb`(실행 점검, 비교표와 Holm 예시, 합친 front, seed별 HV, 평가 횟수·실행시간 기준 수렴, ablation).
- 코드: `src/bakery/problem.py`(`retiming` 옵션, `schedule(order)`), `src/bakery/nsga2.py`(Table 5 NSGA-II, stage2와 같은 snapshot 클래스), `tests/test_problem.py`, `experiments/stage3-b0-p1.py`. 결과 `results/stage3-b0-p1/`(`summary.json`, `runs.csv`, `fronts.csv`, `trace.csv`). run별 checkpoint는 `results/raw/stage3-b0-p1/`(git 제외).
- 설정: Table 5 NSGA-II, seed 1–10, 4 프로세스. B0 = stage2와 같은 설정이며 BK15·BK50 모두 stage2 300세대 front와 **같은 결과**를 재현했다. P1 = decode 직후 Retiming(기본: 경계 그룹, 자원 순서 변경 허용)한 목적값을 NSGA-II에 전달. infeasible은 retime하지 않는다.
- 두 예산: (1) 평가 15,000회, (2) 같은 실행시간 = 같은 seed B0의 `run()` 전체 시간(초기 population 포함, jMetalPy `StoppingByTime`과 같은 시계). 세대 단위로 종료를 확인하므로 P1이 최대 한 세대만큼 더 쓸 수 있다. 모든 run의 wall/CPU 비는 1.003 이하로 절전·과부하 영향이 없었다.
- HV: 인스턴스별 모든 변형·예산의 최종 front min/max로 정규화, RV (1.1, 1.1). 검정: seed로 짝지은 Wilcoxon signed-rank(양측). 아래 p는 **보정 전** 값이다(seed 10개면 최소 p = 0.00195).
- 모든 최종 front 해는 decode → retime으로 다시 만들어 `verify_schedule` 위반 0건, 재계산 목적값 일치. P1 최종 front 해 중 Retiming으로 실제 이동한 비율은 BK15 85.5%, BK50 92.5%다.

| 인스턴스 | 비교 | 평가 횟수(평균) | 시간(s) | HV 평균 | HV p (승/패) | 최소 makespan 평균 | 최소 OIDT 평균 | 최소 OIDT p (승/패) |
|---|---|---:|---:|---:|---|---:|---:|---|
| BK15 | B0 | 15,000 | 19.7 | 0.766 | | 472.2 | 92.5 | |
| BK15 | P1, 같은 평가 횟수 | 15,000 | 79.5 | 0.938 | 0.0059 (9/1) | 474.2 | 73.6 | 0.0098 (9/1) |
| BK15 | P1, 같은 실행시간 | 3,735 | 19.8 | 0.888 | 0.049 (9/1) | 474.2 | 77.5 | 0.033 (9/1) |
| BK50 | B0 | 15,000 | 219.7 | 0.789 | | 986.3 | 1324 | |
| BK50 | P1, 같은 평가 횟수 | 15,000 | 402.5 | 0.896 | 0.037 (8/2) | 974.2 | 1168 | 0.027 (7/3) |
| BK50 | P1, 같은 실행시간 | 8,280 | 220.3 | 0.805 | 0.85 (6/4) | 979.0 | 1326 | 0.70 (4/6) |

- 최소 makespan은 어느 비교에서도 유의한 차이가 없다(p ≥ 0.18). P1의 이득은 주로 OIDT 쪽이다.
- 10 seed 합집합 front: BK50 P1(같은 평가 횟수)의 최소 OIDT는 **846**(makespan 1130)으로, B0 1208과 논문 E2 1243보다 낮다. BK15 P1 최소 OIDT는 56(makespan 520), B0는 74다.
- 해석: 같은 평가 횟수에서는 두 인스턴스 모두 P1이 우세하다. 같은 실행시간에서는 BK15만 우세하고 BK50은 차이가 없다. BK15는 평가 1회가 약 4배 비싸져 평가를 1/4만 하고도 이기지만, BK50은 평가 횟수가 55%로 줄면서 이득이 사라진다.
- Holm 보정을 인스턴스별 주 비교 2개(같은 평가 횟수, 같은 실행시간)에 적용하면 HV 기준 BK15는 둘 다 유의(0.012, 0.049), BK50 같은 평가 횟수는 0.074로 5% 유의가 아니다. 당시 보정 범위는 미정이었다. 현재 범위는 22절 확정안, 현재 Manual 데이터 수치는 23절을 따른다.
- **Ablation (BK15, 평가 15,000회)**: 경계 그룹만 vs 전체 그룹은 10 seed 모두 **결과가 같다**(경계 그룹 선별이 최선 OIDT를 보존한다는 13절 성질과 일치, 시간은 경계 그룹이 약 6% 짧다). 자원 순서를 고정하면 HV 0.799, B0 대비 p = 0.77로 이득이 거의 사라진다. Retiming 효과는 대부분 다른 그룹 사이로 끼어드는 이동(자원 처리 순서 변경)에서 나온다.

## 17. Stage 2: SPEA2·GDE3·OMOPSO·SMPSO 연결과 R1·R2 (2026-12-07)

- 코드: `src/bakery/algorithms.py`(5종 공통 `SnapshotMixin`, `table5_algorithm`), `src/bakery/nsga2.py`(같은 mixin을 쓰도록 정리, NSGA-II 결과는 그대로), `tests/test_algorithms.py`(15개, 전체 pytest 96개 통과), `experiments/stage2-algorithms.py`. 결과 `results/stage2-algorithms/`(`summary.json`, `fronts.csv`, `runs.csv`, `snapshots.csv`, `trace.csv`). run별 checkpoint는 `results/raw/stage2-algorithms/`(git 제외).
- 설정: `stage2-nsga2.py`와 같은 seed 1–10, 15,000회 평가(300세대), 50·100·200·300세대 snapshot, decoder 설정. Table 5에 없는 값은 5절 11번.
- 모든 snapshot front 해가 `verify_schedule` 위반 0건, OIDT 재계산 일치.
- 지표(PDS·MSF·DPF·RHA)는 5종 합집합 PF*로 18절에서 계산했다.

| 인스턴스 | 알고리즘 | 시간(s, 평균) | infeasible 비율 | 최소 makespan (평균 / 최소) | 최소 OIDT (평균 / 최소) |
|---|---|---:|---:|---|---|
| BK15 | NSGA-II (9절) | 26.8 | 0.00022 | 472.2 / 471 | 92.5 / 74 |
| BK15 | SPEA2 | 28.2 | 0.00024 | 472.6 / 471 | 92.7 / 56 |
| BK15 | GDE3 | 26.5 | 0.00026 | 471.8 / 471 | 79.3 / 63 |
| BK15 | OMOPSO | 26.3 | 0.00041 | 471.4 / 471 | 87.8 / 56 |
| BK15 | SMPSO | 25.8 | 0.00202 | 472.6 / 471 | 100.9 / 84 |
| BK50 | NSGA-II (9절) | 304.9 | 0 | 986.3 / 960 | 1324 / 1208 |
| BK50 | SPEA2 | 314.5 | 0 | 982.7 / 952 | 1403 / 1124 |
| BK50 | GDE3 | 331.2 | 0 | 1004.2 / 970 | 1512 / 1395 |
| BK50 | OMOPSO | 324.7 | 0 | 1002.6 / 975 | 1459 / 1172 |
| BK50 | SMPSO | 325.4 | 0 | 1012.4 / 994 | 1574 / 1320 |

- 시간은 8 프로세스 동시 실행 기준이다. 5종 모두 decoder 평가가 시간의 대부분이라 차이가 작다(논문 p.14도 알고리즘 간 차이가 작다고 쓴다).
- **infeasible(A2)**: SMPSO BK15가 0.2%로 가장 높고, seed 하나에서 254회(1.7%)가 나왔다. 나머지는 0.04% 이하, BK50은 모두 0이다. A2 결정의 "PSO 계열에서 발생률이 크면 다시 논의" 조건에는 해당하지 않는다고 본다(팀 확인).
- **논문과 경향 비교(잠정, 지표 계산 전)**: BK50에서 SPEA2가 최소 makespan·최소 OIDT 평균 모두 가장 좋고 NSGA-II가 그 다음이다. 논문도 BK50 PF*가 NSGA-II와 SPEA2 해로만 이루어졌다고 쓴다(p.11). SMPSO는 두 인스턴스 모두 가장 약하다. 논문도 SMPSO를 가장 약한 알고리즘으로 꼽는다(p.11–13). BK15는 최소 makespan 471에 5종 모두 도달해 차이가 OIDT 쪽에서만 난다.
- BK50 SPEA2 최소 OIDT 1124는 논문 E2 1243보다 낮다. NSGA-II 1208과 같은 원인(오븐 구획 수·OIDT 정의, 12절)으로 보이며, 해당 스케줄 확인은 아직 하지 않았다.

## 18. 재현 실험 A: 5종 PF*, 지표, 통계 검정, PCA + GMM (2026-12-07)

- 보기: `notebooks/stage2-reproduction-a.ipynb`(실행 점검, PF*와 기여 알고리즘, iteration별 front, Table 4 대조, DPF·RHA 추이, 통계, GMM, 계산 시간).
- 코드: `experiments/stage2-reproduction-a.py`(최적화 없이 `stage2-nsga2`·`stage2-algorithms`의 저장된 front만 읽음), `src/bakery/paper_ref.py`(Table 4 5종 PDS·MSF 정확값, 본문 정성 결과 추가). 결과 `results/stage2-reproduction-a/`(`summary.json`, `metrics.csv`, `stats.csv`, `clusters.csv`, `pf-star.csv`, `table4.csv`). scikit-learn 추가(`uv add`).
- **두 범위**:
  - R1(논문 방식): 알고리즘·iteration마다 1회 실행 = seed 1. PF*는 seed 1의 5종 × 4 iteration front 합집합이다.
  - R2: seed 1–10. PF*는 5 × 10 × 4개 front 전체의 합집합이다.
  - 9절의 NSGA-II 지표(NSGA-II만으로 만든 잠정 PF* 기준)는 이 절의 값으로 대체한다.
- 정규화(RHA, DPF_norm)는 범위·인스턴스별 모든 front의 min/max, RV (1.1, 1.1)이다(A6).
- **통계(R2)**: 인스턴스·iteration·지표별로 Kruskal–Wallis(5종) 후 쌍별 Wilcoxon rank-sum(양측)을 하고, 10쌍에 Holm을 적용한다. 알고리즘이 다르면 같은 seed라도 실행이 독립이므로 짝지은 signed-rank가 아니라 rank-sum을 쓴다.

**PF***

| 인스턴스 | 범위 | \|PF*\| | E1 | E2 | PF* 점을 찾은 알고리즘 |
|---|---|---:|---|---|---|
| BK15 | R1 | 6 | (471, 146) | (531, 70) | GDE3 2, OMOPSO 2, NSGA-II 1, SPEA2 1 |
| BK15 | R2 | 4 | (471, 100) | (520, 56) | OMOPSO 2, NSGA-II 1, SPEA2 1, GDE3 1 |
| BK15 | 논문(판독) | 3 | (471, 93) | (480, 72) | |
| BK50 | R1 | 4 | (999, 1468) | (1056, 1243) | NSGA-II 4 |
| BK50 | R2 | 11 | (952, 1807) | (1089, 1124) | NSGA-II 6, SPEA2 5 |
| BK50 | 논문(판독) | 7 | (934, 2590) | (995, 1243) | 논문: NSGA-II·SPEA2만(p.11) |

**RHA, 300 iteration (R2 평균)과 Kruskal–Wallis**

| 인스턴스 | NSGA-II | SPEA2 | GDE3 | OMOPSO | SMPSO | KW p |
|---|---:|---:|---:|---:|---:|---:|
| BK15 | 87.3 | 85.7 | 89.6 | 88.4 | 83.5 | 0.21 |
| BK50 | 86.4 | 84.6 | 74.7 | 77.8 | 71.9 | 0.0001 |

- BK50, 300 iteration에서 Holm 후 유의한 쌍:
  - RHA: NSGA-II > GDE3·OMOPSO·SMPSO, SPEA2 > GDE3·SMPSO.
  - DPF도 같은 형태다.
  - 최소 makespan: NSGA-II·SPEA2 > SMPSO.
  - 최소 OIDT: NSGA-II > GDE3·SMPSO.
  - NSGA-II와 SPEA2 사이에는 어느 지표에서도 유의한 차이가 없다.
- BK15에서는 Holm 후 유의한 쌍이 없다. KW도 최소 OIDT(p = 0.045)만 5% 아래다.

**논문과 경향 비교**
- **일치 (BK50)**:
  - PF*가 NSGA-II·SPEA2 해로만 이루어진다(p.11과 같음).
  - NSGA-II·SPEA2가 DPF·RHA에서 나머지 3종보다 좋다(p.12–13). 논문 Fig. 10처럼 GDE3·OMOPSO·SMPSO는 iteration이 늘어도 개선이 작다.
  - SMPSO가 가장 약하다.
- **일치 (BK15)**: iteration이 늘면 알고리즘 간 차이가 작아진다(p.13). 5종 모두 최소 makespan 471에 도달하고 차이는 유의하지 않다.
- **Table 4 (R1)**:
  - 값은 1회 실행이라 잡음이 크다. 그래도 구조는 같다. BK50에서 PF*에 기여하지 못한 알고리즘은 PDS = 1/|PF*|로 같은 양수가 된다(우리 0.25 = 1/4, 논문 0.14 = 1/7).
  - NSGA-II만 음수(PF* 기여)이고, 논문은 NSGA-II·SPEA2가 −0.09다.
- **차이**:
  - BK15 RHA 순위가 논문(NSGA-II 최고)과 다르다(GDE3 ≥ OMOPSO ≥ NSGA-II). 다만 유의하지 않다.
  - R1 BK15는 seed 1의 NSGA-II front가 점 1–2개뿐이라 RHA가 낮다(70.7–78.2).
  - BK50 E1은 952로 논문 934보다 18분 길다.
- **OIDT**:
  - R2 BK50 E2 OIDT 1124는 논문 1243보다 낮다(12절과 같은 원인으로 추정).
  - R1 BK50 E2 OIDT는 1243으로 논문 E2와 같은 값이 나왔으나 makespan은 1056(논문 995)이다.

**PCA + GMM (논문 p.13–14)**
- 특징은 PDS, MSF, DPF(분), RHA다. 표준화 → PCA 2성분 → GMM 3성분(full covariance, n_init 20, random_state 0)이며, cluster는 평균 RHA 순으로 A/B/C라 부른다. 논문은 3 인스턴스 × 5 × 4 = 60점(A 25 / B 21 / C 14)이다.
- **인스턴스를 합친 논문 방식**:
  - R1(40점): A 1 / B 32 / C 7로 A가 점 하나(BK50 NSGA-II 300)뿐이라 퇴화한다.
  - R2(400점): A 112 / B 69 / C 219이고 BK50 200점이 모두 C다.
  - DPF(분)와 RHA 수준이 인스턴스마다 달라 cluster가 인스턴스를 나누는 쪽으로 간다. 논문도 BK50의 65%가 C였다.
- **인스턴스별 GMM(민감도)**: BK50 cluster A는 NSGA-II·SPEA2만(R1: NSGA-II 2, R2: NSGA-II 5·SPEA2 3)이다. GDE3·SMPSO는 대부분 C다(R2 각 35, 37/40). 논문의 BK50 A(NSGA-II 3, SPEA2 2, GDE3 1)와 "OMOPSO·SMPSO 전부 C"와 경향이 같다.
- GMM 결과는 특징(DPF 분 vs 정규화)·covariance 형태에 민감하다(점 40개). 보고서에는 논문 방식(합친 것)과 인스턴스별 결과를 함께 싣고, 결론은 KW·Holm 검정에 둘 것을 제안한다(팀 확인).


## 19. Retiming 이동 방향과 regular measure (2026-12-07)

최종 해의 관찰과 일반적 보장을 구분한다. 반례 재현: `uv run --locked python experiments/stage3-counterexamples.py`, 결과 `results/stage3-counterexamples/`.

- **Makespan = max CT는 regular measure**다. 한 그룹을 늦추고 다른 그룹을 고정하면 완료시각이 줄지 않으므로 makespan은 줄지 않는다. Pareto 비악화 수락 조건까지 적용하면 늦추는 이동의 makespan은 유지된다. OIDT는 첫 오븐 작업을 늦추어 idle을 줄일 수 있는 non-regular measure다.
- **하지만 Retiming이 항상 늦추기라는 보장은 없다.** 현재 decoder는 각 후보 T_g에서 first-fit 자원을 고른 뒤 실패하면 다른 배정 조합을 backtrack하지 않는다. 자원 배정의 존재성을 완전하게 판정하는 earliest-feasible decoder라는 가정이 없으므로, 더 이른 fixed assignment가 가능해도 놓칠 수 있다. Regularity 자체의 오류가 아니다.
- 과거 B2 이전 저장 이동 825건의 Δ>0 관찰은 그 자료 범위의 사실이다. 현재 Manual 기준 BK15·BK50 P1 최종 해 185개(evals 95, time 90)도 makespan 변화 0, 이동 183건 모두 Δ>0이다. 이를 모든 입력으로 일반화하지 않는다.
- **실제 BK50 B0 seed 6, 50세대**: g10 T_g 862→857, Δ=-5, (makespan,OIDT)=(1088,1630)→(1088,1625). 857에서 greedy가 (10,2,3)에 l6 [1039,1042), (10,3,3)에 l7 [1041,1044)를 골라 (10,4,3) [1043,1046)에 실패한다. l6은 고정 (14,5,5) [1044,1046), l7은 직전 greedy 작업에 막힌다. 기존 l7/l6/l7 배정을 유지하면 가능하며 Checker·불변조건 위반 0이다.
- **합성 2그룹 반례**: 순서 [1,2]의 decoder (9,0)에서 g2 Δ=-1로 (8,0), makespan도 감소한다. T2=0에서 greedy가 M1 [0,4)를 골라 같은 그룹 M1 [2,3)에 실패하고, T2=1에서 M2를 골라 성공하기 때문이다. 기존 M2 배정을 1분 앞당긴 스케줄은 실행가능하다. 입력·전후 스케줄·실패 과정은 위 결과와 `tests/data/retiming-first-fit-counterexample.json`에 있다. Pareto 최적성의 별도 증명은 21절.

## 20. 방향 A(평가 비용 절감)와 B2 반영 재실행 (2026-12-07)

**방향 A** (`docs/direction-2026-12-07.md`)
- `RetimingContext`·`PreparedRetimingInstance.retime()`에 `audit` 옵션을 추가했다. `audit=False`이면 다음을 생략한다.
  - JSON 해시 검사
  - 입력 DataFrame 복사
  - 이동 전·후 checker
  - 목적값 직접 재계산
  - 불변조건 비교
- 이동 탐색과 결과는 같다. `tests/test_retiming.py`에서 BK15·BK50 random 순서 × 정책 3개로 audit 여부에 따른 결과 일치를 확인한다.
- `BakerySchedulingProblem.evaluate`는 기본으로 `audit=False`를 쓴다(`audit_evaluations` 옵션). 최종 front를 다시 만드는 `schedule()`은 항상 전체 검사를 한다. stage3 CONFIG에 `"evaluation_audit": False`로 기록했다.
- 평가 1회 비용 (random 순서 60개, 단일 프로세스, 3회 중 최소):

  | | B0 | P1 (전체 검사) | P1 (방향 A) |
  |---|---:|---:|---:|
  | BK15 | 0.98 ms | 4.50 ms (×4.58) | 2.67 ms (×2.72) |
  | BK50 | 13.84 ms | 24.55 ms (×1.77) | 18.27 ms (×1.32) |

**B2 반영**
- 4절의 Group 31 p=3 Boxing을 Manual로 바꿨다. BK50 원래 순서 결과가 (1202, 2409)에서 (1277, 3646)으로 바뀌었다. 같은 순서에 P1을 적용하면 (1277, 3594)다. makespan 하한은 678에서 680이 되었다. 테스트 기대값 5건을 갱신했다.
- 재실행 대상 실험 CONFIG에 `data_revision`을 넣어 이전 체크포인트가 재사용되지 않게 했다. 이전 체크포인트는 git-ignored 백업으로 옮겼다.
- 재실행 순서: stage2-nsga2 → stage2-algorithms → stage3-b0-p1(단독 실행) → a-decisions-cpsat BK50 → a-decisions-nsga2 BK50 → stage2-r0-baseline → stage1-baseline → stage2-gantt-audit → stage2-reproduction-a. 로그는 `results/raw/rerun-b2/`에 있다.

**재실행 결과** (2026-12-07, 9단계 모두 완료, 모든 front `checker_valid`)
- 9–18절의 BK50 수치는 B2 이전 값이다. 그 절들은 기록으로 두고, 현재 값은 아래 표와 3절을 따른다. BK15는 B2와 무관하며 결과가 그대로다(B0 front 동일, `b0_matches_stage2`).
- stage2-gantt-audit가 이전 값(`oidt_9 == 1208`)으로 행을 찾다가 실패해, 행을 순서(`order`)로 찾고 제목·findings를 계산값으로 만들도록 고쳤다. summary 키는 `bk50_oidt_1208_analysis` → `bk50_min_oidt_analysis`다.

  | BK50 항목 | B2 이전 | B2 이후 |
  |---|---|---|
  | 원래 순서 (makespan, OIDT / M2) | (1202, 2409 / 1362) | (1277, 3646 / 2607) |
  | NSGA-II Table 5, 10 seed pooled front | (960, 1956) … (1022, 1208), 7개 | (962, 1411) … (1043, 1155), 5개 |
  | NSGA-II 최소 makespan / 최소 OIDT (seed 평균) | 986.3 / 1324.1 | 990.6 / 1331.0 |
  | seed 1(R1 프로토콜) 최소 OIDT | (1056, 1243) | (1177, 1594) |
  | 10 seed 최소 OIDT | (1022, 1208), seed 8 | (1043, 1155), seed 3. 1243 미만 seed 4개(3, 5, 6, 8) |
  | 재현 A R1 PF* | 4개, (999, 1468) … (1056, 1243), NSGA-II 4 | 9개, (1003, 1963) … (1117, 1244), SPEA2 8·GDE3 1 |
  | 재현 A R2 PF* | 11개, (952, 1807) … (1089, 1124), NSGA-II 6·SPEA2 5 | 8개, (962, 1411) … (1097, 1095), NSGA-II 5·SPEA2 3 |
  | 재현 A RHA 300세대 순위 (R2) | NSGA-II, SPEA2, OMOPSO, GDE3, SMPSO | NSGA-II, SPEA2, GDE3, OMOPSO, SMPSO |
  | 재현 A Holm 유의 쌍 (300세대) | 16 | 15 (min_makespan 쌍이 빠지고 MSF는 SPEA2 > GDE3만 남음) |
  | CP-SAT 전개 600초 (makespan / bound) | 931 / 547 | **970** / 547 |
  | CP-SAT g18_once / no_batch | 969 / 569 | 944 / 572 |
  | makespan 하한 (analytical) | 678 | 680 |

- **B0 vs P1** (stage3, 방향 A 반영, HV는 Wilcoxon p와 P1 승수/10):

  | | 조건 | 평가 수 | 시간(초) | HV | p (승) | 최소 OIDT 평균 | p |
  |---|---|---:|---:|---:|---|---:|---|
  | BK15 | B0 | 15,000 | 19.7 | 0.766 | | 92.5 | |
  | BK15 | P1, 같은 평가 | 15,000 | 48.2 (이전 79.5) | 0.938 | 0.006 (9) | 73.6 | 0.010 |
  | BK15 | P1, 같은 시간 | 6,140 (이전 3,735) | 19.7 | 0.919 (이전 0.888) | **0.006** (이전 0.049) | 75.0 | 0.014 |
  | BK50 | B0 | 15,000 | 227.1 | 0.818 (이전 0.789) | | 1331.0 | |
  | BK50 | P1, 같은 평가 | 15,000 | 291.6 (이전 402.5) | 0.859 (이전 0.896) | **0.375** (8) (이전 0.037) | 1232.1 | 0.193 (이전 0.027) |
  | BK50 | P1, 같은 시간 | 11,660 (이전 8,280) | 227.5 | 0.831 (이전 0.805) | 0.695 (7) (이전 0.846) | 1267.9 | 0.275 |

  - BK15: 방향 A로 같은 시간 평가 수가 1.6배가 되었고, 같은 시간 비교도 같은 평가 비교와 같은 수준으로 유의해졌다. ablation(P1-fixed 무효과)은 그대로다.
  - **BK50: B2 이후에는 같은 평가 횟수에서도 P1 우위가 유의하지 않다**(HV 8/10 승이지만 p = 0.375). 이전 p = 0.037은 B2 이전 데이터에서만 성립했다. 같은 시간 비교는 방향 A로 평가 수가 늘었지만 여전히 유의하지 않다.
  - 10 seed pooled front에서는 P1이 B0를 넓게 지배한다: P1 같은 평가 (947, 1565) … (1075, 924), 13개, B0 (962, 1411) … (1043, 1155), 5개. 이 최종 해 표본의 Retiming 전후 makespan은 모두 같으므로 최소 makespan 947은 이 표본에서 탐색 경로 차이로 얻었다. 일반적인 makespan 개선 불가능 정리는 아니다(19절).
- **해석상 주의**:
  - CP-SAT 600초 해(970)가 NSGA-II(962)와 P1(947)보다 나빠졌다. "CP-SAT이 논문 E1 934 이하에 도달하므로 모델이 과하게 제약되지 않았다"는 근거(`docs/direction-2026-12-07.md` 2절)는 B2 이후 성립하지 않는다. 현재 알려진 최선 makespan은 947로 논문 E1 ≈ 934보다 13분 길다.
  - seed 1 최소 OIDT가 논문 E2 1243과 같았던 일치(12절)는 B2 이후 사라졌다(1594).
  - 재현 A의 정성 결론(NSGA-II·SPEA2만 BK50 PF*에 기여, SMPSO 최하위, BK50 RHA·DPF에서 NSGA-II·SPEA2 우위)은 유지된다.

## 21. Retiming 스케줄의 도달 가능성과 해 단위 이득 (2026-12-08)

`docs/report-plan.md` 2.3절의 근거다.

**도달 가능성** (`experiments/stage3-reachability.py`, `results/stage3-reachability/`)
- 범위: 각 Retiming 스케줄에 대해 **새 시작시각으로 정렬한 한 가지 순서**만 재decode한다. 현재 first-fit은 earliest-feasible 배정 존재성의 완전 판정기가 아니다. 따라서 이 실험은 모든 permutation의 스케줄/목적점 도달 불가능성을 증명하지 않는다.
- 확인: stage3 P1 계열 4개 정책의 최종 front 스케줄을 다시 Retiming하고, 그룹을 새 시작시각 순으로 정렬해 다시 decode했다.

  | | front 스케줄 | 이동 있음 | 같은 목적값 | 재decode가 같거나 우세 | 옮긴 그룹이 앞당겨짐 |
  |---|---:|---:|---:|---:|---:|
  | BK15 | 143 | 121 | 0 | 0 | 117 |
  | BK50 | 116 | 116 | 0 | 0 | 116 |

  - BK15 예외 4건은 모두 자원 순서 고정 정책(P1-fixed, P1-all-fixed)이다. 재decode에서 다른 그룹 위치도 함께 바뀌어 옮긴 그룹만 비교하는 것이 의미가 없다. 이 4건도 목적값은 Retiming 결과보다 나쁘다.
- 해석: 검사한 237개 이동 해의 해당 재정렬 순서에서는 같은 목적값 또는 비악화 목적값을 얻지 못했다. 다른 순서·다른 스케줄의 같은 목적점 가능성은 열려 있다.
- **별도 합성 반례와 최적성 증명** (`experiments/stage3-counterexamples.py`): g1은 NONE rest 4분 뒤 M1 [4,6), g2는 M1/M2 준비 4분→oven 4분과 WT2 뒤 M1 1분 공정으로 구성된다. [1,2]→(9,0), [2,1]→decoder penalty로 두 permutation 모두 (8,0)을 생성하지 못한다. Penalty는 greedy 실패이지 그 순서의 수학적 실행불가능성 증명이 아니다. Retiming은 g2 M2 [0,4), M1 [2,3), oven [4,8)로 Checker-valid (8,0)을 만든다. T2≥0 및 g2 span=8에서 makespan≥8, 합집합 OIDT≥0이므로 (8,0)은 두 전역 하한을 달성하는 Pareto 최적점이다. 이 소형 입력에서는 decoder 표현 범위 밖의 Pareto 최적점이 존재함을 증명하며 CP-SAT은 필요 없다. BK15·BK50의 전 permutation/전역 최적성으로 확대하지 않는다.
- earliest-start decoder가 non-regular objective에서 불완전하다는 것은 inserted idle time 문헌에서 알려진 원리다. 보고서에서는 이 원리를 원논문 설정에 적용해 손실을 측정한 것으로 쓴다.

**해 단위 이득** (P1 같은 평가 횟수, 최종 front)

| | front 해 | 이동 있음 | OIDT 감소 중앙값 | 평균 | 최대 | 원래 OIDT 대비 중앙값 | makespan 변화 |
|---|---:|---:|---:|---:|---:|---:|---:|
| BK15 | 31 | 97% | 69 | 65.2 | 131 | 43.6% | 0 |
| BK50 | 64 | 100% | 36 | 56.7 | 191 | 2.6% | 0 |

- 2.6%는 각 P1 최종 해의 `(원래 OIDT−개선 OIDT)/원래 OIDT` 비율의 중앙값이다. 한 번에 1/62그룹(약 1.61%)을 이동하는 탐색 범위와는 다른 양이다. 구획·그룹 집중, 큰 baseline OIDT, seed 편차를 함께 관찰했지만 이것만으로 비유의성의 인과를 확정하지 않는다.

**BK50 효과 크기** (20절 보충)
- 같은 평가 횟수 HV 차이(P1 − B0) 평균 0.041, 표준편차 0.146, d_z = 0.28. 같은 실행시간 d_z = 0.08.
- seed별 차이에서 seed 3(−0.19)·5(−0.24)가 크게 음수다.
- 관측 paired 효과와 신뢰구간을 보고한다. 작은 표본의 효과를 참 효과로 둔 정규 근사 필요 seed 수는 Wilcoxon/Holm 검정력을 보장하지 않아 핵심 결과에서 제외한다.

## 22. 보고·통계 팀 결정 확정 (2026-12-08)

`docs/report-plan.md` 6절 및 `docs/TODO.md`의 팀 확인 6건을 아래 내용으로 확정했다.

1. **주장 방식**: BK15를 주 근거로 두고, BK50은 "방향은 같지만(8/10승) 같은 평가 OIDT 감소율 중앙값 2.6%, 한 그룹 이동 범위와 seed 편차를 한계로 논의하되 비유의성의 인과를 단정하지 않음 + seed 3·5 관측 분석"으로 보고한다.
2. **B0 vs P1 다중비교 보정(Holm) 범위**: 인스턴스별 주 지표 HV 2비교(같은 평가 횟수·같은 실행시간)에만 Holm을 적용한다. 최소 OIDT·최소 makespan은 보조 지표로 보정 전 p값과 좋은 방향의 승/패/동률 seed 수를 함께 싣는다.
3. **같은 실행시간 정의**: 같은 seed B0의 `run()` 전체 wall-clock 시간을 P1 예산으로 주는 현재 방식(4프로세스 병렬)을 그대로 사용한다.
4. **Table 5 미기재 설정 및 SMPSO infeasible**: jMetalPy 1.9.0 기본값(archive 50, epsilon 0.0075, K 0.5)을 명시하고, SMPSO BK15 infeasible 평균 0.2%(최대 seed 1.7%)는 A2 기준 그대로 유지하되 발생률 표로 함께 보고한다.
5. **재현 A 보고 방식**: 주 결론은 R2(10 seeds 통계 검정)에 두고, 1회 실행(R1)의 순위 역전 현상과 함께 GMM은 논문 방식(인스턴스 합침)과 인스턴스별 결과를 나란히 싣는다.
6. **B5 문안**: `PROGRESS.md` 5절 및 `docs/project-overview.html` 구현 결정 표 내용 그대로 보고서(슬라이드 2)에 확정 반영한다.

## 23. 세부 분석 G3–G8 통합 (2026-12-08)

- 실행 스크립트 `experiments/stage3-granular.py` → `results/stage3-granular/`(`summary.json`, `g3_moves.csv`, `g3_compartment_impacts.csv`, `g4_solution_gains.csv`, `g5_matched_makespan.csv`, `g6_p0_vs_p1_runs.csv`, `g6_hv_by_generation.csv`, `g7_seed_details.csv`, `g8_vs_five_algos.csv`, `figures/*.png`), 보기 노트북 `notebooks/stage3-granular.ipynb`. 저장된 최종 front 해(`BK15 evals 31 / time 27`, `BK50 evals 64 / time 63`)와 P0 사후 front 전부 `verify_schedule` PASS(0건 위반)이며 P1 최종 해의 `d_makespan == 0`이다.
- **G3 (이동: Δ·그룹·구획·자원 순서 변경)**:
  - **BK15**: 이동 `30/31`(`evals`), `26/27`(`time`), 모두 `Δ > 0`(evals 중앙값 **237분**, 범위 15–371분). 이동한 해가 **100% `Group 12` 하나**에 집중되었고(`evals 30/30`, `time 26/26`), 감소는 `Oven A1`(26건, 평균 62.6분)과 `Oven A2`(4건, 평균 98.3분)의 **첫 시작시각(`first_st`) 지연**에서 나왔다. 특히 `evals 30/30`(100%, `time 25/26` 96.2%)이 **자원 처리순서를 실제로 바꿨으며**, 순서 고정(`preserve_order=True`) 대비 추가 이득 중앙값이 67.5분(전체 69.0분의 대부분)이다.
  - **BK50**: 이동 `64/64`(`evals`), `63/63`(`time`), `Δ` 중앙값 **36분**(evals, 평균 109.0분, 최대 402분) / 53분(time). 이동 그룹은 **`Group 1`(51건, Δ 중앙값 22분)과 `Group 2`(11건, Δ 중앙값 132분·감소 82분)** 두 그룹이 97%를 차지하고, **64건 전부가 `Oven C`(`Oven 9` 51건·`Oven 10` 13건)의 `first_st`를 늦춰** idle을 줄였다(`last_ct` 변화 0건). `57/64`(89.1%, 동일시간 `55/63`, 87.3%)가 공정 쌍 기준 자원 처리순서를 바꿨고 순서 고정 대비 추가 이득 중앙값은 35.5분이다.
- **G4 (해 단위 이득)**:
  - BK15(`evals` / `time`): `d_oidt` 중앙값 **69.0 / 57.0분**(최대 131 / 148분), 상대 감소율 중앙값 **43.6% / 39.9%**(최대 60.3%).
  - BK50(`evals` / `time`): `d_oidt` 중앙값 **36.0 / 42.0분**(평균 56.7 / 55.8분, 최대 191 / 179분), 상대 감소율 중앙값 **2.6% / 2.8%**(최대 10.6%). 절대 감소량은 수십 분이지만 중앙값도 다르다(69 vs 36분). baseline OIDT 중앙값은 154 vs 1552.5분이다. 상대 감소율은 해별 비율의 중앙값이며, 두 중앙값의 비율과 같을 필요가 없다. 이것만으로 탐색 성능 차이의 원인을 입증하지 않는다.
- **G5 (front 위치 & 같은 makespan OIDT 비교)**: cutoff별 검정은 탐색적 raw p이며 공식 HV Holm family에 포함하지 않는다.
  - **BK15**: pooled front 전 구간에서 P1이 B0보다 낮다(`471: 119→83`, `475: 86→72`, `489: 86→58`). 해 단위 이득은 knee(`472..480`, 중앙값 88.0분)와 저-OIDT 꼬리(`>=481`, 중앙값 68.5분·45.3%)에서 크다. seed별 같은 makespan 비교(n=10)에서도 P1이 유의하게 우수하다: `ms <= 475`에서 B0 `110.5` vs P1 `90.0`(`evals`, 8/10승, **p = 0.0137**) / `93.5`(`time`, 8/10승, **p = 0.0117**), `ms <= 480`·`490`에서는 두 예산 모두 9/10승(**p = 0.0039**).
  - **BK50**: pooled front에서 구간별로 갈린다. 저-makespan 구간(`962–997`)에서는 B0가 오히려 더 낮은 OIDT(`1411→1186` vs P1 `1548→1392`)를 유지하고, **중·고 makespan 구간(`>=998`, 특히 `1014–1075`)에서 P1이 크게 앞선다**(`1014: 1186→1074`, `1040: 1186→984`, `1075: 1155→924`). seed별 같은 makespan 비교도 `tightest_common_ms`에서는 차이가 없고(`B0 1817.0 vs P1 1853.6`, 5/10승, p = 1.0), `ms <= 1045`에서만 P1이 평균 111분 앞선다(`1516.6 vs 1405.6`, 6/10승, p = 0.375). 해 단위 이득은 `991..1020` 중간 구간(중앙값 82분·4.6%)에서 가장 크고 `<=990`에서는 20분(1.3%)으로 작다.
- **G6 (P0 사후 Retiming vs P1 탐색 내 Retiming · 세대별 HV 수렴)**:
  - **BK15**: B0 최종 front에 Retiming을 1회 사후 적용한 `P0`는 HV를 `0.766 -> 0.836`으로 유의하게 끌어올린다(10/10승, Wilcoxon p = 0.001953). 여기에 탐색 루프 안에 Retiming을 넣은 `P1 (evals)`는 `0.938`(Baldwinian 추가 이득 `+0.101`, 8/10승, 탐색적 raw p = 0.01953), `P1 (time)`은 `0.919`(`+0.083`, 8/10승, 탐색적 raw p = 0.03711)까지 추가 상승한다. 세대별(evals) HV는 50→100→200→300세대에 `B0: 0.629 -> 0.683 -> 0.755 -> 0.766`, `P1: 0.884 -> 0.916 -> 0.935 -> 0.938`로, P1은 **50세대(2,500 평가) 시점(0.884)에 이미 B0 300세대(0.766)와 P0(0.836)를 모두 상회**한다.
  - **BK50**: `P0`가 B0 대비 `0.818 -> 0.834`(`+0.015`, 10/10승, p = 0.001953)로 사후 이득은 확실하지만 크기가 작고, `P1 (evals) = 0.859`(vs P0 `+0.025`, 7/10승, p = 0.4922), `P1 (time) = 0.831`(vs P0 `-0.003`, 6/10승, p = 0.7695)로 탐색 내 추가 이득은 방향만 플러스일 뿐 유의하지 않다. 세대별(evals) HV도 50→100→200→300세대 내내 평행하게 증가한다(`B0: 0.595 -> 0.709 -> 0.781 -> 0.818`, `P1: 0.638 -> 0.749 -> 0.820 -> 0.859`).
- **G7 (효과 크기·신뢰구간 · BK50 seed 3·5 관측 경로)**:
  - **효과 크기(paired Cohen's $d_z$)·95% CI**:
    - **BK15 HV**: `P1 (evals) - B0` mean diff `+0.172`, $d_z = 1.35$, t 95% CI `[0.081, 0.263]`, bootstrap 95% CI `[0.094, 0.244]` (최소 OIDT는 `-18.9분`, $d_z = -1.26$, bootstrap CI `[-27.2, -9.6]`). `P1 (time) - B0`도 `+0.153`, $d_z = 1.27$, t 95% CI `[0.067, 0.239]`.
    - **BK50 HV**: `P1 (evals) - B0` mean diff `+0.041`, $d_z = 0.28$, t 95% CI `[-0.064, 0.145]`, bootstrap 95% CI `[-0.052, 0.119]` (`P1 (time) - B0`: `+0.012`, $d_z = 0.08$). 10 seeds 중 **8/10 seeds에서는 P1 (evals)가 이겼으나**(`seed 7: +0.221`, `seed 4: +0.154`, `seed 2: +0.130`, `seed 1: +0.123`), 두 HV 주 비교의 인스턴스별 Holm p는 모두 0.75이며 CI는 0을 포함한다. 비유의성을 특정 원인이나 검정력 부족으로만 단정하지 않는다.
  - **BK50 seed 3·5 관측 결과**: 10 seeds 전체에서 `seed 5`와 `seed 3`은 각각 **B0가 거둔 1위(`HV 0.996`, `min_ms 962`, `min_oidt 1200`)와 2위(`HV 0.952`, `min_oidt 1155`) 기록**이었고, `P1`에서는 각각 8위(`0.759`, `min_ms 974`, `min_oidt 1449`)·7위(`0.765`, `min_ms 1004`, `min_oidt 1356`)로 최종 HV가 낮았다. 선택 계보·basin 원인은 현재 로그로 확정할 수 없다. checkpoint trace 기준 `seed 3` B0는 100세대에 이미 `min_oidt 1155`(`HV 0.913`)에 도달한 반면 P1은 100세대 `1591`(`HV 0.524`)에 머물렀고, `seed 5` P1은 100~200세대 동안 `pop_min_oidt = 1516` 으로 유지되었다. 그러나 같은 기간 HV는 0.651912→0.742991, 최소 makespan은 986→976으로 개선되므로 OIDT 극단값의 plateau이지 탐색 전체의 정체는 아니다.
- **G8 (Stage 2 R2 5종 벤치마크 좌표계 대비 위치)**: Stage 2 R2(10 seeds, 300세대) 5종 알고리즘 `PF*`와 정규화 구간으로 B0·P0·P1을 직접 평가했다.
  - **BK15 RHA (10-seed 평균, pooled)**: `P1 (evals) = 93.1%` (pooled `101.5%`, DPF_raw `16.6`, 5종 `PF*` `4`개 중 **`3/4` 지배**, 통합 `PF*` `4/4` P1 기여(독점 3, 공동 1: (520,56)은 OMOPSO·SPEA2도 생성)), `P1 (time) = 92.5%` (pooled `101.3%`, DPF_raw `16.9`, `1/4` 지배), `P0 = 89.8%` (DPF_raw `21.3`)로 Stage 2 1~5위(`GDE3 89.6%`, `OMOPSO 88.4%`, `NSGA-II/B0 87.3%`, `SPEA2 85.7%`, `SMPSO 83.5%`)를 모두 앞선다.
  - **BK50 RHA (10-seed 평균, pooled)**: `P1 (evals) = 86.8%` (pooled `107.9%`, DPF_raw `132.3`, 5종 `PF*` `8`개 중 **`4/8` 지배**, 통합 `PF*` `12`개 중 `8`개 기여), `P0 = 85.3%` (pooled `98.5%`, DPF_raw `155.5`, `2/8` 지배), `P1 (time) = 84.7%` (pooled `106.8%`, DPF_raw `167.3`, `4/8` 지배, 통합 `PF*` `11`개 중 `7`개 기여)로 Stage 2 선두 `NSGA-II/B0 (84.2%, DPF_raw 182.9)`·`SPEA2 (82.3%)`·`GDE3 (72.4%)`·`OMOPSO (70.1%)`·`SMPSO (68.9%)`를 모두 상회한다.



### 최종 통합 보완 (2026-12-08)

- 팀원의 Stage 3 G3–G8 구조와 공식 final-front 정규화·원래 5종 PF*/RHA 기준을 유지한다. 독립 분석의 중복 코드·결과·notebook은 추가하지 않는다. G1/G2 반례 입력 2개, 재현 코드, 회귀 테스트와 필요한 전후 스케줄만 선별했다.
- G3 detector는 유한 자원에서 다른 그룹의 **모든 공정 쌍**의 선후 역전을 검사한다(반개구간 경계 허용). 그룹 최소 ST proxy가 누락한 BK50 seed10 4개 해를 수정했다. Notebook G6 집계는 instance/variant/**budget**으로 분리했다.
- 공식 주 검정: 인스턴스별 B0/P1 HV eval·time 두 비교만 Holm. BK15 raw 0.005859375/0.005859375 → Holm 0.01171875/0.01171875, BK50 raw 0.375/0.6953125 → Holm 0.75/0.75. `results/stage3-granular/primary_comparisons.csv`에 최소 OIDT/makespan 보조 지표 raw p와 좋은 방향 승/패/동률도 기록한다. 효과 크기의 부호는 여전히 P1−B0다.
- G6의 P0 비교는 별도 탐색적 raw p다. 공식 정규화에서 BK15 P1-evals vs P0 raw p=0.01953을 유지하며, snapshot까지 포함한 다른 reference에서는 raw p=0.03711로 달라진다. 추가 검정 family/reference에 민감하므로 공식 주 Holm 결과와 혼동하지 않는다.
- 이번 실행의 평균 추가 비용은 BK15 약 0.055초, BK50 약 0.527초다(실행 환경 의존). P0는 B0 최종 비지배 front만 상세 decode→full-audit Retiming→다시 비지배화한다. 갱신된 `g6_p0_vs_p1_runs.csv`는 seed별 준비·decode·Retiming·Checker·비지배화 추가 시간(`postprocess_s`)과 **과거 B0 run 시간+현재 세션 비용 추정**을 구분한다. 정확한 matched-time 재실행이 아니다. 수렴 그림의 P0 수평선도 15,000평가 후 endpoint다. 단발성 후처리의 비용 대비 실용적 이득을 보여주되 P1-time과 같은 총예산으로 부르지 않는다.
- G8 평균 RHA 순위와 pooled front 기여는 통계적 우위가 아니다. BK50 P1-evals는 통합 PF* 12점 중 8점 독점, 기존 8점 중 strict 지배는 4점이며 P1 pooled 13점 중 5점은 기존 PF*에 지배된다. RHA>100은 전체 지배를 뜻하지 않는다. P1-time은 기존 5종의 15,000평가 결과와 동일 평가 비교가 아니다.
- B2: NONE→Manual 전후 BK50 raw HV p가 0.037→0.375로 바뀌었지만 audit 모드도 함께 바뀌었고 실행가능 영역·정규화도 다르다. 데이터 처리 가정에 대한 민감성 한계로만 기술하며 공식 결과는 Manual로 유지한다. 별도 공식 실험이나 단일 요인 인과 결론으로 확대하지 않는다.

- 최종 검증: 전체 pytest 103개 통과(기존 99+신규 4), notebook 2개 총 22개 code cell 실행·오류 0건, 반례 2개와 합성 permutation 2개 재현. 기존 G2 재정렬 237건 수치 유지. P1 최종185건 및 P0 입력100건을 full audit로 재구성했다. 기존 핵심 구현·데이터·MOEA 결과는 Git diff상 변경 0, 원래 로컬 파일289개·리뷰 ZIP3개 SHA-256 보존. G4/G5·HV·RHA 주요 결과 동일(수치 허용오차 1e-12; Spearman p 두 개의 차이는 1e-16 미만). 검증 기록은 `results/stage3-granular/verification.json`.
