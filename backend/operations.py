import json, os, time
from pathlib import Path
from threading import Lock
from copy import deepcopy
SEED=Path(__file__).resolve().parents[1]/'frontend'/'data.json'
lock=Lock()
started=time.monotonic()

def snapshot():
    data=json.loads(SEED.read_text())
    tick=int((time.monotonic()-started)/10)
    for m in data['machines']:
        if m['status'] in ('Running','Available'):
            duration=m['duration']
            offset=int(m['id'].split('-')[1])*3
            phase=(tick+offset)%(duration+9)
            m['status']='Running' if phase<duration else 'Available'
            m['remaining']=duration-phase if phase<duration else 0
            m['cycles']+=(tick+offset+9)//(duration+9)-(offset+9)//(duration+9)
        else: m['remaining']=0
    return data

POLICIES=[('refund','Demo policy: refund requests require owner approval and verified payment/cycle mismatch. No real refunds are executed.'),('maintenance','Demo policy: offline or maintenance machines require technician review; never remotely restart equipment.'),('camera','Demo policy: camera events are synthetic; no live video or identity recognition is available.'),('onboarding','Demo policy: activation requires verified integrations and explicit owner authorization.')]

def context(store,question):
    from langgraph.graph import StateGraph, START, END
    from typing import TypedDict
    class State(TypedDict):
        store: int | None
        question: str
        records: dict
        knowledge: list[str]
    def records(s):
        d=snapshot(); sid=s['store']
        if sid is not None: d={k:[x for x in v if x.get('store',x.get('id'))==sid] for k,v in d.items()}
        return {'records':d}
    def knowledge(s):
        q=s['question'].lower()
        matches=[v for k,v in POLICIES if k in q]
        return {'knowledge':matches or [v for _,v in POLICIES]}
    g=StateGraph(State);g.add_node('records',records);g.add_node('knowledge',knowledge);g.add_edge(START,'records');g.add_edge('records','knowledge');g.add_edge('knowledge',END)
    return g.compile().invoke({'store':store,'question':question})
