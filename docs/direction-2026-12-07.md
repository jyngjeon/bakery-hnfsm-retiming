# 현 상황과 방향 정리 (2026-12-07)

마감은 12/14다. 이 문서는 세 가지를 정리한다.
- 지금까지의 결과와 두 핵심 질문(논문 구현이 맞는가, Retiming이 contribution이 되는가)에 대한 판단
- 외부에서 제안된 "새 방향"(non-regular framing, CP-SAT exact model, LNS 일반화) 검토
- 남은 일주일의 권장 순서

> **2026-12-08**: 이후 계획은 `docs/report-plan.md`가 대체한다. Retiming과 그 세부 분석이 핵심이고, 이 문서 3.2절의 CP-SAT 작업은 시간이 남을 때의 보조 작업으로 바뀌었다.
>
> **B2 재실행 후 갱신 (2026-12-07)**: 이 문서의 BK50 수치는 B2 이전 값이다. B2 이후 결과는 `docs/PROGRESS.md` 20절에 있다. 결론이 달라지는 곳은 두 군데다.
> - 같은 평가 횟수의 BK50 P1 우위: p = 0.037에서 0.375로 바뀌어 유의하지 않다.
> - CP-SAT 600초 해: 931에서 970으로 바뀌었다. 따라서 "CP-SAT이 논문 E1 이하에 도달한다"는 근거가 사라진다. 현재 최선 makespan은 947(P1 탐색)이다.

