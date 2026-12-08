# 최종 보고 계획과 진행 현황 (2026-12-08)

팀 공유용 정리다. 마감은 **12/14**이고, 최종 보고서는 **슬라이드** 형태다.
- 세부 수치와 근거: `docs/PROGRESS.md` (절 번호를 함께 적는다)
- 체크리스트: `docs/TODO.md` (C) 5–6
- 이전 방향 문서: `docs/direction-2026-12-07.md` (12/7 기준, BK50 수치는 B2 이전 값)

## 1. 목표와 결정 (2026-12-08)

- **핵심은 Retiming이다.** 보고서의 중심은 "Retiming이 BK15와 BK50에서 어떻게 나타나는가"를 보이고, 지금까지의 분석에 추가 분석을 더해 결과를 잘게(granular) 해석하는 것이다.
- 해석의 출발점은 regular / non-regular 구분이다. 왜 최종 front에서는 makespan이 유지되고 OIDT가 줄었는지(일반 보장과 구분), 왜 BK15와 BK50에서 효과 크기가 다른지까지 이어서 설명한다.
- **CP-SAT은 보조다.** 시간이 남으면 BK15 OIDT 기준점, BK50 makespan polish를 돌려 근거를 보강한다. 보고서 핵심 주장이 CP-SAT 결과에 기대지 않게 한다.
- k-group LNS 같은 Retiming 확장은 구현하지 않고 논의(한계·향후 과제)로만 다룬다.

## 2. 지금까지 확정된 결과

### 2.1 논문 재현 (PROGRESS 9, 17, 18, 20절)

- 알고리즘 5종(NSGA-II, SPEA2, GDE3, OMOPSO, SMPSO)을 Table 5 설정으로 연결했다. 지표 PDS·MSF·DPF·RHA, PCA + GMM, 통계 검정까지 완료했다.
- 판정: **정성적 결론은 재현, 수치는 근사.**
  - BK15 최소 makespan 471은 논문 E1과 같다(CP-SAT 최적값과도 같음).
  - BK50 PF*에는 NSGA-II·SPEA2만 기여하고 SMPSO가 최하위다. 논문 결론과 같다.
- 논문과 다른 설정(이유가 기록된 것):
  - OIDT를 구획별 합집합으로 정의(논문 식 M2는 co-baking 중첩을 이중 차감).
  - BK50 오븐 구획이 9개(원본 데이터에 Oven 7 없음).
  - 논문에 없는 규칙(자원 tie-break, co-baking, batch 전개)은 팀 결정(`docs/decisions-A.md`).
- **seed**: 논문은 알고리즘마다 1회 실행이다. 우리는 seed 1(R1, 논문 방식)과 seed 10개(R2)를 모두 했다.
  - BK50 RHA 1위: seed 1만 보면 GDE3, 10 seed로 보면 NSGA-II(seed별 1위 NSGA-II 6, SPEA2 3, GDE3 1).
  - BK15는 알고리즘 간 차이가 유의하지 않다(Kruskal p = 0.21).
  - 즉 1회 실행으로는 순위가 뒤집힐 수 있다. 이 점 자체를 재현 결과의 하나로 보고한다.

### 2.2 Retiming: B0 vs P1 (PROGRESS 16, 20절)

seed 10개, 짝지은 Wilcoxon, HV는 인스턴스별 전체 front로 정규화했다.

| | 같은 평가 횟수 (15,000) | 같은 실행시간 |
|---|---|---|
| BK15 | HV 0.766 → 0.938, raw p = 0.00586, Holm = 0.01172, 9/1/0 승/패/동률 | HV 0.919, raw p = 0.00586, Holm = 0.01172, 9/1/0 승/패/동률 |
| BK50 | HV 0.818 → 0.859, raw p = 0.375, Holm = 0.75, 8/2/0 승/패/동률 | HV 0.831, raw p = 0.69531, Holm = 0.75, 7/3/0 승/패/동률 |

- BK15는 두 기준 모두 유의하게 좋다. BK50은 방향은 P1 쪽이지만 유의한 차이가 없다. seed 3·5에서 P1이 크게 졌다.
- BK50 효과 크기는 d_z = 0.28, t 95% CI [-0.064,0.145]다. n80 정규 근사를 핵심 결과에서 제외하고 효과 크기·CI·공식 Holm 결과를 함께 보고한다.
- ablation(BK15): 자원 순서를 고정하면 이득이 사라진다. 경계 그룹만 볼 때와 전체 그룹을 볼 때 결과가 같다.
- 평가 1회 비용(방향 A 적용 후, B0 대비): BK15 ×2.7, BK50 ×1.3.

