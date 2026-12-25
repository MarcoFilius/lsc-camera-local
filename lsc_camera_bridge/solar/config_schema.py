"""Common IPC271 schema: labels align with IPB217 bridge; Keep is no request."""
# field key, observed field, native partition offset, accepted label:value
FIELDS=[
 ('pir_sensitivity','PIR_SENS_RAW',0xc05,{'High':0,'Medium':1,'Low':2}),
 ('pir_recording_duration','PIR_DURATION_SECONDS',0xc01,{str(i):i for i in (15,20,30,45,60,90,120)}),
 ('alarm_linkage','ALARM_LINKAGE_USAGE',0x24e2,{'Light':0,'Siren':1,'Light+Siren':2,'Off':3}),
 ('white_light_mode','WHITE_LIGHT_MODE_RAW',0x83b,{'Steady':0,'Flash':1,'Flash+Siren':2}),
 ('night_mode','NIGHT_MODE_RAW',0xe03,{'Auto':1,'Off':3,'On':4}),
 ('watermark','WATERMARK',0x812,{'Off':0,'On':1}),
 ('anti_flicker','ANTI_FLICKER_RAW',0x811,{'Off':0,'50 Hz':1,'60 Hz':2}),
 ('flip','FLIP',0x80b,{'Off':0,'On':1}),
 ('mirror','MIRROR',0x80c,{'Off':0,'On':1}),
 ('status_led','STATUS_LED_PREF',0xc09,{'Off':0,'On':1}),
]
def encode_byte(n):return chr(65+(n>>4))+chr(65+(n&15))
def encode(settings):
 if set(settings)-{k for k,*_ in FIELDS}:raise ValueError('unknown key')
 return ''.join('--' if settings.get(key,'Keep')=='Keep' else encode_byte(values[settings[key]]) for key,_,_,values in FIELDS)
def decode(vector):
 if len(vector)!=2*len(FIELDS):raise ValueError('length')
 result={}
 for i,(key,_,_,values) in enumerate(FIELDS):
  code=vector[2*i:2*i+2]
  result[key]='Keep' if code=='--' else next(k for k,v in values.items() if encode_byte(v)==code)
 return result
