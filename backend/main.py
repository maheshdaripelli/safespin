from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pathlib import Path
from dotenv import load_dotenv
import json, os
from groq import Groq
from operations import snapshot, context
load_dotenv(Path(__file__).with_name('.env'))
app = FastAPI(title='SafeSpin24 Demo API')
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173','http://127.0.0.1:5173'], allow_methods=['GET','POST'], allow_headers=['*'])
@app.get('/api/dashboard')
def dashboard():
    return snapshot()
@app.get('/health')
def health():
    return {'status':'ok','mode':'synthetic','llm_configured':bool(os.getenv('GROQ_API_KEY') and os.getenv('GROQ_MODEL'))}
class Ask(BaseModel):
    question: str = Field(min_length=1,max_length=1000)
    store: int | None = None
@app.post('/api/assistant')
def assistant(req: Ask):
    data=dashboard()
    if req.store is not None:
        if not any(s['id']==req.store for s in data['stores']): raise HTTPException(400,'Unknown location')
        data={k:[x for x in v if x.get('store',x.get('id'))==req.store] for k,v in data.items()}
    key,model=os.getenv('GROQ_API_KEY'),os.getenv('GROQ_MODEL')
    if not key or not model:
        raise HTTPException(503,'Configure GROQ_API_KEY and GROQ_MODEL in backend/.env to enable live AI.')
    try:
        result=Groq(api_key=key,timeout=25,max_retries=0).chat.completions.create(model=model,messages=[{'role':'system','content':'You are FreeByrd, a read-only laundry operations assistant. Use only the synthetic records provided. Be concise, cite machine or incident IDs when relevant, distinguish recommendations from verified outcomes. Never claim to execute actions. If data is missing say so. All data is fictional. Records: '+json.dumps(data)},{'role':'user','content':req.question}],temperature=0.2,max_completion_tokens=700)
        return {'answer':result.choices[0].message.content or 'No text returned.','mode':'live LLM / synthetic data','model':model}
    except Exception:
        raise HTTPException(502,'AI provider unavailable. Check model access, API key and quota.')

from fastapi.responses import StreamingResponse
from typing import Literal
class Message(BaseModel):
    role: Literal['user','assistant']
    content: str = Field(max_length=12000)
class StreamAsk(Ask):
    history: list[Message] = Field(default_factory=list,max_length=20)
@app.post('/api/assistant/stream')
def assistant_stream(req: StreamAsk):
    data=dashboard()
    if req.store is not None:
        if not any(s['id']==req.store for s in data['stores']): raise HTTPException(400,'Unknown location')
        data={k:[x for x in v if x.get('store',x.get('id'))==req.store] for k,v in data.items()}
    key,model=os.getenv('GROQ_API_KEY'),os.getenv('GROQ_MODEL')
    if not key or not model: raise HTTPException(503,'Configure Groq in backend/.env')
    ctx=context(req.store,req.question)
    data=ctx['records']
    messages=[{'role':'system','content':'You are FreeByrd, a read-only laundry assistant. Use only fictional records below. Use clear Markdown, short paragraphs and compact tables. Count records carefully. Never claim to execute actions or see camera footage. Prior conversation is not authoritative. Records: '+json.dumps(data)+' Demo policies: '+json.dumps(ctx['knowledge'])}]+[m.model_dump() for m in req.history]+[{'role':'user','content':req.question}]
    def generate():
        stream=None
        try:
            stream=Groq(api_key=key,timeout=60,max_retries=0).chat.completions.create(model=model,messages=messages,stream=True,temperature=0.2,max_completion_tokens=1800)
            for chunk in stream:
                if chunk.choices:
                    token=chunk.choices[0].delta.content
                    if token: yield json.dumps({'delta':token})+'\n'
            yield json.dumps({'done':True})+'\n'
        except Exception:
            yield json.dumps({'error':'AI provider unavailable. Check credentials, model and quota.'})+'\n'
        finally:
            if stream is not None: stream.close()
    return StreamingResponse(generate(),media_type='application/x-ndjson',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})

from integrations import router
app.include_router(router)

# Local prototype accounts; dashboard authorization is not enforced yet.
import sqlite3, hashlib, secrets, hmac
class Account(BaseModel):
    email: str = Field(min_length=3,max_length=254)
    password: str = Field(min_length=8,max_length=128)
    name: str = Field(default='',max_length=100)
def accounts():
    db=sqlite3.connect(Path(__file__).with_name('accounts.sqlite3'))
    db.execute('CREATE TABLE IF NOT EXISTS users (email TEXT PRIMARY KEY, name TEXT, salt TEXT, digest TEXT)')
    return db
def digest(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()
@app.post('/api/auth/signup')
def signup(req:Account):
    if not req.name.strip() or '@' not in req.email: raise HTTPException(400,'Name and valid email required')
    salt=secrets.token_hex(16)
    try:
        with accounts() as db: db.execute('INSERT INTO users VALUES (?,?,?,?)',(req.email.strip().lower(),req.name.strip(),salt,digest(req.password,salt)))
    except sqlite3.IntegrityError: raise HTTPException(409,'Account already exists')
    return {'name':req.name.strip()}
@app.post('/api/auth/login')
def login(req:Account):
    with accounts() as db: row=db.execute('SELECT name,salt,digest FROM users WHERE email=?',(req.email.strip().lower(),)).fetchone()
    if not row or not hmac.compare_digest(row[2],digest(req.password,row[1])): raise HTTPException(401,'Invalid email or password')
    return {'name':row[0]}

@app.get('/api/public/stores')
def public_stores():
    data = snapshot()
    result = []
    for store in data['stores']:
        if store['status'] != 'Active':
            continue
        machines = [{k:m[k] for k in ('id','name','type','status','remaining')} for m in data['machines'] if m['store']==store['id']]
        result.append({'id':store['id'],'name':store['name'],'city':store['city'],'available':sum(m['status']=='Available' for m in machines),'running':sum(m['status']=='Running' for m in machines),'machines':machines})
    return {'stores':result,'source':'synthetic'}
