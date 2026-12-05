import os,sys,importlib
name,flag=sys.argv[1],sys.argv[2]
os.environ['MIX_SRC']='/workspace/mixes/src2';os.environ['MIX_NAME']=name
if flag=='legacy':os.environ['TAIL_SHY_LEGACY']='1'
sys.path[:0]=['/workspace/mixes/scratch/mix13/tailval','/workspace/mixes/src2','/workspace/mixes/src/tests','/workspace/mixes/src/build_qa']
os.chdir('/workspace/mixes/src2')
T=importlib.import_module('tail_new')
try:T.test_outgoing_audio_tail_never_drops_abruptly();print(name,flag,'PASS')
except AssertionError as e:print(name,flag,'FAIL',str(e)[:900])
except BaseException as e:print(name,flag,type(e).__name__,str(e)[:300])
