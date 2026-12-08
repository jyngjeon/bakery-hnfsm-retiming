# TODO (2026-12-08 기준)

## (A) 팀 결정 필요 (2026-11-26 전 항목 결정)

이 항목들은 임의로 정하지 않는다. 결정이 나면 `PROGRESS.md` "모델링 가정"에 반영한다.

**결정 자료: [`decisions-A.md`](decisions-A.md)** (2026-11-26). 팀이 권장안을 모두 채택했다. 각 항목의 "결정" 줄이 확정안이다. CP-SAT와 NSGA-II(Table 5)로 변형별 결과를 논문 PF*와 비교했다. 아래 "실험" 줄은 그 요약이다.

- [x] **A1. OIDT 정의**
  - **결정(2026-11-26): (a) 합집합을 주 목적함수로 쓰고, M2 그대로의 값을 병기한다.**
  - 선택지: (a) 구획별 점유구간 합집합(현재 코드), (b) 논문 M2 그대로(end−start−ΣPT, 동시 베이킹 PT 이중 차감)
  - 근거: random search만으로도 M2 값이 논문 PF* 최소 OIDT보다 낮아진다(BK15 19 < 72, BK50 1054 < 1243). 합집합은 논문 값보다 높게 머문다.
  - 권장: (a)를 주 목적함수로 쓰고 (b)를 민감도 지표로 함께 보고한다.
  - 실험: M2를 최적화하면 BK15 OIDT가 −28까지 내려간다(음수 idle). BK50 합집합 최소 OIDT는 1243으로 논문 E2와 같다.
- [x] **A2. infeasible 순서 처리**
  - **결정(2026-11-26): (a) `(1e9, 1e9)`를 유지하고, 알고리즘별 infeasible 발생률을 보고한다. PSO 계열에서 발생률이 크면 다시 논의한다.**
  - 현재: `(1e9, 1e9)`. BK15 random 순서의 3.4%가 해당된다.
  - 선택지: (a) 현행 유지, (b) 근무시간 초과량에 비례하는 penalty, (c) repair(배치 실패 그룹을 앞으로 당겨 재시도 등), (d) constrained-dominance
  - 권장(갱신): 재현에서는 (a)를 유지하고 발생률을 보고한다. PSO 계열에서 발생률이 크면 (d)로 바꾼다.
  - 실험: NSGA-II 실행 중 infeasible 비율은 BK15 0.02%, BK50 0%라 front에 영향이 없다. jMetalPy 기본 comparator는 constraint를 무시하므로, (d)를 쓰려면 위반량 정의와 comparator 지정이 필요하다.
- [x] **A3. 자원 tie-break 규칙**, 특히 오븐
  - **결정(2026-11-26): (a) first-fit을 유지한다. used_first(와 min_idle)는 가정 민감도 실험으로 보고한다. B0·P1은 같은 규칙을 쓴다.**
  - 선택지: (a) first-fit 최저 인덱스(현재), (b) 이미 사용 중인 구획 우선(OIDT 감소), (c) 가장 일찍 비는 자원 / 최소 부하
  - 권장: 재현에는 (a)를 유지하고 문서화한다. (b)는 민감도 실험으로 돌린다. Retiming 비교와 섞이지 않게 B0·P1은 같은 규칙을 쓴다.
  - 실험: BK15에서는 used_first가 OIDT를 유의하게 낮춘다(ms ≤ 480에서 78 vs 86, 논문 72, p = 0.004). BK50에서는 first-fit 최소 OIDT가 논문 E2와 같고(1243), used_first는 962로 논문보다 낮아진다. 두 인스턴스를 동시에 더 잘 맞추는 규칙은 없다.
- [x] **A4. 같은 그룹 co-baking 규칙**
  - **결정(2026-11-26): (a) 같은 그룹이면 겹침 형태에 제한을 두지 않는다.**
  - 선택지: (a) 같은 그룹이면 어떤 겹침도 허용(현재), (b) 같은 구획에서는 ST·CT가 같을 때만 허용(Fig. 3 형태)
  - 권장: (a) 유지. 논문 본문(p.4, p.6)에 동시 시작 조건이 없다.
  - 실험: BK15에서는 CP-SAT 471이 그대로이고 OIDT 차이도 유의하지 않다(p = 0.50). BK50에서는 (b) front가 (1010, 1540)으로 논문 E2(1243)보다 나쁘다(seed 3개).
