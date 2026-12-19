"""ccfuzz.py -- differential test of sdcc -mt51: random C through host gcc and through -mt51 + the toolchain's simulator;
a mismatch is reduced by deleting statements.
usage: ccfuzz.py FIRST_SEED COUNT WORKDIR [--wide] [-j N] [--sdcc PATH] [--sim PROGRAM] [--noreduce]
--wide: the second grammar (signed and 64-bit variables, pointers, structs, floats-free calls with several arguments,
        loops, switch, ?:, compound assignment); without it the first one, so that old seed numbers stay valid
--sim:  a compiled simulator with the command line and output of toolchain/sdcc/test/t51sim_seg.py (the default)"""
import random,subprocess,sys,os,shutil,argparse,multiprocessing
HERE=os.path.dirname(os.path.abspath(__file__)); W=os.path.join(HERE,'..'); T=os.path.join(W,'..','..','toolchain')
ap=argparse.ArgumentParser(); ap.add_argument('seed',type=int); ap.add_argument('count',type=int); ap.add_argument('work')
ap.add_argument('--wide',action='store_true'); ap.add_argument('-j',type=int,default=1); ap.add_argument('--noreduce',action='store_true')
ap.add_argument('--sdcc',default=T+'/opt/sdcc/bin/sdcc'); ap.add_argument('--sim',default=T+'/sdcc-extension-unit/test/t51sim_seg.py'); OPT=ap.parse_args()
SD=os.path.abspath(OPT.sdcc); SIM=[sys.executable,OPT.sim] if OPT.sim.endswith('.py') else [os.path.abspath(OPT.sim)]
TY=['uint8_t','uint16_t','uint32_t']; BITS={'uint8_t':8,'uint16_t':16,'uint32_t':32}; ST={'uint8_t':'int8_t','uint16_t':'int16_t','uint32_t':'int32_t'}
PRE='''#include <stdint.h>
#ifdef __SDCC
__sfr __at(0x99) OUT; __sfr __at(0xFE) XEXIT;
static void pc(char c){ OUT=c; }
#else
#include <stdio.h>
static void pc(char c){ putchar(c); }
#endif
static void hx(uint32_t v){ int8_t i; for(i=28;i>=0;i-=4){ uint8_t d=(uint8_t)(v>>i)&15; pc(d<10?'0'+d:'a'+d-10);} pc('\\n'); }
static volatile uint8_t sink;
uint8_t g8(uint8_t x){ sink=x; return (uint8_t)(x+3); }
uint16_t g16(uint16_t x){ sink=(uint8_t)x; return (uint16_t)(x+0x1203u); }
uint32_t g32(uint32_t x){ sink=(uint8_t)x; return (uint32_t)(x+0x81020304ul); }
void t8(uint8_t *p){ *p=(uint8_t)(*p^0x5a); }
void t16(uint16_t *p){ *p=(uint16_t)(*p^0x5aa5u); }
void t32(uint32_t *p){ *p^=0x5aa5c33cul; }
uint8_t A8[8]; uint16_t A16[8]; uint32_t A32[8];
'''
def gen(rng):
    nv=rng.randint(4,9); V=[(rng.choice(TY),'v%d'%i) for i in range(nv)]
    by=lambda: rng.choice(V)
    def cst(t): return '(%s)0x%xul'%(t,rng.choice([0,1,2,0x7f,0x80,0xff,0x100,rng.getrandbits(16),rng.getrandbits(32)])&((1<<BITS[t])-1))
    def opd(t):
        k=rng.random(); v=by()
        if k<.15: return cst(t)
        if k<.30: return 'g%d(%s)'%(BITS[t],'(%s)%s'%(t,v[1]))
        if k<.38: return 'A%d[%s&7]'%(BITS[t],v[1])
        return v[1] if v[0]==t else '(%s)%s'%(t,v[1])
    def ex(t,d=0):
        k=rng.random(); s=ST[t]
        a=opd(t) if d or rng.random()<.6 else ex(t,1)
        if k<.5: return '(%s)(%s %s %s)'%(t,a,rng.choice(['+','+','-','-','&','|','^','*']),opd(t))
        if k<.58: return '(%s)(%s%s)'%(t,rng.choice(['-','~']),a)
        if k<.70: return '(%s)(%s %s %s)'%(t,a,rng.choice(['<<','>>']),rng.choice([str(rng.randrange(BITS[t])),'(%s&%d)'%(by()[1],7 if t=='uint8_t' else BITS[t]-1)]))
        if k<.78: return '(%s)((%s)%s >> %s)'%(t,s,a,rng.choice([str(rng.randrange(BITS[t])),'(%s&7)'%by()[1]]))
        if k<.83: return '(%s)(%s %s (%s)(%s|1))'%(t,a,rng.choice('/%'),t,opd(t))
        if k<.93:
            o=rng.choice(['<','>','<=','>=','==','!=']); c=t if rng.random()<.6 else s
            return '(%s)((%s)%s %s (%s)%s ? %s : %s)'%(t,c,a,o,c,opd(t),opd(t),opd(t))
        return a
    B=[]
    for i in range(rng.randint(4,11)):
        v=by(); k=rng.random(); t=v[0]
        if k<.68: B.append('%s = %s;'%(v[1],ex(t)))
        elif k<.76: B.append('t%d(&%s);'%(BITS[t],v[1]))
        elif k<.84: B.append('A%d[%s&7] = %s;'%(BITS[t],by()[1],ex(t)))
        elif k<.94: B.append('if (%s) %s = %s;'%(ex(rng.choice(TY)),v[1],ex(t)))
        else: w=by(); B.append('{ uint8_t i; for (i=0;i<%d;i++) %s = (%s)(%s + %s); }'%(rng.randint(1,5),v[1],t,v[1],opd(t)))
    for v in V: B.append('hx(%s);'%v[1])
    return V,B
