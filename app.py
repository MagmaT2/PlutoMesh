import language
import gc, json, time, threading, queue, webbrowser, logging, traceback
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from radio import *
from lora_phy.errors import LoRaPHYError
import paho.mqtt.client as paho

ROOT=V.parent
lock=threading.RLock()
state=dict(nodes={},messages=[],rx='Отключён',online=False,mqtt='Отключён',count=0,level=None)
seen={}
state.update(txBusy=False,txStatus='',txLog=[])
role_path=ROOT/'roles.json'
try:roles=json.loads(role_path.read_text())
except (ValueError,OSError):roles={}

def mark_tx(record,status):
    with lock:
        record['status']=status
        if state['txLog'] and state['txLog'][-1] is record:
            state['txStatus']=record['kind']+' · '+status
        for m in state['messages']:
            if m.get('txid')==record['id']:m['source']=status

def feedback(num,source,gateway=None):
    with lock:
        for record in reversed(state['txLog']):
            if record['id']==num:
                if record.get('publish'):
                    if source=='SDR':record['repeat']=True
                    elif gateway==state['me']:record['echo']=True
                    else:record['other']=True
                    update_publish(record)
                elif source=='MQTT':
                    mark_tx(record,'Замечено в MQTT')
                elif 'MQTT' not in record['status']:
                    mark_tx(record,'Повтор в эфире')
                break

def update_publish(record):
    with lock:
        parts=['Повтор в эфире' if record.get('repeat') else 'TX без подтверждения']
        parts.append('Своя публикация видна в MQTT' if record.get('echo') else record.get('result','MQTT ожидается'))
        if record.get('other'):parts.append('Другой шлюз MQTT')
        mark_tx(record,' · '.join(parts))

def uplink(raw,record):
    try:
        client=broker
        if not client or not client.is_connected():raise ValueError('нет подключения')
        dest,sender,num,flags,ch,_,_=struct.unpack('<IIIBBBB',raw[:16])
        if sender!=src or dest!=0xffffffff or ch!=channel('MediumFast') or num!=record['id']:
            raise ValueError('неверный пакет')
        env=mqtt.ServiceEnvelope(channel_id='MediumFast',gateway_id=state['me'])
        p=env.packet
        setattr(p,'from',src)
        p.id=num
        p.to=dest
        p.channel=ch
        p.hop_limit=flags&7
        p.hop_start=flags>>5
        p.encrypted=raw[16:]
        topic='msh/RU/EKB/2/e/MediumFast/'+state['me']
        result=client.publish(topic,env.SerializeToString(),qos=0,retain=False)
        if result.rc!=paho.MQTT_ERR_SUCCESS:raise IOError(paho.error_string(result.rc))
        record['result']='Отправлено в MQTT · нет эха'
    except Exception as exc:
        record['result']='Ошибка MQTT · '+str(exc)
    update_publish(record)

def prepare(a):
    op=a['op']
    name=a['name']
    if name not in groups:raise ValueError('Выберите радиоканал')
    gain=int(a['gain'])
    if not -80<=gain<=0:raise ValueError('Усиление вне диапазона')
    if op=='send':
        payload=a['text'].strip()
        if not payload or len(payload.encode())>200:raise ValueError('Проверьте длину текста')
        port,kind=1,'Текст'
    elif op=='announce':
        port,kind=4,'Нода'
        payload=mesh.User(id=state['me'],short_name=state['short'],long_name=state['profile']['long'],role=1).SerializeToString()
    else:
        lat,lon=float(a['lat']),float(a['lon'])
        if not (-90<=lat<=90 and -180<=lon<=180) or not lat or not lon or a.get('consent') is not True:
            raise ValueError('Укажите и подтвердите координаты')
        port,kind=3,'Позиция'
        payload=mesh.Position(latitude_i=round(lat*1e7),longitude_i=round(lon*1e7),altitude=state['profile']['alt'],time=int(time.time()),precision_bits=32).SerializeToString()
        # The bundled proto3 schema omits zero scalar values. Preserve explicit sea level.
        if state['profile']['alt']==0:payload+=bytes((24,0))
    num=secrets.randbits(32) or 1
    raw=pack(src,name,payload,port=port,mqtt_ok=a.get('ok') is True,num=num)
    publish=a.get('publish') is True
    if publish and (name!='MediumFast' or a.get('ok') is not True or state['mqtt']!='Приём'):
        raise ValueError('Для публикации выберите Екатеринбург, включите OK в MQTT и дождитесь подписки')
    record=dict(id=num,kind=kind,status='В очереди',publish=publish,ok=a.get('ok') is True)
    if port==3:record['alt']=state['profile']['alt']
    return raw,gain,record,name,payload if port==1 else None