- [x] **A5. batch 전개와 Group 18**
  - **결정(2026-11-26): (a) batch를 독립 그룹으로 전개하고, Group 18 Dough C는 (i) 2회 전개한다.**
  - 선택지: (a) batch를 독립 그룹으로 전개(현재), (b) 전개하지 않음
  - Group 18 Dough C: (i) 2회 전개(현재), (ii) 1회만
  - 권장: (a)와 (i). BK15 CP-SAT 471이 논문 E1(≈471)과 일치한다.
  - 실험: BK15는 전개하지 않아도 471이라 판별할 수 없다. BK50은 전개하지 않으면 makespan 638(NSGA-II), 569(CP-SAT)로 논문 E1 ≈ 940–960과 규모가 다르다. 따라서 (a)를 강하게 지지한다. Group 18 (i)·(ii)는 결과 차이가 잡음 범위라 판별할 수 없다.
- [x] **A6. "iteration"의 의미와 HV reference point**
  - **결정(2026-11-26): iteration은 (a) 세대 수다(population 50 × 300세대 = 15,000회 평가). 주 지표는 RHA(p.13, Eq. 6)다. PF*는 모든 알고리즘의 해를 합친 nondominated set이고, RV는 [0, 1] 정규화 후 (1.1, 1.1)이다.**
  - 논문은 iteration 50/100/200/300의 정의를 밝히지 않는다. 선택지: (a) 세대 수(×population 50 = 최대 15,000 평가), (b) 평가 횟수
  - 권장: (a). 제안서의 "같은 평가 횟수 15,000회"와도 맞는다.
  - HV reference point는 논문에 값이 없다. 권장: B0·P1의 해를 합쳐 정규화한 뒤 (1.1, 1.1)을 쓴다(확인 필요).
  - 근거 보강: p.14에서 "50 iterations"에 NSGA-II가 BK15 13분, BK50 342분 걸렸다. 평가 횟수로 해석하면 50회 평가는 초기 population 50뿐이므로 성립하지 않는다. 부록 알고리즘도 세대 G 단위다(p.17–20). 재현 실험 A는 논문처럼 RHA(p.13, Eq. 6)를 주 지표로 쓰고, PF*는 모든 알고리즘의 해를 합쳐 만든다.

## (B) Stage 2 전 필수 수정

- [x] **B1.** decoder와 CP-SAT의 UNLIMITED 기계 처리를 고친다. (2026-11-24 리팩토링 때 수정, `tests/test_decoder.py`)
- [x] **B2.** BK50 Group 31의 2회차 Boxing 자원 공백을 처리한다.
  - **결정(2026-12-07): Manual로 보정한다.** 2026-12-07 반영(`preprocess.py` (4b), PROGRESS.md 20절). 영향 확인: 저장된 BK50 front 순서 1,088개 중 952개, P1 순서 313개 중 283개의 목적값이 바뀌므로 BK50 실험 전체(stage2-nsga2, stage2-algorithms, stage3-b0-p1, a-decisions, gantt-audit)를 다시 돌려야 한다.
- [x] **B3.** 알고리즘 설정을 Table 5에 맞추고(population 50, SBX rate 1, polynomial mutation 1/NG, binary tournament) seed를 고정한다. 실행 설정을 기록한다.
  - 2026-11-27: NSGA-II는 `experiments/stage2-nsga2.py`로 해소(seed 1–10, `random`·`numpy.random` 고정, CONFIG를 `summary.json`에 저장).
  - 2026-12-07: 나머지 4종도 같은 형식으로 연결했다(`experiments/stage2-algorithms.py`).
- [x] **B4.** 원본 노트북 cell 14의 "논문 BK15 PF* 최소 makespan 약 471분" 표현. 노트북을 삭제해 해소. 보고서에는 출처를 CP-SAT 결과와 Fig. 7a 판독으로 적는다.
- [ ] **B5.** (2026-12-07: 보고서 작성 때 처리) 모델링 가정(PROGRESS.md 5절)을 보고서용 문서로 확정한다. 대상은 OIDT 정의, batch, tie-break, co-baking, infeasible 처리다.
  - 2026-11-26: 내용은 팀 결정으로 확정했다(PROGRESS.md 5절, `decisions-A.md`). 보고서 문안 작성이 남았다.
  - **2026-12-08 확정**: `PROGRESS.md` 5절 및 `docs/project-overview.html` 구현 결정 표 내용 그대로 슬라이드 2에 확정 반영한다.

## (C) 남은 작업 (2026-11-27 계획 변경)