### 2.3 메커니즘 (PROGRESS 19, 21절)

1. **makespan은 regular, OIDT는 non-regular.** 늦추는 이동은 makespan을 줄일 수 없고 비악화 수락 조건하에서는 유지된다. 다만 first-fit은 각 후보 시각의 모든 자원 배정을 검사하지 않아 earliest-feasible 시작을 보장하지 않는다.
   - 기존 Manual P1 최종 해 185개의 makespan 유지 관찰은 그대로다. 일반적인 “항상 늦추기/개선 불가” 주장은 실제 BK50 Δ=-5와 합성 makespan 9→8 반례로 수정한다(`results/stage3-counterexamples/`).
2. **G2의 재디코딩은 한 가지 순서의 실험이다.**
   - 이동한 237개 스케줄을 새 시작시각 순으로 다시 decode한 결과 같은 목적값/비악화 목적값은 0개였다. 모든 permutation이나 다른 스케줄의 같은 목적점까지 배제하지 않는다.
   - 별도 합성 2그룹의 두 permutation은 (9,0)과 decoder penalty를 반환하며 Retiming은 Checker-valid (8,0)을 만든다. T2≥0와 그룹 span8로 makespan≥8, 합집합 OIDT≥0이므로 (8,0)은 이 소형 입력의 전역 Pareto 최적점이다. BK15·BK50 전역 증명으로 확대하지 않는다. CP-SAT은 필요 없다.
3. **해 하나당 이득은 BK15에서 크고 BK50에서 작다** (P1 같은 평가 횟수 최종 front).
   - BK15: OIDT 감소 중앙값 69분, 원래 OIDT 대비 43.6%.
   - BK50: OIDT 감소 중앙값 36분, 원래 OIDT 대비 2.6%.
   - 2.6%는 해별 OIDT 감소 비율의 중앙값이며 1/62그룹(1.61%)과 다르다. 그룹·구획 집중, baseline OIDT 및 seed 편차를 함께 제시하되 비유의성의 원인을 단정하지 않는다.

## 3. 최종 보고서(슬라이드) 구성안

| 순서 | 슬라이드 묶음 | 내용 | 상태 |
|---|---|---|---|
| 1 | 배경·논문 | 베이커리 HNFSM, 목적함수 makespan·OIDT, 원논문 방법(SPV → decoder → 5종 MOEA) | 자료 있음 |
| 2 | 문제 정의 | no-wait, 오븐 구획, 근무시간, co-baking. 논문과 다르게 정한 가정 | 자료 있음 |
| 3 | 재현 결과 | 5종 PF*, RHA·DPF, 통계 검정, GMM. seed 1회 vs 10회 순위 차이 | 자료 있음 |
| 4 | 개선 아이디어 | regular vs non-regular → earliest-start decoder의 한계 → 한 그룹 Retiming | 자료 있음 |
| 5 | Retiming 결과 | B0 vs P1 두 예산, BK15·BK50. ablation | 자료 있음 |
| 6 | 세부 분석 | 4절의 granular 분석 | **작업 필요** |
| 7 | (선택) 기준점 | CP-SAT BK15 OIDT 기준점, BK50 makespan polish | 시간 남을 때 |
| 8 | 결론·한계 | 비용, BK50 유의성, 한 그룹 이동의 한계, 향후 과제(k-group) | 정리 필요 |

## 4. 세부 분석 목록 (슬라이드 6)

regular → non-regular → 이동 → 해 → front → 탐색 → 인스턴스 순으로, 작은 단위부터 큰 단위로 올라간다. 대부분 저장된 결과로 계산할 수 있다.

