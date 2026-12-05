import importlib.util,sys
sys.path.insert(0,'/workspace/mixes/src2')
spec=importlib.util.spec_from_file_location('finephase','/tmp/finephase_old.py');m=importlib.util.module_from_spec(spec);sys.modules['finephase']=m;spec.loader.exec_module(m)
sys.argv=[sys.argv[0]]+sys.argv[1:]
exec(open('/workspace/mixes/scratch/n1rca/pro_check.py').read())
