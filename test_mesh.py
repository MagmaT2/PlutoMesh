import unittest
import app as a
from radio import *

class TestMesh(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        import tempfile
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(a,'role_path',Path(folder.name)/'roles.json'))
        self.enterContext(patch.object(a,'roles',{}))
        a.state.update(nodes={},messages=[],count=0)
        self.enterContext(patch.object(a,'settings',Path(folder.name)/'settings.json'))
        self.enterContext(patch.dict(a.state['profile'],alt=123))
        a.seen.clear()

    def test_altitude(self):
        for value in (0,-12,504,None):
            a.command(dict(op='altitude',alt=value))
            self.assertEqual(a.json.loads(a.settings.read_text())['alt'],value)
            raw,_,record,_,_=a.prepare(dict(op='position',name='MediumFast',gain=-40,lat=55,lon=60,consent=True))
            data=mesh.Data.FromString(crypt(a.src,record['id'],raw[16:]))
            self.assertEqual(mesh.Position.FromString(data.payload).altitude,value or 0)
            if value==0:self.assertTrue(data.payload.endswith(bytes((24,0))))
        for bad in (True,1.3,100001,-501):
            with self.assertRaises(ValueError):a.command(dict(op='altitude',alt=bad))

    def test_wave(self):
        for offset in (-2500,-500,0,500,2500):
            body=pack(123,'MediumFast','Екатеринбург')
            iq=wave(body)
            iq*=np.exp(2j*np.pi*offset*np.arange(len(iq))/RATE)
            self.assertEqual(list(demod(iq)),[body])
            a.from_air(body)
            a.from_air(body)
        self.assertEqual(len(a.state['messages']),5)
        self.assertEqual(a.state['messages'][0]['text'],'Екатеринбург')

    def test_mqtt(self):
        env=mqtt.ServiceEnvelope(channel_id='MediumFast')
        p=env.packet
        setattr(p,'from',123)
        p.to=0xffffffff
        p.id=100
        p.encrypted=crypt(123,100,mesh.Data(portnum=1,payload=b'hello').SerializeToString())
        a.on_message(None,None,types.SimpleNamespace(topic='msh/RU/EKB/2/e/MediumFast/!abc',payload=env.SerializeToString()))
        self.assertEqual(a.state['messages'][0]['text'],'hello')
        node=mqtt.MapReport(short_name='AB',role=2,latitude_i=568000000,longitude_i=606000000)
        a.receive(123,101,'MediumFast',mesh.Data(portnum=73,payload=node.SerializeToString()),'MQTT')
        self.assertEqual(a.state['nodes']['!0000007b']['role'],'ROUTER')
        self.assertEqual(a.state['nodes']['!0000007b']['lat'],56.8)

    def test_russia(self):
        a.state.update(national=True,ruNodes={},ruMessages=[])
        self.addCleanup(a.state.update,national=False)
        env=mqtt.ServiceEnvelope(channel_id='LongFast')
        setattr(env.packet,'from',321)
        env.packet.to=0xffffffff
        env.packet.id=12
        env.packet.decoded.CopyFrom(mesh.Data(portnum=1,payload=b'hello'))
        item=types.SimpleNamespace(topic='msh/RU/MSK/2/e/LongFast/!abc',payload=env.SerializeToString())
        a.on_message(None,None,item)
        a.on_message(None,None,item)
        self.assertEqual(len(a.state['ruMessages']),1)
        self.assertEqual(a.state['ruMessages'][0]['source'],'MSK · LongFast')
        self.assertFalse(a.state['messages'])
        self.assertFalse(a.state['nodes'])
        self.assertEqual(a.state['short'],a.state['me'][-4:].upper())

    def test_metrics(self):
        d=tel.Telemetry()
        d.device_metrics.battery_level=40
        a.receive(1,2,'MediumFast',mesh.Data(portnum=67,payload=d.SerializeToString()),'SDR')
        self.assertEqual(a.state['nodes']['!00000001']['battery_level'],40)

    def test_tx_packets(self):
        for op,port in [('send',1),('announce',4),('position',3)]:
            raw,_,record,_,_=a.prepare(dict(op=op,text='Привет',gain=-40,name='MediumFast',ok=True,
                lat=55,lon=60,consent=True))
            self.assertEqual(list(demod(wave(raw))),[raw])
            body=crypt(a.src,record['id'],raw[16:])
            self.assertTrue(body.endswith(bytes((72,1))))
            self.assertEqual(mesh.Data.FromString(body).portnum,port)
            payload=mesh.Data.FromString(body).payload
            if port==4:
                user=mesh.User.FromString(payload)
                self.assertEqual(user.long_name,'PlutoSDR Nano + PC')
                self.assertEqual(user.short_name,a.state['short'])
                self.assertEqual(user.hw_model,0)
            if port==3:
                self.assertEqual(mesh.Position.FromString(payload).altitude,123)
            a.state['txLog']=[record]
            a.from_air(raw)
            self.assertEqual(record['status'],'Повтор в эфире')
            a.feedback(record['id'],'MQTT')
            self.assertEqual(record['status'],'Замечено в MQTT')
        with self.assertRaises(ValueError):
            a.prepare(dict(op='position',name='MediumFast',gain=-40,lat=55,lon=60))

    def test_roles(self):
        for role,name in [(11,'ROUTER_LATE'),(12,'CLIENT_BASE')]:
            data=mesh.Data(portnum=4,payload=mesh.User(role=role).SerializeToString())
            a.receive(999,role,'MediumFast',data,'MQTT','EKB')
            a.receive(999,role,'MediumFast',mesh.Data(portnum=3),'SDR')
            self.assertEqual(a.state['nodes']['!000003e7']['role'],name)

    def test_uplink(self):
        from unittest.mock import Mock,patch
        client=Mock()
        client.publish.return_value.rc=0
        with patch.object(a,'broker',client),patch.dict(a.state,mqtt='Приём'):
            args=dict(op='send',name='MediumFast',text='test',ok=True,gain=-40)
            self.assertFalse(a.prepare(args)[2]['publish'])
            args['publish']=True
            raw,_,record,_,_=a.prepare(args)
            a.state['txLog']=[record]
            a.uplink(raw,record)
            topic,wire=client.publish.call_args.args
            self.assertEqual(topic,'msh/RU/EKB/2/e/MediumFast/'+a.state['me'])
            env=mqtt.ServiceEnvelope.FromString(wire)
            self.assertEqual(env.packet.encrypted,raw[16:])
            self.assertEqual(env.packet.id,record['id'])
            a.on_message(None,None,types.SimpleNamespace(topic=topic,payload=wire))
            self.assertTrue(record['echo'])
            self.assertFalse(record.get('repeat'))
            self.assertFalse(record.get('other'))
            a.from_air(raw)
            self.assertTrue(record['repeat'])
            args['ok']=False
            with self.assertRaises(ValueError):a.prepare(args)

    def test_tx_offline(self):
        with self.assertRaises(ValueError):
            a.command(dict(op='send',gain=-40,name='MediumFast',text='test'))

if __name__=='__main__':unittest.main()
