import sys, types, struct, secrets, functools, operator
from pathlib import Path
V = Path(__file__).resolve().parent/'vendor'
sys.path.insert(0,str(V))
# Only load generated protobuf modules, without the serial CLI.
pkg = sys.modules['meshtastic'] = types.ModuleType('meshtastic')
pkg.__path__ = [str(V/'meshtastic')]
from meshtastic import mesh_pb2 as mesh, mqtt_pb2 as mqtt, telemetry_pb2 as tel, config_pb2
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import numpy as np
from lora_phy import LoRaReceiver, LoRaTransmitter
from lora_phy.common import calc_sym_num

F = 868825000
RATE = 1000000
KEY = bytes.fromhex('d4f1bb3a20290759f0bcffabcf4e6901')
def channel(name):
    return functools.reduce(operator.xor,name.encode()+KEY)

def crypt(src,num,body):
    nonce = struct.pack('<QII',num,src,0)
    return Cipher(algorithms.AES(KEY),modes.CTR(nonce)).encryptor().update(body)

def pack(src,name,msg,*,port=1,mqtt_ok=False,num=None):
    if num is None:num=secrets.randbits(32) or 1
    payload=msg.encode() if isinstance(msg,str) else msg
    # Data.bitfield (field 9, varint) was added after our generated schema.
    data = mesh.Data(portnum=port,payload=payload).SerializeToString()+bytes((0x48,int(mqtt_ok)))
    return struct.pack('<IIIBBBB',0xffffffff,src,num,0x63,channel(name),0,0)+crypt(src,num,data)

def wave(raw):
    tx = LoRaTransmitter(9,250000,RATE,coding_rate=1,preamble_len=16)
    symbols = tx.encode(np.frombuffer(raw,np.uint8).copy())
    # 0.3.0 pads encode() for CR 4/8 even when using CR 4/5.
    iq = tx.modulate(symbols[:calc_sym_num(True,len(raw),1,True,9,False)])
    # Replace library's fixed 0x34 sync chirps with Meshtastic 0x2b.
    sync = tx.modulate(np.array([16,472],np.uint16))
    iq[16*2048:18*2048] = sync[-4096:]
    return np.pad(iq.astype(np.complex64)*12000,8192)

def demod(iq):
    rx = LoRaReceiver(F,9,250000,RATE,preamble_len=8)
    # lora-phy truncates fractional compensation to uint16. A tiny
    # positive offset would move every symbol down one bin.
    compensate=rx._proc.dynamic_compensation
    rx._proc.dynamic_compensation=lambda symbols,cfo=0: symbols.astype(np.float64)
    packets,offsets,ids = rx.demodulate(iq)
    for symbols,cfo,sync in zip(packets,offsets,ids):
        if abs(sync[0]-16)>2 or min(abs(sync[1]-88),abs(sync[1]-472))>2:continue
        corrected=np.rint(compensate(symbols,cfo)).astype(np.uint16)%512
        for candidate in (symbols,corrected):
            data,crc = rx.decode(candidate)
            if crc and tuple(data[-2:])==crc:
                yield data[:-2].tobytes()
                break

def connect(uri):
    import adi
    dev = adi.Pluto(uri=uri)
    dev.sample_rate=RATE
    dev.rx_lo=F
    dev.rx_rf_bandwidth=450000
    dev.gain_control_mode_chan0='slow_attack'
    dev.rx_buffer_size=131072
    return dev

def send_block(dev,iq):
    """Submit one finite IQ block explicitly, without waiting for a second tx() call."""
    import iio
    dev.disable_dds()
    dac=dev._txdac
    mask=iio.ChannelsMask(dac)
    mask.channels=[dac.find_channel(name,True) for name in dev._tx_channel_names[:2]]
    samples=np.empty((len(iq),2),dtype='<i2')
    samples[:,0]=iq.real
    samples[:,1]=iq.imag
    stream=dac.get_buffer().open(mask)
    block=stream.create_block(samples.nbytes)
    if block.write(bytearray(samples))!=samples.nbytes:
        raise IOError('Неполная запись IQ в буфер')
    block.enqueue(cyclic=False)
    try:
        stream.started=True
        block.dequeue()
    finally:
        if stream.started:stream.started=False