def transmit(dev,job,halt):
    raw,gain,record,name,text=job
    try:
        buf=wave(raw)
        if halt.is_set():raise ValueError('Остановлено')
        dev.tx_hardwaregain_chan0=-80
        try:
            dev.tx_lo=F
            dev.tx_rf_bandwidth=450000
            dev.tx_hardwaregain_chan0=gain
            record['gain']=float(dev.tx_hardwaregain_chan0)
            send_block(dev,buf)
            time.sleep(len(buf)/RATE+.1)
        finally:dev.tx_hardwaregain_chan0=-80
        if record['publish']:uplink(raw,record)
        with lock:
            if record['kind']=='Позиция':
                data=mesh.Data.FromString(crypt(src,record['id'],raw[16:]))
                pos=mesh.Position.FromString(data.payload)
                state['nodes'][state['me']]=dict(state['profile'],lat=pos.latitude_i/1e7,lon=pos.longitude_i/1e7,
                    time=time.time(),pos=pos.time,alt=record.get('alt'),source='Моя нода · TX')
            if record['status']=='В очереди':mark_tx(record,'Буфер TX принят · доставка неизвестна')
            if text:
                message(state['me'],name,text,record['status'])
                state['messages'][-1]['txid']=record['id']
    except Exception as e:
        mark_tx(record,'Ошибка TX · '+str(e))
        traceback.print_exc()
    finally:state['txBusy']=False
out=queue.Queue(1)
stop=threading.Event()
worker=broker=None
groups=['MediumFast']
identity=ROOT/'node.txt'
if not identity.exists():
    identity.write_text(secrets.token_hex(4))
src=int(identity.read_text(),16)
state['me']=f'!{src:08x}'
state.update(short=state['me'][-4:].upper(),ruNodes={},ruMessages=[],national=False)
settings=ROOT/'settings.json'
def altitude(value):
    if value is not None and (type(value)!=int or not -500<=value<=100000):
        raise ValueError('Укажите целую высоту от -500 до 100000 м')
    return value

try: saved_alt=altitude(json.loads(settings.read_text())['alt'])
except (ValueError,OSError,KeyError,TypeError):saved_alt=None

state['profile']=dict(id=state['me'],short=state['short'],long='PlutoSDR Nano + PC',
                      hw='PlutoSDR Nano + PC',alt=saved_alt,role='CLIENT_MUTE',modem='MediumFast')
STANDARD={'LongFast','LongSlow','LongMod','LongModerate','VeryLongSlow','MediumFast','MediumSlow','ShortFast','ShortSlow','ShortTurbo','LongTurbo'}

def label(enum,n):
    try: return enum.Name(n)
    except ValueError: return str(n)

def message(id,name,text,source):
    state['messages'].append(dict(id=id,group=name,text=text,source=source,time=time.time()))
    del state['messages'][:-300]

def receive(sender,num,name,data,source,city=None):
    if sender==src:
        feedback(num,source)
        return
    if not sender or name not in (STANDARD if city else groups): return
    key=(bool(city),sender,num)
    id=f'!{sender:08x}'
    extra={}
    if data.portnum==1:
        text=data.payload.decode('utf8').strip()
        if not text:return
    elif data.portnum in (4,73,3):
        obj={4:mesh.User,73:mqtt.MapReport,3:mesh.Position}[data.portnum].FromString(data.payload)
        if data.portnum!=3:
            extra.update(short=obj.short_name,long=obj.long_name,role={11:'ROUTER_LATE',12:'CLIENT_BASE'}.get(obj.role,label(config_pb2.Config.DeviceConfig.Role,obj.role)),hw=label(mesh.HardwareModel,obj.hw_model))
        if data.portnum==73:
            extra.update(fw=obj.firmware_version,modem=label(config_pb2.Config.LoRaConfig.ModemPreset,obj.modem_preset))
        if data.portnum!=4 and obj.latitude_i and obj.longitude_i:
            lat,lon=obj.latitude_i/1e7,obj.longitude_i/1e7
            if abs(lat)<=90 and abs(lon)<=180:
                extra.update(lat=lat,lon=lon,alt=obj.altitude or None,pos=time.time())
    elif data.portnum==67:
        metrics=tel.Telemetry.FromString(data.payload)
        if metrics.HasField('device_metrics'):
            d=metrics.device_metrics
            for field,value in d.ListFields():
                if field.name in ('battery_level','voltage','channel_utilization','air_util_tx') and np.isfinite(value):
                    extra[field.name]=round(value,2)
    else:return
    with lock:
        if num and key in seen:return
        seen[key]=True
        if len(seen)>8000:seen.pop(next(iter(seen)))
        node=state['ruNodes' if city else 'nodes'].setdefault(id,dict(id=id))
        if 'role' in extra:
            if roles.get(id)!=extra['role']:
                roles[id]=extra['role']
                try:role_path.write_text(json.dumps(roles))
                except OSError:logging.warning('Cannot save roles')
            for collection in (state['nodes'],state['ruNodes']):
                if id in collection:collection[id]['role']=extra['role']
        elif id in roles:node['role']=roles[id]
        node.update(extra,time=time.time(),source=source,group=name)
        if city:
            node.update(city=city,modem=node.get('modem') or name)
            if data.portnum==1:
                state['ruMessages'].append(dict(id=id,text=text,source=f'{city} · {name}',time=time.time()))
                del state['ruMessages'][:-300]
            return
        if data.portnum==1:message(id,name,text,source)
        state['count']+=1