def src(V,B,args):
    p=[v for v in V[:3]]
    s=PRE+'void f(%s)\n{\n'%', '.join('%s %s'%v for v in p)
    for v in V[3:]:
        q=p[int(v[1][1:])%3]; s+='  %s %s = (%s)%s(%s + %d);\n'%(v[0],v[1],v[0],'(uint16_t)' if q[0]=='uint16_t' else '',q[1],int(v[1][1:])*37)
    s+=''.join('  '+b+'\n' for b in B)+'}\nvoid main_(void)\n{\n'
    s+=' { uint8_t i; for(i=0;i<8;i++){ A8[i]=(uint8_t)(i*29+1); A16[i]=(uint16_t)(i*3001u+5); A32[i]=i*0x1234567ul+9; } }\n'
    for a in args: s+='  f(%s);\n'%', '.join('(%s)0x%xul'%(v[0],x&((1<<BITS[v[0]])-1)) for v,x in zip(p,a))
    s+='  { uint8_t i; for(i=0;i<8;i++){ hx(A8[i]); hx(A16[i]); hx(A32[i]); } }\n}\n'
    return s+'#ifdef __SDCC\nvoid main(void){ main_(); XEXIT=0; for(;;); }\n#else\nint main(void){ main_(); return 0; }\n#endif\n'
def test(d,s):
    """None equal, else the reason"""
    open(d+'/x.c','w').write(s)
    r=subprocess.run(['gcc','-w','-O1','-fwrapv','x.c','-o','x'],cwd=d,capture_output=True,text=True)
    if r.returncode: return 'host '+r.stderr[:200]
    try: h=subprocess.run([d+'/x'],capture_output=True,text=True,timeout=5).stdout
    except subprocess.TimeoutExpired: return None
    r=subprocess.run([SD,'-mt51','x.c','-o','x.ihx'],cwd=d,capture_output=True,text=True)
    if r.returncode or 'rror' in r.stderr+r.stdout: return 'compile '+' '.join(l for l in (r.stderr+r.stdout).split('\n') if 'rror' in l)[:200]
    try: o=subprocess.run(SIM+['x.ihx','--max','12000000'],cwd=d,capture_output=True,text=True,timeout=60).stdout
    except subprocess.TimeoutExpired: return 'sim timeout'
    return None if o.split('\n[t51sim')[0].split()==h.split() else 'mismatch'