**계획 변경(2026-11-27)**: 제안서 일정은 알고리즘 5종을 먼저 모두 연결하는 순서였다. NSGA-II가 기준 알고리즘이고 B0 vs P1도 NSGA-II만 쓰므로, 순서를 다음처럼 바꾼다.
1. NSGA-II로 구현과 검증을 끝낸다.
2. Retiming을 구현하고 검증한다.
3. B0 vs P1 비교까지 마친다.
4. 그 다음에 나머지 알고리즘 4종(SPEA2 → OMOPSO → GDE3 → SMPSO)을 연결해 재현 실험 A에 덧붙인다.

**1. NSGA-II 구현·검증 마무리**
- [x] 논문 Table 1 손계산 예제를 대조한다. makespan 244, oven idle 53 (`tests/data/paper-table1-example.json`, `tests/test_decoder.py`)
- [x] Gantt chart를 시각화하고 oven idle 구간과 OIDT 값을 대조한다. (2026-12-02, `src/bakery/gantt.py`, `experiments/stage2-gantt-audit.py`, `notebooks/stage2-gantt.ipynb`)
- [x] makespan 하한과 baseline을 점검한다. random search보다 좋은지 확인한다. (2026-12-02, `src/bakery/bounds.py`, `experiments/stage2-r0-baseline.py`, `results/stage2-r0-baseline/`)
- [x] R0: random search와 원래 순서를 비교한다. (2026-12-02, `experiments/stage2-r0-baseline.py`, 10 seeds × 15,000회)
- [x] NSGA-II를 Table 5 설정으로 정식 연결한다. (2026-11-27, `experiments/stage2-nsga2.py`)
- [x] NSGA-II R1·R2: BK15·BK50 × seed 10개, 300세대까지 실행하고 50·100·200·300세대 front 저장. R1은 seed 1 snapshot (2026-11-27, `results/stage2-nsga2/`)
- [x] 지표 PDS·MSF·DPF·HV/RHA 구현 (2026-11-27, `src/bakery/metrics.py`, `tests/test_metrics.py`)
- [x] NSGA-II 단독으로 논문 PF*·Table 4·Fig. 10–12와 대조한다. (2026-11-27, `notebooks/stage2-nsga2.ipynb`, PROGRESS.md 9절. 논문 그림 판독값은 `src/bakery/paper_ref.py`)
- [x] BK50 최소 OIDT 1208이 논문 E2 1243보다 낮은 원인을 확인한다(오븐 구획 9 vs 10, OIDT 정의). 해당 스케줄을 Gantt로 본다. (2026-12-02, `results/stage2-gantt-audit/`, PROGRESS.md 12절)

**2. Retiming**
- [x] 명세(`proposal/proposal-idea-01-event-point-retiming.md`)대로 한 그룹 Event-Point Retiming을 구현한다. (2026-11-28: BK15·BK50 공통 최종 모듈, 성능 최적화·API 보완 완료)
- [x] 부분문제 검증: 소형 예제를 전수탐색해 비교한다. (266개 전체·두 정책, 17,712개 부분문제, 불일치 0건; pytest 68개 통과)
- [x] 제안서의 BK15 예비 검증(66개 중 54개 개선) 코드와 자료 위치를 확인한다. (원본 ZIP 확보·체크섬 고정·66개 재현; 별도 공유 경로는 `retiming.md`, `repro/retiming-evidence.json`)

- [x] 최신 main과 Retiming의 호환성을 확인한다. (2026-11-28: `1ec9e45` 병합, pytest 78개, BK15·BK50 기본 모델 API 각 4개 정책 조합 PASS. 소스 수정·NSGA-II 통합 없음)
- [x] `feature/retiming`을 main에 병합하고 NSGA-II front 해로 다시 검증한다. (2026-12-06, pytest 81개, front 406개 × 4개 정책 위반 0건, 300세대 front 전수탐색 불일치 0건. PROGRESS.md 15절)

