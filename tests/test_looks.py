import ctypes as c
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'skills/cinematic-look-director'
sys.path[:0]=[str(BASE/'scripts'),str(ROOT/'skills/cinematic-travel-director/scripts')]
from looks import presets, shader, match
from travel import tokens

# Test the actual generated source as scalar C. The GPU test is a separate gate.
def compile_shader(key, folder, source=None):
    binary=Path(folder)/(key+'.dylib')
    src="""#include <math.h>
#define __DEVICE__
#define _fminf fminf
#define _fmaxf fmaxf
#define _fabs fabsf
#define DEFINE_UI_PARAMS(name,label,type,value,lo,hi,step) float name=value;
typedef struct {float x,y,z;} float3;
float3 make_float3(float x,float y,float z){return (float3){x,y,z};}
""" + (source or shader(key)) + """
void apply(float *rgb,int n,float mix){
    strength=mix;
    for(int i=0;i<3*n;i+=3){
        float3 v=transform(1,1,0,0,rgb[i],rgb[i+1],rgb[i+2]);
        rgb[i]=v.x;rgb[i+1]=v.y;rgb[i+2]=v.z;
    }
}
"""
    subprocess.run(['clang','-O2','-shared','-fPIC','-x','c','-','-o',binary,'-lm'],
                   input=src,text=True,check=True)
    fun=c.CDLL(str(binary)).apply
    fun.argtypes=[c.POINTER(c.c_float),c.c_int,c.c_float]
    fun.restype=None
    return fun


class Looks(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(set(presets),set('tropical teal-orange golden luxury film moody mediterranean pastel night natural'.split()))
        for key,recipe in presets.items():
            self.assertLess(tokens(json.dumps(recipe)),220)
            self.assertNotIn('@',shader(key))
        self.assertLess(tokens((BASE/'SKILL.md').read_text()),480)

    def test_neutral_ramp_and_range(self):
        import numpy as np
        colors=np.array([[r,g,b] for r in (0,.2,.8,1) for g in (0,.3,1) for b in (0,.5,1)],dtype='f')
        ramp=np.repeat(np.linspace(0,1,256,dtype='f')[:,None],3,axis=1)
        signatures=set()
        with tempfile.TemporaryDirectory() as tmp:
            for key in presets:
                fn=compile_shader(key,tmp)
                rgb=np.vstack((ramp,colors))
                raw=rgb.copy()
                ptr=rgb.ctypes.data_as(c.POINTER(c.c_float))
                fn(ptr,len(rgb),0)
                np.testing.assert_array_equal(rgb,raw)
                fn(ptr,len(rgb),1)
                self.assertTrue(np.all(np.isfinite(rgb)) and rgb.min()>=0 and rgb.max()<=1,key)
                self.assertLess(np.ptp(rgb[:256],axis=1).max(),1e-5)
                self.assertGreater(np.diff(rgb[:256,0]).min(),0,key)
                # A saturated turquoise patch reached the red floor in the Resolve pilot.
                sea=np.array([[25,155,171]],dtype='f')/255
                fn(sea.ctypes.data_as(c.POINTER(c.c_float)),1,1)
                self.assertGreater(sea.min(),.005,key)
                signatures.add(rgb.tobytes())
        self.assertEqual(len(signatures),10)

    def test_match(self):
        ref=[[.2]*3,[.4]*3,[.6]*3]
        src=[[.19,.2,.21],[.38,.4,.42],[.57,.6,.63]]
        result=match(ref,src,'rec709-g24')
        self.assertEqual(result['status'],'preview')
        self.assertAlmostEqual(result['gains'][0],1/.95,places=4)
        for bad in ([[.4]*3],[[1]*3]*3,[[.5,.6,.1]]*3,[[.3]*3]*3):
            self.assertEqual(match(ref,bad,'rec709-g24')['status'],'hold')
        self.assertEqual(match(ref,src,'unknown')['status'],'hold')

    def test_match_then_look_preserves_highlights(self):
        import numpy as np
        from looks import match_shader
        with tempfile.TemporaryDirectory() as tmp:
            src=match_shader([1.052632,1.02,1.00])
            correction=compile_shader('match',tmp,'float strength;\n'+src)
            a=np.array([[r,.6,.4] for r in np.linspace(.91,1,512)],dtype='f')
            buf=a.ctypes.data_as(c.POINTER(c.c_float))
            correction(buf,len(a),1)
            self.assertLessEqual(a.max(),1)
            self.assertGreater(np.diff(a[:,0]).min(),0)
            compile_shader('golden',tmp)(buf,len(a),1)
            self.assertLess(abs(np.diff(a,axis=0)).max(),.002)

    def test_match_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            src=folder/'input.json'
            path=folder/'preview.dctl'
            args=['python3',BASE/'scripts/looks.py','match',src,'--preview',path]
            for space in ('unknown','rec709-g24'):
                src.write_text(json.dumps(dict(space=space,reference=[[.2]*3,[.4]*3,[.6]*3],
                    sample=[[.2]*3,[.4]*3,[.6]*3])))
                out=json.loads(subprocess.check_output(args))
                self.assertEqual(path.exists(),space=='rec709-g24')
            self.assertIn('transform(int p_Width',path.read_text())
            self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