# ---- the second grammar
WT={'uint8_t':(8,0),'int8_t':(8,1),'uint16_t':(16,0),'int16_t':(16,1),'uint32_t':(32,0),'int32_t':(32,1),'uint64_t':(64,0),'int64_t':(64,1)}
WPRE=PRE+"""static void hx64(uint64_t v){ hx((uint32_t)(v>>32)); hx((uint32_t)v); }
uint64_t g64(uint64_t x){ sink=(uint8_t)x; return (uint64_t)(x+0x8102030405060708ull); }
int8_t h8(int8_t x){ sink=(uint8_t)x; return (int8_t)(x^0x55); }
int16_t h16(int16_t x){ sink=(uint8_t)x; return (int16_t)(x^0x5533); }
int32_t h32(int32_t x){ sink=(uint8_t)x; return (int32_t)(x^0x55331177l); }
int64_t h64(int64_t x){ sink=(uint8_t)x; return (int64_t)(x^0x5533117799bbdd00ll); }
uint32_t m2(uint32_t a, uint8_t b){ return a+b; }
uint32_t m3(uint8_t a, uint32_t b, uint16_t c){ return (uint32_t)(b^c)-a; }
uint16_t m4(uint16_t a, uint8_t b, uint8_t c, uint32_t d){ return (uint16_t)(a+b*3+c+(uint16_t)(d>>16)); }
uint8_t  p1(const uint8_t *p, uint8_t i){ return p[i&7]; }
uint32_t p4(const uint32_t *p, uint8_t i){ return p[i&7]; }
void q2(uint16_t *p, uint16_t v){ *p+=v; }
typedef struct { uint8_t a; uint16_t b; uint32_t c; int16_t d; uint8_t f3:3, f5:5; uint16_t w; } S; S GS[4];
void s1(S *s, uint16_t v){ s->b=(uint16_t)(s->b+v); s->c^=v; s->d--; }
#ifdef __SDCC
#define U(x) x##ul
#define I(x) x##l
#else
#define U(x) x##u
#define I(x) x
#endif
#define SW(x) ((uint16_t)((((x) & 0x00ffU) << 8) | (((x) & 0xff00U) >> 8)))
uint16_t sw16(uint16_t n){ return SW(n); }
typedef uint32_t (*FP)(uint32_t); static FP const FT[2]={g32,g32};
"""
def wgen(rng):
    nv=rng.randint(5,10); V=[(rng.choice(list(WT)),'v%d'%i) for i in range(nv)]
    L=[v for v in V if WT[v[0]][0]<=32] or [('uint8_t','GS[0].a')]
    nm=lambda: rng.choice(V)[1]
    ix=lambda m: '((uint8_t)%s&%d)'%(nm(),m)
    def cst(t):
        n=WT[t][0]; x=rng.choice([0,1,2,3,5,10,0x7f,0x80,0xff,0x100,0x8000,rng.getrandbits(8),rng.getrandbits(16),rng.getrandbits(32),rng.getrandbits(64)])&((1<<n)-1)
        return '((%s)0x%x%s)'%(t,x,'ull' if n==64 else 'ul')
    def ex(t,d=0):
        n,s=WT[t]; u='uint%d_t'%n; k=rng.random()
        if d>=2 or k<.22:
            k=rng.random()
            if k<.2: return cst(t)
            if k<.3 and n<64: return '((%s)A%d[%s])'%(t,n,ix(7))
            if k<.36: return '((%s)GS[%s].%s)'%(t,ix(3),rng.choice(['a','b','c','d','f3','f5','w']))
            if k<.42: return '((%s)%s)'%(t,rng.choice(['p1(A8,%s)'%ix(255),'p4(A32,%s)'%ix(255)]))
            if k<.5: return '((%s)%s%d((%s)%s))'%(t,'h' if s else 'g',n,t,nm())
            return '((%s)%s)'%(t,nm())
        if k<.60:
            o=rng.choice(['+','+','-','-','&','|','^','*']); w=u if o in '+-*' else t
            if w in ('uint16_t',) and o=='*': w='uint32_t'
            return '((%s)((%s)%s %s (%s)%s))'%(t,w,ex(t,d+1),o,w,ex(t,d+1))
        if k<.66: return '((%s)(%s(%s)%s))'%(t,rng.choice(['-','~']),u,ex(t,d+1))
        if k<.78:
            o=rng.choice(['<<','>>']); w=u if o=='<<' else t
            c=str(rng.randrange(n)) if rng.random()<.6 else ix(n-1 if n<64 else 63)
            return '((%s)((%s)%s %s %s))'%(t,w,ex(t,d+1),o,c)
        if k<.81: return '((%s)((%s)%s %s (%s)(%s|1)))'%(t,u,ex(t,d+1),rng.choice('/%'),u,ex(t,d+1))
        if k<.90:
            c=rng.choice(list(WT)); return '((%s)(%s %s %s ? %s : %s))'%(t,ex(c,d+1),rng.choice(['<','>','<=','>=','==','!=']),ex(c,d+1),ex(t,d+1),ex(t,d+1))
        if k<.93: return '((%s)(%s(%s) %s (%s)))'%(t,rng.choice(['','!']),ex(rng.choice(list(WT)),d+1),rng.choice(['&&','||']),ex(rng.choice(list(WT)),d+1))
        return '((%s)%s)'%(t,rng.choice(['m2(%s,%s)'%(ex('uint32_t',d+1),ex('uint8_t',d+1)),'m3(%s,%s,%s)'%(ex('uint8_t',d+1),ex('uint32_t',d+1),ex('uint16_t',d+1)),
            'm4(%s,%s,%s,%s)'%(ex('uint16_t',d+1),ex('uint8_t',d+1),ex('uint8_t',d+1),ex('uint32_t',d+1)),'FT[%s](%s)'%(ix(1),ex('uint32_t',d+1))]))
    def asg():
        t,v=rng.choice(V); k=rng.random(); u='uint%d_t'%WT[t][0]
        if k<.12:
            f=rng.choice([('a','uint8_t'),('b','uint16_t'),('c','uint32_t'),('d','int16_t'),('w','uint16_t')]); return 'GS[%s].%s = %s;'%(ix(3),f[0],ex(f[1]))
        if k<.16: f=rng.choice(['f3','f5']); return 'GS[%s].%s = %s&%d;'%(ix(3),f,ex('uint8_t'),7 if f=='f3' else 31)
        if k<.24: n=rng.choice([8,16,32]); return 'A%d[%s] = %s;'%(n,ix(7),ex('uint%d_t'%n))
        if k<.34 and WT[t][1]==0: return '%s %s= %s;'%(v,rng.choice('+-&|^'),ex(t))
        if k<.38: return rng.choice(['%s++;','%s--;'])%rng.choice(L)[1]
        return '%s = %s;'%(v,ex(t))
    def stmt(d=0):
        k=rng.random()
        if d or k<.68: return asg()
        if k<.72: return 's1(&GS[%s],%s);'%(ix(3),ex('uint16_t'))
        if k<.76: n=rng.choice([8,16,32]); return 't%d(&A%d[%s]);'%(n,n,ix(7))
        if k<.79:
            c=[v for v in V if v[0]=='uint32_t']
            if c: return 't32(&%s);'%rng.choice(c)[1]
            return asg()
        if k<.82: return 'GS[%s] = GS[%s];'%(ix(3),ix(3))
        if k<.90: return 'if (%s) { %s } else { %s }'%(ex(rng.choice(list(WT))),stmt(1),stmt(1))
        if k<.96: return '{ uint8_t i; for (i=0;i<%d;i++) { %s A8[i&7]+=i; } }'%(rng.randint(1,6),stmt(1))
        return 'switch (%s) { case 0: %s break; case 1: %s case 2: %s break; case 3: %s break; default: %s }'%(ix(7),stmt(1),stmt(1),stmt(1),stmt(1),stmt(1))
    B=[stmt() for _ in range(rng.randint(3,9))]
    # functions that return a value: an expression, a call, a call inside an expression (own random stream: the
    # statements above stay the same for a given seed)
    rng=random.Random(rng.getrandbits(32)); sv=V[:]; V[:]=V[:4]; R=[]
    def mx(w,d=0):
        # no casts: the usual arithmetic conversions, signed and unsigned operands mixed.  The left operand has w = 32 or 64
        # bits (long), so host and target compute in the same type whatever the width of int
        wide=[v[1] for v in V if WT[v[0]][0]==w] or ['((%sint%d_t)%s)'%(rng.choice(['','u']),w,rng.choice(V)[1])]
        def lit():
            x=rng.choice([0xff,0xff00,0xffff,0x10000,0xff0000,0xff000000,0x80000000,0xffff0000,0x7fffffff,1,5,rng.getrandbits(8),rng.getrandbits(16),rng.getrandbits(31)])
            if w==64: return '0x%x%s'%(x if rng.random()<.5 else rng.getrandbits(63),rng.choice(['ull','ll']))
            return 'U(0x%x)'%x if x>>31 or rng.random()<.6 else 'I(0x%x)'%x
        a=rng.choice(wide) if d>=3 or rng.random()<.3 else mx(w,d+1)
        b=rng.choice([lit,lit,lambda: rng.choice(wide),lambda: rng.choice([v[1] for v in V if WT[v[0]][0]<=w]+[rng.choice(wide)]),lambda: mx(w,d+1) if d<2 else lit()])()
        k=rng.random()
        if k<.42: return '(%s %s %s)'%(a,rng.choice(['&','&','|','^']),b)
        if k<.58: return '(%s %s %s)'%(a,rng.choice(['+','-','*']),b)
        if k<.80: return '(%s %s %d)'%(a,rng.choice(['>>','>>','>>','<<']),rng.choice([8,16,w-8,rng.randrange(w)]))
        if k<.86: return '(%s%s)'%(rng.choice('~-'),a)
        if k<.93: return '(%s %s %s ? %s : %s)'%(a,rng.choice(['<','>','<=','>=','==','!=']),b,a,b)
        return '((uint%d_t)%s %s (uint%d_t)(%s|1))'%(w,a,rng.choice('/%'),w,b)
    def chk():
        # an inline checksum as in lwIP: 16-bit terms into a u32, stores between them, the folds, the complement
        T=['SW(a|(b<<8))','SW(b|(g->a<<8))','(q[%d]&0xffff)'%rng.randrange(8),'(q[%d]>>16)'%rng.randrange(8),'g->b','g->w','sw16(n)','n','((&g->c)[0]&0xffff)','(g->c>>16)','SW(n)','(uint8_t)(a+b)','((h>>2)|0x40)']
        W=['g->a=a;','g->b=sw16(n);','g->w=SW(n);','g->c=q[a&7];','if (b) g->c=q[b&7]; else g->c=0;','if (a==6 && n<=576) g->w=sw16(0); else { g->w=sw16(h); ++h; }','g->d=(int16_t)n;','g->a=(uint8_t)((4<<4)|(h/4));','q[b&7]=g->c;']
        x='  uint32_t c = %s; uint16_t h = 20; S *g = &GS[a&3]; uint32_t *q = A32;\n'%rng.choice(['0','n','(uint32_t)a*3'])
        for _ in range(rng.randint(4,11)): x+='  '+rng.choice(W)+'\n' if rng.random()<.4 else '  c += %s;\n'%rng.choice(T)
        x+='  c = (c >> 16) + (c & 0xFFFF);\n  c = (c >> 16) + c;\n  c = ~c;\n' if rng.random()<.8 else ''
        return 'uint16_t ck(uint8_t a, uint8_t b, uint16_t n)\n{\n%s  g->w = (uint16_t)c; return (uint16_t)c;\n}\n'%x
    for i in range(3):
        w=rng.choice([32,32,64]); t=rng.choice(['uint%d_t'%w,'int%d_t'%w,'uint16_t','uint8_t'])
        R.append((t,'m%d'%(i+10),'(%s)%s'%(t,mx(w))))
    R.append(('CK',chk(),''))
    for i in range(4):
        t=rng.choice(list(WT)); q=rng.choice([z for z in R if z[0]!='CK'])
        # (the width is explicit: int has 32 bits on the host and 16 here)
        e=ex(t) if rng.random()<.6 or not R else '((%s)(uint%d_t)%s)'%(t,WT[q[0]][0],rng.choice(['(%s*%d)','(%s<<%d)','(%s>>%d)','(%s+%d)','(-%s-%d)','(~%s&%d)'])%('(uint%d_t)%s(%s)'%(WT[q[0]][0],q[1],','.join(v[1] for v in V)),rng.randint(1,7)))
        R.append((t,'r%d'%i,e))
    V[:]=sv; B.append(R)
    return V,B