**3. 개선안 비교 (B0 vs P1)**
- [x] NSGA-II와 최종 Retiming API를 통합하고 수정된 실제 스케줄·목적값을 함께 보존한다. (2026-12-06, `problem.py` `retiming` 옵션, `experiments/stage3-b0-p1.py`, PROGRESS.md 16절)
  - `BakerySchedulingProblem`에 `retiming` 옵션을 추가한다. instance마다 `PreparedRetimingInstance`를 한 번 만들고, `evaluate`에서 decode 직후 `prepared.retime()`의 목적값을 반환한다. infeasible은 기존 penalty를 그대로 쓴다.
  - 해는 순서만 담으므로 최종 front의 스케줄은 decode → retime으로 다시 만든다(둘 다 결정적). 저장 시 `checker_valid`와 이동 그룹·Δ를 함께 기록한다.
  - `experiments/stage3-b0-p1.py`: `stage2-nsga2.py`와 같은 seed·snapshot·출력 형식. B0는 기존 결과(`results/stage2-nsga2/`)를 재사용할 수 있는지 확인한다.
  - 동일 실행시간 기준: B0 1회 실행 시간을 측정해 P1에 같은 wall time을 준다. 평가 1회 시간이 B0(HNFSM, 상세 스케줄 없음) 대비 BK15 약 6.1배(2.22→13.53ms), BK50 약 1.9배(30.46→57.72ms)여서(retiming.md 6절) P1의 평가 횟수가 줄어든다.
- [x] B0 vs P1: 같은 평가 횟수(15,000)와 같은 실행 시간 두 기준, seed 10개, Wilcoxon (2026-12-06, `results/stage3-b0-p1/`, PROGRESS.md 16절)
- [x] 통합 후 B0·P1의 통계적 성능을 검증한다. Retiming 자체의 시간 감소를 Pareto front·HV 향상으로 해석하지 않는다. (2026-12-06, 보정 전 p와 승/패. 다중비교 보정 범위는 아래 팀 확인)
- [x] **팀 확인 (2026-12-08 확정)**: B0 vs P1 다중비교 보정 범위 — **인스턴스별 주 지표 HV 2비교(같은 평가 횟수·같은 실행시간)에만 Holm을 적용**하고, 최소 OIDT·최소 makespan은 보조 지표로 보정 전 p값과 좋은 방향 승/패/동률 seed 수를 함께 보고한다.
- [x] **팀 확인 (2026-12-08 확정)**: 같은 실행시간 기준 — **같은 seed B0의 `run()` 전체 시간을 P1 예산으로 주는 현재 방식(4 프로세스 동시 실행)을 그대로 보고**한다.
- [x] Ablation(BK15): 자원 순서 변경 허용/고정, 경계 그룹만/전체 그룹 (2026-12-06, 평가 15,000회 기준. 경계/전체 결과 동일, 순서 고정 시 이득 소멸. PROGRESS.md 16절)
- [x] `notebooks/stage3-b0-p1.ipynb`: `results/stage3-b0-p1/`을 읽어 front 비교 그림, HV box plot, 세대별 수렴(trace)을 그린다. (2026-12-06)

**4. 나머지 알고리즘과 재현 실험 A 완성**
- [x] SPEA2를 연결한다. (2026-12-07, `src/bakery/algorithms.py`, PROGRESS.md 17절)
- [x] OMOPSO를 연결한다(uniform + non-uniform mutation, Table 5 계수). (2026-12-07)
- [x] GDE3를 연결한다(CR=1, F=0.4). (2026-12-07)
- [x] SMPSO를 연결한다(Table 5 계수). (2026-12-07, jMetalPy 기본 계수를 Table 5 값으로 덮어씀)
- [x] 4종 R1·R2: `experiments/stage2-nsga2.py`와 같은 seed·snapshot·출력 형식 (2026-12-07, `results/stage2-algorithms/`, front 전부 checker 통과)
- [x] **팀 확인 (2026-12-08 확정)**: Table 5에 없는 설정(PSO leaders archive 50, OMOPSO epsilon 0.0075, GDE3 K 0.5)은 jMetalPy 1.9.0 기본값으로 명시하고, SMPSO BK15 infeasible 0.2%(seed 최대 1.7%)는 A2 기준 그대로 두고 발생률 표로 함께 보고한다.
- [x] 5종 합집합으로 PF*를 다시 만들고 PDS·MSF·DPF·RHA를 재계산한다. (2026-12-07, R1 = seed 1(논문 방식), R2 = 10 seeds. `experiments/stage2-reproduction-a.py`, PROGRESS.md 18절)
- [x] PCA + GMM cluster (2026-12-07, 논문 방식(인스턴스 합침)과 인스턴스별 민감도)
- [x] 통계 검정: Kruskal–Wallis, Wilcoxon, Holm (2026-12-07, R2, 쌍별 Wilcoxon rank-sum + Holm 10쌍)
- [x] 논문과 경향을 비교한다(E1≠E2, front 모양, BK50 알고리즘 순위). (2026-12-07, `notebooks/stage2-reproduction-a.ipynb`, PROGRESS.md 18절)
- [x] **팀 확인 (2026-12-08 확정)**: 재현 실험 A 보고 방식 — 주 결론은 **R2(10 seeds 통계 검정)**에 두고, 1회 실행(R1)은 순위 역전 사례로 비교 제시하며, **GMM은 논문 방식(인스턴스 합침)과 인스턴스별 결과를 나란히 싣는다.** (쌍별 검정은 unpaired rank-sum 유지)

