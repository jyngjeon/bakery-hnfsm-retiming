# 베이커리 HNFSM 스케줄링 재현 및 Group-Based Event-Point Retiming

- **과목**: IIE4124 최적화이론및응용 (팀 13: 김성우, 전제영, 한준희)
- **기준 논문**: Babor, M., Paquet-Durand, O., Kohlus, R., & Hitzmann, B. (2023). *Modeling and optimization of bakery production scheduling to minimize makespan and oven idle time*. Scientific Reports, 13, 235.

## 개요

베이커리 hybrid no-wait flow shop 스케줄링(HNFSM)의 bi-objective 최소화 문제(makespan, OIDT)를 재현하고, HNFSM decoder 출력에 **Group-Based Event-Point Retiming**을 결합한 개선안(P1, P0)을 구현·검증한 코드 저장소입니다.

- **대상 인스턴스**: Mendeley 공개 데이터 `BK15` (16그룹, 21제품, 164작업, 오븐 4구획), `BK50` (62그룹, 77제품, 679작업, 오븐 9구획)
- **평가 구조**: 연속 벡터 → SPV rule → 그룹 순서 → HNFSM decoder (→ Retiming) → `(makespan, OIDT)`
- **재현 알고리즘**: NSGA-II, SPEA2, GDE3, OMOPSO, SMPSO (jMetalPy 1.9.0, 논문 Table 5 설정)

## 디렉토리 구조

```text
submission/
├── pyproject.toml          # Python 3.12 패키지 및 의존성 정의
├── uv.lock                 # 재현 가능한 패키지 버전 잠금 파일
├── data/
│   ├── raw/                # Mendeley 공개 원본 Excel (BK15, BK50)
│   └── processed/          # preprocess-data.py 정제 산출물 (JSON, XLSX)
├── src/bakery/             # 핵심 라이브러리 패키지
│   ├── paths.py            # 저장소 루트 기준 경로 관리
│   ├── preprocess.py       # BK15·BK50 데이터 정제 및 batch 독립 그룹 전개
│   ├── decoder.py          # SPV rule, HNFSM decoder, OIDT(합집합/M2) 계산
│   ├── checker.py          # 제약조건(M5–M19) 독립 검증기
│   ├── problem.py          # jMetalPy bi-objective 문제 정의 (B0 / P1)
│   ├── algorithms.py       # 5종 MOEA (NSGA-II, SPEA2, GDE3, OMOPSO, SMPSO)
│   ├── nsga2.py            # 동일 평가/동일 시간 예산 지원 NSGA-II
│   ├── retiming.py         # Group-Based Event-Point Retiming
│   ├── retiming_audit.py   # 독립 전수탐색 oracle (ExhaustiveOracle)
│   ├── metrics.py          # PDS, MSF, DPF, HV, RHA 및 nondominated 유틸
│   ├── bounds.py           # 해석적 makespan 하한 계산
│   ├── cpsat.py            # OR-Tools CP-SAT makespan 최소화 모델
│   ├── variants.py         # 모델링 규칙 대안(A1–A5) 생성
│   ├── gantt.py            # 자원별 Gantt 차트 및 oven idle 시각화
│   ├── paper_ref.py        # 원논문 Table 4·그림 판독 기준값
│   └── io.py               # JSON/CSV 결과 저장 및 로드
├── experiments/            # 실험 및 분석 실행 스크립트 (13개)
├── tests/                  # pytest 회귀·정확성·전수탐색 테스트 (103개)
└── results/                # 각 실험의 사전 계산된 요약 결과 (JSON, CSV, PNG)
```

## 환경 설정 및 테스트