def from_air(raw):
    dest,sender,num,flags,ch,_,_=struct.unpack('<IIIBBBB',raw[:16])
    if dest!=0xffffffff:return
    for name in groups:
        if channel(name)==ch:
            receive(sender,num,name,mesh.Data.FromString(crypt(sender,num,raw[16:])),'SDR')

def on_message(client,userdata,item):
    try:
        env=mqtt.ServiceEnvelope.FromString(item.payload)
        p=env.packet
        sender=getattr(p,'from')
        if p.to not in (0,0xffffffff):return
        name=env.channel_id or item.topic.split('/')[-2]
        data=mesh.Data.FromString(crypt(sender,p.id,p.encrypted)) if p.encrypted else p.decoded
        if data.portnum==73:name='MediumFast'
        parts=item.topic.split('/')
        if parts[:2]!=['msh','RU'] or len(parts)<4:return
        city=parts[2] if parts[2]!='2' else 'RU'
        if sender==src:
            feedback(p.id,'MQTT',env.gateway_id)
            return
        if state['national']:
            receive(sender,p.id,name,data,'MQTT',city)
        if city=='EKB':
            receive(sender,p.id,name,data,'MQTT')
    except Exception:logging.debug('MQTT',exc_info=True)

def mqtt_switch(enable,national=False):
    global broker
    if broker:
        broker.disconnect()
        broker.loop_stop()
        broker=None
    state['mqtt']='Отключён'
    state['national']=enable and national
    if enable:
        def connected(c,u,f,code,props):
            if code.is_failure:state['mqtt']=str(code)
            else:
                c.subscribe('msh/RU/#' if national else 'msh/RU/EKB/#')
                state['mqtt']='Подписка…'
        broker=paho.Client(paho.CallbackAPIVersion.VERSION2)
        broker.username_pw_set('onemeshz','onecat')
        broker.on_connect=connected
        broker.on_connect_fail=lambda *_:state.update(mqtt='Нет связи · повтор…')
        broker.on_disconnect=lambda *_:state.update(mqtt='Связь потеряна')
        broker.on_subscribe=lambda c,u,i,codes,p:state.update(mqtt='Отказ' if any(r.is_failure for r in codes) else 'Приём')
        broker.on_message=on_message
        state['mqtt']='Подключение…'
        broker.connect_async('mqtt.onemesh.ru',1883)
        broker.loop_start()

def radio_loop(uri,stop):
    blocks=queue.Queue(20)
    def decode():
        tail=np.array([],np.complex64)
        while not stop.is_set():
            try: samples=blocks.get(timeout=.4)
            except queue.Empty:continue
            chunk=np.concatenate((tail,samples))
            tail=chunk[-1100000:]
            try:
                for raw in demod(chunk):
                    try:from_air(raw)
                    except Exception:logging.debug('frame',exc_info=True)
            except LoRaPHYError:pass
            except Exception as e:state['decoder']=str(e)
    try:
        state.update(rx='Подключение…',decoder='')
        dev=connect(uri)
        threading.Thread(target=decode,daemon=True).start()
        batch=[]
        while not stop.is_set():
            iq=dev.rx().astype(np.complex64)
            state.update(rx='Приём',online=True,level=round(20*np.log10(max(1,float(np.mean(abs(iq))))/2048)))
            batch.append(iq)
            if len(batch)>=4:
                try:blocks.put_nowait(np.concatenate(batch))
                except queue.Full:state['decoder']='Перегрузка декодера'
                batch=[]
            if not stop.is_set() and not out.empty():
                transmit(dev,out.get(),stop)
        state['rx']='Отключён'
    except Exception as e:
        traceback.print_exc()
        state['rx']='Ошибка · '+str(e)
    finally:
        state.update(online=False,level=None)
        stop.set()
        while not out.empty():mark_tx(out.get()[2],'Отменено')
        state['txBusy']=False
        
