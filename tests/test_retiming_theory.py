"""Regression evidence for the scope of the regular-measure argument."""
from itertools import permutations
import json
import runpy

from bakery.checker import verify_schedule
from bakery.decoder import INFEASIBLE, hnfsm_decode, load_hnfsm_instance
from bakery.paths import REPO_ROOT
from bakery.retiming import PreparedRetimingInstance


def test_first_fit_counterexample_left_shift_and_all_permutations():
    path=REPO_ROOT/'tests/data/retiming-first-fit-counterexample.json'
    inst=load_hnfsm_instance(path)
    ms,oi,df=hnfsm_decode(inst,[1,2],return_schedule=True)
    assert (ms,oi)==(9,0)
    assert verify_schedule(path,df,ms,oi)['is_valid']
    result=PreparedRetimingInstance(path).retime(df)
    assert (result.makespan,result.oidt,result.delta,result.moved_group)==(8,0,-1,2)
    assert result.checker['is_valid'] and result.invariants['is_valid']
    assert verify_schedule(path,result.schedule,8,0)['is_valid']
    obtained=[]
    for order in permutations([1,2]):
        a,b,s=hnfsm_decode(inst,order,return_schedule=True)
        if a<INFEASIBLE:
            assert verify_schedule(path,s,a,b)['is_valid']
            obtained.append((a,b))
    assert obtained==[(9,0)]
    assert (8,0) not in obtained
    # Separate optimality proof: valid (8,0) attains both global lower bounds.
    assert inst['group_span'][2] == 8
    diagnostic = runpy.run_path(str(REPO_ROOT/'experiments/stage3-counterexamples.py'))['first_fit_attempt']
    attempt = diagnostic(inst, df, [1,2], 2, 0)
    assert not attempt['success'] and attempt['failed_key'] == [2,2,1]
    assert attempt['trace'][0]['selected'] == ['k',1]


def test_actual_bk50_snapshot_can_shift_left_with_fixed_assignments():
    fixture=json.loads((REPO_ROOT/'tests/data/retiming-bk50-left-shift-order.json').read_text())
    path=REPO_ROOT/'data/processed/bk50-clean.json'
    prep=PreparedRetimingInstance(path);inst=prep.instance;order=fixture['order']
    ms,oi,baseline=hnfsm_decode(inst,order,return_schedule=True)
    assert (ms,oi)==(1088,1630)
    result=prep.retime(baseline)
    assert (result.makespan,result.oidt,result.moved_group,result.delta)==(1088,1625,10,-5)
    assert result.old_tg==862 and result.new_tg==857
    assert verify_schedule(path,result.schedule,1088,1625)['is_valid']
    assert result.invariants['is_valid']
    diagnostic = runpy.run_path(str(REPO_ROOT/'experiments/stage3-counterexamples.py'))['first_fit_attempt']
    attempt = diagnostic(inst, baseline, order, 10, 857)
    assert not attempt['success'] and attempt['failed_key'] == [10,4,3]
    by_key = {tuple(r['key']): r for r in attempt['trace']}
    assert by_key[(10,2,3)]['selected'] == ['l',6]
    assert by_key[(10,3,3)]['selected'] == ['l',7]
