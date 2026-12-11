import os, json, time, secrets
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
router=APIRouter(prefix='/api/integrations')

def guard(token):
    expected=os.getenv('INTEGRATION_TOKEN','')
    if not expected or not secrets.compare_digest(token or '',expected):
        raise HTTPException(401,'Enter the local integration access token')

def request_json(url, headers, body=None):
    if urlparse(url).scheme!='https': raise HTTPException(503,'HTTPS endpoint required')
    try:
        with urlopen(Request(url,headers=headers,data=None if body is None else json.dumps(body).encode()),timeout=15) as r:
            d=json.load(r)
        if isinstance(d,dict) and d.get('error'): raise ValueError()
        return d
    except Exception: raise HTTPException(502,'Provider request failed; check access and configuration')

def rhombus(path,body):
    key=os.getenv('RHOMBUS_API_KEY')
    if not key: raise HTTPException(503,'Rhombus API key not configured')
    host='https://api2.eu.rhombussystems.com' if os.getenv('RHOMBUS_REGION')=='EU' else 'https://api2.rhombussystems.com'
    return request_json(host+'/api/camera/'+path,{'x-auth-scheme':'api-token','x-auth-apikey':key,'Content-Type':'application/json'},body)

def cameras():
    allowed=set(os.getenv('RHOMBUS_CAMERA_IDS','').split(','))-{''}
    if not allowed: raise HTTPException(503,'Configure authorized camera UUID allowlist')
    return [{k:c.get(k) for k in ('uuid','name','connectionStatus','locationUuid')} for c in rhombus('getMinimalCameraStateList',{}).get('cameraStates',[]) if c.get('uuid') in allowed]

@router.get('/cameras')
def list_cameras(x_integration_token:str=Header(default='')):
    guard(x_integration_token); return cameras()

class Camera(BaseModel):
    uuid:str

@router.post('/camera-stream')
def stream(req:Camera,x_integration_token:str=Header(default='')):
    guard(x_integration_token)
    if req.uuid not in {c['uuid'] for c in cameras()}: raise HTTPException(403,'Camera not authorized')
    if os.getenv('RHOMBUS_ALLOW_SHARED_STREAMS')!='true': raise HTTPException(403,'Shared playback not enabled by administrator')
    d=rhombus('createSharedLiveVideoStream',{'cameraUuid':req.uuid,'expirationTimeSecs':int(time.time())+300,'includeAudio':False,'vodEnabled':False})
    url=d.get('sharedLiveVideoStreamUrl','')
    if urlparse(url).scheme!='https': raise HTTPException(502,'No valid playback URL returned')
    return {'url':url,'expires_in':300}

@router.get('/machines')
def machines(x_integration_token:str=Header(default='')):
    guard(x_integration_token)
    url=os.getenv('MACHINE_GATEWAY_URL'); key=os.getenv('MACHINE_GATEWAY_TOKEN')
    if not url or not key: raise HTTPException(503,'Authorized machine gateway not configured')
    d=request_json(url,{'Authorization':'Bearer '+key,'Accept':'application/json'})
    if not isinstance(d,dict) or not isinstance(d.get('machines'),list): raise HTTPException(502,'Invalid gateway contract')
    fields=('id','name','store','type','status','remaining','cycles','observed_at')
    if any(not isinstance(m,dict) or not all(k in m for k in fields) for m in d['machines']): raise HTTPException(502,'Incomplete telemetry')
    return [{k:m[k] for k in fields} for m in d['machines']]
