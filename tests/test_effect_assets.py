"""Offline format and math checks only. Resolve playback still required."""
import ctypes as c
from pathlib import Path
import subprocess
import tempfile
import unittest

FX = Path(__file__).resolve().parents[1]/'skills/cinematic-effects-director'
LIB = Path('/Applications/DaVinci Resolve Studio.app/Contents/Libraries/Fusion/libluajit-5.1.2.dylib')


class Assets(unittest.TestCase):
    @unittest.skipUnless(LIB.exists(), 'requires macOS Resolve Studio LuaJIT')
    def test_macro_table(self):
        body=(FX/'macros/TravelDrift.setting').read_text()
        lua=c.CDLL(str(LIB))
        lua.luaL_newstate.restype=c.c_void_p
        state=c.c_void_p(lua.luaL_newstate())
        self.assertTrue(state)
        try:
            lua.luaL_openlibs(state)
            # Simulate table constructors, never connect to Resolve.
            program="""local function obj(t) return t end
local function ordered() return obj end
local MacroOperator,Transform,InstanceInput,InstanceOutput,Input=obj,obj,obj,obj,obj
local m= (""" + body + """).Tools.TravelDrift
assert(m.Tools.Drift)
assert(m.Inputs.MainInput1.Source=='Input' and m.Outputs.MainOutput1.Source=='Output')
for _,input in pairs(m.Inputs) do assert(m.Tools[input.SourceOp]) end
assert(m.Outputs.MainOutput1.SourceOp=='Drift')
assert(m.Inputs.Input1.Source=='Size' and m.Inputs.Input1.Default==1)
"""
            self.assertEqual(lua.luaL_loadstring(state,program.encode()),0)
            self.assertEqual(lua.lua_pcall(state,0,0,0),0)
        finally:
            lua.lua_close(state)

    def test_resolve_transform_declaration(self):
        shader=(FX/'shaders/QuietEdges.dctl').read_text()
        # Resolve 21.2.1 rejected the split signature even though Clang accepted it.
        signature = next(line for line in shader.splitlines() if 'float3 transform(' in line)
        self.assertIn('transform(int p_Width, int p_Height, int p_X, int p_Y, '
                      'float p_R, float p_G, float p_B)', signature)

    def test_shader_math(self):
        shader=(FX/'shaders/QuietEdges.dctl').read_text()
        program="""#include <assert.h>
#define __DEVICE__
#define DEFINE_UI_PARAMS(name,label,type,value,lo,hi,step) float name=value;
typedef struct {float r,g,b;} float3;
float3 make_float3(float x,float y,float z){return (float3){x,y,z};}
""" + shader + """
int main(void){
    assert(amount==0);
    assert(transform(5,5,0,0,2,1,-1).r==2);
    amount=0.1f;
    float3 a=transform(5,5,0,0,2,1,-1);
    assert(a.r < 2 && a.r >= 1.8f && a.g*2==a.r && a.b==-a.g);
    assert(transform(5,5,4,4,2,1,-1).r==a.r);
    assert(transform(5,5,2,2,2,1,-1).r==2);
    assert(transform(1,1,0,0,2,1,-1).r==2);
}"""
        with tempfile.TemporaryDirectory() as folder:
            binary=Path(folder)/'test'
            subprocess.run(['clang','-x','c','-','-o',binary],input=program,text=True,check=True)
            subprocess.run([binary],cwd=folder,check=True)