이전 정리 문서는 [Retiming gain 정리 및 다음 방향](https://claude.ai/artifact/XFSb5gx6EUUKmwJiUoxPMT)이다. 그 문서의 다음 방향 A–E는 Retiming의 비용을 줄이거나 Retiming을 강화하는 안이다.

> **이름 구분**: 이 문서에는 "A"와 "B"가 세 가지 뜻으로 나온다.
> - **TODO (A)/(B)/(C)**: `docs/TODO.md`의 절이다. (A) 팀 결정, (B) 필수 수정, (C) 남은 작업. 예: B2 = (B) 절 2번, BK50 Group 31 Boxing 보정.
> - **방향 A–E**: 이전 정리 문서의 다음 방향 후보다. 예: 방향 A = 평가 비용 절감(탐색 중 checker 끄기).
> - **재현 실험 A**: 5종 알고리즘 재현 실험이다(완료).

> **주의**: 아래 BK50 수치는 모두 B2 보정 전 값이다. B2(Group 31의 2회차 Boxing을 Manual로 처리)를 반영하면 저장된 BK50 front 순서 1,088개 중 952개, P1 순서 313개 중 283개의 목적값이 바뀐다. 보고서에 쓰는 BK50 수치는 재실행 후 값으로 바꿔야 한다.

---

## 1. 현재 상황

### 1.1 완료

| 단계 | 내용 | 위치 |
|---|---|---|
| 모델·decoder | 논문 Table 1 예제 (244, 53) 일치, 독립 checker(M1–M19) | `tests/`, `src/bakery/checker.py` |
| 팀 결정 A1–A6 | OIDT 합집합 정의, first-fit, co-baking 제한 없음, batch 전개, iteration = 세대 | `docs/decisions-A.md` |
| 재현 실험 A | 5종(NSGA-II, SPEA2, GDE3, OMOPSO, SMPSO) × BK15·BK50 × seed 10, Table 5 설정. PF*, PDS·MSF·DPF·RHA, KW·Wilcoxon·Holm, PCA+GMM | PROGRESS.md 17–18절 |
| Retiming | 한 그룹 Event-Point Retiming, 부분문제 17,712개 전수탐색 대조 불일치 0건 | `docs/retiming.md`, PROGRESS.md 13–15절 |
| B0 vs P1 | 같은 평가 횟수와 같은 실행시간 두 기준, ablation(BK15) | PROGRESS.md 16절 |
| CP-SAT (min makespan) | BK15 471 OPTIMAL(0.1초), BK50 931 FEASIBLE(600초, bound 547) | `src/bakery/cpsat.py`, `results/a-decisions-cpsat/` |

### 1.2 남은 일

| 항목 | 상태 |
|---|---|
| B2 반영 + BK50 전체 재실행 | 결정됨(Manual), 미반영. 대상은 stage2-nsga2, stage2-algorithms, stage3-b0-p1, a-decisions, gantt-audit. 계산 약 2–3시간 |
| 팀 확인 4건 | 다중비교 보정 범위, 같은 실행시간 정의, Table 5에 없는 4종 설정, 재현 실험 A 보고 방식 (TODO.md) |
| B5 | 보고서 작성 때 모델링 가정 문안 확정 |
| BK20 | 제외(원논문에 없는 데이터) |
| 보고서 | 미착수 |

---

## 2. 핵심 질문 두 가지

### 2.1 논문 알고리즘 구현이 제대로 되었는가

**판단: 정성적 결론은 재현되고 수치는 근사한다.** 남은 차이는 구현 오류보다 논문에 적히지 않은 가정과 데이터 차이로 설명된다.

| 근거 | 강도 |
|---|---|
| Table 1 손계산 예제 일치. 모든 front 해가 checker 위반 0건 | 강함 |
| CP-SAT 최적 makespan BK15 471 = 논문 E1. BK50 931 ≤ 논문 E1 약 934. 모델이 논문보다 과하게 제약되지 않았다 | 강함 |
| BK50: PF*가 NSGA-II·SPEA2 해로만 구성된다(논문 p.11과 같음). 이 둘이 GDE3·SMPSO보다 유의하게 좋다(Holm). SMPSO가 가장 약하다 | 강함 |
| BK15: 5종 모두 471에 도달하고 차이가 유의하지 않다(KW p = 0.21). 논문 p.13의 서술과 맞는다 | 중간 |
| Table 5 설정을 5종에 적용했다. 다만 논문에 라이브러리 이름이 없어 jMetalPy는 우리 선택이다 | 중간 |

차이는 원인과 짝지어 보고한다.
- **BK50 E1**: 952 vs 논문 934. CP-SAT은 931에 도달하므로 모델 문제가 아니라 탐색 성능 차이다.
- **최소 OIDT가 논문보다 낮다**: OIDT 정의(A1, 합집합)와 오븐 구획 수(공개 데이터는 9개, 논문은 10개) 때문이다.
- **BK15 RHA 1위가 다르다**: 우리는 GDE3, 논문은 NSGA-II다. 유의한 차이는 아니다.

보고서 표현은 "논문과 일치"가 아니라 **"정성적 결론 재현 + 수치 근사"**로 쓴다.

### 2.2 Retiming이 충분한 contribution을 갖는가

**판단: 같은 평가 횟수 기준으로는 충분하다. 같은 실행시간 기준에서는 BK50 이득이 없다.** 이 조건부 결과를 그대로 밝혀야 한다.

| 기준 | BK15 | BK50 |
|---|---|---|
| 같은 평가 횟수(15,000), HV B0 → P1 | 0.766 → 0.938 (p = 0.006) | 0.789 → 0.896 (p = 0.037, Holm 후 0.074) |
| 같은 실행시간, HV | 0.888 (p = 0.049) | 0.805 (p = 0.85) |
| 최소 makespan | 유의한 차이 없음 | 유의한 차이 없음 |
| 평가 1회 비용 (B0 대비) | ×4.0 | ×1.83 |

- **강점**
  - 정확성이 검증됐다.
  - 이득은 OIDT에서만 나고 makespan 손해는 없다.
  - BK50 P1 합친 front의 최소 OIDT는 846분이다. 5종 최선 1124분보다 낮다.
  - ablation에서 이득은 자원 순서를 바꾸는 이동에서만 나왔다.
- **약점**
  - BK50 같은 실행시간 비교에서 이득이 없다.
  - instance는 2개, seed는 10개다.
  - 한 그룹 이동은 선행연구에 있는 발상이다.
  - 탐색 안에 넣는 효과를 사후 적용(P0)과 HV로 직접 비교한 결과가 아직 없다.

---

## 3. 새 방향 제안 검토

제안의 골자는 세 가지다.
1. OIDT는 non-regular objective이므로 permutation + greedy decoder가 OIDT에 대해 불완전하고, Retiming이 이를 보정한다는 framing
2. 그룹 시작시각 s_g 하나로 모든 작업 시각이 정해지므로 CP-SAT exact model로 BK15 exact Pareto front와 BK50 bound를 구한다
3. Retiming을 k-group LNS(CP-SAT repair)의 k = 1 특수경우로 일반화한다

판정 요약:

| 제안 | 판정 | 핵심 이유 |
|---|---|---|
| 1. non-regular framing | **채택. 단 서술을 고쳐야 한다** | 방향은 맞다. 그러나 "빈틈 끼우기라서 decoder가 못 한다"는 설명은 코드와 맞지 않는다(3.1) |
| 2a. CP-SAT, BK15 exact front | **채택(최우선)** | 모델 대부분이 이미 있다. BK15 makespan은 0.1초에 최적이 나온다 |
| 2b. CP-SAT, BK50 bound·gap | **기각(보고 방식 변경)** | 기존 600초 실행의 makespan bound가 547(해 931)이다. OIDT bound는 사실상 0이라 gap 해석이 무의미하다 |
| 3. k-group LNS | **선택 사항** | 기여 주장이 Retiming에서 matheuristic으로 옮겨 간다. 비용 문제도 커진다 |

### 3.1 non-regular framing: 채택하되 서술을 바로잡는다

**맞는 부분**
- makespan = max CT는 완료시각에 대해 nondecreasing이므로 regular objective다.
- OIDT_k = (마지막 종료 − 첫 시작 − 가동시간)은 non-regular objective다. 구획을 처음 여는 작업을 늦추면 값이 줄어든다. 첫 시작에는 earliness, 마지막 종료에는 tardiness 성격이 섞인 구획별 span 목적이다.
- **당시 저장된 개선 이동은 모두 Δ>0이었다.** 일반 보장은 아니며, 12/8 실제 BK50 Δ=-5와 합성 makespan 9→8 반례로 보완했다(PROGRESS 19·21절).
  - 당시 논증의 전제: 각 후보 시각에서 자원 배정 존재성을 완전히 판정하는 decoder라면 그룹 g를 earliest-feasible T_g에 둔다. 나머지 그룹을 모두 고정하면 장애물이 늘기만 한다. 완전한 배정 존재성 판정기라면 배정이 같을 때 현재 T_g가 earliest-feasible이다. 현재 first-fit에는 그 전제가 없다. 그러나 first-fit이 배정 조합을 완전히 탐색하지 않으므로 이 일반 논증에는 전제가 빠져 있다. 예외 빈도는 추정하지 않았다.
  - 데이터(`results/stage3-b0-p1/fronts.csv`, P1 계열 front의 이동 전부):

    | instance, 변형 | 이동 수 | Δ > 0 | Δ < 0 | Δ 중앙값 | Δ 최대 |
    |---|---:|---:|---:|---:|---:|
    | BK15 P1 | 173 | 173 | 0 | 220분 | 371분 |
    | BK15 P1-all | 145 | 145 | 0 | 221분 | 371분 |
    | BK15 P1-fixed | 120 | 120 | 0 | 3분 | 14분 |
    | BK15 P1-all-fixed | 120 | 120 | 0 | 3분 | 14분 |
    | BK50 P1 | 387 | 387 | 0 | 57분 | 434분 |

- 귀결: 한 그룹을 늦추면 어떤 완료시각도 줄지 않으므로 **makespan은 그대로이거나 늘어난다.** 이는 늦추는 이동에 대한 명제다. 모든 Retiming 이동의 makespan 개선 불가능을 의미하지 않는다. regular objective에서는 쓸모없는 늦추기가 non-regular objective인 OIDT에서만 쓸모 있다.

**과장이거나 틀린 부분**
1. **"makespan 쪽은 decoder가 이미 완전하다"는 성립하지 않는다.**
   - regular measure 이론이 보장하는 것은 "순서와 배정이 고정되면 semi-active schedule 안에 최적해가 있다"까지다.
   - 우리 decoder는 permutation에 더해 그룹 단위 earliest 배치와 first-fit 배정을 쓴다. 모든 permutation을 돌려도 makespan 최적이 나온다는 보장은 없다.
     - 그룹이 no-wait로 한 덩어리로 움직인다.
     - 그룹 시작 순서와 자원별 처리 순서가 다를 수 있다.
     - first-fit은 다른 자원 선택을 놓칠 수 있다.
   - 정황 증거로 BK50에서 heuristic 최선은 952, CP-SAT는 931이다. 다만 탐색 부족과 섞여 있어 원인을 분리할 수 없다.
2. **"어떤 permutation으로도 닿지 못한다"는 증명되지 않았다.**
   - 이것은 regularity와 별개의 질문이다.
   - 늦춘 그룹은 다른 그룹을 건너뛰어 순서가 바뀐다(P1 Δ 중앙값 220분). 그 결과는 다른 permutation으로 decode해도 나올 수 있다.
   - 그런 경우라면 Retiming의 효과는 표현력 확장이 아니라 탐색 가속이다.
   - 따라서 소형 반례 실험이 필요하다. 논문 Table 1 예제나 BK15에서 그룹 6–7개를 뽑은 부분 instance에서, 모든 permutation decode 결과의 최소 OIDT와 CP-SAT 최소 OIDT를 같은 makespan 상한에서 비교하는 것이 당시 제안이었다. 현재 합성 2그룹에서는 CP-SAT 없이 하한을 달성한 (8,0)의 최적성과 decoder 두 permutation의 누락을 증명했다(PROGRESS 21절).
3. **"Retiming = timetabling 보정"은 ablation과 맞지 않는다.**
   - decoder는 `T_g`를 0부터 1분씩 올리며 찾으므로, 앞선 그룹들 사이 빈틈에 배치하는 것은 이미 한다.
   - 순서를 고정하고 시각만 옮기는 순수 timetabling(P1-fixed)은 Δ 중앙값 3분이고 이득이 없었다(HV p = 0.77).
   - 이득은 순서를 바꾸며 크게 늦추는 이동에서 나왔다.
   - "P1을 탐색 안에 넣으면 이득이 커진다"는 regularity로 설명되지 않는다. 탐색 효과다.

**보고서용 서술**
1. makespan은 regular이고 OIDT는 non-regular다. first-fit은 모든 배정 조합을 검사하지 않아 earliest-feasible 시작을 보장하지 않는다.
2. 당시 825건의 양수 Δ 관찰과 일반 보장을 구분한다. 늦추기는 makespan을 줄일 수 없지만, 실제 앞당기기 및 합성 makespan 개선이 확인되었다(PROGRESS 19절).
3. 한 가지 순서 재decode는 전 permutation 증명이 아니다. 12/8 합성 2그룹 반례에서는 두 permutation 검사 + 하한으로 (8,0)의 도달 불가와 Pareto 최적성을 별도 증명했다(PROGRESS 21절).

### 3.2 CP-SAT exact model: BK15는 최우선, BK50은 보고 방식을 바꾼다

**이미 있는 것** (`src/bakery/cpsat.py`, min makespan)
- 작업별 ST·CT, 대체 기계·직원 optional interval, NoOverlap, 직원 근무시간(M17–M18)
- WT(M6)와 no-wait(M9) 등식이 있어 그룹마다 실질 변수는 시작시각 하나다. 제안서의 관찰과 같다.
- co-baking 규칙(A4) 변형, checker 검증 경로(`a-decisions-cpsat.py`)

**새로 필요한 것: OIDT 목적식 (합집합 정의, A1)**
- 다른 그룹은 한 구획에서 겹칠 수 없다(M12). 그래서 구획 k의 가동시간 = Σ_g (그룹 g가 k에서 쓰는 구간들의 합집합 길이)다.
- 그룹 안 오븐 작업의 상대 시각은 고정이다. 따라서 그룹 g의 오븐 작업 구간 경계로 상대 시간축을 elementary segment로 나눈다. segment마다 "이 segment를 덮는 작업 중 하나라도 k에 배정됨"을 BoolVar로 두면 합집합 길이가 선형식이 된다. 시간 이산화는 필요 없다.
- OIDT_k = max(CT) − min(ST) − busy_k이고, 쓰이지 않은 구획은 0이다.
- 이 OIDT는 decoder의 `oidt_union`과 같은 값이어야 한다. 해마다 decoder식 재계산과 checker로 대조한다.

**BK15 exact front (ε-constraint)**
- makespan 상한 c = 471, 472, …에 대해 OIDT를 최소화한다. OIDT가 더 내려가지 않는 지점까지 간다(우리 PF* 기준 약 520).
- 결과는 제안서 범위의 "모델 M1–M19 + A1–A6 가정 하의 exact front"다. 논문 PF*(M2, 구획 10개)와는 정의가 달라 직접 비교하지 않는다. **우리 5종 PF*, B0, P1과 비교한다.**
- 각 점에 OPTIMAL 증명이 나오는지가 가장 큰 리스크다. 시간 제한에 걸리면 그 점은 "best + bound"로 보고한다.

**BK50 (보고 방식 변경)**
- 기존 600초 실행에서 makespan bound는 547, 해는 931이다(gap 41%). OIDT의 bound는 사실상 0이다.
- 따라서 "B0→최적 gap 중 P1이 몇 %를 메웠나" 식의 보고는 불가능하다.
- 대신 P1·B0 front 해를 hint로 넣고 시간 제한을 둔 polish를 한다. 이를 **"더 좋은 해가 존재한다(상한 개선)"**로만 보고한다.

**리스크 점검 목록** (모델과 decoder·checker 규칙 일치 여부)
- co-baking "any"(A4), first-fit은 decoder 규칙일 뿐 모델 제약이 아니라는 점
- UNLIMITED 기계(M13), 직원 근무시간, batch 전개(A5)
- B2 반영 후 BK50 데이터

### 3.3 k-group LNS: 선택 사항

- 사다리 구조는 설명력이 좋다: P1-fixed → P1 → k-group LNS → 전체 CP-SAT.
- 그러나 두 가지 이유로 우선순위를 낮춘다.
  - k ≥ 2의 CP-SAT repair는 새 방법이다. contribution의 중심이 Retiming(제안서 5·6절)에서 matheuristic으로 옮겨 간다.
  - 평가 안에서 쓰면 비용이 Retiming보다 훨씬 크다. 그러면 같은 실행시간 약점이 더 나빠진다. 최종 front 사후 polish로만 쓰면 B0 vs P1 비교와는 별개다.
- 그래서 사다리는 **보고서의 논의(discussion) 그림**으로 쓴다. 실험은 3.2의 BK50 polish를 "전체 그룹 k"의 한 점으로 두는 정도로 충분하다.

---

## 4. 권장 방향

**보고서의 이야기 구조**
1. 재현: 정성적 결론 재현 + 수치 근사 (2.1)
2. 동기: OIDT는 non-regular인데 decoder는 earliest-start다. 소형 반례로 불완전성을 보인다 (3.1)
3. 개선안: Retiming은 non-earliest 한 그룹 배치를 정확히 푸는 보정 단계다. 같은 평가 횟수에서 유의한 개선을 보이고, 비용은 한계로 명시한다 (2.2)
4. 기준점: BK15 exact front를 놓고 B0, P1, 5종 PF*가 최적에서 얼마나 떨어져 있는지 잰다 (3.2)

이 구조는 같은 실행시간 BK50 결과가 뒤집히지 않아도 성립한다. 그래서 이전 문서의 A안(checker 끄기)은 "보너스"로 둔다.

**일정 제안**

| 날짜 | 작업 | 비고 |
|---|---|---|
| 12/8 | (1) A안: 탐색 중 checker·불변조건 검사 끄기, 최종 front만 검사. (2) B2 반영 → BK50 전체 재실행 시작(백그라운드). (3) CP-SAT OIDT 목적식 구현 | (1)을 재실행 전에 해야 stage3를 두 번 돌리지 않는다 |
| 12/9 | CP-SAT를 checker·decoder OIDT와 대조. 소형 instance 반례(전수 permutation vs CP-SAT) | 반례가 framing의 근거 |
| 12/10 | BK15 ε-constraint exact front. P0(사후 Retiming) vs P1 HV 비교. P1을 5종 PF*·RHA 기준에 놓기 | P0·RHA 비교는 기존 결과로 수 분 |
| 12/11 | BK50 재실행 결과 반영(재현 실험 A, B0 vs P1 수치 갱신). 여유가 있으면 BK50 CP-SAT polish | |
| 12/12–14 | 보고서 | B5(가정 문안) 포함 |

---

## 5. 결정 사항과 팀 확인

- [x] (2026-12-07) 방향 A(탐색 중 checker·불변조건 검사 끄기, 최종 front만 검사)를 B2 재실행 전에 넣는다. 그 뒤 B2를 반영하고 재실행한다. 같은 실행시간 결과는 기존 보고값과 달라진다.
- [ ] 새 방향 채택 범위: 반례 + BK15 exact front(권장)까지 할지, k-group LNS까지 할지
- [ ] 기존 팀 확인 4건(TODO.md): 다중비교 보정 범위, 같은 실행시간 정의, Table 5에 없는 4종 설정, 재현 실험 A 보고 방식
