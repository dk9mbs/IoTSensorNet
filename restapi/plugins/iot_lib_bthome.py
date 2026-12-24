#
# Helper module (no execute): decoder for BTHome v2 service data
# (UUID fcd2, https://bthome.io/format/), used by iot_plugin_shelly_bthome.
# Only plain python, no database.
#

VERSION=2

# object id: (name, bytes, signed, factor). name None: known length, value not used
# (an object with unknown length ends the decoding, the lengths are not in the data).
OBJECTS={
    0x00: ("packet_id", 1, False, 1),
    0x01: ("battery", 1, False, 1),
    0x02: ("temperature", 2, True, 0.01),
    0x03: ("humidity", 2, False, 0.01),
    0x04: ("pressure", 3, False, 0.01),
    0x05: ("illuminance", 3, False, 0.01),
    0x08: ("dewpoint", 2, True, 0.01),
    0x2E: ("humidity", 1, False, 1),
    0x45: ("temperature", 2, True, 0.1),
    0x57: ("temperature", 1, True, 1),
    0x58: ("temperature", 1, True, 0.35),
    # binary sensors: 1 = open or detected
    0x11: ("opening", 1, False, 1),
    0x1A: ("door", 1, False, 1),
    0x21: ("motion", 1, False, 1),
    0x2D: ("window", 1, False, 1),
    # event, once for every button
    0x3A: ("buttons", 1, False, 1),
}

_SKIP={
    1: [0x09, 0x0F, 0x10, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0x20, 0x22, 0x23,
        0x24, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x2F, 0x46, 0x59, 0x60, 0x64, 0x65, 0x67],
    2: [0x06, 0x07, 0x0C, 0x0D, 0x0E, 0x12, 0x13, 0x14, 0x3D, 0x3F, 0x40, 0x41, 0x43, 0x44, 0x47, 0x48,
        0x49, 0x4A, 0x51, 0x52, 0x56, 0x5A, 0x5D, 0x5E, 0x5F, 0x61, 0x66, 0xF0],
    3: [0x0A, 0x0B, 0x42, 0x4B, 0xF2],
    4: [0x3E, 0x4C, 0x4D, 0x4E, 0x4F, 0x50, 0x55, 0x5B, 0x5C, 0x62, 0x63, 0xF1],
}
for _length, _ids in _SKIP.items():
    for _id in _ids:
        OBJECTS[_id]=(None, _length, False, 1)

class BTHomeError(Exception):
    pass

class BTHomeEncrypted(BTHomeError):
    pass

#
# Values of the service data (hex text): {"temperature": 21.4, "window": 1, ...}.
# If an object occurs several times the first one counts, except the buttons:
# "buttons" is the list of the event ids, one for every button of the device.
# Objects behind an unknown one are lost, the values before it are returned.
#
def decode(payload):
    try:
        data=bytes.fromhex(payload)
    except (TypeError, ValueError):
        raise BTHomeError("payload is no hex text")
    if len(data)==0:
        raise BTHomeError("payload is empty")

    if data[0]>>5!=VERSION:
        raise BTHomeError(f"BTHome version {data[0]>>5} is not supported")
    if data[0]&1:
        raise BTHomeEncrypted("payload is encrypted")

    values={}
    pos=1
    while pos<len(data):
        object_id=data[pos]
        pos+=1

        if object_id in (0x53, 0x54):       # text, raw: length byte
            if pos>=len(data):
                raise BTHomeError("payload is truncated")
            pos+=1+data[pos]
            continue
        if object_id==0x3C:                 # dimmer: with steps, except event none
            pos+=1 if data[pos:pos+1]==b'\x00' else 2
            continue
        if object_id not in OBJECTS:
            break

        name, length, signed, factor=OBJECTS[object_id]
        raw=data[pos:pos+length]
        if len(raw)<length:
            raise BTHomeError("payload is truncated")
        pos+=length

        if name=="buttons":
            values.setdefault(name, []).append(raw[0])
        elif name!=None and name not in values:
            number=int.from_bytes(raw, "little", signed=signed)
            values[name]=number if factor==1 else round(number*factor, 2)

    return values