def command(a):
    global worker,groups,stop
    op=a['op']
    if op=='altitude':
        value=altitude(a['alt'])
        with lock:
            tmp=settings.with_suffix('.tmp')
            tmp.write_text(json.dumps({'alt':value}))
            tmp.replace(settings)
            state['profile']['alt']=value
    elif op=='mqtt':mqtt_switch(a['enable'],a.get('national',False))
    elif op=='group':
        name=a['name'].strip()
        if not name or name=='@RU' or len(name.encode())>11 or any(channel(g)==channel(name) for g in groups):
            raise ValueError('Нужно уникальное имя до 11 байт без совпадения хеша канала')
        groups=groups+[name]
    elif op=='start':
        if worker and worker.is_alive():raise ValueError('Приёмник уже работает')
        gc.collect()
        stop=threading.Event()
        worker=threading.Thread(target=radio_loop,args=(a['uri'],stop),daemon=True)
        worker.start()
    elif op=='stop':stop.set()
    elif op in ('send','announce','position'):
        with lock:
            if not state['online'] or stop.is_set():raise ValueError('Сначала подключите PlutoSDR')
            if state['txBusy']:raise ValueError('Передатчик занят')
            job=prepare(a)
            state['txLog'].append(job[2])
            del state['txLog'][:-12]
            mark_tx(job[2],'В очереди')
            state['txBusy']=True
            out.put_nowait(job)
    else:raise ValueError('Неизвестная команда')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,data,kind='application/json',code=200):
        self.send_response(code)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.headers.get('Host')!=host:return self.send_error(403)
        self.path,_,query=self.path.partition('?')
        english=query=='lang=en'
        if self.path=='/state':
            with lock:
                data=dict(state,groups=groups)
                self.reply(json.dumps(language.english_state(data) if english else data).encode())
        elif self.path in ('/','/leaflet.js','/leaflet.css'):
            file='index.html' if self.path=='/' else self.path[1:]
            body=(ROOT/file).read_bytes()
            if english and file=='index.html':body=language.template(body.decode()).encode()
            self.reply(body,'text/'+('javascript' if file.endswith('js') else file.split('.')[-1]))
        else:self.send_error(404)
    def do_POST(self):
        self.path,_,query=self.path.partition('?')
        if self.headers.get('Origin')!='http://'+host or self.headers.get('Host')!=host or self.path!='/cmd':return self.send_error(403)
        try:
            command(json.loads(self.rfile.read(min(4096,int(self.headers['Content-Length'])))))
            self.reply(b'{}')
        except Exception as e:self.reply(json.dumps(language.translate(str(e)) if query=='lang=en' else str(e)).encode(),code=400)

class LocalServer(ThreadingHTTPServer):
    allow_reuse_address=False
    allow_reuse_port=False

if __name__=='__main__':
    logging.getLogger('lora_phy').setLevel(logging.ERROR)
    host='127.0.0.1:8765'
    try:
        server=LocalServer(('127.0.0.1',8765),Handler)
    except OSError as exc:
        if getattr(exc,'winerror',None) not in (10048,10013) or '--headless' in sys.argv:raise
        import urllib.request
        with urllib.request.urlopen('http://'+host+'/state',timeout=2) as res:
            if 'MediumFast' not in json.load(res)['groups']:raise
        webbrowser.open('http://'+host)
        sys.exit()
    print('http://'+host,flush=True)
    if '--usb' in sys.argv:command(dict(op='start',uri='usb:'))
    if '--mqtt' in sys.argv:mqtt_switch(True,'--national' in sys.argv)
    if '--headless' not in sys.argv:webbrowser.open('http://'+host)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        stop.set()
        if worker:worker.join(3)
        if broker:mqtt_switch(False)
        server.server_close()