def wsrc(V,B,args):
    p=V[:4]
    s=WPRE+'void f(%s)\n{\n'%', '.join('%s %s'%v for v in p)
    for i,v in enumerate(V[4:]): s+='  %s %s = (%s)((uint%d_t)%s + %du);\n'%(v[0],v[1],v[0],max(WT[v[0]][0],32),p[i%4][1],i*37+1)
    R=[r for b in B if isinstance(b,list) for r in b]; B=[b for b in B if isinstance(b,str)]
    s=s.replace('void f(',''.join(n if t=='CK' else '%s %s(%s) { return %s; }\n'%(t,n,', '.join('%s %s'%v for v in p),e) for t,n,e in R)+'void f(',1)
    s+=''.join('  '+b+'\n' for b in B)+''.join('  hx64((uint64_t)%s);\n'%v[1] for v in V)+'}\nvoid main_(void)\n{\n'
    s+=' { uint8_t i; for(i=0;i<8;i++){ A8[i]=(uint8_t)(i*29+1); A16[i]=(uint16_t)(i*3001u+5); A32[i]=i*0x1234567ul+9; } for(i=0;i<4;i++){ GS[i].a=i*7+250; GS[i].b=i*30011u; GS[i].c=i*0x7654321ul; GS[i].d=i*777-900; GS[i].f3=i; GS[i].f5=i*9; GS[i].w=i; } }\n'
    for a in args:
        l=', '.join('(%s)0x%xull'%(v[0],x&((1<<WT[v[0]][0])-1)) for v,x in zip(p,a))
        s+='  f(%s);\n'%l+''.join('  hx(ck(255,6,0x2c)); hx(ck(64,17,0x8150)); hx(ck((uint8_t)0x%x,(uint8_t)0x%x,(uint16_t)0x%x));\n'%(a[0]&255,a[1]&255,a[2]&65535) if t=='CK' else '  hx64((uint64_t)%s(%s));\n'%(n,l) for t,n,e in R)
    s+='  { uint8_t i; for(i=0;i<8;i++){ hx(A8[i]); hx(A16[i]); hx(A32[i]); } for(i=0;i<4;i++){ hx(GS[i].a); hx(GS[i].b); hx(GS[i].c); hx((uint32_t)(int32_t)GS[i].d); hx(GS[i].f3); hx(GS[i].f5); hx(GS[i].w); } }\n}\n'
    return s+'#ifdef __SDCC\nvoid main(void){ main_(); XEXIT=0; for(;;); }\n#else\nint main(void){ main_(); return 0; }\n#endif\n'
