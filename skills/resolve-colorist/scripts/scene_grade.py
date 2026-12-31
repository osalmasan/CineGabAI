"""Emit a scene-linear density trial for an RGB DWG/Intermediate corrector."""
import argparse
import math

# Blackmagic Design, DaVinci Wide Gamut and DaVinci Intermediate.
A, B, C, M = .0075, 7., .07329248, 10.44426855
LINEAR, LOG = .00262409, .02740668


def encode(x):
    return x*M if x <= LINEAR else (math.log2(x+A)+B)*C


def decode(x):
    return x/M if x <= LOG else 2**(x/C-B)-A


def scene_steps(stage, chroma, stops, cool):
    """Cumulative trials. All light ratios use the original linear luminance."""
    steps = [
        f"""    float subtract_di=ease_di((sat-0.10f)/0.34f)*(1.0f-0.70f*warm);
    float gain=1.0f+{chroma:.6f}f*subtract_di*(1.0f-ease_di((sat-0.57f)/0.42f));
    float light=_exp2f(-{stops:.6f}f*subtract_di*(1.0f-0.85f*ease_di((sat-0.54f)/0.32f)));""",
        """    float contrast_di=2.0f*ease_di((_log2f(y/0.18f)+3.0f)/6.0f)-1.0f;
    light*=_exp2f(0.50f*contrast_di);""",
        """    float shadow_di=1.0f-ease_di(y/0.11f);
    light*=_exp2f(-0.30f*shadow_di*ease_di(y/0.012f));""",
        """    float shoulder_di=_fmaxf(0.0f,y*light-0.38f);
    light/=(1.0f+0.72f*shoulder_di/(1.0f+1.40f*shoulder_di));""",
        """    float palette_di=ease_di((sat-0.14f)/0.30f)*(1.0f-0.94f*warm);
    float tint=palette_di*(1.0f-0.80f*ease_di((sat-0.68f)/0.32f))*(0.18f*(1.0f-shadow_di)-0.35f*shadow_di);
    r+=y*tint;
    b-=y*tint;
    g-=y*tint*0.48289f;""",
    ]
    if cool:
        steps[-1] = """    float palette_di=ease_di((sat-0.20f)/0.32f)*(1.0f-0.94f*warm);
    float blue=ease_di((b-r)/span);
    float tint=palette_di*(0.08f*(1.0f-blue)-0.11f*blue);
    gain+=0.12f*palette_di*(1.0f-ease_di((sat-0.45f)/0.50f));
    light*=_exp2f(0.26f*blue*palette_di*shadow_di);
    r+=y*tint;
    b-=y*tint;
    g-=y*tint*0.48289f;"""
    return "    if (y<=0.0f) return make_float3(p_R,p_G,p_B);\n" + "\n".join(steps[:stage])


def dctl(chroma, stops, *, stage=0, cool=False):
    if cool and stage != 5:
        raise ValueError("Cool palette requires the palette stage")
    if stage not in range(6):
        raise ValueError("Choose stage 0–5")
    if not (0 <= chroma <= .5 and 0 <= stops <= .4):
        raise ValueError("Choose 0–0.5 chroma gain and 0–0.4 stops of density")
    body = scene_steps(stage, chroma, stops, cool) if stage else f"""    float weight=ease_di((sat-0.03f)/0.22f)*(1.0f-ease_di((sat-0.48f)/0.42f));
    weight*=ease_di(y/0.025f)*(1.0f-ease_di((y-0.45f)/1.5f))*(1.0f-0.75f*warm);
    if (weight<=0.0f) return make_float3(p_R,p_G,p_B);
    float gain=1.0f+weight*{chroma:.6f}f;
    float light=_exp2f(-weight*{stops:.6f}f);"""
    return f"""// Input and output DaVinci Wide Gamut / Intermediate
__DEVICE__ float linear_di(float x)
{{
    return x <= {LOG}f ? x/{M}f : _exp2f(x/{C}f-{B}f)-{A}f;
}}
__DEVICE__ float log_di(float x)
{{
    return x <= {LINEAR}f ? x*{M}f : (_log2f(x+{A}f)+{B}f)*{C}f;
}}
__DEVICE__ float ease_di(float x)
{{
    float u = _fminf(1.0f,_fmaxf(0.0f,x));
    return u*u*(3.0f-2.0f*u);
}}
__DEVICE__ float3 transform(int p_Width, int p_Height, int p_X, int p_Y, float p_R, float p_G, float p_B)
{{
    float r=linear_di(p_R), g=linear_di(p_G), b=linear_di(p_B);
    float y=0.27411851f*r+0.87363190f*g-0.14775041f*b;
    float lo=_fminf(r,_fminf(g,b)), hi=_fmaxf(r,_fmaxf(g,b));
    float span=_fmaxf(hi-lo,0.000001f);
    float sat=span/_fmaxf(hi,0.000001f);
    float warm=ease_di((r-g)/span*4.0f)*ease_di((g-b)/span*5.0f);
{body}
    return make_float3(log_di(light*(y+gain*(r-y))),log_di(light*(y+gain*(g-y))),log_di(light*(y+gain*(b-y))));
}}
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chroma", type=float, required=True)
    parser.add_argument("--stops", type=float, default=0.)
    parser.add_argument("--stage", type=int, choices=range(6), default=0, help="0 classic, 1 density, 2 contrast, 3 shadows, 4 highlights, 5 palette (cumulative)")
    parser.add_argument("--cool", action="store_true", help="Stage 5 alternate for blue backgrounds")
    args = parser.parse_args()
    print(dctl(args.chroma, args.stops, stage=args.stage, cool=args.cool), end="")