**추가 실험**
- [ ] 가정 민감도: batch, oven 선택 규칙, OIDT 정의
- [ ] 평가 횟수에 따른 HV 수렴, 알고리즘별 계산 시간
- [x] ~~BK20 적용~~ (2026-12-07 제외 결정: 원논문에 없는 데이터)

**5. 최종 보고 준비 (2026-12-08 정리, `docs/report-plan.md`)**

핵심은 Retiming이다. 세부 분석(G1–G8)을 먼저 하고, CP-SAT은 시간이 남을 때 한다.

완료
- [x] 방향 A: P1 탐색 중 평가에서 checker·불변조건 검사·JSON 해시 검사를 끄고, 최종 front만 검사한다. (2026-12-07)
- [x] B2 반영 후 BK50 재실행 (2026-12-07, PROGRESS.md 20절)
- [x] G1 Retiming 이동 방향과 regular measure (PROGRESS.md 19절)
- [x] G2 Retiming 스케줄의 도달 가능성 (2026-12-08, `experiments/stage3-reachability.py`, PROGRESS.md 21절)

세부 분석 (`docs/report-plan.md` 4절, 통합: `experiments/stage3-granular.py` → `results/stage3-granular/`, `PROGRESS.md` 23절)
- [x] G3 이동: Δ 분포, 옮겨지는 그룹·구획, 자원 순서 변경 여부
- [x] G4 해: 해 하나당 OIDT 감소량·감소율 (`figures/g4-solution-gains.png`)
- [x] G5 front: 이득이 나는 front 위치, 같은 makespan에서 OIDT 비교 (`figures/g5-front-location-and-matched-oidt.png`)
- [x] G6 탐색: P0(B0 최종 front에 사후 Retiming) vs P1, 세대별 HV 수렴 (`figures/g6-p0-vs-p1-convergence.png`)
- [x] G7 인스턴스: BK50 seed 3·5 관측 경로, 효과 크기와 신뢰구간(n80 제외) (`figures/g7-bk50-seed35-and-effects.png`)
- [x] G8 비교: P1 front를 5종 PF*·RHA 기준에 놓기 (`figures/g8-p1-vs-five-algorithms.png`)

CP-SAT (시간이 남을 때, 순서대로)
- [ ] BK50 makespan polish: P1 해 hint, 시간 제한. bound·gap은 보고하지 않는다
- [ ] OIDT 목적식(합집합 정의, 그룹별 elementary segment BoolVar). decoder `oidt_union`·checker와 대조
- [x] 소형 반례: 두 permutation decode + Checker-valid (8,0) 및 하한 최적성 증명 (`stage3-counterexamples`, CP-SAT 불필요)
- [ ] BK15 exact front(ε-constraint), 5종 PF*·B0·P1과 비교

- [x] ~~k-group LNS~~ (2026-12-08: 구현하지 않고 보고서 논의로만 다룸)
- [x] **팀 확인 (2026-12-08 확정)**: 보고서 주장 방식 — **BK15를 주 근거로 두고, BK50은 "방향은 같지만(8/10승) 같은 평가 OIDT 감소율 중앙값 2.6%, 한 그룹 범위·seed 편차를 한계로논의(인과 단정 금지) + seed 3·5 관측 분석"**으로 보고한다.

**6. 결과 분석·보고서**
- [ ] 최종 보고서는 슬라이드다. 구성안은 `docs/report-plan.md` 3절
- [ ] 슬라이드 1–5(배경, 문제, 재현, 개선 아이디어, Retiming 결과) 초안
- [ ] 슬라이드 6–8(세부 분석, 선택 CP-SAT, 결론·한계)

- [x] 최종 분석 통합: 기존 Stage 3 G3–G8 구조 유지, G1/G2 반례·주장 범위, G3 공정 순서 57/64·55/63, notebook budget 분리, 공식 HV Holm·보조 지표 승/패/동률, G6 P0 비용, G7 OIDT plateau 해석, G8 독점/공동 기여 및 B2 한계 반영(2026-12-08). 기존 MOEA·원본 데이터·핵심 알고리즘 변경 없음.