if OPT.wide: gen,src=wgen,wsrc

def one(seed):
    rng=random.Random(seed); d='%s/s%d'%(OPT.work,seed); os.makedirs(d,exist_ok=True)
    V,B=gen(rng); args=[[rng.getrandbits(64 if OPT.wide else 32) for _ in range(4 if OPT.wide else 3)] for _ in range(2)]
    w=test(d,src(V,B,args))
    if w is None or w.startswith('host'):
        shutil.rmtree(d); return (w is not None, '%d %s'%(seed,w) if w else None)
    kind=w.split()[0]; ch=not OPT.noreduce
    while ch:
        ch=False
        for i in range(len(B)-1,-1,-1):
            if isinstance(B[i],list) and len(B[i])>1:
                for k in range(len(B[i])-1,-1,-1):
                    if B[i][k][0]!='CK' and any(B[i][k][1]+'(' in z[2] for z in B[i]): continue
                    C=B[:i]+[B[i][:k]+B[i][k+1:]]+B[i+1:]; x=test(d,src(V,C,args))
                    if x and x.split()[0]==kind: B=C; ch=True; break
                continue
            C=B[:i]+B[i+1:]; x=test(d,src(V,C,args))
            if x and x.split()[0]==kind: B=C; ch=True
        if len(args)>1:
            for a in args:
                x=test(d,src(V,B,[a]))
                if x and x.split()[0]==kind: args=[a]; ch=True; break
    w=test(d,src(V,B,args))
    return (True,'SEED %d %s | %s | %s'%(seed,w,', '.join((t[:-2] if OPT.wide else t[4:-2])+' '+n for t,n in V),' '.join(b if isinstance(b,str) else ' '.join('%s %s(){ return %s; }'%x for x in b) for b in B)))
def main():
    bad=0; n=0
    with multiprocessing.Pool(OPT.j) as p:
        for b,l in p.imap_unordered(one,range(OPT.seed,OPT.seed+OPT.count)):
            n+=1; bad+=b
            if l: print(l,flush=True)
    print('ccfuzz: %s grammar, seeds %d..%d, %d programs, %d different'%('wide' if OPT.wide else 'first',OPT.seed,OPT.seed+OPT.count-1,n,bad))
    return bad>0
if __name__=='__main__': sys.exit(main())