| # | 단위 | 질문 | 자료 | 상태 |
|---|---|---|---|---|
| G1 | 원리 | regularity와 first-fit 한계, 실제 앞당기기·합성 makespan 반례 | 19절 | 완료 |
| G2 | 표현 범위 | Retiming 스케줄을 decoder가 만들 수 있는가 | `results/stage3-reachability/` | 완료 |
| G3 | 이동 | Δ 분포, 어떤 그룹·구획이 옮겨지는가, 자원 순서 변경 여부 | `results/stage3-granular/` (23절) | 완료 |
| G4 | 해 | 해 하나당 OIDT 감소량·감소율, BK15 vs BK50 | `results/stage3-granular/` (23절) | 완료 |
| G5 | front | 이득이 front의 어디(낮은 makespan 쪽 vs 낮은 OIDT 쪽)에서 나는가. 같은 makespan에서 OIDT 비교(제안서 주 지표) | `results/stage3-granular/` (23절) | 완료 |
| G6 | 탐색 | P0(B0 최종 front에 사후 Retiming) vs P1: 탐색 안에 넣은 효과(Baldwinian)와 후처리 효과 구분. 세대별 HV 수렴 | `results/stage3-granular/` (23절) | 완료 |
| G7 | 인스턴스 | BK50 seed 3·5의 관측 경로와 해석 한계, 효과 크기와 신뢰구간 | `results/stage3-granular/` (23절) | 완료 |
| G8 | 비교 | P1 front를 5종 PF*와 RHA 기준에 놓기 | `results/stage3-granular/` (23절) | 완료 |

## 5. 일정 (12/8 – 12/14)

| 날짜 | 작업 |
|---|---|
| 12/8 | 현황·계획 정리(이 문서). G3·G4·G5 |
| 12/9 | G6(P0 vs P1)·G7·G8. 분석 노트북 정리 |
| 12/10 | 슬라이드 초안(1–5). 그림 확정 |
| 12/11 | 슬라이드 6·8. 여유가 있으면 CP-SAT(7) 시작 |
| 12/12 | (선택) CP-SAT 결과 반영. 전체 검토 |
| 12/13–14 | 수정, 발표 준비 |

CP-SAT 작업은 순서대로 진행한다. 각 단계는 앞 단계가 끝나야 할 수 있다.
1. BK50 makespan polish: P1 해를 시작해(hint)로 넣고 시간 제한을 둔다. 기존 모델을 그대로 써서 가장 싸다.
2. OIDT 목적식: 합집합 OIDT를 CP-SAT으로 구현하고 checker와 대조한다.
3. 소형 반례는 두 permutation 전수 검사 + 하한 증명으로 완료(`stage3-counterexamples`). 추가 CP-SAT은 선택 사항이다.
4. BK15 exact front: 2의 목적식으로 구한다.

## 6. 팀 확인 완료 (2026-12-08 확정)

- [x] **보고서 주장 방식**: BK15를 주된 근거로 하고 BK50은 "방향은 같으나(8/10승) 같은 평가 OIDT 감소율 중앙값 2.6%, 한 그룹 범위·seed 편차를 한계로 논의 + seed 3·5 관측 분석(G4, G7), 인과 단정 금지"으로 보고한다.
- [x] **다중비교 보정 범위(B0 vs P1)**: 인스턴스별 주 지표 HV 2비교(같은 평가 횟수·같은 실행시간)에만 Holm을 적용하고, 최소 OIDT·makespan은 보조 지표로 보정 전 p값과 좋은 방향 승/패/동률 seed 수를 함께 싣는다.
- [x] **같은 실행시간 정의**: 같은 seed B0의 `run()` 전체 실행시간을 P1 예산으로 주는 현재 방식(4프로세스 병렬)을 그대로 보고한다.
- [x] **Table 5 미기재 4종 설정 및 SMPSO infeasible**: jMetalPy 1.9.0 기본값(archive 50, epsilon 0.0075, K 0.5)을 명시하고, SMPSO BK15 infeasible 평균 0.2%(seed 최대 1.7%)는 A2 기준 그대로 발생률 표를 제시해 작음을 어필한다.
- [x] **재현 실험 A 보고 방식**: 주 결론은 R2(10 seeds 통계 검정)에 두고, R1(1회 실행) 순위 변화와 함께 GMM은 논문 방식(인스턴스 합침)과 인스턴스별 결과를 나란히 싣는다.
- [x] **B5 문안**: `PROGRESS.md` 5절 및 `docs/project-overview.html` 정리 표 내용을 그대로 보고서에 확정 사용한다.

슬라이드 6 보완: G3 순서 변경은 공정 쌍 기준 BK50 evals 57/64, time 55/63. G6는 공식 HV를 유지하고 P0 추가 비용과 추정 총시간을 구분한다. G7 seed5의 OIDT plateau 동안 HV·makespan 개선을 함께 표시한다. G8은 PF* 독점/공동 기여와 seed별 통계적 우위를 구분한다. B2 NONE→Manual은 audit 동시 변경을 포함한 데이터 가정 민감성 한계로만 짧게 언급한다. 별도 Stage 5는 추가하지 않는다.
