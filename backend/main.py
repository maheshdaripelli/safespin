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
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173','http://127.0.0.1:5173']+[v.strip().rstrip('/') for v in os.getenv('CORS_ORIGINS','').split(',') if v.strip()], allow_methods=['GET','POST'], allow_headers=['*'])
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
    db_path=Path(os.getenv('SQLITE_PATH',str(Path(__file__).with_name('accounts.sqlite3'))))
    db_path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(db_path,timeout=15)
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

# Customer support prototype: separate from owner assistant, no payment execution.
class SupportRequest(BaseModel):
    store: int
    machine: str = Field(default='',max_length=80)
    category: Literal['Machine problem','Payment problem','Refund request','Other assistance']
    description: str = Field(min_length=5,max_length=1500)
    payment_reference: str = Field(default='',max_length=100)

def support_db():
    db=accounts()
    db.execute('CREATE TABLE IF NOT EXISTS support_requests (reference TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    return db

@app.post('/api/public/support')
def create_support(req:SupportRequest):
    data=snapshot()
    if not any(s['id']==req.store and s['status']=='Active' for s in data['stores']):
        raise HTTPException(400,'Unknown store')
    if req.machine and not any(m['id']==req.machine and m['store']==req.store for m in data['machines']):
        raise HTTPException(400,'Unknown machine for this store')
    reference=secrets.token_urlsafe(24)
    record={'reference':reference,'store':req.store,'machine':req.machine,'category':req.category,'status':'Request submitted','update':'Your request has been received. Keep your reference to check its status.'}
    with support_db() as db:
        db.execute('INSERT INTO support_requests VALUES (?,?)',(reference,json.dumps({**record,'description':req.description,'payment_reference':req.payment_reference})))
    return record

@app.get('/api/public/support/{reference}')
def track_support(reference:str):
    with support_db() as db:
        row=db.execute('SELECT payload FROM support_requests WHERE reference=?',(reference,)).fetchone()
    if not row: raise HTTPException(404,'Request not found')
    record=json.loads(row[0])
    if record['status']=='Awaiting human review':
        record.update(status='Request submitted',update='Your request has been received. Keep your reference to check its status.')
    return {k:record[k] for k in ('reference','store','machine','category','status','update')}

class CustomerQuestion(BaseModel):
    question: str = Field(min_length=1,max_length=1000)

@app.post('/api/public/assistant')
def customer_assistant(req:CustomerQuestion):
    key,model=os.getenv('GROQ_API_KEY'),os.getenv('GROQ_MODEL')
    if not key or not model: raise HTTPException(503,'Customer assistant is unavailable. Use Report an issue.')
    try:
        result=Groq(api_key=key,timeout=25,max_retries=0).chat.completions.create(model=model,messages=[{'role':'system','content':'You are the SafeSpin24 Customer Support Assistant. Help customers identify machine or payment issues and direct them to Report an issue to submit a request, or My requests to track it. Ask for store, machine identifier and issue details, never card details or passwords. Do not claim to access payments, execute refunds, contact staff or resolve issues. Do not provide equipment repair instructions. For immediate hazards advise moving away and contacting local emergency services if needed. No approved refund policy is configured; do not promise refunds. You have no access to owner records. Keep replies brief.'},{'role':'user','content':req.question}],temperature=0.2,max_completion_tokens=400)
        return {'answer':result.choices[0].message.content or 'Please use Report an issue.'}
    except Exception:
        raise HTTPException(502,'Customer assistant unavailable. Use Report an issue.')

@app.get('/api/reports/operations')
def operations_report(store: str = 'all', type: str = 'All', status: str = 'All', search: str = ''):
    from io import BytesIO
    from datetime import datetime, timezone
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    data=snapshot()
    names={str(s['id']):s['name'] for s in data['stores']}
    if store!='all' and store not in names: raise HTTPException(404,'Store not found')
    machines=[m for m in data['machines'] if (store=='all' or str(m['store'])==store) and (type=='All' or m['type']==type) and (status=='All' or m['status']==status) and search.lower() in (str(m['id'])+' '+m['name']+' '+names.get(str(m['store']),'')).lower()]
    if not machines: raise HTTPException(404,'No report records available')
    out=BytesIO()
    doc=SimpleDocTemplate(out,pagesize=landscape(A4),leftMargin=36,rightMargin=36,topMargin=36,bottomMargin=40,title='SafeSpin24 Operations Report')
    styles=getSampleStyleSheet()
    navy=colors.HexColor('#17234B'); blue=colors.HexColor('#244BCE')
    cell=ParagraphStyle('Cell',fontName='Helvetica',fontSize=9,leading=12,textColor=navy)
    header=ParagraphStyle('Header',parent=cell,fontName='Helvetica-Bold',textColor=colors.white)
    def p(v,style=cell): return Paragraph(escape(str(v)),style)
    rows=[[p(v,header) for v in ['Machine ID','Machine','Store','Type','Status','Cycles today','Remaining (min)']]]
    for m in machines:
        rows.append([p(v) for v in [m['id'],m['name'],names.get(str(m['store']),''),m['type'],m['status'],m['cycles'],m['remaining'] if m['status']=='Running' else 0]])
    table=Table(rows,colWidths=[78,112,130,85,105,100,110],repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),blue),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#EEF1FF')]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9),('LINEBELOW',(0,0),(-1,0),1,blue)]))
    stamp=datetime.now(timezone.utc).strftime('%d %b %Y, %H:%M UTC')
    story=[Paragraph('SAFESPIN24 | BYRDVIEW',styles['Heading3']),Paragraph('Store operations report',styles['Title']),p('Store: '+names.get(store,'All stores')),p('Generated: '+stamp),p('Machine records: '+str(len(machines))),p('Filters: '+type+' | '+status+' | Search: '+(search or 'None')),Spacer(1,12),table,Spacer(1,12),p('Data source: simulated operational snapshot. Not verified historical data.')]
    def footer(canvas,doc):
        canvas.setFont('Helvetica',9); canvas.setFillColor(navy)
        canvas.drawString(36,22,'SafeSpin24 | Operations report')
        canvas.drawRightString(landscape(A4)[0]-36,22,'Page '+str(doc.page))
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    out.seek(0)
    return StreamingResponse(out,media_type='application/pdf',headers={'Content-Disposition':'attachment; filename="safespin-operations.pdf"'})