Python 3.12와 [`uv`](https://docs.astral.sh/uv/)를 사용합니다. 모든 실험은 `experiments/`의 `.py` 스크립트로 실행합니다.

```bash
uv sync
uv run pytest
```

## 실험 스크립트 구성

사전 계산된 요약 결과가 `results/`에 포함되어 있으므로, 분석 스크립트(`stage2-reproduction-a.py`, `stage2-gantt-audit.py`, `stage3-granular.py`, `stage3-counterexamples.py`, `stage3-reachability.py`)는 긴 MOEA 재실행 없이 바로 실행할 수 있습니다.

| 단계 | 스크립트 | 내용 | 출력 경로 |
|---|---|---|---|
| 0. 전처리 | `uv run python experiments/preprocess-data.py` | BK15·BK50 원본 정제 및 batch 독립 그룹 전개 | `data/processed/` |
| 1. 기준선·모델링 결정 | `uv run python experiments/stage1-baseline.py` | 원래 순서 기준선 평가 | `results/stage1-baseline/` |
| | `uv run python experiments/a-decisions-cpsat.py BK15` (`BK50`) | CP-SAT makespan 최소화 및 co-baking·batch 대안 검증 | `results/a-decisions-cpsat/` |
| | `uv run python experiments/a-decisions-nsga2.py BK15` (`BK50`) | OIDT 정의(M2 vs 합집합), 자원 tie-break, co-baking 비교 | `results/a-decisions-nsga2/` |
| 2. 원논문 재현 | `uv run python experiments/stage2-nsga2.py` | NSGA-II 10 seed 실행 (50/100/200/300 세대) | `results/stage2-nsga2/` |
| | `uv run python experiments/stage2-algorithms.py` | SPEA2, GDE3, OMOPSO, SMPSO 10 seed 실행 | `results/stage2-algorithms/` |
| | `uv run python experiments/stage2-reproduction-a.py` | PF\*, Table 4(PDS·MSF·DPF·RHA), Kruskal–Wallis+Holm, PCA+GMM | `results/stage2-reproduction-a/` |
| | `uv run python experiments/stage2-r0-baseline.py` | Random search(R0) 비교 및 해석적 makespan 하한 검증 | `results/stage2-r0-baseline/` |
| | `uv run python experiments/stage2-gantt-audit.py` | 논문 Table 1 예제, BK15 E1 Gantt, BK50 9 vs 10 오븐 구획 감사 | `results/stage2-gantt-audit/` |
| 3. Retiming 개선 | `uv run python experiments/stage3-b0-p1.py` | B0 vs P1(동일 평가·동일 시간 예산) 및 Ablation 실험 | `results/stage3-b0-p1/` |
| | `uv run python experiments/stage3-granular.py` | 이동·오븐 구획·makespan 상한·P0 비교·효과크기·5종 대비 분석 | `results/stage3-granular/` |
| | `uv run python experiments/stage3-counterexamples.py` | First-fit 한계 합성 반례 `(9,0)→(8,0)` 및 BK50 앞당김 사례 | `results/stage3-counterexamples/` |
| | `uv run python experiments/stage3-reachability.py` | 실데이터 이동 해 237건 re-decoding 도달성 검증 | `results/stage3-reachability/` |

## 주요 실험 결과 요약

### 1. 구현 검증 및 원논문 재현 (Stage 1–2)

- **독립 검증**: 모든 최종 front 해는 독립 checker(`bakery.checker.verify_schedule`) 위반 0건, 논문 Table 1 예제 `(makespan=244, OIDT=53)` 재현, 해석적 makespan 하한(`BK15 415`, `BK50 680`) 준수.
- **CP-SAT 최적해**: `BK15` 최소 makespan `471` OPTIMAL 확인.
- **5종 MOEA 비교 (R2, 10 seed, 300세대 = 15,000회 평가)**:
  - `BK15`: PF\* 범위 makespan `471`, 최소 OIDT `56` (makespan `520`). 알고리즘 간 RHA 유의차 없음 (Kruskal–Wallis `p = 0.21`).
  - `BK50`: PF\* 범위 makespan `962`, 최소 OIDT `1,095`. Kruskal–Wallis `p = 0.0001`로 유의하며 NSGA-II·SPEA2가 GDE3·OMOPSO·SMPSO보다 유의 우수 (Holm `p ≤ 0.028`, NSGA-II vs SPEA2 `p = 1.0`).
- **Random Search 기준선 (R0)**: 동일 평가 예산에서 NSGA-II가 random search보다 평균 RHA 유의 우수 (`BK15` 95.4% vs 93.1% `p = 0.037`, `BK50` 85.7% vs 56.1% `p = 0.002`).

### 2. Group-Based Event-Point Retiming (Stage 3, B0 vs P1 / P0)

10 seed 평균 기준, `[0, 1]` 정규화 HV (`RV = (1.1, 1.1)`), 짝지은 Wilcoxon signed-rank 검정 + 인스턴스별 Holm 보정:

| 인스턴스 | 방법 / 예산 | 평가 횟수 | 시간(초) | HV | Holm p (승/패/동률) | 최소 OIDT | 최소 makespan |
|---|---|---:|---:|---:|---|---:|---:|
| BK15 | B0 (기존) | 15,000 | 19.7 | 0.766 | — | 92.5 | 472.2 |
| BK15 | P1 (동일 평가) | 15,000 | 48.2 | **0.938** | **0.0117** (9/1/0) | 73.6 | 474.2 |
| BK15 | P1 (동일 시간) | 6,140 | 19.7 | **0.919** | **0.0117** (9/1/0) | 75.0 | 474.2 |
| BK50 | B0 (기존) | 15,000 | 227.1 | 0.818 | — | 1,331.0 | 990.6 |
| BK50 | P1 (동일 평가) | 15,000 | 291.6 | 0.859 | 0.75 (8/2/0) | 1,232.1 | 994.3 |
| BK50 | P1 (동일 시간) | 11,660 | 227.5 | 0.831 | 0.75 (7/3/0) | 1,267.9 | 998.6 |

- **사후 적용 (P0)**: B0 최종 front에만 Retiming을 1회 적용 시 추가 시간 `0.055초`(BK15)·`0.527초`(BK50)로 10/10 seed 모두 HV 개선 (`BK15 +0.070`, `BK50 +0.015`).
- **Ablation (`BK15`, 15,000회 평가)**: 경계 그룹 선별은 전체 그룹 탐색과 동일 HV(`0.938`)를 유지하며 실행시간 11% 단축 (`53.9s → 48.2s`). 자원 처리 순서를 고정하면 HV 이득이 `+0.172 → +0.033`으로 감소.
- **기존 5종 MOEA 대비 투영 (Stage 2 R2 PF\* 기준)**: 동일 평가 P1의 평균 RHA 최고 (`BK15 93.1%`, `BK50 86.8%`), 통합 PF\* 신규 기여 `BK15 3/4`, `BK50 8/12`.
- **표현력 및 정확성 검증**: 합성 2-그룹 반례에서 first-fit decoder가 도달하지 못하는 Pareto 최적점 `(8, 0)` 도달 확인; 실데이터 이동 해 237건 re-decoding 시 같거나 더 좋은 해 0건; `tests/test_retiming.py`의 `ExhaustiveOracle`로 정수 시각 전수탐색과 불일치 0건 검증.
