// Compares what math.blood wrote with results of 113 bits, and prints the largest error of each function in units of the last place.
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <quadmath.h>
static double d(uint64_t v){double x;memcpy(&x,&v,8);return x;}
static int64_t o(double x){int64_t v;memcpy(&v,&x,8);return v<0?INT64_MIN-v:v;}
static __float128 R(int f,__float128 x,__float128 y){switch(f){case 0:return expq(x);case 1:return exp2q(x);case 2:return expm1q(x);case 3:return tanhq(x);case 4:return sinhq(x);case 5:return coshq(x);case 6:return logq(x);case 7:return log1pq(x);case 8:return log2q(x);case 9:return log10q(x);case 10:return cbrtq(x);case 11:return tanq(x);case 12:return atanq(x);case 13:return asinq(x);case 14:return acosq(x);case 15:return sinq(x);case 16:return cosq(x);case 17:return erfq(x);case 18:return erfcq(x);case 19:return powq(x,y);case 20:return hypotq(x,y);default:return atan2q(y,x);}}
int main(){const char*N[]={"exp","exp2","expm1","tanh","sinh","cosh","ln","log1p","log2","log10","cbrt","tan","atan","asin","acos","sin","cos","erf","erfc","pow","hypot","atan2"};
int f;unsigned long long a,b,g;long n[22]={0},off[22]={0},ov1[22]={0};int64_t mx[22]={0};double mr[22]={0};unsigned long long ma[22],mb[22],mg[22];
while(scanf("%d %llu %llu %llu",&f,&a,&b,&g)==4){__float128 e=R(f,d(a),d(b));double c=(double)e,G=d(g);n[f]++;if(isnan(c)&&isnan(G))continue;
 int64_t k=llabs(o(c)-o(G));if(isnan(c)!=isnan(G))k=1ll<<60;if(k)off[f]++;double re=0;if(isfinite(c)&&isfinite(G)&&k<1000000){int ex;double ac=fabs(c);frexp(ac,&ex);if(ex<-1021)ex=-1021;re=(double)fabsq(((__float128)G-e)/scalbnq(1,ex-53));}
 if(k>1)ov1[f]++;if(k>mx[f]||(k==mx[f]&&re>mr[f])){mx[f]=k;mr[f]=re;ma[f]=a;mb[f]=b;mg[f]=g;}}
for(f=0;f<22;f++)printf("%-6s n=%ld off=%.2f%% >1ulp=%ld max=%lld ulp (%.3f real) at x=%.17g y=%.17g got=%.17g want=%.17g\n",N[f],n[f],100.*off[f]/n[f],ov1[f],(long long)mx[f],mr[f],d(ma[f]),d(mb[f]),d(mg[f]),(double)R(f,d(ma[f]),d(mb[f])));}
